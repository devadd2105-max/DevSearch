"""Turn raw OpenAlex records into ranked, labelled results."""
import html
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


def as_dict(value):
    return value if isinstance(value, dict) else {}


def as_text(value):
    return value if isinstance(value, str) else ""


def dicts(value):
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def clean(value):
    """Plain text from a title that may contain HTML tags or entities."""
    without_tags = re.sub(r"</?[a-zA-Z][^<>]*>", "", html.unescape(as_text(value)))
    return " ".join(without_tags.split())


def safe_url(*candidates):
    return next((u for u in map(as_text, candidates) if u.startswith(("https://", "http://"))), "")


def to_paper(work):
    """Return a clean paper, or None if it should not be shown."""
    work = as_dict(work)
    title = re.sub(r"^title\s*:\s*", "", clean(work.get("title")), flags=re.I)
    if not title or is_retracted({**work, "title": title}) or work.get("is_paratext"):
        return None
    location = as_dict(work.get("primary_location"))
    source = as_dict(location.get("source"))
    work = {**work, "primary_location": {**location, "source": source}}
    abstract = clean(rebuild_abstract(work.get("abstract_inverted_index")))
    topics = [as_text(t.get("display_name")) for t in dicts(work.get("topics"))]
    if not is_cybersecurity(title, abstract, topics):
        return None
    authors = [clean(as_dict(a.get("author")).get("display_name")) for a in dicts(work.get("authorships"))]
    year, citations = work.get("publication_year"), work.get("cited_by_count")
    return {
        "title": title,
        "abstract": abstract,
        "authors": [a for a in authors if a],
        "year": year if isinstance(year, int) else None,
        "venue": clean(source.get("display_name")),
        "url": safe_url(work.get("doi"), location.get("landing_page_url"), work.get("id")),
        "citations": citations if isinstance(citations, int) and citations > 0 else 0,
        "study_type": study_type(work.get("type"), title, abstract),
        "status": publication_status(work),
    }


def same_paper(a, b):
    """Titles already match. Different first authors mean different papers."""
    if a["url"] and a["url"] == b["url"]:
        return True
    if not a["authors"] or not b["authors"]:
        return True
    return a["authors"][0].casefold() == b["authors"][0].casefold()


def unique_papers(works):
    """Clean, filtered and de-duplicated papers, still in OpenAlex's order.

    Of two copies of one paper, the published one is kept.
    """
    seen, papers = {}, []
    for work in works if isinstance(works, list) else []:
        paper = to_paper(work)
        if not paper:
            continue
        # Non-Latin titles fall back to the exact text.
        key = " ".join(tokenize(paper["title"])) or paper["title"].casefold()
        copies = seen.setdefault(key, [])
        match = next((i for i in copies if same_paper(papers[i], paper)), None)
        if match is None:
            copies.append(len(papers))
            papers.append(paper)
        elif paper["status"].startswith("Published") and not papers[match]["status"].startswith("Published"):
            papers[match] = paper
    return papers


def process(query, works):
    ranked = rank(query, unique_papers(works))
    for paper in ranked:
        paper["evidence"] = best_sentence(query, paper.pop("abstract"))
    return ranked
