import yt_dlp.version
from fastapi import APIRouter, Depends, Request

import app
from app.auth import require_token
from app.errors import ApiError, ErrorCode
from app.models import Job

public = APIRouter(prefix="/api/v1")
router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_token)])


@public.get("/health")
def health(request: Request) -> dict:
    return {
        "status": "ok",
        "version": app.__version__,
        "yt_dlp_version": yt_dlp.version.__version__,
        "audio_engine": request.app.state.settings.AUDIO_ENGINE,
    }


@router.get("/jobs/{job_id}", response_model=Job)
def get_job(job_id: str, request: Request) -> Job:
    job = request.app.state.store.get(job_id)
    if job is None:
        raise ApiError(ErrorCode.JOB_NOT_FOUND, 404)
    return job
