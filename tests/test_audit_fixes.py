"""One test for each audit finding that can be checked without a browser."""
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import app as web
from devsearch.labels import is_cybersecurity, study_type
from devsearch.openalex import SearchError, fetch_works
from devsearch.pipeline import process, unique_papers
from devsearch.spelling import suggest
from tests.test_devsearch import work


def reply(status=200, body=None):
    session = mock.Mock()
    session.get.return_value = mock.Mock(status_code=status, json=mock.Mock(return_value=body))
    return session


class LabelAndFilterTests(unittest.TestCase):
    def test_negated_and_attributed_wording(self):
        for abstract, wrong in (("We did not conduct any experiments.", "Experimental study"),
                                ("Prior work conducted experiments; we only argue a position.", "Experimental study"),
                                ("Unlike a systematic review, this essay gives one view.", "Systematic review")):
            with self.subTest(abstract=abstract):
                self.assertNotEqual(study_type("article", "Phishing", abstract), wrong)
        self.assertEqual(study_type("article", "Keys", "We conducted a controlled experiment."), "Experimental study")

    def test_other_senses_of_hacking(self):
        self.assertFalse(is_cybersecurity("Growth hacking for startups", "", []))
        self.assertFalse(is_cybersecurity("Life hacking and productivity", "", []))
        for title in ("Keylogger detection", "Detecting trojans in integrated circuits", "Secure multiparty computation"):
            with self.subTest(title=title):
                self.assertTrue(is_cybersecurity(title, "", []))


class DuplicateTests(unittest.TestCase):
    def paper(self, author, doi, **extra):
        return work("Phishing study", "We study phishing.", doi=doi,
                    authorships=[{"author": {"display_name": author}}], **extra)

    def test_different_authors_are_different_papers(self):
        self.assertEqual(len(unique_papers([self.paper("Ann", "https://a"), self.paper("Bob", "https://b")])), 2)

    def test_published_copy_is_preferred(self):
        journal = {"version": "publishedVersion", "source": {"type": "journal"}}
        papers = unique_papers([self.paper("Ann", "https://a", type="preprint"),
                                self.paper("Ann", "https://b", primary_location=journal)])
        self.assertEqual([p["status"] for p in papers], ["Published in a journal"])

    def test_title_prefix_is_removed(self):
        self.assertEqual(process("password", [work("Title: Password habits")])[0]["title"], "Password habits")


class UpstreamTests(unittest.TestCase):
    def test_operator_symbols_are_not_sent(self):
        session = reply(body={"results": []})
        fetch_works("sql* injection~ {x}", session=session)
        self.assertEqual(session.get.call_args.kwargs["params"]["search"], "sql injection x")

    def test_symbols_only_makes_no_call(self):
        session = reply(body={"results": []})
        self.assertEqual(fetch_works("*** ~~~", session=session), [])
        session.get.assert_not_called()

    def test_odd_replies_are_search_errors(self):
        for body in ([], None, "text", {"results": 5}):
            with self.subTest(body=body), self.assertRaises(SearchError):
                fetch_works("malware", session=reply(body=body))


class ServerTests(unittest.TestCase):
    def setUp(self):
        web.cache.clear()
        web.limiter.clear()
        self.client = web.app.test_client()

    def test_waiting_searches_share_one_failure(self):
        started, release, calls = threading.Event(), threading.Event(), []

        def fail():
            calls.append(1)
            started.set()
            release.wait(2)
            raise SearchError("down")

        with ThreadPoolExecutor(5) as pool:
            first = pool.submit(web.cache.get, "q", fail)
            started.wait(2)
            others = [pool.submit(web.cache.get, "q", fail) for _ in range(4)]
            threading.Timer(0.2, release.set).start()
            for job in [first, *others]:
                with self.assertRaises(SearchError):
                    job.result()
        self.assertEqual(len(calls), 1)
        self.assertEqual(web.cache.get("q", lambda: "ok"), "ok")

    def test_rate_limit_says_when_to_retry(self):
        with mock.patch.object(web, "fetch_works", return_value=[]):
            for _ in range(web.RATE_LIMIT):
                self.client.get("/api/search?q=malware")
            response = self.client.get("/api/search?q=malware")
        self.assertEqual(response.status_code, 429)
        self.assertTrue(1 <= int(response.headers["Retry-After"]) <= 60)

    def test_full_limiter_forgets_only_the_oldest(self):
        limiter = web.RateLimiter(limit=1, capacity=3)
        for who in "abcd":
            limiter.wait(who)
        self.assertEqual(list(limiter.hits), ["b", "c", "d"])
        self.assertGreater(limiter.wait("d"), 0)

    def test_upstream_failures_are_logged(self):
        with mock.patch.object(web, "fetch_works", side_effect=SearchError("down")), \
                self.assertLogs(web.app.logger, "WARNING"):
            self.assertEqual(self.client.get("/api/search?q=malware").status_code, 502)

    def test_api_headers_and_errors(self):
        response = self.client.post("/api/search")
        self.assertEqual((response.status_code, response.is_json), (405, True))
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn("camera=()", response.headers["Permissions-Policy"])


class SpellingTests(unittest.TestCase):
    def test_real_words_are_left_alone(self):
        for word in "secret protect police election media engineer forensic tracking tunnel secured trusted privacy".split():
            with self.subTest(word=word):
                self.assertEqual(suggest(word), "")


if __name__ == "__main__":
    unittest.main()
