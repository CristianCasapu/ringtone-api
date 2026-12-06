import hashlib
import json
import logging
import re
from urllib.parse import quote

import httpx
import yt_dlp.version
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

import app
from app.auth import require_token
from app.errors import ApiError, ErrorCode
from app.i18n import pick_lang, t
from app.models import (
    AiProvider,
    Instrumental,
    Job,
    JobCreate,
    Lyrics,
    LyricsVersion,
    RingtoneRequest,
    SongGuess,
    SongMeta,
)
from app.pipeline.audio import cut
from app.pipeline.download import parse_query
from app.pipeline.fusion import label_sections
from app.pipeline.lyrics import lookup_lyrics, split_title
from app.pipeline.meta import lookup_meta, search_ytmusic
from app.pipeline.versions import lyrics_versions
from app.store import ACTIVE

public = APIRouter(prefix="/api/v1")
log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_token)])

MEDIA_TYPES = {"m4a": "audio/mp4", "mp3": "audio/mpeg", "ogg": "audio/ogg"}
EDGE_TOLERANCE = 0.05  # s past the end still accepted (duration rounding)


root = APIRouter()


@root.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    """A browser opening the bare address lands on the API docs instead of a 404."""
    return RedirectResponse("/docs")


@public.get("/health")
def health(request: Request) -> dict:
    return {
        "status": "ok",
        "version": app.__version__,
        "yt_dlp_version": yt_dlp.version.__version__,
        "audio_engine": request.app.state.settings.AUDIO_ENGINE,
    }


def _job(request: Request, job_id: str) -> Job:
    job = request.app.state.store.get(job_id)
    if job is None:
        raise ApiError(ErrorCode.JOB_NOT_FOUND, 404)
    return job


def _done(request: Request, job_id: str) -> Job:
    job = _job(request, job_id)
    if job.status != "done":
        raise ApiError(ErrorCode.JOB_NOT_READY, 409)
    return job


def _localize(job: Job, request: Request) -> Job:
    lang = pick_lang(request.headers.get("accept-language"))
    update: dict = {"sections": label_sections(job.sections, lang)}
    if job.error:
        msg = t(f"error.{job.error.code}", lang, **job.error.details)
        update["error"] = job.error.model_copy(update={"message": msg})
    return job.model_copy(update=update)


@router.post("/jobs", response_model=Job, status_code=202)
def create_job(
    body: JobCreate, request: Request, response: Response, token: str = Depends(require_token)
) -> Job:
    request.app.state.jobs_limiter.check(token)
    state = request.app.state
    kind, value = parse_query(body.query)
    if kind == "url" and (twin := state.store.find_by_video(value)):
        response.status_code = 200
        return _localize(twin, request)
    job = state.store.create(body.query.strip(), state.settings.JOB_TTL_HOURS)
    state.runner.submit(job.id)
    response.headers["Location"] = f"/api/v1/jobs/{job.id}"
    return job


@router.get("/lyrics", response_model=Lyrics)
async def get_lyrics(
    request: Request,
    title: str = Query(min_length=1, max_length=200),
    artist: str | None = Query(None, max_length=200),
    duration: float | None = Query(None, gt=0, le=3600),
) -> Lyrics:
    """Lyrics for a song the client already has (no download): LRCLIB, then Romanian sites."""
    state = request.app.state
    http = getattr(getattr(state, "runner", None), "http", None)
    if http is None:
        async with httpx.AsyncClient(follow_redirects=True) as tmp:
            ly = await lookup_lyrics(tmp, state.settings.LRCLIB_URL, artist or None, title.strip(), duration)
    else:
        ly = await lookup_lyrics(http, state.settings.LRCLIB_URL, artist or None, title.strip(), duration)
    log.info(
        "lyrics artist=%r title=%r duration=%s -> source=%s synced=%s lines=%d",
        artist,
        title,
        duration,
        ly.source,
        ly.synced,
        len(ly.lines),
    )
    if ly.source == "none":
        raise ApiError(ErrorCode.LYRICS_NOT_FOUND, 404)
    return ly


