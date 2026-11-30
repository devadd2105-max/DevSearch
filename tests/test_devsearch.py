"""Tests use made-up records, so they need no network or API key."""
import random
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import requests

import app as web
from devsearch.labels import is_cybersecurity, is_retracted, publication_status, study_type
from devsearch.openalex import SearchError, fetch_works
from devsearch.pipeline import best_sentence, process, safe_url
from devsearch.rank import bm25, rank
from devsearch.text import rebuild_abstract, tokenize


def work(title, abstract="", **extra):
    index = {}
    for position, word in enumerate(abstract.split()):
        index.setdefault(word, []).append(position)
    return {"title": title, "abstract_inverted_index": index, "type": "article", **extra}


class TextAndRankingTests(unittest.TestCase):
    def test_abstract_is_rebuilt_in_order(self):
        self.assertEqual(rebuild_abstract({"b": [1], "a": [0, 2]}), "a b a")

    def test_bad_abstracts(self):
        for bad in (None, [], "text", 5, {"a": None}, {"a": ["x"]}):
            with self.subTest(bad=bad):
                self.assertEqual(rebuild_abstract(bad), "")

    def test_tokenize(self):
        self.assertEqual(tokenize("The Attacks on a Class"), ["attack", "class"])
        self.assertEqual(tokenize(None), [])

    def test_bm25(self):
        scores = bm25("phishing attacks", [tokenize("phishing attack study"), tokenize("soil chemistry")])
        self.assertGreater(scores[0], scores[1])
        self.assertEqual(bm25("x", []), [])
        self.assertEqual(bm25("x", [[], []]), [0.0, 0.0])

    def test_rank_empty(self):
        self.assertEqual(rank("malware", []), [])

    def test_best_sentence_is_shortened(self):
        self.assertLessEqual(len(best_sentence("malware", "malware " * 200)), 320)
        self.assertEqual(best_sentence("malware", "Nothing relevant."), "")


class LabelTests(unittest.TestCase):
    def test_cybersecurity_filter(self):
        yes = ["Malware analysis", "Phishing emails", "Ransomware recovery", "Cybersecurity skills",
               "SQL injection defence", "A zero-day market", "DDoS mitigation", "Password managers",
               "Network intrusion detection", "Software security vulnerability study"]
        no = ["Food security and drought", "Cyberbullying in schools", "Cybernetics history",
              "Social security pensions", "Heart attack outcomes", "Energy security policy", "Soil chemistry"]
        for title in yes + no:
            with self.subTest(title=title):
                self.assertEqual(is_cybersecurity(title, "", []), title in yes)

    def test_real_world_false_positives(self):
        """Wording that let off-topic papers through in a live search."""
        for title in ("Climate threats and food security vulnerability", "Social engineering in Singapore",
                      "Confucian ideology and social engineering", "Food security: attack on hunger networks"):
            with self.subTest(title=title):
                self.assertFalse(is_cybersecurity(title, "", []))
        for title in ("Social engineering attacks on staff", "Web server vulnerability study",
                      "Zero trust migration", "How hackers work"):
            with self.subTest(title=title):
                self.assertTrue(is_cybersecurity(title, "", []))

    def test_unrelated_words_in_different_sentences(self):
        abstract = "Food security faces a threat. We used computer models and online data."
        self.assertFalse(is_cybersecurity("Climate change and food security", abstract, []))

    def test_retraction_titles(self):
        yes = ["RETRACTED: Filters", "Retracted article: Filters", "[RETRACTED] Filters",
               "Retraction Note: Filters", "Withdrawn: Filters", "Retraction of: Filters"]
        no = ["Retraction-resistant ledgers for security", "How users react to withdrawn apps",
              "Detecting retracted certificates"]
        for title in yes + no:
            with self.subTest(title=title):
                self.assertEqual(is_retracted({"title": title}), title in yes)

    def test_study_types(self):
        cases = [
            ("dissertation", "Anything", "", "Thesis"),
            ("article", "A systematic literature review of phishing", "", "Systematic review"),
            ("article", "Phishing", "We run a meta-analysis.", "Systematic review"),
            ("review", "Phishing", "", "Review or survey"),
            ("article", "Phishing detection: A survey", "", "Review or survey"),
            ("article", "A survey of malware techniques", "", "Review or survey"),
            ("article", "A survey of employees", "500 respondents answered.", "Observational study"),
            ("article", "Passwords", "We interviewed users.", "Observational study"),
            ("article", "Detector", "We evaluate it on a dataset.", "Experimental study"),
            ("article", "Thoughts on keys", "", "Other research"),
            ("article", "Keys", "We propose a scheme for key exchange.", "Proposed method"),
            ("article", "Keys", "This paper presents a firewall.", "Proposed method"),
            ("article", "A novel intrusion detection framework", "", "Proposed method"),
            ("article", "Detector", "We propose a model. It achieves 99% accuracy.", "Experimental study"),
            ("article", "Detector", "The proposed model achieved a high detection rate.", "Experimental study"),
        ]
        for kind, title, abstract, expected in cases:
            with self.subTest(title=title, abstract=abstract):
                self.assertEqual(study_type(kind, title, abstract), expected)

    def test_publication_status(self):
        def record(kind="article", version="publishedVersion", source="journal"):
            return {"type": kind, "primary_location": {"version": version, "source": {"type": source}}}

        self.assertEqual(publication_status(record()), "Published in a journal")
        self.assertEqual(publication_status(record(source="conference")), "Published at a conference")
        self.assertEqual(publication_status(record(kind="preprint")), "Preprint: not peer-reviewed")
        self.assertEqual(publication_status(record(version="submittedVersion")), "Peer review not confirmed")
        self.assertIn("thesis", publication_status(record(kind="dissertation")))
        self.assertEqual(publication_status(record(source="repository")), "Peer review not confirmed")
        self.assertEqual(publication_status({}), "Peer review not confirmed")


