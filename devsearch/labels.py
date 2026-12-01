"""Rule-based filtering and evidence labels. These are estimates, not judgements of truth."""
import re

from .text import tokenize

# One strong phrase is enough to count as cybersecurity.
STRONG = re.compile(
    r"cyber(?!bully|netic|[ \-\u2010-\u2015]?physical)|malware|ransomware|phishing|botnet|spyware|intrusion detection|network security|"
    r"information security|computer security|software security|web security|iot security|cryptograph|encryption|"
    r"sql injection|cross-site|zero[- ]day|zero[- ]trust|denial[- ]of[- ]service|\bddos\b|penetration test|"
    r"access control|side[- ]channel|threat intelligence|authentication protocol|man[- ]in[- ]the[- ]middle|"
    r"data breach|(?<!growth )(?<!life )\bhack(er|ers|ing)\b|password|firewall|adversarial attack|"
    r"key[- ]?logg(er|ers|ing)\b|\btrojans? (detection|horse)|hardware trojan|detecting trojans|"
    r"anonymity network|secure multi[- ]?party|spam (filter|detection)|\bfuzz(ing)? (the )?(\w+ )?(kernel|protocol|firmware|browser)",
    re.I,
)
# Otherwise a security word needs a computing word beside it. "Food security" and its
# "threats" and "vulnerability" must not count.
SECURITY = {"security", "attack", "vulnerability", "threat", "privacy", "exploit", "breach"}
COMPUTING = set(tokenize("computer computing software internet web server authentication firmware "
                         "online digital malicious email iot"))
# "Social engineering" is also a sociology term, so it needs a sign of deception or attack.
DECEPTION = re.compile(r"\b(attack|attacks|attacker|attackers|scam|scams|fraud|deception|victims?)\b", re.I)


OTHER_SECURITY = re.compile(r"\b(food|soil|water|energy|social|job|income|livelihood|nutrition) security\b", re.I)


# "Cyber-physical" names a kind of system, so it needs a security word beside it.
CYBER_PHYSICAL = re.compile(r"cyber[ \-\u2010-\u2015]?physical", re.I)


def is_cybersecurity(title, abstract, topics):
    text = " ".join([title, abstract, *topics])
    if STRONG.search(text):
        return True
    if re.search(r"social engineering", text, re.I) and DECEPTION.search(text):
        return True
    # Both words must be in the same sentence, ignoring other meanings of "security".
    for sentence in re.split(r"(?<=[.!?])\s+", ". ".join([title, abstract, *topics])):
        words = set(tokenize(CYBER_PHYSICAL.sub("computer", OTHER_SECURITY.sub(" ", sentence))))
        if words & SECURITY and words & COMPUTING:
            return True
    return False


RETRACTION_TITLE = re.compile(
    r"^\W*(retracted\b|(retraction|withdrawn)( article| paper| notice| note)?(\s*:|\s*\]|\s+-\s|\s*$|\s+of\b))", re.I
)


def is_retracted(work):
    title = work.get("title")
    return bool(work.get("is_retracted")) or bool(RETRACTION_TITLE.match(title if isinstance(title, str) else ""))


# Words that may sit between "a" and "review", as in "a comprehensive survey".
QUALIFIER = (r"(?:comprehensive|critical|scoping|narrative|literature|brief|short|concise|detailed|extensive|"
             r"thorough|recent|technical|holistic|state[- ]of[- ]the[- ]art|mini|taxonomy and)")
REVIEW_TITLE = re.compile(
    rf"\b(literature (survey|review)|a review)\b|[:\-\u2013\u2014] ?a survey\b|"
    rf"\b(a|an) ({QUALIFIER},? (and )?){{1,3}}(survey|review|overview)\b|"
    rf"\b(scoping|narrative|comprehensive|critical) (survey|review)\b|"
    rf"[:\-\u2013\u2014] ?reviews? and (challenges|future)"
)
# Saying the authors ran an experiment outweighs a mention of the people who took part.
RAN_EXPERIMENT = re.compile(
    r"\b(conduct(ed|s)?|ran|run|performed?|carried out)\b[^.]{0,60}?\bexperiments?\b|"
    r"\b(field|controlled|randomi[sz]ed|laboratory|lab) (experiment|trial)"
)


