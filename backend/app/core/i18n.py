"""Supported languages and per-request language resolution (``?lang=`` or the ``Accept-Language`` header)."""
from __future__ import annotations

from typing import Optional

from fastapi import Header, Query

DEFAULT_LANGUAGE = "en"
# code -> (English name, native name)
LANGUAGES: dict[str, tuple[str, str]] = {
    "en": ("English", "English"),
    "hi": ("Hindi", "हिन्दी"),
    "fr": ("French", "Français"),
    "kn": ("Kannada", "ಕನ್ನಡ"),
    "ta": ("Tamil", "தமிழ்"),
}
TRANSLATED_LANGUAGES = [code for code in LANGUAGES if code != DEFAULT_LANGUAGE]


def normalize_language(value: Optional[str]) -> str:
    """Pick the first supported language from a code or an Accept-Language value; fall back to English."""
    if not value:
        return DEFAULT_LANGUAGE
    for part in value.split(","):
        code = part.split(";")[0].strip().lower().split("-")[0]
        if code in LANGUAGES:
            return code
    return DEFAULT_LANGUAGE


def get_language(
    lang: Optional[str] = Query(default=None, max_length=20, description="Language code (en, hi, fr, kn, ta)"),
    accept_language: Optional[str] = Header(default=None, max_length=200),
) -> str:
    return normalize_language(lang or accept_language)


def language_label(code: str) -> str:
    english, native = LANGUAGES.get(code, LANGUAGES[DEFAULT_LANGUAGE])
    return english if english == native else f"{english} ({native})"
