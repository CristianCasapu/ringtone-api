import subprocess

import pytest

from app.pipeline.structure import analyze_structure


@pytest.fixture(scope="module")
def abab_wav(tmp_path_factory):
    """A(8 s C-major chord) B(8 s pink noise) A B = 32 s, mono 22.05 kHz."""
    d = tmp_path_factory.mktemp("abab")
    chord = "sine=f=261.63:d=8[a1];sine=f=329.63:d=8[a2];sine=f=392:d=8[a3];[a1][a2][a3]amix=inputs=3"
    a, b = d / "a.wav", d / "b.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-filter_complex", chord,
                    "-ar", "22050", "-ac", "1", str(a)], check=True)  # fmt: skip
    noise = "anoisesrc=d=8:c=pink:a=0.3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", noise,
                    "-ar", "22050", "-ac", "1", str(b)], check=True)  # fmt: skip
    out = d / "abab.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(a), "-i", str(b), "-i", str(a),
                    "-i", str(b), "-filter_complex", "[0][1][2][3]concat=n=4:v=0:a=1",
                    "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le", str(out)], check=True)  # fmt: skip
    return out


@pytest.mark.slow
def test_abab_boundaries(abab_wav):
    segs = analyze_structure(abab_wav, 32.0, threads=4)
    bounds = [s.start for s in segs[1:]]
    hits = [t for t in (8, 16, 24) if any(abs(b - t) <= 1.0 for b in bounds)]
    assert len(hits) >= 2, bounds


@pytest.mark.slow
def test_segments_cover_without_gaps(abab_wav):
    segs = analyze_structure(abab_wav, 32.0, threads=4)
    assert segs[0].start == 0 and segs[-1].end == 32.0
    for a, b in zip(segs, segs[1:], strict=False):
        assert a.end == b.start and a.start < a.end
    assert all(s.label is None and s.score == 0.5 for s in segs)


@pytest.mark.slow
def test_similar_segments_share_group(abab_wav):
    segs = analyze_structure(abab_wav, 32.0, threads=4)

    def at(t):
        return next(s for s in segs if s.start <= t < s.end).group

    assert at(4) == at(20)
    assert at(12) == at(28)
    assert at(4) != at(12)
