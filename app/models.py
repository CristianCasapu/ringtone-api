from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

JobStatus = Literal["queued", "downloading", "lyrics", "analyzing", "done", "failed"]
SectionKind = Literal["intro", "verse", "pre_chorus", "chorus", "bridge", "instrumental", "outro"]
SectionSource = Literal["lyrics", "audio", "both"]


class LyricLine(BaseModel):
    start: float
    end: float
    text: str


class Section(BaseModel):
    id: str
    kind: SectionKind
    index: int
    label: str
    start: float
    end: float
    source: SectionSource
    confidence: float = Field(ge=0, le=1)
    line_ids: list[int] = []


class Meta(BaseModel):
    title: str
    artist: str | None = None
    track: str | None = None
    duration: float
    video_id: str
    source_url: str
    thumbnail: str | None = None


class Lyrics(BaseModel):
    source: Literal["lrclib", "ytmusic", "versuri_org", "versmuzica", "versuri_ro", "youtube_subs", "none"]
    synced: bool
    lines: list[LyricLine] = []
    text: str | None = None  # whole lyrics, one verse per line, blank line between stanzas
    url: str | None = None  # source page, for plain-text sources
    diacritics_restored: bool = False  # true when missing Romanian diacritics were added automatically


class LyricsVersion(BaseModel):
    """One of the versions GET /lyrics/versions found; the client previews it and saves the one chosen."""

    id: str
    artist: str | None = None  # who sings this version, as the source names it
    title: str | None = None
    same_artist: bool = False  # the artist asked for (when given) sings this version
    preview: str  # the first four lines
    lyrics: Lyrics


class SongGuess(BaseModel):
    """GET /parse: artist and title an AI read from a file name the app's rules could not split."""

    artist: str | None = None
    title: str
    source: Literal["ai"] = "ai"
    provider: str
    model: str


class AiProvider(BaseModel):
    provider: str
    enabled: bool
    has_key: bool
    models: list[str]
    usable: bool
    reason: str | None = None  # disabled | no API key | no models | paused | no credit


class SongMeta(BaseModel):
    """GET /meta: what a tagless song is missing, from YouTube Music or iTunes."""

    title: str
    artist: str | None = None
    album: str | None = None
    year: int | None = None
    cover_url: str | None = None  # a square picture (544 px or 600 px), public, no key needed
    source: Literal["ytmusic", "itunes"]


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, str | int | float] = {}


InstrumentalStatus = Literal["queued", "separating", "done", "failed"]


class Instrumental(BaseModel):
    """The negativ (song without vocals), made on request after the job is done."""

    status: InstrumentalStatus
    progress: int = 0
    error: ErrorBody | None = None


class Job(BaseModel):
    id: str
    status: JobStatus
    progress: int = 0
    query: str
    created_at: datetime
    expires_at: datetime
    error: ErrorBody | None = None
    meta: Meta | None = None
    lyrics: Lyrics | None = None
    sections: list[Section] = []
    links: dict[str, str] = {}
    instrumental: Instrumental | None = None


class JobCreate(BaseModel):
    query: str = Field(min_length=2, max_length=300)


class RingtoneRequest(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    fade_in: float = Field(0.5, ge=0, le=5)
    fade_out: float = Field(1.0, ge=0, le=5)
    format: Literal["m4a", "mp3", "ogg"] = "m4a"
    normalize: bool = True
