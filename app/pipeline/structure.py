"""Audio structure: section boundaries from librosa (D-0006: allin1 does not build on Python 3.13).

Labels stay None: section kinds come from lyrics + repetition in fusion.py.
Run inside a worker process: threads are limited through env vars set before numpy/numba load.
"""

from dataclasses import dataclass
from pathlib import Path

from app.models import SectionKind

HOP = 2048  # ~93 ms at 22.05 kHz
SECONDS_PER_SEGMENT = 20.0
MIN_K, MAX_K = 4, 16
GROUP_DISTANCE = 0.25  # cosine distance under which two segments count as the same material


@dataclass
class AudioSegment:
    start: float
    end: float
    label: SectionKind | None
    score: float
    group: int | None = None  # segments with the same group sound alike (repetition)


def analyze_structure(wav: Path, duration: float, threads: int) -> list[AudioSegment]:
    import librosa
    import numpy as np
    import scipy.ndimage
    from threadpoolctl import threadpool_limits

    with threadpool_limits(limits=threads):
        y, sr = librosa.load(str(wav), sr=22050, mono=True)
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP)
        mfcc = librosa.feature.mfcc(y=y, sr=sr, hop_length=HOP, n_mfcc=13)
        n = min(chroma.shape[1], mfcc.shape[1])
        c, m = chroma[:, :n], mfcc[:, :n]
        feats = np.vstack([c / (np.linalg.norm(c, axis=0) + 1e-9), m / (np.linalg.norm(m, axis=0) + 1e-9)])
        feats = scipy.ndimage.median_filter(feats, size=(1, 9))
        k = int(np.clip(round(duration / SECONDS_PER_SEGMENT), MIN_K, MAX_K))
        frames = librosa.segment.agglomerative(feats, min(k, max(n - 1, 1)))
        times = librosa.frames_to_time(frames, sr=sr, hop_length=HOP)
    fps = sr / HOP
    cuts = sorted({round(float(t), 2) for t in times if 0.5 < t < duration - 0.5})
    edges = [0.0, *cuts, float(duration)]
    segs = [AudioSegment(a, b, None, 0.5) for a, b in zip(edges, edges[1:], strict=False) if b > a]
    _assign_groups(segs, feats, fps)
    return segs


def _assign_groups(segs: list[AudioSegment], feats, fps: float) -> None:
    import numpy as np
    from sklearn.cluster import AgglomerativeClustering

    means = []
    for s in segs:
        a, b = int(s.start * fps), max(int(s.end * fps), int(s.start * fps) + 1)
        means.append(feats[:, a:b].mean(axis=1))
    if len(means) < 2:
        for s in segs:
            s.group = 0
        return
    x = np.array(means)
    x = x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-9)
    labels = AgglomerativeClustering(
        n_clusters=None, metric="cosine", linkage="average", distance_threshold=GROUP_DISTANCE
    ).fit_predict(x)
    for s, g in zip(segs, labels, strict=True):
        s.group = int(g)
