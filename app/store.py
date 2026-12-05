from pathlib import Path

from app.models import Job


class JobStore:
    def __init__(self, root: Path):
        self.root = root / "jobs"
        self.root.mkdir(parents=True, exist_ok=True)

    def dir(self, job_id: str) -> Path:
        return self.root / job_id

    def get(self, job_id: str) -> Job | None:
        if not job_id.isalnum():
            return None
        p = self.dir(job_id) / "job.json"
        if not p.is_file():
            return None
        return Job.model_validate_json(p.read_text())