class PipelineTests(unittest.TestCase):
    def test_removals(self):
        results = process("phishing", [
            work("Phishing detection"), work("Phishing Detection"), work("Phishing trends", is_retracted=True),
            work("RETRACTED: Phishing filters"), work("Food security and drought"), work(""),
            work("Phishing front matter", is_paratext=True),
        ])
        self.assertEqual([r["title"] for r in results], ["Phishing detection"])

    def test_title_markup(self):
        self.assertEqual(process("malware", [work("<i>Malware</i> &amp; defences")])[0]["title"], "Malware & defences")
        self.assertEqual(process("malware", [work("Malware where n < 5 and m > 2")])[0]["title"],
                         "Malware where n < 5 and m > 2")

    def test_unsafe_links(self):
        for bad in ("javascript:alert(1)", "data:text/html,x", "//evil", None, 5):
            with self.subTest(bad=bad):
                self.assertEqual(safe_url(bad), "")

    def test_malformed_records_never_crash(self):
        junk = [None, 0, -3, "", "text", [], [None], ["x"], {}, {"a": None}, {"display_name": None}, True, 3.5]
        fields = ["title", "abstract_inverted_index", "primary_location", "topics", "authorships",
                  "publication_year", "cited_by_count", "doi", "id", "type", "is_retracted", "locations"]
        rng = random.Random(7)
        for number in range(500):
            record = work(f"Malware study {number}", "We evaluate malware.")
            for field in rng.sample(fields, 4):
                record[field] = rng.choice(junk)
            with self.subTest(number=number):
                for paper in process("malware", [record, rng.choice(junk)]):
                    self.assertGreaterEqual(paper["citations"], 0)

    def test_large_batch_is_fast(self):
        batch = [work(f"Malware sample {n}", "We evaluate malware on a dataset. " * 50) for n in range(1000)]
        start = time.perf_counter()
        self.assertEqual(len(process("malware dataset", batch)), 1000)
        self.assertLess(time.perf_counter() - start, 5)


