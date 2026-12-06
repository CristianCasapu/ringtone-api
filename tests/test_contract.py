"""docs/API.md and docs/ANDROID.md must match the code (published Android clients rely on them)."""

from pathlib import Path

import pytest

from app import models
from app.errors import ErrorCode

DOCS = Path(__file__).parent.parent / "docs"


@pytest.fixture(scope="module")
def api_md():
    return (DOCS / "API.md").read_text()


@pytest.fixture(scope="module")
def android_md():
    return (DOCS / "ANDROID.md").read_text()


def test_every_path_documented(client, api_md):
    for path, ops in client.app.openapi()["paths"].items():
        for method in ops:
            assert f"{method.upper()} {path}" in api_md, f"{method.upper()} {path}"


def test_every_error_code_documented(api_md):
    for c in ErrorCode:
        assert f"`{c}`" in api_md, c


@pytest.mark.parametrize(
    "model",
    [models.Job, models.Section, models.Meta, models.Lyrics, models.LyricLine, models.ErrorBody,
     models.RingtoneRequest, models.JobCreate, models.Instrumental, models.SongMeta, models.SongGuess,
     models.AiProvider, models.LyricsVersion],
)  # fmt: skip
def test_every_field_in_android_models(model, android_md):
    for name in model.model_fields:
        assert f"val {name}" in android_md or f"val `{name}`" in android_md, f"{model.__name__}.{name}"


def test_section_kinds_and_statuses_documented(api_md, android_md):
    from typing import get_args

    for k in get_args(models.SectionKind):
        assert f"`{k}`" in api_md
    for s in get_args(models.JobStatus):
        assert f"`{s}`" in api_md
