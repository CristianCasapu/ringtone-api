import pytest

from app.pipeline.audio import cut, probe_duration, to_analysis_wav, to_listen_m4a
from app.pipeline.waveform import peaks, vocal_free_spans


@pytest.fixture(scope="module")
def wav(tone_file, tmp_path_factory):
    return to_analysis_wav(tone_file, tmp_path_factory.mktemp("w") / "a.wav")


def test_duration(tone_file):
    assert probe_duration(tone_file) == pytest.approx(22.0, abs=0.1)


@pytest.mark.parametrize("fmt", ["m4a", "mp3", "ogg"])
def test_cut_exact(tone_file, tmp_path, fmt):
    out = cut(tone_file, tmp_path / f"r.{fmt}", 1.0, 21.0, 0.5, 1.0, fmt, True)
    assert out.suffix == f".{fmt}"
    assert probe_duration(out) == pytest.approx(20.0, abs=0.06)


def test_listen_m4a(tone_file, tmp_path):
    out = to_listen_m4a(tone_file, tmp_path / "listen.m4a")
    assert probe_duration(out) == pytest.approx(22.0, abs=0.1)


def test_wav_is_mono_22k(wav):
    import wave

    with wave.open(str(wav)) as w:
        assert w.getnchannels() == 1 and w.getframerate() == 22050


def test_peaks_len_and_silence(wav):
    p = peaks(wav, per_second=100)
    assert abs(len(p) - 2200) <= 10  # AAC priming/padding adds a few frames
    assert max(p) <= 255 and max(p) > 100
    silent = p[1020:1180]
    assert sum(silent) / len(silent) < 5


def test_silence_span(wav):
    spans = vocal_free_spans(wav)
    assert any(s <= 10.1 and e >= 11.9 for s, e in spans), spans
