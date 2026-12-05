"""yt-dlp wrapper: audio only, metadata, synced subtitles (json3). Runs in a worker thread."""

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yt_dlp

from app.errors import ApiError, ErrorCode
from app.models import Meta

log = logging.getLogger(__name__)

_YT = re.compile(
    r"^(?:https?://)?(?:www\.|m\.|music\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/)|youtu\.be/)"
    r"(?P<id>[A-Za-z0-9_-]{11})"
)
_URLISH = re.compile(r"^[a-z]+://|^www\.|^[\w-]+\.[a-z]{2,}/", re.I)
MAX_FILESIZE = 200 * 1024 * 1024
SUB_LANGS = ["ro", "en", "ro-orig", "en-orig"]


@dataclass
class DownloadResult:
    path: Path
    meta: Meta
    subtitles: dict | None


def parse_query(q: str) -> tuple[Literal["url", "search"], str]:
    q = q.strip()
    m = _YT.match(q)
    if m:
        return "url", m.group("id")
    if _URLISH.match(q):
        raise ApiError(ErrorCode.QUERY_INVALID, 422)
    return "search", f"ytsearch1:{q}"


def _reason(e: Exception) -> str:
    msg = re.sub(r"^ERROR:\s*", "", str(e)).strip()
    return msg[:160]


def _pick_subtitles(info: dict) -> dict | None:
    subs = info.get("requested_subtitles") or {}
    for lang in [*SUB_LANGS, *subs.keys()]:
        path = (subs.get(lang) or {}).get("filepath")
        if path and Path(path).is_file():
            try:
                return json.loads(Path(path).read_text())
            except (OSError, ValueError):
                log.warning("unreadable subtitles %s", path)
    return None


def download(
    query: str, workdir: Path, progress: Callable[[int], None], max_minutes: int = 15
) -> DownloadResult:
    kind, value = parse_query(query)
    target = f"https://www.youtube.com/watch?v={value}" if kind == "url" else value

    def hook(d: dict) -> None:
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d.get("status") == "downloading" and total:
            progress(5 + int(35 * min(d.get("downloaded_bytes", 0) / total, 1)))

    opts = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "outtmpl": {"default": str(workdir / "source.%(ext)s")},
        "max_filesize": MAX_FILESIZE,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": SUB_LANGS,
        "subtitlesformat": "json3",
        "ignoreerrors": False,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": [hook],
        "cachedir": False,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=False)
            if info and info.get("_type") == "playlist":
                entries = [e for e in info.get("entries") or [] if e]
                info = entries[0] if entries else None
            if not info:
                raise ApiError(ErrorCode.NO_AUDIO, 404)
            duration = float(info.get("duration") or 0)
            if duration > max_minutes * 60:
                raise ApiError(ErrorCode.TOO_LONG, 422, max=max_minutes * 60)
            info = ydl.process_ie_result(info, download=True)
    except (yt_dlp.utils.DownloadError, yt_dlp.utils.ExtractorError) as e:
        raise ApiError(ErrorCode.DOWNLOAD_FAILED, 502, reason=_reason(e)) from None
    files = [Path(d["filepath"]) for d in info.get("requested_downloads") or [] if d.get("filepath")]
    if not files or not files[0].is_file():
        raise ApiError(ErrorCode.NO_AUDIO, 404)
    meta = Meta(
        title=info.get("title") or value,
        artist=info.get("artist") or (info.get("artists") or [None])[0],
        track=info.get("track"),
        duration=duration,
        video_id=info["id"],
        source_url=info.get("webpage_url") or target,
        thumbnail=info.get("thumbnail"),
    )
    return DownloadResult(path=files[0], meta=meta, subtitles=_pick_subtitles(info))