@router.get("/lyrics/versions", response_model=list[LyricsVersion])
async def get_lyrics_versions(
    request: Request,
    title: str = Query(min_length=1, max_length=200),
    artist: str | None = Query(None, max_length=200),
    duration: float | None = Query(None, gt=0, le=3600),
) -> list[LyricsVersion]:
    """Every version of the lyrics, found by title; the artist (if any) only puts its own versions first."""
    url = request.app.state.settings.LRCLIB_URL
    found = await _with_http(
        request, lambda http: lyrics_versions(http, url, artist or None, title.strip(), duration)
    )
    if not found:
        raise ApiError(ErrorCode.LYRICS_NOT_FOUND, 404)
    return found


@router.get("/meta", response_model=SongMeta)
async def get_meta(
    request: Request,
    title: str = Query(min_length=1, max_length=200),
    artist: str | None = Query(None, max_length=200),
    duration: float | None = Query(None, gt=0, le=3600),
) -> SongMeta:
    """Album, year and cover for a song the client already has: YouTube Music, then iTunes."""
    state = request.app.state
    ytm = search_ytmusic if state.settings.YTMUSIC_LYRICS else None
    http = getattr(getattr(state, "runner", None), "http", None)
    if http is None:
        async with httpx.AsyncClient(follow_redirects=True) as tmp:
            found = await lookup_meta(tmp, artist or None, title.strip(), duration, ytm_search=ytm)
    else:
        found = await lookup_meta(http, artist or None, title.strip(), duration, ytm_search=ytm)
    if found is None:
        log.info("meta artist=%r title=%r duration=%s -> not found", artist, title, duration)
        raise ApiError(ErrorCode.META_NOT_FOUND, 404)
    log.info(
        "meta artist=%r title=%r duration=%s -> source=%s %r - %r album=%r year=%s cover=%s",
        artist,
        title,
        duration,
        found.source,
        found.artist,
        found.title,
        found.album,
        found.year,
        bool(found.cover_url),
    )
    return found


async def _with_http(request: Request, use):
    http = getattr(getattr(request.app.state, "runner", None), "http", None)
    if http is not None:
        return await use(http)
    async with httpx.AsyncClient(follow_redirects=True) as tmp:
        return await use(tmp)


@router.get("/parse", response_model=SongGuess)
async def parse_name(request: Request, name: str = Query(min_length=1, max_length=300)) -> SongGuess:
    """Artist and title from a file name, by an AI: for the names the app's own rules could not split."""
    ai = request.app.state.ai
    if not ai.any_usable:
        raise ApiError(ErrorCode.AI_UNAVAILABLE, 503)
    found = await _with_http(request, lambda http: ai.guess(http, name))
    if found is None:
        raise ApiError(ErrorCode.PARSE_NOT_FOUND, 404)
    return SongGuess(artist=found.artist, title=found.title, provider=found.provider, model=found.model)


@router.get("/ai/status", response_model=list[AiProvider])
async def ai_status(request: Request) -> list[AiProvider]:
    """Which AI providers would be used, in order, and why not (never the keys)."""
    ai = request.app.state.ai
    return [AiProvider(**p) for p in await _with_http(request, ai.status)]


@router.get("/jobs/{job_id}", response_model=Job)
def get_job(job_id: str, request: Request) -> Job:
    return _localize(_job(request, job_id), request)


@router.get("/jobs/{job_id}/audio")
def get_audio(job_id: str, request: Request) -> FileResponse:
    _done(request, job_id)
    return FileResponse(request.app.state.store.dir(job_id) / "listen.m4a", media_type="audio/mp4")


@router.get("/jobs/{job_id}/waveform")
def get_waveform(job_id: str, request: Request) -> JSONResponse:
    _done(request, job_id)
    data = json.loads((request.app.state.store.dir(job_id) / "waveform.json").read_text())
    return JSONResponse(data, headers={"Cache-Control": "private, max-age=86400"})


