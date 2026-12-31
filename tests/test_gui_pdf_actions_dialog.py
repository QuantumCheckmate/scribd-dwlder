"""Configuration checks only. No Tk interpreter or window is constructed."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from string import Formatter
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from scribd_dwlder.gui import pdf_actions_dialog as dialog
from scribd_dwlder.gui.pdf_actions_dialog import (
    PdfActionsConfig,
    PdfActionsDialog,
    PdfActionSelection,
    PdfActionSource,
    _build_config,
    _Draft,
    _valid_range_shape,
    _ValidationError,
    configure_pdf_actions,
)
from scribd_dwlder.gui.themes import THEMES
from scribd_dwlder.i18n import get_language, set_language, t
from scribd_dwlder.locales import de, en, fr, ro
from scribd_dwlder.pdf_sequence import PageExport, PartialOutputPolicy, PdfSequenceItem

CATALOGS = {"en": en.TRANSLATIONS, "de": de.TRANSLATIONS, "fr": fr.TRANSLATIONS, "ro": ro.TRANSLATIONS}


@pytest.mark.parametrize("spec", ["1", "1-3, 5, 8-", "-3", "12-,1-2,1", "999999999-9999999999"])
def test_valid_range_shape(spec):
    assert _valid_range_shape(spec)


@pytest.mark.parametrize("spec", ["", "0", "0-2", "3-2", "1-0", "-", "1--3", "2,", "x"])
def test_invalid_range_shape(spec):
    assert not _valid_range_shape(spec)


def test_config_follows_confirmed_order_and_keeps_missing_positions(tmp_path):
    target, joined = tmp_path / "selection.pdf", tmp_path / "final.pdf"
    rows = [
        _Draft(PdfActionSource(2, "Second")),
        _Draft(PdfActionSource(1, "First"), False, "bad", "ignored"),
        _Draft(PdfActionSource(3, "Third"), True, " 3,1 ", str(target)),
    ]

    config = _build_config(rows, True, str(joined), PartialOutputPolicy.SKIP_FAILED, (), t)

    assert config.selections == (PdfActionSelection(2), PdfActionSelection(3, PageExport("3,1", target)))
    assert config.merge_target == joined
    assert config.policy is PartialOutputPolicy.SKIP_FAILED
    saved = tmp_path / "saved.pdf"
    assert config.to_sequence_items({1: tmp_path / "excluded.pdf", 3: saved}) == (
        PdfSequenceItem(None), PdfSequenceItem(saved, PageExport("3,1", target)),
    )
    assert list(tmp_path.iterdir()) == []


def test_export_only_omits_untouched_rows_and_stale_merge_target(tmp_path):
    target = tmp_path / "selection.pdf"
    rows = [
        _Draft(PdfActionSource(1, "First")),
        _Draft(PdfActionSource(2, "Second"), True, "2", str(target)),
    ]

    config = _build_config(rows, False, str(target), PartialOutputPolicy.STOP, (), t)

    assert config.selections == (PdfActionSelection(2, PageExport("2", target)),)
    assert config.merge_target is None
    assert config.policy is PartialOutputPolicy.STOP


@pytest.mark.parametrize("mode", ["same", "dotdot", "nested", "protected", "reserved_parent"])
def test_preview_detects_output_conflicts(tmp_path, mode):
    target = tmp_path / "export.pdf"
    rows = [_Draft(PdfActionSource(1, "First"), True, "1", str(target)), _Draft(PdfActionSource(2, "Second"))]
    merged = {
        "same": target, "dotdot": tmp_path / "leaf" / ".." / "export.pdf", "nested": target / "final.pdf",
        "protected": tmp_path / "final.pdf", "reserved_parent": tmp_path / "final.pdf",
    }[mode]
    protected = {
        "protected": (merged,), "reserved_parent": (merged / "source.pdf",),
    }.get(mode, ())

    with pytest.raises(_ValidationError) as error:
        _build_config(rows, True, str(merged), PartialOutputPolicy.SKIP_FAILED, protected, t)
    assert str(error.value) == t("gui.d07.target_conflict", path=merged)


@pytest.mark.parametrize("target", ["", "relative.pdf", "report.txt"])
def test_export_requires_an_absolute_pdf_path(tmp_path, target):
    if target == "report.txt":
        target = str(tmp_path / target)
    rows = [_Draft(PdfActionSource(1, "First"), True, "1", target)]

    with pytest.raises(_ValidationError) as error:
        _build_config(rows, False, "", PartialOutputPolicy.STOP, (), t)
    assert str(error.value) == t("gui.d07.target_required", label="First")


def test_empty_config_and_single_source_merge_cannot_be_confirmed(tmp_path):
    rows = [_Draft(PdfActionSource(1, "First"))]
    with pytest.raises(_ValidationError) as error:
        _build_config(rows, False, "", PartialOutputPolicy.STOP, (), t)
    assert str(error.value) == t("gui.d07.no_action")
    with pytest.raises(_ValidationError) as error:
        _build_config(rows, True, str(tmp_path / "final.pdf"), PartialOutputPolicy.STOP, (), t)
    assert str(error.value) == t("merge.need_two")


@pytest.mark.parametrize("language", CATALOGS)
def test_preview_translations_preserve_fields_in_real_catalogs(language):
    captions = (
        "title", "disclaimer", "action_column", "target_column", "source_options", "include",
        "range", "range_hint", "export_target", "merge", "merge_target", "policy", "policy_stop",
        "policy_skip", "policy_hint", "confirm", "choose_target", "use_original", "no_row_action",
        "excluded", "no_action", "review_ready",
    )
    expected = {f"gui.d07.{caption}": set() for caption in captions}
    expected.update({
        "gui.d07.export_range": {"range"},
        "gui.d07.target_required": {"label"},
        "gui.d07.target_conflict": {"path"},
        "gui.d07.invalid_range": {"label"},
        "gui.dialog_cancel": set(),
    })
    original = get_language()
    try:
        set_language(language)
        for key, fields in expected.items():
            text = CATALOGS[language][key]
            assert text.strip() and text != key
            assert {field for _, field, _, _ in Formatter().parse(text) if field is not None} == fields
            values = dict.fromkeys(fields, "sample")
            assert t(key, **values) == text.format(**values)
    finally:
        set_language(original)


def test_preview_does_not_read_or_resolve_paths(tmp_path, monkeypatch):
    def unexpected(*_args):
        pytest.fail("Config preview must avoid file operations")

    target = tmp_path / "extract.pdf"
    with monkeypatch.context() as paths:
        paths.setattr(Path, "resolve", unexpected)
        paths.setattr(Path, "stat", unexpected)
        config = _build_config(
            [_Draft(PdfActionSource(1, "First"), True, "1-", str(target))],
            False, "", PartialOutputPolicy.STOP, (), t,
        )
    assert config.selections[0].export == PageExport("1-", target)


@pytest.mark.parametrize("confirmed", [False, True])
def test_configure_preserves_the_modal_api(tmp_path, confirmed):
    sources = (PdfActionSource(3, "First", tmp_path / "export.pdf"), PdfActionSource(1, "Second"))
    protected = (tmp_path / "original.pdf",)
    merge = tmp_path / "merge.pdf"
    config = PdfActionsConfig((PdfActionSelection(3), PdfActionSelection(1)), merge, PartialOutputPolicy.STOP)
    with patch.object(dialog, "PdfActionsDialog") as modal:
        modal.return_value.result = config if confirmed else None
        parent = object()
        result = configure_pdf_actions(parent, sources, suggested_merge_target=merge, protected_paths=protected)
        modal.assert_called_once_with(parent, sources, suggested_merge_target=merge,
                                      protected_paths=protected, translate=t)
    assert result is (config if confirmed else None)


def test_duplicate_row_ids_are_rejected_before_opening_a_window():
    with patch.object(dialog.simpledialog.Dialog, "__init__") as open_window:
        with pytest.raises(ValueError, match="unique"):
            PdfActionsDialog(object(), (PdfActionSource(1, "First"), PdfActionSource(1, "Second")))
        open_window.assert_not_called()


def test_destroy_removes_traces_and_releases_dialog_controls(monkeypatch):
    widgets, variables = [], []

    def make_widget(master, **_options):
        widget = Mock(master=master)
        widgets.append(widget)
        return widget

    def make_variable(_master, **_options):
        variable = Mock()
        variable.trace_add.return_value = f"trace{len(variables)}"
        variables.append(variable)
        return variable

    widget_types = ("Button", "Checkbutton", "Entry", "Frame", "Label", "LabelFrame", "Radiobutton",
                    "Scrollbar", "Treeview")
    monkeypatch.setattr(dialog, "ttk", SimpleNamespace(**dict.fromkeys(widget_types, make_widget)))
    from scribd_dwlder.gui import help_context

    monkeypatch.setattr(help_context, "ttk", dialog.ttk)
    monkeypatch.setattr(dialog.tk, "BooleanVar", make_variable)
    monkeypatch.setattr(dialog.tk, "StringVar", make_variable)
    monkeypatch.setattr(dialog.simpledialog.Dialog, "__init__", lambda *_args: None)
    monkeypatch.setattr(PdfActionsDialog, "_apply_dialog_theme", lambda *_args: "")
    for method in ("bind", "_select", "_refresh"):
        monkeypatch.setattr(PdfActionsDialog, method, lambda *_args: None)

    window = PdfActionsDialog(object(), ())
    window.body(make_widget(window))
    window.buttonbox()
    traced = ((window._pages, window._edit), (window._target, window._edit),
              (window._merge_path, window._refresh))
    config = PdfActionsConfig((PdfActionSelection(1),), None, PartialOutputPolicy.STOP)
    window._validated = config
    window.apply()

    def destroy_widgets(closed):
        for variable, callback in traced:
            variable.trace_add.assert_called_once_with("write", callback)
            variable.trace_remove.assert_called_once_with("write", variable.trace_add.return_value)
        assert closed._tree.master.master.master is closed

    monkeypatch.setattr(dialog.simpledialog.Dialog, "destroy", destroy_widgets)
    window.destroy()

    # A caller may still hold the modal while reading its plain Python result.
    assert window.result is config
    assert not window._write_traces
    control_ids = {id(control) for control in (*widgets, *variables)}
    assert all(id(value) not in control_ids for value in vars(window).values())


@pytest.mark.parametrize("name", THEMES)
def test_dialog_uses_local_styles_for_the_parent_palette(name):
    palette = THEMES[name]
    window, container = Mock(), Mock()
    window.parent.winfo_toplevel.return_value.cget.return_value = palette["bg"]
    with patch.object(dialog.ttk, "Style") as style:
        prefix = PdfActionsDialog._apply_dialog_theme(window, container)
        style.assert_called_once_with(window)
        configured = style.return_value.configure.call_args_list
    assert prefix == f"PdfActions{name.title()}."
    assert all(call.args[0].startswith(prefix) for call in configured)
    assert any(call.args == (prefix + "TLabel",) and call.kwargs["foreground"] == palette["text"]
               for call in configured)
    window.configure.assert_called_once_with(background=palette["bg"])
    container.configure.assert_called_once_with(background=palette["bg"])


def test_dialog_import_keeps_the_pdf_engine_and_download_stack_lazy():
    subprocess.run([sys.executable, "-B", "-c", """
import sys
from scribd_dwlder.gui import pdf_actions_dialog
for name in ("pymupdf", "fitz", "PIL", "curl_cffi", "requests", "scribd_dwlder.pdf",
             "scribd_dwlder.core", "scribd_dwlder.renderer"):
    assert name not in sys.modules, name
assert pdf_actions_dialog.tk._default_root is None
"""], check=True, timeout=20)
