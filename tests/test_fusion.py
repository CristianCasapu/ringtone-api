import pytest

from app.models import LyricLine
from app.pipeline.fusion import fuse
from app.pipeline.structure import AudioSegment

CHORUS = ["we sing it all night long", "hands up to the sky", "never let it go"]


def block(texts, start, step=5.0, length=4.5):
    return [
        LyricLine(start=start + i * step, end=start + i * step + length, text=t) for i, t in enumerate(texts)
    ]


def segs(bounds, duration, labels=None, groups=None):
    edges = [0.0, *bounds, duration]
    out = []
    for i, (a, b) in enumerate(zip(edges, edges[1:], strict=False)):
        out.append(AudioSegment(a, b, (labels or {}).get(i), 0.5, (groups or {}).get(i)))
    return out


def classic():
    lines = (
        block(["walking down the road", "sun is in my eyes", "nothing on my mind", "just the open sky"], 10)
        + block(CHORUS, 30)
        + block(
            ["city lights are calling", "people passing by", "every little moment", "makes me feel alive"], 45
        )
        + block(CHORUS, 65)
        + block(["and when the night is over", "we will find our way", "home again"], 80)
        + block(CHORUS, 95)
    )
    audio = segs([10, 30, 45, 65, 80, 95, 110], 120, labels={5: "bridge"})
    return lines, audio, 120.0


def check_invariants(sections, duration):
    assert sections[0].start == 0 and sections[-1].end == duration
    for a, b in zip(sections, sections[1:], strict=False):
        assert a.end == b.start
    for s in sections:
        assert s.start < s.end and 0 <= s.confidence <= 1


def test_classic_pop():
    lines, audio, dur = classic()
    out = fuse(lines, audio, [], dur, "ro")
    assert [s.kind for s in out] == [
        "intro",
        "verse",
        "chorus",
        "verse",
        "chorus",
        "bridge",
        "chorus",
        "outro",
    ]
    assert [s.index for s in out if s.kind == "chorus"] == [1, 2, 3]
    assert out[1].label == "Strofa 1" and out[3].label == "Strofa 2"
    assert out[2].label == "Refren" and out[4].label == "Refren 2"
    assert out[0].start == 0 and out[0].end == 10
    assert out[2].line_ids == [4, 5, 6]
    check_invariants(out, dur)


def test_labels_english():
    lines, audio, dur = classic()
    out = fuse(lines, audio, [], dur, "en")
    assert out[2].label == "Chorus" and out[1].label == "Verse 1"


def test_chorus_fuzzy():
    lines, audio, dur = classic()
    lines[12] = LyricLine(start=70, end=74.5, text="Oh yeah, we sing it all night long!")
    out = fuse(lines, audio, [], dur, "ro")
    assert [s.kind for s in out].count("chorus") == 3


def test_chorus_without_audio_boundaries():
    lines, _, dur = classic()
    out = fuse(lines, segs([], dur), [], dur, "ro")
    kinds = [s.kind for s in out]
    assert kinds.count("chorus") == 3
    assert kinds[0] == "intro" and kinds[-1] == "outro"


def test_pre_chorus():
    pre = ["here it comes again", "feel it in the air"]
    lines = (
        block(["first verse line one", "first verse line two"], 10)
        + block(pre, 22)
        + block(CHORUS, 32)
        + block(["second verse is different", "totally other words"], 50)
        + block(pre, 62)
        + block(CHORUS, 72)
    )
    audio = segs([10, 22, 32, 50, 62, 72, 87], 95)
    out = fuse(lines, audio, [], 95.0, "ro")
    kinds = [s.kind for s in out]
    assert kinds == ["intro", "verse", "pre_chorus", "chorus", "verse", "pre_chorus", "chorus", "outro"]


def test_no_lyrics_uses_audio():
    audio = segs([12, 40, 60, 90, 110], 125, groups={0: 0, 1: 1, 2: 2, 3: 1, 4: 2, 5: 3})
    out = fuse([], audio, [], 125.0, "ro")
    assert all(s.source == "audio" for s in out)
    kinds = [s.kind for s in out]
    assert kinds[0] == "intro" and kinds[-1] == "outro"
    assert "chorus" in kinds
    check_invariants(out, 125.0)


def test_no_lyrics_labeled_audio():
    audio = segs([10, 40], 60, labels={0: "intro", 1: "chorus", 2: "outro"})
    out = fuse([], audio, [], 60.0, "ro")
    assert [s.kind for s in out] == ["intro", "chorus", "outro"]


def test_no_repetition_all_verses():
    lines = block(["a b c d", "e f g h", "i j k l"], 5) + block(["m n o p", "q r s t"], 22)
    out = fuse(lines, segs([22], 50), [], 50.0, "ro")
    kinds = [s.kind for s in out]
    assert "chorus" not in kinds
    assert kinds == ["intro", "verse", "outro"]


@pytest.mark.parametrize(("bound", "start", "source"), [(29.2, 29.2, "both"), (27.0, 30.0, "lyrics")])
def test_snap_to_audio(bound, start, source):
    lines = (
        block(["one two three", "four five six"], 10, step=8)
        + block(CHORUS, 30)
        + block(["seven eight", "nine ten"], 48, step=8)
        + block(CHORUS, 66)
    )
    out = fuse(lines, segs([bound], 90), [], 90.0, "ro")
    first_chorus = next(s for s in out if s.kind == "chorus")
    assert first_chorus.start == start
    assert first_chorus.source == source


def test_lines_beyond_duration():
    lines = block(["la la la", "na na na"], 10) + [LyricLine(start=58, end=70, text="end line")]
    out = fuse(lines, segs([], 60), [], 60.0, "ro")
    assert out[-1].end == 60.0
    check_invariants(out, 60.0)


def test_long_instrumental_gap():
    lines = block(["a b c", "d e f"], 5) + block(["g h i", "j k l"], 40)
    out = fuse(lines, segs([], 60), [], 60.0, "ro")
    assert "instrumental" in [s.kind for s in out]
    check_invariants(out, 60.0)


def test_consecutive_bridges_merge():
    lines = (
        block(["v one", "v two"], 10) + block(CHORUS, 22)
        + block(["w three", "w four"], 40) + block(CHORUS, 52)
        + block(["bridge part one here", "first half"], 70) + block(["totally new words", "second half"], 82)
        + block(CHORUS, 94)
    )  # fmt: skip
    out = fuse(lines, segs([10, 22, 40, 52, 70, 82, 94, 109], 115), [], 115.0, "ro")
    assert [s.kind for s in out].count("bridge") == 1
