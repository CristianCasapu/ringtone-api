"""Fuse synced lyrics with audio structure into labelled song sections.

Lyrics decide verse / chorus / pre-chorus / bridge through repetition; audio boundaries split
blocks and fine-tune section edges; instrumental gaps become intro / outro / instrumental.
Without lyrics, audio segments (labels or similarity groups) decide alone.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from app.i18n import t
from app.models import LyricLine, Section, SectionKind
from app.pipeline.structure import AudioSegment

GAP_SPLIT = 2.0  # s of silence between lines that starts a new block
BOUNDARY_NEAR = 0.5  # audio boundary this close to a line start splits the block
LINE_SIM = 0.75  # two lines are "the same line"
SIM = 0.6  # two blocks are "the same block"
SNAP = 1.5  # max distance to move a section edge onto an audio boundary
MIN_EDGE = 1.0  # min intro / outro length
MIN_INSTR = 6.0  # min gap between lyric blocks that becomes its own section
EDGE_MAX = 25.0  # audio-only: longest first/last segment still called intro/outro

BASE_CONFIDENCE: dict[str, float] = {
    "intro": 0.9, "outro": 0.9, "instrumental": 0.7, "verse": 0.7,
    "chorus": 0.8, "pre_chorus": 0.6, "bridge": 0.6,
}  # fmt: skip
AGREE_BONUS = {"chorus": 0.15}
AGREE_BONUS_DEFAULT = 0.1


@dataclass
class _Sec:
    kind: SectionKind
    start: float
    end: float
    source: str
    confidence: float
    line_ids: list[int] = field(default_factory=list)
    snapped: bool = False


def _norm(text: str) -> str:
    text = re.sub(r"\(x?\d+x?\)", " ", text.lower())
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def _similar(a: str, b: str, threshold: float) -> bool:
    if not a or not b:
        return False
    m = SequenceMatcher(None, a, b)
    return m.real_quick_ratio() >= threshold and m.quick_ratio() >= threshold and m.ratio() >= threshold


def _clusters(texts: list[str], threshold: float) -> list[int]:
    """Union-find over pairwise similarity; returns a cluster id per text."""
    parent = list(range(len(texts)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            if find(i) != find(j) and _similar(texts[i], texts[j], threshold):
                parent[find(j)] = find(i)
    return [find(i) for i in range(len(texts))]


def _smooth_runs(flags: list[bool]) -> list[bool]:
    """Flip runs of length 1 so a single repeated (or unique) line does not split a block."""
    out = flags[:]
    i = 0
    while i < len(out):
        j = i
        while j < len(out) and out[j] == out[i]:
            j += 1
        if j - i == 1 and (i > 0 or j < len(out)) and len(out) > 1:
            out[i] = not out[i]
        i = j
    return out


def _blocks(lines: list[LyricLine], bounds: list[float]) -> list[list[int]]:
    norm = [_norm(ln.text) for ln in lines]
    cl = _clusters(norm, LINE_SIM)
    counts = Counter(cl)
    rep = _smooth_runs([counts[c] >= 2 and bool(n) for c, n in zip(cl, norm, strict=True)])
    blocks = [[0]]
    for i in range(1, len(lines)):
        prev, cur = lines[i - 1], lines[i]
        split = (
            cur.start - prev.end > GAP_SPLIT
            or any(prev.end <= b <= cur.start or abs(b - cur.start) <= BOUNDARY_NEAR for b in bounds)
            or rep[i] != rep[i - 1]
        )
        if split:
            blocks.append([i])
        else:
            blocks[-1].append(i)
    return blocks


def _label_blocks(blocks: list[list[int]], lines: list[LyricLine], segments) -> list[SectionKind]:
    texts = [" ".join(_norm(lines[i].text) for i in b) for b in blocks]
    cl = _clusters(texts, SIM)
    counts = Counter(cl)
    kinds: list[SectionKind] = ["verse"] * len(blocks)
    repeated = [c for c, n in counts.items() if n >= 2]
    if not repeated:
        return kinds
    chorus = max(
        repeated, key=lambda c: (counts[c], sum(len(x) for x, k in zip(texts, cl, strict=True) if k == c))
    )
    for i, c in enumerate(cl):
        if c == chorus:
            kinds[i] = "chorus"
    start = lambda i: lines[blocks[i][0]].start  # noqa: E731
    end = lambda i: lines[blocks[i][-1]].end  # noqa: E731
    for c in repeated:
        if c == chorus:
            continue
        idx = [i for i, k in enumerate(cl) if k == c]
        if all(
            i + 1 < len(blocks) and kinds[i + 1] == "chorus" and start(i + 1) - end(i) <= GAP_SPLIT
            for i in idx
        ):
            for i in idx:
                kinds[i] = "pre_chorus"
    chorus_idx = [i for i, k in enumerate(kinds) if k == "chorus"]
    if len(chorus_idx) >= 2:
        second = chorus_idx[1]
        for i in range(second + 1, len(blocks)):
            if kinds[i] == "verse" and counts[cl[i]] == 1 and any(j > i for j in chorus_idx):
                label = _audio_label(segments, start(i), end(i))
                if label in (None, "bridge"):
                    kinds[i] = "bridge"
    return kinds


def _audio_label(segments: list[AudioSegment], a: float, b: float) -> SectionKind | None:
    best, best_overlap = None, 0.0
    for s in segments:
        ov = min(b, s.end) - max(a, s.start)
        if ov > best_overlap:
            best, best_overlap = s, ov
    return best.label if best else None


def _from_lyrics(lines: list[LyricLine], segments: list[AudioSegment], duration: float) -> list[_Sec]:
    bounds = [s.start for s in segments[1:]]
    blocks = _blocks(lines, bounds)
    kinds = _label_blocks(blocks, lines, segments)
    secs: list[_Sec] = []
    for b, k in zip(blocks, kinds, strict=True):
        if (
            secs
            and secs[-1].kind == k
            and k in ("verse", "bridge")
            and lines[b[0]].start - secs[-1].end < MIN_INSTR
        ):
            secs[-1].end = lines[b[-1]].end
            secs[-1].line_ids += b
            continue
        secs.append(_Sec(k, lines[b[0]].start, lines[b[-1]].end, "lyrics", BASE_CONFIDENCE[k], list(b)))

    out: list[_Sec] = []
    if secs[0].start >= MIN_EDGE:
        out.append(_Sec("intro", 0.0, secs[0].start, "lyrics", BASE_CONFIDENCE["intro"]))
    else:
        secs[0].start = 0.0
    for s in secs:
        if out:
            gap = s.start - out[-1].end
            if gap >= MIN_INSTR:
                label = _audio_label(segments, out[-1].end, s.start)
                kind: SectionKind = label if label in ("bridge", "instrumental") else "instrumental"
                out.append(_Sec(kind, out[-1].end, s.start, "lyrics", BASE_CONFIDENCE["instrumental"]))
            else:
                out[-1].end = s.start
        out.append(s)
    if duration - out[-1].end >= MIN_EDGE:
        out.append(_Sec("outro", out[-1].end, duration, "lyrics", BASE_CONFIDENCE["outro"]))
    else:
        out[-1].end = duration

    for i in range(1, len(out)):
        edge = out[i].start
        near = min(bounds, key=lambda b: abs(b - edge), default=None)
        if near is not None and abs(near - edge) <= SNAP and out[i - 1].start < near < out[i].end:
            out[i - 1].end = out[i].start = near
            out[i - 1].snapped = out[i].snapped = True
    for s in out:
        label = _audio_label(segments, s.start, s.end)
        if s.snapped and label in (None, s.kind):
            s.source = "both"
            s.confidence = min(1.0, s.confidence + AGREE_BONUS.get(s.kind, AGREE_BONUS_DEFAULT))
    return out


def _from_audio(segments: list[AudioSegment], duration: float) -> list[_Sec]:
    if any(s.label for s in segments):
        out = [_Sec(s.label or "verse", s.start, s.end, "audio", s.score) for s in segments]
    else:
        groups = Counter(s.group for s in segments if s.group is not None)
        kinds: list[SectionKind] = ["verse"] * len(segments)
        n = len(segments)
        if n >= 3:
            for i in (0, n - 1):
                s = segments[i]
                if s.end - s.start <= EDGE_MAX and groups.get(s.group, 0) <= 1:
                    kinds[i] = "intro" if i == 0 else "outro"
        middle = [s for i, s in enumerate(segments) if kinds[i] == "verse" and s.group is not None]
        mid_counts = Counter(s.group for s in middle)
        rep = [g for g, c in mid_counts.items() if c >= 2]
        if rep:
            chorus = max(
                rep, key=lambda g: (mid_counts[g], sum(s.end - s.start for s in middle if s.group == g))
            )
            for i, s in enumerate(segments):
                if kinds[i] == "verse" and s.group == chorus:
                    kinds[i] = "chorus"
        out = [_Sec(k, s.start, s.end, "audio", 0.4) for k, s in zip(kinds, segments, strict=True)]
    merged: list[_Sec] = []
    for s in out:
        if merged and merged[-1].kind == s.kind:
            merged[-1].end = s.end
        else:
            merged.append(s)
    merged[0].start, merged[-1].end = 0.0, duration
    return merged


def fuse(
    lines: list[LyricLine],
    segments: list[AudioSegment],
    quiet: list[tuple[float, float]],
    duration: float,
    lang: str,
) -> list[Section]:
    """`quiet` (silent spans) is accepted for future use; edges already come from lyric gaps."""
    clean = []
    for ln in sorted(lines, key=lambda x: x.start):
        if ln.start < duration:
            end = min(ln.end, duration)
            if end > ln.start:
                clean.append(LyricLine(start=ln.start, end=end, text=ln.text))
    if not segments:
        segments = [AudioSegment(0.0, duration, None, 0.5, 0)]
    secs = _from_lyrics(clean, segments, duration) if clean else _from_audio(segments, duration)
    return label_sections(
        [
            Section(
                id=f"s{i + 1}", kind=s.kind, index=0, label="", start=round(s.start, 3), end=round(s.end, 3),
                source=s.source, confidence=round(s.confidence, 2), line_ids=s.line_ids,
            )
            for i, s in enumerate(secs)
        ],
        lang,
    )  # fmt: skip


def label_sections(sections: list[Section], lang: str) -> list[Section]:
    """(Re)compute index and localized label; also used per request for Accept-Language."""
    seen: Counter[str] = Counter()
    out = []
    for s in sections:
        seen[s.kind] += 1
        n = seen[s.kind]
        name = t(f"section.{s.kind}", lang)
        label = f"{name} {n}" if s.kind == "verse" or n > 1 else name
        out.append(s.model_copy(update={"index": n, "label": label}))
    return out
