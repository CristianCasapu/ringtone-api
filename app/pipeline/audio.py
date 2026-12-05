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
