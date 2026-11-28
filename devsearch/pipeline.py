"""Turn raw OpenAlex records into ranked, labelled results."""
import re

from .labels import is_cybersecurity, is_retracted, publication_status, study_type
from .rank import rank
from .text import rebuild_abstract, tokenize


def best_sentence(query, abstract):
    """The abstract sentence sharing the most words with the query, quoted as written."""
    terms = set(tokenize(query))
    sentences = re.split(r"(?<=[.!?])\s+", abstract)
    best = max(sentences, key=lambda s: len(terms & set(tokenize(s))), default="")
    if not terms & set(tokenize(best)):
        return ""
    return best if len(best) <= 320 else best[:317].rsplit(" ", 1)[0] + "..."


def safe_url(*candidates):
    return next((u for u in candidates if u and u.startswith(("https://", "http://"))), "")


def to_paper(work):
    """Return a clean paper, or None if it should not be shown."""
    title = re.sub(r"<[^>]+>", "", work.get("title") or "").strip()
    if not title or is_retracted(work) or work.get("is_paratext"):
        return None
    abstract = rebuild_abstract(work.get("abstract_inverted_index"))
    topics = [t.get("display_name") or "" for t in work.get("topics") or []]
    if not is_cybersecurity(title, abstract, topics):
        return None
    location = work.get("primary_location") or {}
    authors = [(a.get("author") or {}).get("display_name") for a in work.get("authorships") or []]
    return {
        "title": title,
        "abstract": abstract,
        "authors": [a for a in authors if a],
        "year": work.get("publication_year"),
        "venue": (location.get("source") or {}).get("display_name") or "",
        "url": safe_url(work.get("doi"), location.get("landing_page_url"), work.get("id")),
        "citations": work.get("cited_by_count") or 0,
        "study_type": study_type(work.get("type"), title, abstract),
        "status": publication_status(work),
    }


def process(query, works):
    seen, papers = set(), []
    for work in works:
        paper = to_paper(work)
        if not paper:
            continue
        key = " ".join(tokenize(paper["title"]))  # same title = same paper
        if key in seen:
            continue
        seen.add(key)
        papers.append(paper)
    ranked = rank(query, papers)
    for paper in ranked:
        paper["evidence"] = best_sentence(query, paper.pop("abstract"))
    return ranked
