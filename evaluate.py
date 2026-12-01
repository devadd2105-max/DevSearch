"""Measure DevSearch against OpenAlex's own order, using your judgements.

    python evaluate.py collect    write evaluation.csv for you to mark
    python evaluate.py score      report the results once it is marked
"""
import csv
import os
import sys

from devsearch.openalex import SearchError, fetch_works
from devsearch.pipeline import process, unique_papers

QUERIES = [
    "phishing awareness training", "password reuse", "ransomware detection", "zero trust architecture",
    "sql injection prevention", "iot botnet", "intrusion detection", "social engineering attacks",
    "post-quantum cryptography", "cross-site scripting",
]
TOP = 5
FILE = "evaluation.csv"
COLUMNS = ["query", "devsearch_rank", "openalex_rank", "title", "url", "label", "relevant", "label_correct"]


def safe_cell(text):
    """Stop a spreadsheet from running a title as a formula."""
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


def rows_for(query, works):
    """One row per paper in either top list, so each paper is only judged once."""
    original = unique_papers(works)[:TOP]
    ours = process(query, works)[:TOP]
    def key(p):
        return (p["title"], p["url"])

    openalex_rank = {key(p): i for i, p in enumerate(original, 1)}
    our_rank = {key(p): i for i, p in enumerate(ours, 1)}
    papers = {key(p): p for p in [*ours, *original]}
    # Alphabetical order hides which ranking chose a paper while you judge it.
    return [
        {"query": query, "devsearch_rank": our_rank.get(k, ""), "openalex_rank": openalex_rank.get(k, ""),
         "title": safe_cell(title), "url": paper["url"], "label": paper["study_type"],
         "relevant": "", "label_correct": ""}
        for k, paper in sorted(papers.items())
        for title in [k[0]]
    ]


def yes_no(value):
    return {"y": True, "yes": True, "n": False, "no": False}.get((value or "").strip().lower())


def score(rows):
    """Share of relevant papers in each top list, and share of correct labels. None if unmarked."""
    def share(values):
        marked = [v for v in values if v is not None]
        return sum(marked) / len(marked) if marked else None

    return {
        "DevSearch relevant in top 5": share(yes_no(r["relevant"]) for r in rows if r["devsearch_rank"]),
        "OpenAlex relevant in top 5": share(yes_no(r["relevant"]) for r in rows if r["openalex_rank"]),
        "Labels correct": share(yes_no(r["label_correct"]) for r in rows),
    }


def collect():
    if os.path.exists(FILE):
        sys.exit(f"{FILE} already exists. Rename it first, so your marks are not overwritten.")
    key = os.environ.get("OPENALEX_API_KEY")
    try:
        rows = [row for query in QUERIES for row in rows_for(query, fetch_works(query, key))]
    except SearchError as error:
        sys.exit(str(error))
    with open(FILE, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows to {FILE}. Mark 'relevant' and 'label_correct' with y or n.")


def report():
    if not os.path.exists(FILE):
        sys.exit(f"No {FILE} yet. Run: python evaluate.py collect")
    with open(FILE, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    unmarked = sum(yes_no(r["relevant"]) is None for r in rows)
    if unmarked:
        print(f"Warning: {unmarked} of {len(rows)} rows have no 'relevant' mark. Figures are partial.")
    for name, value in score(rows).items():
        print(f"{name}: {'not marked' if value is None else f'{value:.0%}'}")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    {"collect": collect, "score": report}.get(command, lambda: sys.exit(__doc__))()
