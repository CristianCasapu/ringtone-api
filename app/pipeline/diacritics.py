"""Romanian lyrics shown with correct diacritics.

Three fixes, safest first:
1. mojibake (UTF-8 read as cp1252/latin-1: "Ã®mi" -> "îmi");
2. legacy forms: cedilla s/t -> comma s/t, a-tilde -> a-breve;
3. missing diacritics restored from a frequency dictionary (app/data/ro_words.tsv), only for
   unambiguous words, only when the text has (almost) no diacritics, never on English lines.
"""

import re
from functools import cache
from pathlib import Path

_DATA = Path(__file__).resolve().parent.parent / "data" / "ro_words.tsv"
_LEGACY = str.maketrans("\u015f\u0163\u015e\u0162\u00e3\u00c3", "șțȘȚăĂ")
_MOJIBAKE = re.compile("[\u00c3\u00c4\u00c5\u00c8][\u0080-\u00bf\u201a-\u203a\u0152-\u0178]")
_RO_DIACRITICS = set("ăâîșțĂÂÎȘȚ")
_WORD = re.compile(r"[^\W\d_]+")
_ENGLISH = {"the", "you", "and", "my", "me", "is", "are", "your", "we", "be", "what", "this", "that",
            "with", "love", "baby", "i'm", "don't", "it's", "so", "i"}  # fmt: skip
# fmt: off
_RO_MARKERS = {"si", "sa", "nu", "de", "ca", "ma", "te", "se", "pe", "la", "cu", "din", "mai", "esti",
               "sunt", "eu", "tu", "noi", "ce", "cand", "asa", "iar", "tot", "imi", "iti", "unde", "doar"}
# fmt: on
RO_MARKER_SHARE = 0.08  # below this share of common Romanian words the text is not treated as Romanian
ALREADY_DIACRITIC = 0.03  # share of words with diacritics above which the text is left as is


@cache
def _words() -> dict[str, str]:
    with _DATA.open(encoding="utf-8") as f:
        return dict(line.rstrip("\n").split("\t") for line in f if "\t" in line)


def _unmojibake(text: str) -> str:
    if not _MOJIBAKE.search(text):
        return text
    for enc in ("cp1252", "latin-1"):
        try:
            return text.encode(enc).decode("utf-8")
        except UnicodeError:
            continue
    return text


def _with_case(src: str, dst: str) -> str:
    if src.isupper() and len(src) > 1:
        return dst.upper()
    if src[0].isupper():
        return dst[0].upper() + dst[1:]
    return dst


def _restore_line(line: str, words: dict[str, str]) -> str:
    tokens = {t.lower() for t in re.findall(r"[\w']+", line)}
    if tokens & _ENGLISH:
        return line

    def repl(m: re.Match) -> str:
        w = m.group(0)
        hit = words.get(w.lower())
        return _with_case(w, hit) if hit else w

    return _WORD.sub(repl, line)


def fix_text(text: str) -> tuple[str, bool]:
    """Returns the corrected text and whether diacritics were added (fixes 1-2 do not count)."""
    text = _unmojibake(text).translate(_LEGACY)
    found = _WORD.findall(text)
    if not found:
        return text, False
    with_dia = sum(1 for w in found if _RO_DIACRITICS & set(w))
    if with_dia / len(found) > ALREADY_DIACRITIC:
        return text, False
    if sum(1 for w in found if w.lower() in _RO_MARKERS) / len(found) < RO_MARKER_SHARE:
        return text, False
    words = _words()
    out = "\n".join(_restore_line(line, words) for line in text.split("\n"))
    return out, out != text
