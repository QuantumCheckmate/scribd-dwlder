"""Small, dependency-free translations used by the GUI, CLI and core."""

from __future__ import annotations

import threading

from .locales import de, en, fr, ro

DEFAULT_LANGUAGE = "en"
LANGUAGES = {
    "en": "English",
    "ro": "Română",
    "fr": "Français",
    "de": "Deutsch",
}
_LANGUAGE_CODES = {
    "en": "en",
    "english": "en",
    "ro": "ro",
    "romanian": "ro",
    "romana": "ro",
    "română": "ro",
    "fr": "fr",
    "french": "fr",
    "francais": "fr",
    "français": "fr",
    "de": "de",
    "german": "de",
    "deutsch": "de",
}
_CATALOGS = {
    "en": en.TRANSLATIONS,
    "ro": ro.TRANSLATIONS,
    "fr": fr.TRANSLATIONS,
    "de": de.TRANSLATIONS,
}
_current = DEFAULT_LANGUAGE
_lock = threading.Lock()


def normalize_language(value: str | None) -> str:
    key = (value or "").strip().lower()
    if key in _LANGUAGE_CODES:
        return _LANGUAGE_CODES[key]
    raise ValueError(f"Unsupported language: {value!r}")


def get_language() -> str:
    return _current


def set_language(language: str) -> str:
    """Switch the active language; returns its two-letter code."""
    global _current
    code = normalize_language(language)
    with _lock:
        _current = code
    return code


def language_name(code: str | None = None) -> str:
    return LANGUAGES[code or _current]


def t(key: str, **kwargs) -> str:
    """Translate ``key`` in the current language and format parameters."""
    catalog = _CATALOGS.get(_current, _CATALOGS[DEFAULT_LANGUAGE])
    text = catalog.get(key)
    if text is None:
        text = _CATALOGS[DEFAULT_LANGUAGE].get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text
    return text
