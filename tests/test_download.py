import pytest
import yt_dlp

from app.errors import ApiError
from app.pipeline import download as dl

VID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "q",
    [
        f"https://youtu.be/{VID}",
        f"https://www.youtube.com/watch?v={VID}&t=10",
        f"https://music.youtube.com/watch?v={VID}&list=RDAMVM",
        f"https://youtube.com/shorts/{VID}",
        f"youtube.com/watch?v={VID}",
    ],
)
def test_parse_query_urls(q):
    assert dl.parse_query(q) == ("url", VID)


def test_parse_query_other_url_rejected():
    with pytest.raises(ApiError) as e:
        dl.parse_query("https://vimeo.com/1")
    assert e.value.code == "QUERY_INVALID" and e.value.status == 422


def test_parse_query_search():
    assert dl.parse_query("  Artist - Song ") == ("search", "ytsearch1:Artist - Song")


INFO = {
    "id": VID,
    "title": "Artist - Song (Official Video)",
    "track": "Song",
    "artist": "Artist",
    "duration": 212,
    "webpage_url": f"https://www.youtube.com/watch?v={VID}",
    "thumbnail": "https://i.ytimg.com/x.jpg",
}


class FakeYDL:
    info = INFO
    error: Exception | None = None
    last_opts: dict = {}

    def __init__(self, opts):
        FakeYDL.last_opts = opts
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, target, download=False):
        if self.error:
            raise self.error
        if target.startswith("ytsearch1:"):
            return {"_type": "playlist", "entries": [self.info] if self.info else []}
        return dict(self.info)

    def process_ie_result(self, info, download=True):
        path = self.opts["outtmpl"]["default"].replace("%(ext)s", "webm")
        with open(path, "wb") as f:
            f.write(b"x" * 1000)
        for hook in self.opts["progress_hooks"]:
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
        sub = path.replace("source.webm", "source.en.json3")
        with open(sub, "w") as f:
            f.write('{"events": []}')
        return {**info, "requested_downloads": [{"filepath": path}],
                "requested_subtitles": {"en": {"filepath": sub, "ext": "json3"}}}  # fmt: skip


@pytest.fixture
def fake(monkeypatch):
    FakeYDL.info, FakeYDL.error = INFO, None
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    return FakeYDL


def test_download_maps_meta(fake, tmp_path):
    seen = []
    r = dl.download(f"https://youtu.be/{VID}", tmp_path, seen.append)
    assert r.path.exists() and r.path.name == "source.webm"
    assert r.meta.video_id == VID and r.meta.artist == "Artist" and r.meta.track == "Song"
    assert r.meta.duration == 212.0
    assert not fake.last_opts.get("writesubtitles") and not fake.last_opts.get("writeautomaticsub")
    assert seen and all(5 <= p <= 40 for p in seen)
    assert fake.last_opts["format"] == "bestaudio/best" and fake.last_opts["noplaylist"]


def test_download_search(fake, tmp_path):
    r = dl.download("Artist - Song", tmp_path, lambda p: None)
    assert r.meta.title == INFO["title"]


def test_search_no_results(fake, tmp_path):
    fake.info = None
    with pytest.raises(ApiError) as e:
        dl.download("nothing", tmp_path, lambda p: None)
    assert e.value.code == "NO_AUDIO" and e.value.status == 404


def test_download_error(fake, tmp_path):
    fake.error = yt_dlp.utils.DownloadError("ERROR: [youtube] x: Video unavailable")
    with pytest.raises(ApiError) as e:
        dl.download(f"https://youtu.be/{VID}", tmp_path, lambda p: None)
    assert e.value.code == "DOWNLOAD_FAILED" and e.value.status == 502
    assert "Video unavailable" in e.value.params["reason"]


def test_too_long(fake, tmp_path):
    fake.info = {**INFO, "duration": 16 * 60}
    with pytest.raises(ApiError) as e:
        dl.download(f"https://youtu.be/{VID}", tmp_path, lambda p: None, max_minutes=15)
    assert e.value.code == "TOO_LONG" and e.value.status == 422


class FakeSubsYDL(FakeYDL):
    def extract_info(self, target, download=False):
        if self.error:
            raise self.error
        outdir = self.opts["outtmpl"]["default"].rsplit("/", 1)[0]
        path = f"{outdir}/subs.en.vtt"
        with open(path, "w") as f:
            f.write("WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nhello\n")
        return {"requested_subtitles": {"en": {"filepath": path, "ext": "vtt"}}}


def test_fetch_subtitles_vtt(monkeypatch, tmp_path):
    FakeSubsYDL.error = None
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeSubsYDL)
    assert dl.fetch_subtitles(VID, tmp_path).startswith("WEBVTT")
    assert FakeSubsYDL.last_opts["skip_download"] is True


def test_fetch_subtitles_error_is_none(monkeypatch, tmp_path):
    FakeSubsYDL.error = yt_dlp.utils.DownloadError("HTTP Error 429: Too Many Requests")
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeSubsYDL)
    assert dl.fetch_subtitles(VID, tmp_path) is None


@pytest.mark.parametrize("extra", [{"is_live": True}, {"live_status": "is_upcoming"}, {"duration": None}])
def test_live_or_unknown_duration_rejected(fake, tmp_path, extra):
    fake.info = {**INFO, **extra}
    with pytest.raises(ApiError) as e:
        dl.download(f"https://youtu.be/{VID}", tmp_path, lambda p: None)
    assert e.value.code == "TOO_LONG"
