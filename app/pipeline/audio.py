"""ffmpeg helpers. stderr goes to a temp file (never an unread pipe)."""

import json
import logging
import subprocess
import tempfile
from pathlib import Path

from app.errors import ApiError, ErrorCode

log = logging.getLogger(__name__)

CODECS = {
    "m4a": ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"],
    "mp3": ["-c:a", "libmp3lame", "-b:a", "192k"],
    "ogg": ["-c:a", "libvorbis", "-q:a", "5"],
}


def run_ffmpeg(args: list[str], timeout: int = 300, binary: str = "ffmpeg") -> str:
    with tempfile.TemporaryFile("w+") as err:
        try:
            p = subprocess.run(
                [binary, "-hide_banner", *(["-nostdin"] if binary == "ffmpeg" else []), *args],
                stdout=subprocess.PIPE,
                stderr=err,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            log.error("%s timed out after %ss: %s", binary, timeout, args)
            raise ApiError(ErrorCode.INTERNAL, 500) from None
        if p.returncode != 0:
            err.seek(0)
            tail = "".join(err.readlines()[-20:])
            log.error("%s failed rc=%s args=%s\n%s", binary, p.returncode, args, tail)
            raise ApiError(ErrorCode.INTERNAL, 500)
        return p.stdout


def probe_duration(path: Path) -> float:
    out = run_ffmpeg(
        ["-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        timeout=60,
        binary="ffprobe",
    )
    return float(json.loads(out)["format"]["duration"])


def _codec(path: Path) -> str:
    out = run_ffmpeg(
        ["-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name", "-of", "json",
         str(path)],
        timeout=60,
        binary="ffprobe",
    )  # fmt: skip
    streams = json.loads(out).get("streams") or []
    return streams[0]["codec_name"] if streams else ""


def to_analysis_wav(src: Path, dst: Path) -> Path:
    run_ffmpeg(["-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "22050", "-c:a", "pcm_s16le", str(dst)])
    return dst


def to_listen_m4a(src: Path, dst: Path) -> Path:
    codec = ["-c:a", "copy"] if _codec(src) == "aac" else ["-c:a", "aac", "-b:a", "192k"]
    run_ffmpeg(["-y", "-i", str(src), "-vn", *codec, "-movflags", "+faststart", str(dst)])
    return dst


def cut(
    src: Path,
    dst: Path,
    start: float,
    end: float,
    fade_in: float,
    fade_out: float,
    fmt: str,
    normalize: bool,
) -> Path:
    length = end - start
    filters = []
    if fade_in > 0:
        filters.append(f"afade=t=in:st=0:d={fade_in:.3f}")
    if fade_out > 0:
        filters.append(f"afade=t=out:st={max(length - fade_out, 0):.3f}:d={fade_out:.3f}")
    if normalize:
        filters.append("loudnorm=I=-14:TP=-1.5")
    args = ["-y", "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{length:.3f}", "-vn"]
    if filters:
        args += ["-af", ",".join(filters)]
    args += ["-ar", "44100", *CODECS[fmt], str(dst)]
    run_ffmpeg(args)
    return dst


# Negatives (owner, 2026-12-06): MP3 between 128 and 320 kbps, loudness fixed only when really needed.
MP3_RATES = (128, 160, 192, 224, 256, 320)
TARGET_I, TARGET_TP = -14.0, -1.5  # same target as the ringtones' "normalize"


def mp3_rate(source_kbps: float | None) -> int:
    """The smallest standard MP3 rate that keeps the source's quality.

    The source is usually AAC from YouTube, which MP3 needs ~25% more bits to match; unknown means 192."""
    if not source_kbps:
        return 192
    want = source_kbps * 1.25
    return next((r for r in MP3_RATES if r >= want), MP3_RATES[-1])


def bitrate_kbps(path: Path) -> float | None:
    out = run_ffmpeg(
        ["-v", "error", "-select_streams", "a:0", "-show_entries", "stream=bit_rate:format=bit_rate",
         "-of", "json", str(path)],
        timeout=60,
        binary="ffprobe",
    )  # fmt: skip
    data = json.loads(out)
    for v in [
        *(s.get("bit_rate") for s in data.get("streams") or []),
        (data.get("format") or {}).get("bit_rate"),
    ]:
        if v and str(v).isdigit():
            return int(v) / 1000
    return None


def loudness(path: Path) -> dict:
    """EBU R128 measurement (ffmpeg loudnorm, first pass).

    Returns input_i (LUFS), input_tp (dBTP), input_lra and input_thresh."""
    with tempfile.TemporaryFile("w+") as err:
        p = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-vn",
             "-af", f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:print_format=json", "-f", "null", "-"],
            stdout=subprocess.DEVNULL, stderr=err, text=True, timeout=300,
        )  # fmt: skip
        err.seek(0)
        text = err.read()
    if p.returncode != 0 or "{" not in text:
        raise ApiError(ErrorCode.INTERNAL, 500)
    data = json.loads(text[text.rindex("{") : text.rindex("}") + 1])
    return {k: float(data[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh")}


def needs_normalizing(m: dict) -> bool:
    """Only when really needed: peaks at the edge of clipping, or far quieter / louder than usual music."""
    return m["input_tp"] > -1.0 or m["input_i"] < -20.0 or m["input_i"] > -9.0


def to_negative_mp3(src: Path, dst: Path, source_kbps: float | None) -> tuple[int, bool]:
    """Encode the separated instrumental; returns (kbps, normalized)."""
    rate = mp3_rate(source_kbps)
    m = loudness(src)
    norm = needs_normalizing(m)
    args = ["-y", "-i", str(src), "-vn"]
    if norm:  # second loudnorm pass with the measured values: accurate and linear when possible
        args += ["-af", (
            f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
            f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:linear=true"
        )]  # fmt: skip
    args += ["-ar", "44100", "-c:a", "libmp3lame", "-b:a", f"{rate}k", str(dst)]
    run_ffmpeg(args)
    log.info(
        "negative mp3 %dk, loudness %.1f LUFS / %.1f dBTP, normalized=%s",
        rate,
        m["input_i"],
        m["input_tp"],
        norm,
    )
    return rate, norm
