"""Tests use made-up records, so they need no network or API key."""
import unittest
from unittest import mock

import requests

import app as web
from devsearch.openalex import SearchError, fetch_works
from devsearch.pipeline import process
from devsearch.rank import bm25
from devsearch.text import rebuild_abstract, tokenize


def work(title, abstract="", **extra):
    index = {}
    for position, word in enumerate(abstract.split()):
        index.setdefault(word, []).append(position)
    return {"title": title, "abstract_inverted_index": index, "type": "article", **extra}


class DevSearchTests(unittest.TestCase):
    def test_abstract_is_rebuilt_in_order(self):
        self.assertEqual(rebuild_abstract({"b": [1], "a": [0, 2]}), "a b a")

    def test_bm25_prefers_matching_document(self):
        scores = bm25("phishing attacks", [tokenize("phishing attack study"), tokenize("soil chemistry")])
        self.assertGreater(scores[0], scores[1])

    def test_retracted_off_topic_and_duplicates_are_removed(self):
        results = process("phishing", [
            work("Phishing detection"),
            work("Phishing Detection"),
            work("Phishing trends", is_retracted=True),
            work("RETRACTED: Phishing filters"),
            work("Food security and drought"),
        ])
        self.assertEqual([r["title"] for r in results], ["Phishing detection"])

    def test_labels_and_evidence_sentence(self):
        result = process("password reuse", [work(
            "Password habits", "We interviewed people. Password reuse was common among participants.",
            type="preprint")])[0]
        self.assertEqual(result["study_type"], "Observational study")
        self.assertEqual(result["status"], "Preprint: not peer-reviewed")
        self.assertEqual(result["evidence"], "Password reuse was common among participants.")

    def test_unsafe_links_are_dropped(self):
        self.assertEqual(process("malware", [work("Malware", doi="javascript:alert(1)")])[0]["url"], "")

    def test_errors_do_not_leak_the_key(self):
        session = mock.Mock()
        session.get.side_effect = requests.ConnectionError("url?api_key=SECRET")
        with self.assertRaises(SearchError) as caught:
            fetch_works("malware", "SECRET", session=session)
        self.assertNotIn("SECRET", str(caught.exception))

    def test_web_routes(self):
        web.run_search.cache_clear()
        client = web.app.test_client()
        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/api/search?q=a").status_code, 400)
        with mock.patch.object(web, "fetch_works", return_value=[work("Ransomware study")]):
            response = client.get("/api/search?q=ransomware")
        self.assertEqual(response.get_json()["results"][0]["title"], "Ransomware study")


if __name__ == "__main__":
    unittest.main()
