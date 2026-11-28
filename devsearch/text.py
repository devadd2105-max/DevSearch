"""Small text helpers shared by the other modules."""
import re

STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how in is it of on or that the "
    "this to was were what when which who why will with".split()
)


def tokenize(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    # Very light plural stripping, so "attacks" matches "attack".
    words = [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words]
    return [w for w in words if w not in STOPWORDS]


def rebuild_abstract(inverted_index):
    """OpenAlex stores abstracts as {word: [positions]}. Put the words back in order."""
    if not isinstance(inverted_index, dict):
        return ""
    placed = [
        (position, word)
        for word, positions in inverted_index.items()
        if isinstance(positions, list)
        for position in positions
        if isinstance(position, int)
    ]
    return " ".join(str(word) for _, word in sorted(placed, key=lambda pair: pair[0]))
