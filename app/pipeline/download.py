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


def _read_subtitles(info: dict) -> dict | str | None:
    """json3 → dict, anything else (vtt) → text."""
    subs = info.get("requested_subtitles") or {}
    for lang in [*SUB_LANGS, *subs.keys()]:
        path = (subs.get(lang) or {}).get("filepath")
        if not path or not Path(path).is_file():
            continue
        try:
            text = Path(path).read_text()
            return json.loads(text) if path.endswith(".json3") else text
        except (OSError, ValueError):
            log.warning("unreadable subtitles %s", path)
    return None


def fetch_subtitles(video_id: str, workdir: Path) -> dict | str | None:
    """Synced subtitles as a fallback for lyrics. Never raises: YouTube often answers 429 here."""
    opts = {
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": SUB_LANGS,
        "subtitlesformat": "json3/vtt/best",
        "outtmpl": {"default": str(workdir / "subs.%(ext)s")},
        "quiet": True,
        "no_warnings": True,
        "cachedir": False,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=True)
    except Exception as e:  # noqa: BLE001 - any failure just means "no subtitles"
        log.warning("subtitles for %s unavailable: %s", video_id, _reason(e))
        return None
    return _read_subtitles(info or {})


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
            live = info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming", "post_live")
            if live or duration <= 0 or duration > max_minutes * 60:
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
    return DownloadResult(path=files[0], meta=meta)
