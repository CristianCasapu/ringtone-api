import json
import shutil

import pytest

from app.models import Meta, Section
from app.pipeline.audio import probe_duration
from app.pipeline.fusion import label_sections
from app.pipeline.run import links


@pytest.fixture
def submitted(client):
    seen = []
    client.app.state.runner.submit = seen.append
    return seen


@pytest.fixture
def done_job(client, tone_file):
    store = client.app.state.store
    job = store.create("Artist - Song", 24)
    d = store.dir(job.id)
    shutil.copy(tone_file, d / "listen.m4a")
    (d / "waveform.json").write_text(json.dumps({"per_second": 100, "peaks": [1, 2, 3]}))
    secs = label_sections(
        [
            Section(
                id="s1", kind="intro", index=0, label="", start=0, end=5, source="lyrics", confidence=0.9
            ),
            Section(
                id="s2", kind="chorus", index=0, label="", start=5, end=22, source="both", confidence=0.95
            ),
        ],
        "ro",
    )
    meta = Meta(title="Song", artist="Artist", duration=22.0, video_id="dQw4w9WgXcQ", source_url="u")
    store.save(job.model_copy(update={"status": "done", "progress": 100, "meta": meta, "sections": secs,
                                      "links": links(job.id)}))  # fmt: skip
    return job.id


def test_create_returns_202_and_location(client, auth, submitted):
    r = client.post("/api/v1/jobs", json={"query": "Artist - Song"}, headers=auth)
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "queued"
    assert r.headers["location"] == f"/api/v1/jobs/{body['id']}"
    assert submitted == [body["id"]]


def test_create_dedupes_done_video(client, auth, submitted, done_job):
    r = client.post("/api/v1/jobs", json={"query": "https://youtu.be/dQw4w9WgXcQ"}, headers=auth)
    assert r.status_code == 200 and r.json()["id"] == done_job
    assert submitted == []


