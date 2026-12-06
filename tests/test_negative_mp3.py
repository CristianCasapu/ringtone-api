import json
import subprocess

from app.pipeline.audio import bitrate_kbps, loudness, mp3_rate, needs_normalizing, to_negative_mp3


def test_mp3_rate_stays_between_128_and_320():
    assert mp3_rate(None) == 192
    assert mp3_rate(64) == 128
    assert mp3_rate(128) == 160  # YouTube AAC 128k
    assert mp3_rate(160) == 224
    assert mp3_rate(256) == 320
    assert mp3_rate(999) == 320


def test_normalize_only_when_needed():
    ok = {"input_i": -14.0, "input_tp": -2.0}
    assert not needs_normalizing(ok)
    assert not needs_normalizing({"input_i": -19.0, "input_tp": -1.2})
    assert needs_normalizing({"input_i": -14.0, "input_tp": -0.3})  # about to clip
    assert needs_normalizing({"input_i": -26.0, "input_tp": -12.0})  # far too quiet
    assert needs_normalizing({"input_i": -7.0, "input_tp": -1.2})  # far too loud


def _tone(path, volume):
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
         "-af", f"volume={volume}", "-ac", "2", str(path)],
        check=True,
    )  # fmt: skip


def _probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,bit_rate", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    return json.loads(out)["streams"][0]


def test_quiet_instrumental_is_normalized_and_encoded_as_mp3(tmp_path, tone_file):
    src = tmp_path / "quiet.wav"
    _tone(src, "-30dB")
    dst = tmp_path / "neg.mp3"
    rate, norm = to_negative_mp3(src, dst, bitrate_kbps(tone_file))
    assert norm and 128 <= rate <= 320
    s = _probe(dst)
    assert s["codec_name"] == "mp3" and abs(int(s["bit_rate"]) / 1000 - rate) < 8
    assert abs(loudness(dst)["input_i"] - -14) < 2


def test_a_well_mastered_instrumental_is_left_alone(tmp_path):
    src = tmp_path / "ok.wav"
    _tone(src, "7.5dB")  # lavfi sine (amplitude 1/8) raised 7.5 dB: about -14 LUFS, peaks near -14 dBTP
    m = loudness(src)
    assert not needs_normalizing(m), m
    rate, norm = to_negative_mp3(src, tmp_path / "neg.mp3", None)
    assert (rate, norm) == (192, False)
