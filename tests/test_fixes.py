"""One test for each problem found while testing the live site."""
import unittest
from unittest import mock

from flask import Flask, request

import app as web
from devsearch.labels import is_cybersecurity, publication_status, study_type
from devsearch.openalex import ALLOWED_TYPES
from devsearch.spelling import suggest
from tests.test_devsearch import work


class LabelFixes(unittest.TestCase):
    def test_reviews_with_words_in_between(self):
        for title in ("Zero Trust Architecture (ZTA): A Comprehensive Survey",
                      "AI-Based Ransomware Detection: A Comprehensive Review",
                      "Intrusion detection system: A comprehensive review",
                      "Exploring the evidence for email phishing training: A scoping review",
                      "Migrating to Zero Trust Architecture: Reviews and Challenges"):
            with self.subTest(title=title):
                self.assertEqual(study_type("article", title, "We propose a model."), "Review or survey")

    def test_peer_review_systems_are_not_reviews(self):
        self.assertEqual(study_type("article", "A secure review system for firewalls", ""), "Other research")

    def test_experiment_beats_mention_of_people(self):
        abstract = "Researchers conducted a large-scale experiment that tracked workers. Participants got emails."
        self.assertEqual(study_type("article", "Going spear phishing", abstract), "Experimental study")
        self.assertEqual(study_type("article", "Passwords", "We interviewed participants."), "Observational study")

    def test_repository_copy_of_a_book_is_not_a_preprint(self):
        book = {"type": "article", "primary_location": {
            "version": "submittedVersion", "source": {"type": "repository", "display_name": "CERN Document Server"}}}
        self.assertEqual(publication_status(book), "Peer review not confirmed")

    def test_real_preprints_still_say_so(self):
        arxiv = {"type": "article", "primary_location": {
            "version": "submittedVersion", "source": {"type": "repository", "display_name": "arXiv"}}}
        self.assertEqual(publication_status(arxiv), "Preprint: not peer-reviewed")

    def test_conference_papers(self):
        self.assertIn("conference-paper", ALLOWED_TYPES.split("|"))
        series = {"type": "conference-paper", "primary_location": {
            "version": "publishedVersion", "source": {"type": "book series"}}}
        self.assertEqual(publication_status(series), "Published at a conference")
        copy = {"type": "preprint", "primary_location": {"version": "submittedVersion"},
                "locations": [None, "x", {"source": {"type": "conference"}}]}
        self.assertEqual(publication_status(copy), "Published at a conference")
        unclear = {"type": "conference-paper", "primary_location": {}, "locations": 5}
        self.assertEqual(publication_status(unclear), "Conference paper: peer review not confirmed")

    def test_cyber_physical_alone_is_not_enough(self):
        editorial = "This issue covers utility financial and cyber-physical resilience, and water reuse."
        self.assertFalse(is_cybersecurity("Sheet Cake for Standards", editorial, []))
        self.assertTrue(is_cybersecurity("Attacks on cyber-physical systems", "", []))
        # Journals often use a typographic dash, which the live record did.
        for dash in "\u2010\u2011\u2012\u2013\u2014":
            with self.subTest(dash=ascii(dash)):
                self.assertFalse(is_cybersecurity("Sheet Cake", editorial.replace("-", dash), []))


class SearchHelpFixes(unittest.TestCase):
    def test_suggestions(self):
        self.assertEqual(suggest("ransomwear detction"), "ransomware detection")
        self.assertEqual(suggest("phising emials"), "phishing emials")
        for fine in ("ransomware detection", "passwords", "chocolate cake recipe", "网络安全防护", "iot"):
            with self.subTest(fine=fine):
                self.assertEqual(suggest(fine), "")

    def test_api_sends_a_suggestion_only_when_results_are_few(self):
        web.cache.clear()
        web.limiter.clear()
        client = web.app.test_client()
        with mock.patch.object(web, "fetch_works", return_value=[]):
            self.assertEqual(client.get("/api/search?q=ransomwear").json["suggestion"], "ransomware")
        many = [work(f"Malware study {n}") for n in range(8)]
        with mock.patch.object(web, "fetch_works", return_value=many):
            self.assertEqual(client.get("/api/search?q=malwear").json["suggestion"], "")

    def test_forwarded_address_is_used_only_behind_a_known_proxy(self):
        for environ, expected in (({}, "127.0.0.1"), ({"CODESPACES": "true"}, "9.9.9.9"),
                                  ({"TRUST_PROXY": "1"}, "9.9.9.9")):
            with self.subTest(environ=environ):
                other = Flask("proxy-test")
                other.add_url_rule("/", view_func=lambda: request.remote_addr)
                web.trust_one_proxy(other, environ)
                reply = other.test_client().get("/", headers={"X-Forwarded-For": "1.1.1.1, 9.9.9.9"})
                self.assertEqual(reply.text, expected)


if __name__ == "__main__":
    unittest.main()
