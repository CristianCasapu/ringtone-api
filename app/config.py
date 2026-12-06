from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    API_TOKEN: str = Field(min_length=24)
    APP_PORT: int = 8790
    DATA_DIR: Path = Path("/data")
    JOB_TTL_HOURS: int = Field(24, ge=1)
    MAX_STORAGE_GB: float = Field(20, gt=0)
    MAX_JOBS: int = Field(2, ge=1, le=16)
    ANALYSIS_THREADS: int = Field(12, ge=1, le=64)
    MAX_RINGTONE_SECONDS: int = Field(60, ge=5, le=300)
    MAX_SONG_MINUTES: int = Field(15, ge=1)
    YTMUSIC_LYRICS: bool = True  # jobs: lyrics from YouTube Music first (owner, 2026-12-06)
    MAX_INSTRUMENTAL_MINUTES: int = Field(10, ge=1)
    RATE_LIMIT_JOBS_PER_MIN: int = Field(20, ge=1)
    RATE_LIMIT_PER_MIN: int = Field(300, ge=1)
    LRCLIB_URL: str = "https://lrclib.net"
    AUDIO_ENGINE: str = "librosa"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"  # trial period: INFO (owner, 2026-12-06)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # reads env
