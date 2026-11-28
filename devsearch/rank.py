"""BM25 ranking, written from scratch."""
import math
from collections import Counter

from .text import tokenize


def bm25(query, documents, k1=1.5, b=0.75):
    """Score each document (a list of tokens) against the query."""
    if not documents:
        return []
    terms = set(tokenize(query))
    average = sum(map(len, documents)) / len(documents) or 1
    frequency = Counter(term for doc in documents for term in set(doc))
    total = len(documents)
    scores = []
    for doc in documents:
        counts = Counter(doc)
        score = 0.0
        for term in terms:
            if not counts[term]:
                continue
            idf = math.log(1 + (total - frequency[term] + 0.5) / (frequency[term] + 0.5))
            score += idf * counts[term] * (k1 + 1) / (counts[term] + k1 * (1 - b + b * len(doc) / average))
        scores.append(score)
    return scores


def rank(query, papers):
    """Blend our BM25 score, OpenAlex's order and a small citation boost."""
    if not papers:
        return []
    # The title is repeated so that a title match counts three times.
    documents = [tokenize(f"{p['title']} " * 3 + p["abstract"]) for p in papers]
    scores = bm25(query, documents)
    best = max(scores) or 1
    most_cited = max(math.log1p(p["citations"]) for p in papers) or 1
    for position, (paper, score) in enumerate(zip(papers, scores)):
        paper["score"] = round(
            0.65 * score / best
            + 0.25 * (1 - position / len(papers))
            + 0.10 * math.log1p(paper["citations"]) / most_cited,
            4,
        )
    return sorted(papers, key=lambda p: p["score"], reverse=True)
