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


_VTT_TIME = re.compile(r"(?:(\d+):)?(\d{2}):(\d{2})\.(\d{3})\s+-->\s+(?:(\d+):)?(\d{2}):(\d{2})\.(\d{3})")
_TAGS = re.compile(r"<[^>]+>")


def _vtt_sec(h, m, s, ms) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_vtt(text: str, duration: float) -> list[LyricLine]:
    """WebVTT cues → lines; drops tags, [Music]/♪ and YouTube's repeated rolling cues."""
    out: list[LyricLine] = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "")):
        rows = block.strip().split("\n")
        idx = next((i for i, r in enumerate(rows) if _VTT_TIME.search(r)), None)
        if idx is None:
            continue
        g = _VTT_TIME.search(rows[idx]).groups()
        start, end = _vtt_sec(*g[:4]), _vtt_sec(*g[4:])
        body = " ".join(_NOISE.sub(" ", _TAGS.sub("", " ".join(rows[idx + 1 :]))).split())
        if not body or start >= duration or end - start < 0.05:
            continue
        if out and out[-1].text == body:
            continue
        out.append(LyricLine(start=start, end=min(end, duration), text=body))
    return out
