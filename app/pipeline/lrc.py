"""Parsers for synced lyrics: LRC text and YouTube json3 subtitles."""

import re

from app.models import LyricLine

_TAG = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
_OFFSET = re.compile(r"^\[offset:\s*([+-]?\d+)\s*\]", re.I | re.M)
MAX_LINE = 8.0
LAST_LINE = 6.0


def _finish(raw: list[tuple[float, str]], duration: float) -> list[LyricLine]:
    raw = sorted((s, txt) for s, txt in raw if 0 <= s < duration and txt)
    out = []
    for i, (start, text) in enumerate(raw):
        nxt = raw[i + 1][0] if i + 1 < len(raw) else min(start + LAST_LINE, duration)
        end = min(nxt, start + MAX_LINE, duration)
        out.append(LyricLine(start=round(start, 3), end=round(max(end, start), 3), text=text))
    return out


def parse_lrc(text: str, duration: float) -> list[LyricLine]:
    m = _OFFSET.search(text)
    offset = int(m.group(1)) / 1000 if m else 0.0  # positive offset = lyrics earlier
    raw: list[tuple[float, str]] = []
    for line in text.splitlines():
        tags = list(_TAG.finditer(line))
        if not tags:
            continue
        content = line[tags[-1].end() :].strip()
        for t in tags:
            sec = int(t.group(1)) * 60 + float(t.group(2).replace(":", "."))
            raw.append((sec - offset, content))
    return _finish(raw, duration)


_NOISE = re.compile(r"[♪♫]|\[(?:music|muzică|muzica|applause|aplauze)\]", re.I)


def parse_json3(data: dict, duration: float) -> list[LyricLine]:
    out: list[LyricLine] = []
    for ev in data.get("events", []):
        text = "".join(s.get("utf8", "") for s in ev.get("segs") or [])
        text = " ".join(_NOISE.sub(" ", text).split())
        if not text:
            continue
        start = ev.get("tStartMs", 0) / 1000
        if start >= duration:
            continue
        end = min(start + ev.get("dDurationMs", 0) / 1000, duration)
        out.append(LyricLine(start=start, end=end, text=text))
    return out
