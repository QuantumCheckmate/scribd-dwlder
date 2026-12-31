"""Localization catalog and fallback tests."""

import re
from string import Formatter

import pytest

from scribd_dwlder import i18n
from scribd_dwlder.locales import de, en, fr, ro

CATALOGS = {
    "en": en.TRANSLATIONS,
    "ro": ro.TRANSLATIONS,
    "fr": fr.TRANSLATIONS,
    "de": de.TRANSLATIONS,
}
PRINTF_PLACEHOLDER = re.compile(
    r"%(?:\(([^)]+)\))?([#0\- +]*\d*(?:\.\d+)?[diouxXeEfFgGcrsa])"
)


@pytest.fixture(autouse=True)
def restore_language():
    previous = i18n.get_language()
    i18n.set_language(i18n.DEFAULT_LANGUAGE)
    yield
    i18n.set_language(previous)


def format_placeholders(text):
    return sorted(
        (field, format_spec, conversion)
        for _literal, field, format_spec, conversion in Formatter().parse(text)
        if field is not None
    )


def printf_placeholders(text):
    return sorted(match.groups() for match in PRINTF_PLACEHOLDER.finditer(text))


def test_registered_languages_match_catalogs():
    assert set(i18n.LANGUAGES) == set(CATALOGS)
    assert i18n.DEFAULT_LANGUAGE in CATALOGS


@pytest.mark.parametrize("language", sorted(CATALOGS))
@pytest.mark.parametrize("count", [0, 1, 2, 19, 20, 21, 101])
def test_count_labels_keep_the_number_separate_from_the_noun(language, count):
    i18n.set_language(language)
    for key in ("doc.fonts_log", "doc.images_log", "gui.queue_count_status", "gui.removed_items"):
        assert i18n.t(key, count=count).rstrip(".").endswith(f": {count}") or (
            language == "fr" and i18n.t(key, count=count).rstrip(".").endswith(f" : {count}")
        )
    assert f": {count} · " in i18n.t("gui.file_stats", pages=count, size=1)


@pytest.mark.parametrize("language", sorted(CATALOGS))
def test_bundled_help_topics_and_cross_references(language):
    from scribd_dwlder.gui import help_topics

    i18n.set_language(language)
    catalog = CATALOGS[language]
    assert help_topics.RELATED.keys() <= help_topics.TOPICS.keys()
    for topic, keys in help_topics.TOPICS.items():
        assert set(keys) <= catalog.keys()
        assert f"help.{topic}.title" in catalog
        assert set(help_topics.RELATED.get(topic, ())) <= help_topics.TOPICS.keys()
    assert set(help_topics.RELATED["reference"]) == set(help_topics.REFERENCE)
    for topic, controls in help_topics.REFERENCE.items():
        labels = help_topics.control_labels(topic)
        for control, label in zip(controls, labels, strict=True):
            assert help_topics.control_key(control) in catalog
            assert label and not format_placeholders(label)
    assert i18n.t("gui.undo_cleanup", count="…") in help_topics.control_labels("actions")
    assert i18n.t("help.hide") in help_topics.control_labels("keys")
    assert i18n.t("gui.transfer_review_use_imported") in help_topics.control_labels("transfer")
    for shortcut in ("Tab", "F2", "F10", "Ctrl+F" if language != "de" else "Strg+F"):
        assert shortcut in catalog["help.keys.body"]
    assert "1-3,5,8-" in catalog["help.pdf.saved"]
    assert "{index} - {title}" in catalog["help.queue.organize"]


@pytest.mark.parametrize("language", sorted(CATALOGS))
def test_catalog_has_exact_key_and_placeholder_parity(language):
    reference = CATALOGS[i18n.DEFAULT_LANGUAGE]
    catalog = CATALOGS[language]
    assert set(catalog) == set(reference)
    for key, english_text in reference.items():
        translated_text = catalog[key]
        assert isinstance(translated_text, str) and translated_text.strip(), key
        assert format_placeholders(translated_text) == format_placeholders(
            english_text
        ), key
        assert printf_placeholders(translated_text) == printf_placeholders(
            english_text
        ), key