def test_create_rejects_other_urls(client, auth, submitted):
    r = client.post("/api/v1/jobs", json={"query": "https://vimeo.com/123"}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "QUERY_INVALID"


def test_create_validation_shape(client, auth):
    r = client.post("/api/v1/jobs", json={"query": "x"}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION"


def test_get_localized_labels(client, auth, done_job):
    ro = client.get(f"/api/v1/jobs/{done_job}", headers=auth).json()
    en = client.get(f"/api/v1/jobs/{done_job}", headers={**auth, "Accept-Language": "en"}).json()
    assert ro["sections"][1]["label"] == "Refren"
    assert en["sections"][1]["label"] == "Chorus"


def test_get_failed_job_error_localized(client, auth):
    from app.errors import ApiError, ErrorCode
    from app.pipeline.run import fail

    store = client.app.state.store
    job = store.create("q", 24)
    fail(store, job, ApiError(ErrorCode.DOWNLOAD_FAILED, 502, reason="Video unavailable"))
    en = client.get(f"/api/v1/jobs/{job.id}", headers={**auth, "Accept-Language": "en"}).json()
    assert en["error"]["code"] == "DOWNLOAD_FAILED"
    assert en["error"]["message"] == "Download failed: Video unavailable"


def test_audio_range(client, auth, done_job):
    r = client.get(f"/api/v1/jobs/{done_job}/audio", headers={**auth, "Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    assert r.headers["content-type"] == "audio/mp4"


def test_audio_not_ready(client, auth):
    job = client.app.state.store.create("q", 24)
    r = client.get(f"/api/v1/jobs/{job.id}/audio", headers=auth)
    assert r.status_code == 409 and r.json()["error"]["code"] == "JOB_NOT_READY"


def test_waveform(client, auth, done_job):
    r = client.get(f"/api/v1/jobs/{done_job}/waveform", headers=auth)
    assert r.json() == {"per_second": 100, "peaks": [1, 2, 3]}
    assert "private" in r.headers["cache-control"]


@pytest.mark.parametrize(
    ("fmt", "ctype"), [("m4a", "audio/mp4"), ("mp3", "audio/mpeg"), ("ogg", "audio/ogg")]
)
def test_ringtone_ok_each_format(client, auth, done_job, tmp_path, fmt, ctype):
    body = {"start": 5, "end": 20, "fade_in": 0.5, "fade_out": 1, "format": fmt}
    r = client.post(f"/api/v1/jobs/{done_job}/ringtone", json=body, headers=auth)
    assert r.status_code == 200 and r.headers["content-type"] == ctype
    assert "Artist%20-%20Song%20%28ringtone%29." + fmt in r.headers["content-disposition"]
    out = tmp_path / f"r.{fmt}"
    out.write_bytes(r.content)
    assert probe_duration(out) == pytest.approx(15.0, abs=0.06)


def test_ringtone_cached(client, auth, done_job):
    body = {"start": 1, "end": 6}
    client.post(f"/api/v1/jobs/{done_job}/ringtone", json=body, headers=auth)
    client.post(f"/api/v1/jobs/{done_job}/ringtone", json=body, headers=auth)
    files = list(client.app.state.store.dir(done_job).glob("ringtone-*.m4a"))
    assert len(files) == 1


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"start": 5, "end": 5}, "RANGE_INVALID"),
        ({"start": 10, "end": 5}, "RANGE_INVALID"),
        ({"start": 0, "end": 23}, "RANGE_INVALID"),
        ({"start": 0, "end": 22, "fade_in": 3, "fade_out": 3, "format": "m4a"}, None),
        ({"start": 1, "end": 5, "fade_in": 3, "fade_out": 3}, "RANGE_INVALID"),
        ({"start": -1, "end": 5}, "VALIDATION"),
        ({"start": 0, "end": 5, "format": "wav"}, "VALIDATION"),
    ],
)
def test_ringtone_invalid(client, auth, done_job, body, code):
    r = client.post(f"/api/v1/jobs/{done_job}/ringtone", json=body, headers=auth)
    if code is None:
        assert r.status_code == 200
    else:
        assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_ringtone_too_long(client, auth, done_job, settings):
    client.app.state.settings = settings.model_copy(update={"MAX_RINGTONE_SECONDS": 10})
    r = client.post(f"/api/v1/jobs/{done_job}/ringtone", json={"start": 0, "end": 12}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "TOO_LONG"


def test_delete_then_404(client, auth, done_job):
    assert client.delete(f"/api/v1/jobs/{done_job}", headers=auth).status_code == 204
    r = client.get(f"/api/v1/jobs/{done_job}", headers=auth)
    assert r.status_code == 404 and r.json()["error"]["code"] == "JOB_NOT_FOUND"


def test_delete_active_job_refused(client, auth):
    job = client.app.state.store.create("q", 24)
    r = client.delete(f"/api/v1/jobs/{job.id}", headers=auth)
    assert r.status_code == 409 and r.json()["error"]["code"] == "JOB_NOT_READY"


def test_unknown_job_404(client, auth):
    for path in ("", "/audio", "/waveform"):
        r = client.get(f"/api/v1/jobs/ffffffffffff{path}", headers=auth)
        assert r.status_code == 404 and r.json()["error"]["code"] == "JOB_NOT_FOUND"


def test_jobs_rate_limit(client, auth, submitted, settings):
    from app.auth import RateLimiter

    client.app.state.jobs_limiter = RateLimiter(2)
    codes = [
        client.post("/api/v1/jobs", json={"query": f"song {i}"}, headers=auth).status_code for i in range(3)
    ]
    assert codes == [202, 202, 429]


def test_ringtone_filename_from_title(client, auth, done_job):
    store = client.app.state.store
    job = store.get(done_job)
    meta = job.meta.model_copy(
        update={"artist": None, "track": None, "title": "Adele – Someone Like You (Lyrics)"}
    )
    store.save(job.model_copy(update={"meta": meta}))
    r = client.post(f"/api/v1/jobs/{done_job}/ringtone", json={"start": 1, "end": 4}, headers=auth)
    assert "Adele%20-%20Someone%20Like%20You%20%28ringtone%29.m4a" in r.headers["content-disposition"]
