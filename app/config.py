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
    # AI for file names the app cannot split (owner, 2026-12-06): providers in this order, each only when
    # enabled, with the API key it needs and with credit. OpenRouter and OpenCode: free models only.
    LLM_PROVIDER_ORDER: str = "deepseek,openrouter,opencode"
    LLM_TIMEOUT_S: float = Field(20, gt=0, le=120)
    DEEPSEEK_ENABLED: bool = True
    DEEPSEEK_API_KEY: str | None = None
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODELS: str = "deepseek-flash"
    OPENROUTER_ENABLED: bool = True
    OPENROUTER_API_KEY: str | None = None
    OPENROUTER_MODELS: str = "google/gemma-4-26b-a4b-it:free,dots-studio/dots-3-note-preview:free"
    OPENCODE_ENABLED: bool = True
    OPENCODE_API_KEY: str | None = None  # the free models answer without one
    OPENCODE_BASE_URL: str = "https://opencode.ai/inference/openai/v1"
    OPENCODE_MODELS: str = "deepseek-v4.1-flash-free,glm-5.3-flash-free"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"  # trial period: INFO (owner, 2026-12-06)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # reads env
