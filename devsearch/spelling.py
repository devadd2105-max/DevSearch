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
# Real words that sit close to a vocabulary word and must be left alone.
REAL_WORDS = """
secret secrets protect protects police crime election elections media engineer engineers forensic tracking
tunnel secured trusted private privacy detective banking crypto wallet camera drone drones voting servers
""".split()
KNOWN = frozenset(VOCABULARY + REAL_WORDS)


def suggest(query):
    """Return the query with likely typos fixed, or "" if nothing looks misspelt."""
    def fix(match):
        word = match.group()
        stems = {word, word.rstrip("s"), word[:-1] if word.endswith("d") else word}
        if len(word) < 5 or stems & KNOWN:
            return word
        close = get_close_matches(word, VOCABULARY, n=1, cutoff=0.8)
        return close[0] if close else word

    corrected = re.sub(r"[a-z]+", fix, query.lower())
    return corrected if corrected != query.lower() else ""
