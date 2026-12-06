"""Jobs on disk: /data/jobs/<id>/job.json plus the job's audio files. No database (D-0005)."""

import os
import secrets
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.errors import ErrorCode
from app.i18n import t
from app.models import ErrorBody, Job

ACTIVE = {"queued", "downloading", "lyrics", "analyzing"}


class JobStore:
    def __init__(self, root: Path):
        self.root = root / "jobs"
        self.root.mkdir(parents=True, exist_ok=True)

    def dir(self, job_id: str) -> Path:
        return self.root / job_id

    def create(self, query: str, ttl_hours: int) -> Job:
        now = datetime.now(UTC)
        job = Job(
            id=secrets.token_hex(6),
            status="queued",
            query=query,
            created_at=now,
            expires_at=now + timedelta(hours=ttl_hours),
        )
        self.dir(job.id).mkdir(parents=True)
        self.save(job)
        return job

    def get(self, job_id: str) -> Job | None:
        if not job_id or not job_id.isalnum():
            return None
        p = self.dir(job_id) / "job.json"
        try:
            return Job.model_validate_json(p.read_text())
        except (FileNotFoundError, ValueError):
            return None

    def save(self, job: Job) -> None:
        d = self.dir(job.id)
        if not d.is_dir():
            return  # deleted meanwhile
        tmp = d / f"job.{secrets.token_hex(4)}.tmp"
        tmp.write_text(job.model_dump_json())
        os.replace(tmp, d / "job.json")

    def delete(self, job_id: str) -> None:
        if job_id.isalnum():
            shutil.rmtree(self.dir(job_id), ignore_errors=True)

    def all(self) -> list[Job]:
        jobs = [self.get(p.name) for p in self.root.iterdir() if p.is_dir()]
        return sorted((j for j in jobs if j), key=lambda j: j.created_at)

    def size_bytes(self, job_id: str) -> int:
        return sum(f.stat().st_size for f in self.dir(job_id).rglob("*") if f.is_file())

    def find_by_video(self, video_id: str) -> Job | None:
        now = datetime.now(UTC)
        for j in reversed(self.all()):
            if j.status == "done" and j.meta and j.meta.video_id == video_id and j.expires_at > now:
                return j
        return None

    def mark_interrupted(self) -> int:
        n = 0
        code = ErrorCode.INTERRUPTED
        err = ErrorBody(code=code, message=t(f"error.{code}", "ro"))
        for j in self.all():
            if j.status in ACTIVE:
                self.save(j.model_copy(update={"status": "failed", "error": err}))
                n += 1
            elif j.instrumental and j.instrumental.status in ("queued", "separating"):
                failed = j.instrumental.model_copy(update={"status": "failed", "error": err})
                self.save(j.model_copy(update={"instrumental": failed}))
                n += 1
        return n