class ClientTests(unittest.TestCase):
    def test_errors_do_not_leak_the_key(self):
        session = mock.Mock()
        session.get.side_effect = requests.ConnectionError("url?api_key=SECRET")
        with self.assertRaises(SearchError) as caught:
            fetch_works("malware", "SECRET", session=session)
        self.assertNotIn("SECRET", str(caught.exception))

    def test_limit_message_depends_on_key(self):
        session = mock.Mock()
        session.get.return_value = mock.Mock(status_code=429)
        for key, expected in ((None, "Set OPENALEX_API_KEY"), ("k", "Try again tomorrow")):
            with self.subTest(key=key), self.assertRaisesRegex(SearchError, expected):
                fetch_works("malware", key, session=session)

    def test_requests_only_the_fields_it_reads(self):
        session = mock.Mock()
        session.get.return_value = mock.Mock(status_code=200, json=mock.Mock(return_value={"results": []}))
        fetch_works("malware", session=session)
        fields = session.get.call_args.kwargs["params"]["select"].split(",")
        for name in ("title", "type", "is_retracted", "is_paratext", "abstract_inverted_index", "primary_location", "locations",
                     "topics", "authorships", "publication_year", "cited_by_count", "doi", "id"):
            with self.subTest(name=name):
                self.assertIn(name, fields)

    def test_bad_replies(self):
        for status in (401, 403, 429, 500, 503, 200):
            session = mock.Mock()
            session.get.return_value = mock.Mock(status_code=status, json=mock.Mock(side_effect=ValueError))
            with self.subTest(status=status), self.assertRaises(SearchError):
                fetch_works("malware", session=session)


class WebTests(unittest.TestCase):
    def setUp(self):
        web.cache.clear()
        web.limiter.clear()
        self.client = web.app.test_client()
        patcher = mock.patch.object(web, "fetch_works", return_value=[work("Ransomware study")])
        self.fetch = patcher.start()
        self.addCleanup(patcher.stop)

    def test_pages_and_headers(self):
        for path in ("/", "/static/app.js", "/static/style.css", "/static/icon.svg"):
            with self.subTest(path=path), self.client.get(path) as response:
                self.assertEqual(response.status_code, 200)
                self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])

    def test_query_length(self):
        for query, status in (("", 400), ("ab", 400), ("   a   ", 400), ("abc", 200), ("a" * 200, 200), ("a" * 201, 400)):
            with self.subTest(query=query[:10], length=len(query)):
                self.assertEqual(self.client.get("/api/search", query_string={"q": query}).status_code, status)

    def test_hostile_queries(self):
        for query in ("<script>alert(1)</script>", "' OR 1=1 --", "../../etc/passwd", "%00%00%00",
                      "${jndi:ldap://x}", "ransomware ‮\u0000", "网络安全研究", "🔥🔥🔥"):
            web.limiter.clear()
            with self.subTest(query=query):
                self.assertEqual(self.client.get("/api/search", query_string={"q": query}).status_code, 200)

    def test_repeat_searches_are_cached(self):
        for query in ("ransomware", "  RANSOMWARE ", "Ransomware"):
            self.client.get("/api/search", query_string={"q": query})
        self.assertEqual(self.fetch.call_count, 1)

    def test_simultaneous_searches_make_one_call(self):
        gate = threading.Event()
        self.fetch.side_effect = lambda *a: (gate.wait(1), [work("Ransomware study")])[1]
        with ThreadPoolExecutor(20) as pool:
            jobs = [pool.submit(web.run_search, "ransomware") for _ in range(20)]
            gate.set()
            self.assertTrue(all(job.result() for job in jobs))
        self.assertEqual(self.fetch.call_count, 1)

    def test_cache_is_bounded_and_expires(self):
        for number in range(web.CACHE_SIZE + 20):
            web.run_search(f"ransomware {number}")
        self.assertEqual(len(web.cache.entries), web.CACHE_SIZE)
        calls = self.fetch.call_count
        with mock.patch.object(web.time, "monotonic", return_value=time.monotonic() + web.CACHE_SECONDS + 1):
            web.run_search(f"ransomware {web.CACHE_SIZE}")
        self.assertEqual(self.fetch.call_count, calls + 1)

    def test_errors_are_not_cached(self):
        self.fetch.side_effect = [SearchError("down"), [work("Ransomware study")]]
        self.assertEqual(self.client.get("/api/search?q=ransomware").status_code, 502)
        self.assertEqual(self.client.get("/api/search?q=ransomware").status_code, 200)

    def test_unexpected_errors_stay_private(self):
        self.fetch.side_effect = RuntimeError("SECRET")
        with self.assertLogs(web.app.logger):
            response = self.client.get("/api/search?q=ransomware")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("SECRET", response.get_data(as_text=True))

    def test_rate_limit(self):
        codes = [self.client.get("/api/search?q=ransomware").status_code for _ in range(web.RATE_LIMIT + 5)]
        self.assertEqual(codes.count(200), web.RATE_LIMIT)
        self.assertEqual(codes.count(429), 5)


if __name__ == "__main__":
    unittest.main()
