import json
from pathlib import Path

from app.pipeline.lrc import parse_json3, parse_lrc, parse_vtt

FX = Path(__file__).parent / "fixtures"


def test_basic():
    lines = parse_lrc((FX / "song.lrc").read_text(), duration=200)
    assert [ln.text for ln in lines] == ["First line here", "Second line", "Third line"]
    assert lines[0].start == 12.34
    assert lines[0].end == 15.0
    assert lines[-1].end == 26.5  # last line: start + 6


def test_multi_tag_line():
    lines = parse_lrc("[01:10.00][00:10.00]la la", duration=200)
    assert [(ln.start, ln.text) for ln in lines] == [(10.0, "la la"), (70.0, "la la")]


def test_end_capped_at_8s():
    lines = parse_lrc("[00:10.00]a\n[00:40.00]b", duration=200)
    assert lines[0].end == 18.0


def test_offset():
    lines = parse_lrc("[offset:+500]\n[00:10.00]a", duration=200)
    assert lines[0].start == 9.5


def test_beyond_duration_dropped():
    lines = parse_lrc("[00:10.00]a\n[05:00.00]b", duration=200)
    assert [ln.text for ln in lines] == ["a"]


def test_last_line_capped_by_duration():
    lines = parse_lrc("[03:18.00]end", duration=200)
    assert lines[0].end == 200


def test_json3_cleans_music_marks():
    data = json.loads((FX / "subs.json3").read_text())
    lines = parse_json3(data, duration=60)
    assert [ln.text for ln in lines] == ["hello world", "second line"]
    assert lines[0].start == 5.0 and lines[0].end == 7.5


VTT = """WEBVTT
Kind: captions

00:00:05.000 --> 00:00:07.500 align:start position:0%
<c>hello</c> world

00:00:07.500 --> 00:00:07.510
hello world

00:00:09.000 --> 00:00:12.000
[Music]

00:00:12.000 --> 00:00:14.000
second line
"""


def test_vtt():
    lines = parse_vtt(VTT, duration=60)
    assert [(ln.start, ln.end, ln.text) for ln in lines] == [
        (5.0, 7.5, "hello world"),
        (12.0, 14.0, "second line"),
    ]
