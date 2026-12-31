"""Small, dependency-free translations used by the GUI, CLI and core."""

from __future__ import annotations

import threading
from string import Formatter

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


class _CommaDecimalFormatter(Formatter):
    def format_field(self, value, format_spec):
        result = super().format_field(value, format_spec)
        return result.replace(".", ",") if format_spec.endswith("f") else result


_comma_formatter = _CommaDecimalFormatter()


def format_percent(value: float, *, precision: int = 0, width: int = 0) -> str:
    """Format a display value already expressed on a 0–100 scale."""
    language = _current
    number = format(value, f"{width}.{precision}f")
    return number + "%" if language == "en" else number.replace(".", ",") + " %"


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
    language = _current
    catalog = _CATALOGS.get(language, _CATALOGS[DEFAULT_LANGUAGE])
    text = catalog.get(key)
    if text is None:
        text = _CATALOGS[DEFAULT_LANGUAGE].get(key, key)
        language = DEFAULT_LANGUAGE
    if kwargs:
        try:
            if language != DEFAULT_LANGUAGE:
                return _comma_formatter.vformat(text, (), kwargs)
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text
    return text
