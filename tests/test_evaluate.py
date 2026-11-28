import unittest

from devsearch.rank import rank
from evaluate import TOP, rows_for, safe_cell, score


def work(title, abstract=""):
    return {"title": title, "type": "article",
            "abstract_inverted_index": {w: [i] for i, w in enumerate(abstract.split())}}


class EvaluationTests(unittest.TestCase):
    def test_abstract_wins_between_similar_papers(self):
        # Neighbours in a long list: OpenAlex's order barely separates them.
        papers = [{"title": "Malware", "abstract": "", "citations": 0, "id": 1},
                  {"title": "Malware", "abstract": "malware", "citations": 0, "id": 2}]
        papers += [{"title": "Other", "abstract": "", "citations": 0, "id": n} for n in range(3, 30)]
        self.assertEqual(rank("malware", papers)[0]["id"], 2)

    def test_abstract_does_not_beat_much_more_relevant_paper(self):
        papers = [{"title": "Ransomware recovery", "abstract": "", "citations": 0},
                  {"title": "Network study", "abstract": "firewall logs", "citations": 0}]
        self.assertEqual(rank("ransomware recovery", papers)[0]["title"], "Ransomware recovery")

    def test_rows_list_each_paper_once(self):
        rows = rows_for("malware", [work(f"Malware sample {n}") for n in range(20)])
        self.assertEqual(len(rows), len({r["title"] for r in rows}))
        for column in ("devsearch_rank", "openalex_rank"):
            self.assertEqual(sorted(r[column] for r in rows if r[column]), list(range(1, TOP + 1)))

    def test_score(self):
        def row(ours, theirs, relevant, label=""):
            return {"devsearch_rank": ours, "openalex_rank": theirs, "relevant": relevant, "label_correct": label}

        result = score([row("1", "", "y", "y"), row("2", "1", "N", "n"), row("", "2", "yes")])
        self.assertEqual(result["DevSearch relevant in top 5"], 0.5)
        self.assertEqual(result["OpenAlex relevant in top 5"], 0.5)
        self.assertEqual(result["Labels correct"], 0.5)
        self.assertIsNone(score([row("1", "1", "")])["Labels correct"])

    def test_formula_titles_are_defused(self):
        self.assertEqual(safe_cell("=HYPERLINK(1)"), "'=HYPERLINK(1)")


if __name__ == "__main__":
    unittest.main()
