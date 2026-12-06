"""Vocal separation with Demucs (htdemucs, two stems), run as a child process so its memory is freed after."""

import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

MODEL = "htdemucs"
TIMEOUT_S = 30 * 60
_PCT = re.compile(r"(\d{1,3})%\|")


def parse_progress(chunk: str) -> int | None:
    """Percent from a tqdm progress chunk printed by demucs, or None."""
    m = _PCT.search(chunk)
    return int(m.group(1)) if m else None


def separate(
    src: Path, out_dir: Path, threads: int, progress: Callable[[int], None], cmd: list[str] | None = None
) -> Path:
    """Writes `<out_dir>/htdemucs/<stem>/no_vocals.wav` and returns it; raises RuntimeError on failure."""
    base = cmd or [sys.executable, "-m", "demucs"]
    args = [*base, "--two-stems=vocals", "-n", MODEL, "-o", str(out_dir), str(src)]
    env = {**os.environ, "OMP_NUM_THREADS": str(threads), "MKL_NUM_THREADS": str(threads)}
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile() as tail:
        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
        assert proc.stderr is not None
        buf = b""
        while True:
            chunk = proc.stderr.read(256)
            if not chunk:
                break
            tail.write(chunk)
            buf = (buf + chunk)[-4096:]
            *done, buf = re.split(rb"[\r\n]", buf)
            for piece in done:
                p = parse_progress(piece.decode("utf-8", "replace"))
                if p is not None:
                    progress(p)
        try:
            rc = proc.wait(timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise RuntimeError("demucs timeout") from None
        if rc != 0:
            tail.seek(max(0, tail.tell() - 2000))
            raise RuntimeError(f"demucs exit {rc}: {tail.read().decode('utf-8', 'replace')[-500:]}")
    out = out_dir / MODEL / src.stem / "no_vocals.wav"
    if not out.is_file():
        raise RuntimeError("demucs produced no output")
    return out