# Sentences about other people's work say nothing about what this paper did.
ELSEWHERE = re.compile(r"^\W*(unlike\b|(prior|previous|earlier|existing|other|past) (work|works|stud(y|ies)|research|authors)\b)")
# "We did not conduct any experiments" must not count as conducting one.
NEGATED = re.compile(
    r"\b(not|no|never|without)\b( \w+){0,3}? (experiments?|interviews?|questionnaires?|participants|"
    r"systematic (literature )?review|meta-analysis|case stud(y|ies))\b"
)


def own_claims(text):
    """Drop negated phrases and sentences that describe other work."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(NEGATED.sub(" ", s) for s in sentences if not ELSEWHERE.match(s))


def study_type(work_type, title, abstract):
    """Return the kind of evidence, judged from the record type and the wording."""
    if work_type == "dissertation":
        return "Thesis"
    text = f"{title.lower()} {own_claims(abstract.lower())}"
    heading = title.lower()
    if re.search(r"systematic (literature )?review|meta-analysis|systematic mapping", text):
        return "Systematic review"
    if work_type == "review" or REVIEW_TITLE.search(heading):
        return "Review or survey"
    if RAN_EXPERIMENT.search(text):
        return "Experimental study"
    # "A survey of 500 employees" is a study of people, not a survey of the literature.
    if re.search(r"\binterview|questionnaire|participants|respondents|measurement study|case study", text):
        return "Observational study"
    if re.search(r"\ba survey\b|survey (of|on)\b", heading):
        return "Review or survey"
    if re.search(r"\bexperiment|we (evaluate|implement|test|conducted)|results show|empirical evaluation|dataset|testbed|simulation|accuracy of|(achieves?|achieved|achieving) (an? )?(\S+ ){0,3}(accuracy|precision|recall|detection rate)|"
                 r"\bwe (analy[sz]ed?|measured?|compared?)\b|performance evaluation", text):
        return "Experimental study"
    # A technique is put forward, but the abstract does not say it was tested.
    if re.search(r"\b(we|this (paper|study|article|work|research)) (propose|present|introduce|design|develop)s?\b|"
                 r"\b(a|an) (novel|new|proposed) (\w+[ -]){0,3}(method|approach|framework|model|system|technique|scheme)\b|"
                 r"\bproposed (method|approach|framework|model|system|technique|scheme)\b", text):
        return "Proposed method"
    return "Other research"


PREPRINT_SERVERS = re.compile(r"arxiv|ssrn|research square|biorxiv|medrxiv|techrxiv|preprints", re.I)


def publication_status(work):
    """Say where it appeared. OpenAlex cannot prove that peer review happened."""
    location = work.get("primary_location") or {}
    source = location.get("source") or {}
    others = work.get("locations") if isinstance(work.get("locations"), list) else []
    places = [place for place in [location, *others] if isinstance(place, dict)]
    work_type, version = work.get("type"), location.get("version")
    if work_type == "dissertation":
        return "Examined thesis, not journal peer review"
    at_conference = any(
        (isinstance(place.get("source"), dict) and place["source"].get("type") == "conference")
        or place.get("raw_type") == "proceedings-article"
        for place in places
    )
    if work_type == "conference-paper":
        if at_conference or version == "publishedVersion":
            return "Published at a conference"
        return "Conference paper: peer review not confirmed"
    if work_type == "preprint" or version == "submittedVersion":
        # A preprint copy of a paper that a conference also lists was published there.
        if at_conference:
            return "Published at a conference"
        # A repository copy (of a book, say) is not proof that something is a preprint.
        name = source.get("display_name")
        if (work_type == "preprint" or location.get("raw_type") == "posted-content"
                or (isinstance(name, str) and PREPRINT_SERVERS.search(name))):
            return "Preprint: not peer-reviewed"
        return "Peer review not confirmed"
    if version == "publishedVersion":
        if source.get("type") == "journal":
            return "Published in a journal"
        if source.get("type") == "conference":
            return "Published at a conference"
    return "Peer review not confirmed"
