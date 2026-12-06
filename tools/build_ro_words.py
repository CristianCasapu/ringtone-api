"""Builds app/data/ro_words.tsv: word without diacritics -> its dominant diacritic form.

Source: FrequencyWords (Hermit Dave), ro_full.txt, built from OpenSubtitles 2018, CC-BY-SA-4.0.
Usage: python3 tools/build_ro_words.py ro_full.txt > app/data/ro_words.tsv

A word is kept only when its best diacritic form is clearly dominant: at least 5x the second
diacritic form and 3x the same spelling without diacritics (so "ca", "fata", "viata", "inima",
which are words in their own right or ambiguous, are never changed).
"""

import collections
import sys
import unicodedata

MIN_COUNT = 20
FIX = str.maketrans("\u015f\u0163\u015e\u0162\u00e3", "șțȘȚă")  # cedilla, a-tilde


def strip(w: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", w) if not unicodedata.combining(c))


def main(path: str) -> None:
    groups: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    with open(path, encoding="utf-8") as f:
        for line in f:
            w, _, n = line.rstrip("\n").rpartition(" ")
            if int(n) < MIN_COUNT:
                break  # the file is sorted by count
            w = w.translate(FIX).lower()
            if w.isalpha():
                groups[strip(w)][w] += int(n)
    for plain in sorted(groups):
        c = groups[plain]
        dia = sorted(((n, w) for w, n in c.items() if w != plain), reverse=True)
        if not dia:
            continue
        best_n, best = dia[0]
        second = dia[1][0] if len(dia) > 1 else 0
        if best_n >= 5 * second and best_n >= 3 * c.get(plain, 0):
            print(f"{plain}\t{best}")


if __name__ == "__main__":
    main(sys.argv[1])
