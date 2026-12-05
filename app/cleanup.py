"""Delete expired jobs, then the oldest finished ones until under MAX_STORAGE_GB."""

import logging
from datetime import UTC, datetime

from app.store import ACTIVE, JobStore

log = logging.getLogger(__name__)


def sweep(store: JobStore, max_gb: float) -> list[str]:
    now = datetime.now(UTC)
    deleted: list[str] = []
    jobs = store.all()
    for j in jobs:
        if j.status not in ACTIVE and j.expires_at <= now:
            store.delete(j.id)
            deleted.append(j.id)
    remaining = [j for j in jobs if j.id not in deleted]
    sizes = {j.id: store.size_bytes(j.id) for j in remaining}
    total = sum(sizes.values())
    limit = max_gb * 1e9
    for j in remaining:  # oldest first
        if total <= limit:
            break
        if j.status in ACTIVE:
            continue
        store.delete(j.id)
        deleted.append(j.id)
        total -= sizes[j.id]
    if deleted:
        log.info("cleanup removed %d job(s)", len(deleted))
    return deleted
