"""Suggest a correction when a search with a typing mistake finds little."""
import re
from difflib import get_close_matches

VOCABULARY = """
access adversarial analysis android anomaly architecture attack authentication authorisation authorization
automotive awareness backdoor behaviour biometric blockchain botnet breach browser buffer certificate cloud
compliance computer control credential cryptocurrency cryptography cyber cybersecurity database deception
defence defense denial detection device digital education email embedded employee encryption engineering
enterprise exploit factor firewall firmware forensics framework fraud governance hacker hacking hardware
healthcare identity incident industrial information injection insider intelligence internet intrusion kernel
learning machine malware management medical memory mitigation mobile model monitoring network overflow
password patching payment penetration phishing policy prevention privacy protection protocol quantum
ransomware response reverse risk router scanning scripting secure security server service signature smart
social software spam spoofing spyware storage survey system testing threat training trojan trust tunnelling
tunneling usability vehicle verification virus vulnerability website wireless worm zero
""".split()
KNOWN = frozenset(VOCABULARY)


def suggest(query):
    """Return the query with likely typos fixed, or "" if nothing looks misspelt."""
    def fix(match):
        word = match.group()
        if len(word) < 5 or word in KNOWN or word.rstrip("s") in KNOWN:
            return word
        close = get_close_matches(word, VOCABULARY, n=1, cutoff=0.8)
        return close[0] if close else word

    corrected = re.sub(r"[a-z]+", fix, query.lower())
    return corrected if corrected != query.lower() else ""