@pytest.mark.parametrize("language", sorted(CATALOGS))
def test_every_catalog_entry_formats_through_translation_consumer(language):
    i18n.set_language(language)
    for key, text in CATALOGS[language].items():
        placeholders = format_placeholders(text)
        values = {
            field: 1 if format_spec.endswith("d") else 1.5 if format_spec.endswith("f") else "fixture"
            for field, format_spec, _conversion in placeholders
            if not field.isdigit()
        }
        rendered = i18n.t(key, **values)
        assert rendered and rendered != key
        if values:
            expected = text.format(**values)
            if language != "en":
                for field, spec, _ in placeholders:
                    if spec.endswith("f"):
                        number = format(values[field], spec)
                        expected = expected.replace(number, number.replace(".", ","))
            assert rendered == expected


@pytest.mark.parametrize("language", sorted(CATALOGS))
def test_display_sizes_times_and_percentages(language):
    i18n.set_language(language)
    decimal = "." if language == "en" else ","
    space = " " if language == "en" else " "
    unit = "Mio" if language == "fr" else "MiB"
    size = 1_310_720 / (1024 * 1024)
    assert f"1{decimal}25{space}{unit}" in i18n.t("gui.file_stats", pages=1, size=size)
    assert f"1{decimal}5{space}s" in i18n.t("cli.size_line", size=size, elapsed=1.5)
    assert i18n.format_percent(12.5, precision=1) == f"12{decimal}5{' ' if language != 'en' else ''}%"


@pytest.mark.parametrize("language", sorted(CATALOGS))
def test_queue_filter_labels_and_captions_render_in_each_language(language):
    i18n.set_language(language)
    modes = ("all", "failed", "cancelled", "active", "saved")
    keys = {f"gui.queue_filter_{mode}" for mode in modes}
    assert keys <= CATALOGS[language].keys()
    assert len({i18n.t(key) for key in keys}) == len(modes)

    assert "0/27" in i18n.t("gui.queue_filter_count", visible=0, total=27)

    actions = (
        "retry_failed", "restart_cancelled", "remove_finished", "clear",
        "add_download", "download_pending", "queued_only",
    )
    for action in actions:
        caption_key = f"gui.queue_wide_{action}"
        assert caption_key in CATALOGS[language]
        assert not format_placeholders(CATALOGS[language][caption_key])
        assert i18n.t(caption_key) != i18n.t(f"gui.{action}")


@pytest.mark.parametrize(
    ("alias", "expected"),
    [
        ("en", "en"),
        (" ENGLISH ", "en"),
        ("ro", "ro"),
        ("Romanian", "ro"),
        ("română", "ro"),
        ("FR", "fr"),
        ("francais", "fr"),
        ("français", "fr"),
        ("de", "de"),
        ("German", "de"),
        ("Deutsch", "de"),
    ],
)
def test_normalize_language_accepts_codes_and_names(alias, expected):
    assert i18n.normalize_language(alias) == expected


@pytest.mark.parametrize("value", [None, "", "  ", "es", "en-US", "english-us"])
def test_normalize_language_rejects_unknown_values(value):
    with pytest.raises(ValueError):
        i18n.normalize_language(value)


def test_set_language_updates_current_language_and_language_name():
    assert i18n.set_language("română") == "ro"
    assert i18n.get_language() == "ro"
    assert i18n.language_name() == "Română"
    assert i18n.language_name("de") == "Deutsch"


def test_rejected_language_does_not_change_current_language():
    i18n.set_language("fr")
    with pytest.raises(ValueError):
        i18n.set_language("unsupported")
    assert i18n.get_language() == "fr"


def test_translation_uses_active_catalog_and_formats_placeholders():
    i18n.set_language("en")
    english = i18n.t("fetch.http", status=503)
    i18n.set_language("ro")
    romanian = i18n.t("fetch.http", status=503)
    assert english == "Scribd returned HTTP 503."
    assert romanian == "Scribd a returnat HTTP 503."
    assert romanian != english


def test_missing_translation_falls_back_to_english(monkeypatch):
    monkeypatch.setitem(i18n._CATALOGS, "fr", {"gui.language": "Langue :"})
    i18n.set_language("fr")
    assert i18n.t("gui.language") == "Langue :"
    assert i18n.t("fetch.http", status=404) == "Scribd returned HTTP 404."


def test_unknown_key_falls_back_to_key_itself():
    assert i18n.t("tests.no_such_key") == "tests.no_such_key"


def test_formatting_failure_returns_unformatted_translation():
    assert i18n.t("fetch.http", unexpected=500) == "Scribd returned HTTP {status}."
    text = i18n.t("cli.size_line", size="not-a-number", elapsed=1)
    assert "{size:.1f}" in text
