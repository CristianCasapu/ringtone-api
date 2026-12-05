"""Waveform peaks and silent spans from the 22.05 kHz mono analysis WAV."""

import wave
from pathlib import Path

import numpy as np

SILENCE_DBFS = -45.0


def _read(wav: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(wav)) as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return data.astype(np.float32) / 32768.0, sr


def peaks(wav: Path, per_second: int = 100) -> list[int]:
    y, sr = _read(wav)
    win = max(sr // per_second, 1)
    n = int(np.ceil(len(y) / win))
    padded = np.zeros(n * win, dtype=np.float32)
    padded[: len(y)] = np.abs(y)
    p = padded.reshape(n, win).max(axis=1)
    top = float(p.max()) or 1.0
    return np.clip(np.round(p / top * 255), 0, 255).astype(int).tolist()


def vocal_free_spans(wav: Path, min_len: float = 1.0) -> list[tuple[float, float]]:
    """Spans whose RMS (100 ms windows) stays below SILENCE_DBFS."""
    y, sr = _read(wav)
    win = sr // 10
    n = len(y) // win
    if n == 0:
        return []
    rms = np.sqrt((y[: n * win].reshape(n, win) ** 2).mean(axis=1) + 1e-12)
    quiet = 20 * np.log10(rms) < SILENCE_DBFS
    spans, start = [], None
    for i, q in enumerate([*quiet, False]):
        if q and start is None:
            start = i
        elif not q and start is not None:
            if (i - start) * 0.1 >= min_len:
                spans.append((round(start * 0.1, 2), round(i * 0.1, 2)))
            start = None
    return spans
