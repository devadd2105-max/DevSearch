"""Rule-based filtering and evidence labels. These are estimates, not judgements of truth."""
import re

from .text import tokenize

# One strong phrase is enough to count as cybersecurity.
STRONG = re.compile(
    r"cyber(?!bully|netic)|malware|ransomware|phishing|botnet|spyware|intrusion detection|network security|"
    r"information security|computer security|software security|web security|cryptograph|encryption|"
    r"sql injection|cross-site|zero[- ]day|denial[- ]of[- ]service|\bddos\b|penetration test|"
    r"social engineering|access control|side[- ]channel|threat intelligence|authentication protocol|"
    r"password|firewall|adversarial attack",
    re.I,
)
# Weaker words are ambiguous ("food security"), so two different ones are needed.
WEAK = ("security", "attack", "vulnerability", "threat", "privacy", "exploit", "breach",
        "network", "software", "computer", "authentication", "protocol")


def is_cybersecurity(title, abstract, topics):
    text = " ".join([title, abstract, *topics])
    if STRONG.search(text):
        return True
    words = set(tokenize(text))
    return "security" in words and len(words & set(WEAK)) >= 2


RETRACTION_TITLE = re.compile(
    r"^\W*(retracted\b|(retraction|withdrawn)( article| paper| notice| note)?(\s*:|\s*\]|\s+-\s|\s*$|\s+of\b))", re.I
)


def is_retracted(work):
    title = work.get("title")
    return bool(work.get("is_retracted")) or bool(RETRACTION_TITLE.match(title if isinstance(title, str) else ""))


def study_type(work_type, title, abstract):
    """Return the kind of evidence, judged from the record type and the wording."""
    if work_type == "dissertation":
        return "Thesis"
    text = f"{title} {abstract}".lower()
    heading = title.lower()
    if re.search(r"systematic (literature )?review|meta-analysis|systematic mapping", text):
        return "Systematic review"
    if work_type == "review" or re.search(r"\b(literature (survey|review)|a review)\b|[:\-] a survey\b", heading):
        return "Review or survey"
    # "A survey of 500 employees" is a study of people, not a survey of the literature.
    if re.search(r"\binterview|questionnaire|participants|respondents|measurement study|case study", text):
        return "Observational study"
    if re.search(r"\ba survey\b|survey (of|on)\b", heading):
        return "Review or survey"
    if re.search(r"\bexperiment|we evaluate|we implement|dataset|testbed|simulation|accuracy of", text):
        return "Experimental study"
    return "Other research"


def publication_status(work):
    """Say where it appeared. OpenAlex cannot prove that peer review happened."""
    location = work.get("primary_location") or {}
    source = location.get("source") or {}
    if work.get("type") == "preprint" or location.get("version") == "submittedVersion":
        return "Preprint: not peer-reviewed"
    if work.get("type") == "dissertation":
        return "Examined thesis, not journal peer review"
    if location.get("version") == "publishedVersion":
        if source.get("type") == "journal":
            return "Published in a journal"
        if source.get("type") == "conference":
            return "Published at a conference"
    return "Peer review not confirmed"