def _filename(job: Job, fmt: str, kind: str = "ringtone") -> str:
    m = job.meta
    if m and m.artist:
        name = f"{m.artist} - {m.track or m.title}"
    elif m:
        artist, track = split_title(m.title)
        name = f"{artist} - {track}" if artist else track
    else:
        name = "ringtone"
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", name).strip()[:120] or kind
    return f"{name} ({kind}).{fmt}"


@router.post("/jobs/{job_id}/ringtone")
def make_ringtone(job_id: str, body: RingtoneRequest, request: Request) -> FileResponse:
    job = _done(request, job_id)
    settings = request.app.state.settings
    duration = job.meta.duration if job.meta else 0
    length = body.end - body.start
    if length <= 0:
        raise ApiError(ErrorCode.RANGE_INVALID, 422, detail="end <= start")
    if body.end > duration + EDGE_TOLERANCE:
        raise ApiError(ErrorCode.RANGE_INVALID, 422, detail=f"end > duration ({duration:.2f})")
    if length > settings.MAX_RINGTONE_SECONDS:
        raise ApiError(ErrorCode.TOO_LONG, 422, max=settings.MAX_RINGTONE_SECONDS)
    if body.fade_in + body.fade_out > length:
        raise ApiError(ErrorCode.RANGE_INVALID, 422, detail="fade_in + fade_out > length")
    end = min(body.end, duration)
    d = request.app.state.store.dir(job_id)
    key = hashlib.sha1(body.model_dump_json().encode()).hexdigest()[:16]
    out = d / f"ringtone-{key}.{body.format}"
    if not out.is_file():
        tmp = d / f"ringtone-{key}.part.{body.format}"
        cut(d / "listen.m4a", tmp, body.start, end, body.fade_in, body.fade_out, body.format, body.normalize)
        tmp.replace(out)
    fname = _filename(job, body.format)
    disposition = f"attachment; filename=\"ringtone.{body.format}\"; filename*=UTF-8''{quote(fname)}"
    return FileResponse(
        out, media_type=MEDIA_TYPES[body.format], headers={"Content-Disposition": disposition}
    )


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: str, request: Request) -> Response:
    job = _job(request, job_id)
    if job.status in ACTIVE:
        raise ApiError(ErrorCode.JOB_NOT_READY, 409)
    request.app.state.store.delete(job_id)
    return Response(status_code=204)


@router.post("/jobs/{job_id}/instrumental", response_model=Job, status_code=202)
def request_instrumental(
    job_id: str, request: Request, response: Response, token: str = Depends(require_token)
) -> Job:
    """Starts the negativ (vocals removed) for a finished job; asking again while it runs is a no-op."""
    state = request.app.state
    job = _done(request, job_id)
    if job.instrumental and job.instrumental.status != "failed":
        response.status_code = 200
        return _localize(job, request)
    limit_s = state.settings.MAX_INSTRUMENTAL_MINUTES * 60
    if job.meta and job.meta.duration > limit_s:
        raise ApiError(ErrorCode.TOO_LONG, 422, max=limit_s)
    state.jobs_limiter.check(token)
    job = job.model_copy(update={"instrumental": Instrumental(status="queued")})
    state.store.save(job)
    state.runner.submit_instrumental(job_id)
    return _localize(job, request)


@router.get("/jobs/{job_id}/instrumental")
def get_instrumental(job_id: str, request: Request) -> FileResponse:
    job = _job(request, job_id)
    inst = job.instrumental
    if inst is None or inst.status == "failed":
        raise ApiError(ErrorCode.INSTRUMENTAL_NOT_REQUESTED, 404)
    if inst.status != "done":
        raise ApiError(ErrorCode.JOB_NOT_READY, 409)
    # MP3 since 2026-12-06; negatives made before that are still M4A until their job expires.
    d = request.app.state.store.dir(job_id)
    ext = "mp3" if (d / "instrumental.mp3").exists() else "m4a"
    name = _filename(job, ext, "negativ")
    return FileResponse(
        d / f"instrumental.{ext}",
        media_type=MEDIA_TYPES[ext],
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )
