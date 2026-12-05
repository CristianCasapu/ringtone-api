from typing import get_args

from app.errors import ErrorCode
from app.i18n import pick_lang, t
from app.models import SectionKind


def test_every_error_code_has_ro_and_en():
    for c in ErrorCode:
        for lang in ("ro", "en"):
            assert t(f"error.{c}", lang) != f"error.{c}", (c, lang)


def test_every_section_kind_has_ro_and_en():
    for k in get_args(SectionKind):
        for lang in ("ro", "en"):
            assert t(f"section.{k}", lang) != f"section.{k}", (k, lang)


def test_pick_lang():
    assert pick_lang("en-US,en;q=0.9") == "en"
    assert pick_lang(None) == "ro"
    assert pick_lang("de") == "ro"
    assert pick_lang("ro-RO") == "ro"


def test_params_interpolated():
    assert "60" in t("error.TOO_LONG", "en", max=60)
