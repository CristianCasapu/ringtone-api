import pytest
from pydantic import ValidationError

from app.config import Settings


def test_short_token_rejected():
    with pytest.raises(ValidationError):
        Settings(API_TOKEN="x")


def test_defaults():
    s = Settings(API_TOKEN="a" * 24)
    assert s.APP_PORT == 8790
    assert s.MAX_JOBS == 2
    assert s.ANALYSIS_THREADS == 12
    assert s.MAX_RINGTONE_SECONDS == 60
    assert s.JOB_TTL_HOURS == 24
