"""Artist/title matching for lyrics sites whose search returns loose results."""

import html
import re
import unicodedata
from difflib import SequenceMatcher

THRESHOLD = 0.8
_NOISE = re.compile(r"\b(versuri|lyrics|lyric)\b")
_SEPS = (" - ", " – ", " — ")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", html.unescape(s).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(_NOISE.sub(" ", s).split())


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, norm(a), norm(b)).ratio()


def title_matches(artist: str | None, title: str, candidate: str) -> bool:
    cand = html.unescape(candidate)
    if artist:
        return _ratio(f"{artist} {title}", cand) >= THRESHOLD
    for sep in _SEPS:
        if sep in cand:
            cand = cand.split(sep, 1)[1]
            break
    return _ratio(title, cand) >= THRESHOLD
