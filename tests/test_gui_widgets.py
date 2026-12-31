"""Exercise real Tk widgets where a display is available."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest import mock

import pytest

from scribd_dwlder import i18n
from scribd_dwlder.gui import application as gui
from scribd_dwlder.models import BatchDownloadItem


def _await_download_worker(app, ready=lambda: True):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if app.worker is not None and ready():
            return app.worker
        app._dispatch_events()
        time.sleep(0.005)
    raise AssertionError("Download worker did not start after checking its folders")


def test_queue_theme_language_and_save_with_real_widgets(tmp_path, monkeypatch):
    config = tmp_path / "settings.json"
    config.write_text('{"theme": [], "advanced": {"workers": 4}}', encoding="utf-8")
    monkeypatch.setenv("SCRIBD_CONFIG_PATH", str(config))
    previous = i18n.get_language()
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        pytest.skip("No Tk display")
    root.withdraw()
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        assert str(app.download_btn.cget("state")) == "disabled"
        app.links_text.insert("1.0", "123\n456\n123")
        assert app.input_visible
        assert app._add_links_from_box() == 2
        assert not app.input_visible and not app.input_panel.winfo_manager()
        app.input_toggle_btn.invoke()
        app.links_text.edit_undo()
        assert app.links_text.get("1.0", "end-1c") == "123\n456\n123"
        app.links_text.edit_redo()
        app.input_pin.invoke()
        app.tree.selection_set("1")
        assert app._selected_tasks() == [app.tasks[0]]
        app._set_busy(True)
        app._set_progress(42, "active")
        app._append_log("worker message")
        app.set_theme("light")
        app.set_language("fr")
        app._toggle_advanced()
        root.update_idletasks()
        assert app.tree.selection() == ("1",)
        assert float(app.progress["value"]) == 42
        assert "worker message" in app.log_text.get("1.0", "end")
        app._set_busy(False)
        assert app._advanced_options().workers == 4
        assert tuple(app.tree["columns"]) == (
            "num", "link", "document_id", "folder", "status", "progress"
        )
        shared = i18n.t("gui.shared_short")
        assert app.tree.item("1", "values") == (
            "1", i18n.t("gui.document_id", id="123"), "123", shared, i18n.t("gui.queued"), "0\u00a0%"
        )
        with mock.patch.object(gui.filedialog, "askdirectory", return_value=str(tmp_path / "Lab")), \
                mock.patch.object(gui.text_dialog, "ask_text", return_value="Notes"):
            app._set_selected_folder()
            app._set_selected_name()
        assert app.tree.item("1", "values")[1:4] == ("Notes.pdf", "123", "Lab")
        app._use_shared_folder()
        app._default_selected_name()
        assert app.tree.set("1", "folder") == shared
        assert app.tree.set("1", "link") == i18n.t("gui.document_id", id="123")
        source = tmp_path / "items.txt"
        source.write_text("123\n789\n789\nbad link", encoding="utf-8-sig")
        with mock.patch.object(gui.filedialog, "askopenfilename", return_value=str(source)):
            app._load_links()
        app._on_links_ctrl_enter()
        assert app.links_text.get("1.0", "end-1c") == "bad link"
        assert app.input_visible and app.input_panel.winfo_manager()
        assert app.status_label.cget("text") == i18n.t(
            "gui.import_summary", added=1, duplicates=2, rejected=1
        )
        app.clear_draft_btn.invoke()
        assert not app.links_text.get("1.0", "end-1c")
        source.write_text("  check this  \n", encoding="utf-8-sig")
        with mock.patch.object(root, "clipboard_get", return_value="  unfinished"):
            app._paste_links()
        with mock.patch.object(gui.filedialog, "askopenfilename", return_value=str(source)), \
                mock.patch.object(gui.messagebox, "showwarning") as warning:
            app._load_links()
            warning.assert_called_once()
        assert app.links_text.get("1.0", "end-1c") == "  unfinished\n  check this  "
        records = app.queue_state.to_records()
        app._clear_tasks()
        assert app._restore_queue(records) == 3
        assert app.tree.get_children() == ("1", "2", "3")
        assert app.tree.set("3", "document_id") == "789"
        app._on_close()
        saved = json.loads(config.read_text(encoding="utf-8"))
        assert saved["language"] == "fr" and saved["theme"] == "light"
        assert len(saved["queue"]) == 3
        assert saved["pin_input"] is True
    finally:
        i18n.set_language(previous)
        try:
            root.destroy()
        except gui.tk.TclError:
            pass


@pytest.mark.parametrize("language,theme,dpi", [
    ("en", "dark", 96), ("fr", "light", 120), ("de", "dark", 144), ("ro", "light", 96),
])
def test_visible_workspace(tmp_path, monkeypatch, language, theme, dpi):
    _run_tk_case("_check_workspace", tmp_path, language, theme, dpi)


def _run_tk_case(case, *args):
    # One root per process. Reinitializing Tk after destroying a previous
    # root can fail while sourcing ttk.tcl on Windows.
    result = subprocess.run(
        [sys.executable, "-c", "import faulthandler, runpy, sys; "
         "faulthandler.dump_traceback_later(50); "
         "runpy.run_path(sys.argv[1])[sys.argv[2]](*sys.argv[3:])",
         str(Path(__file__).resolve()), case, *map(str, args)],
        timeout=60,
    )
    if result.returncode == 77:
        pytest.skip("No Tk display")
    result.check_returncode()


@pytest.mark.parametrize("pin,clipboard,visible", [
    (False, "", False), (True, "", True), (False, "https://scribd.com/doc/987", False),
])
def test_restored_input(tmp_path, pin, clipboard, visible):
    _run_tk_case("_check_restored_input", tmp_path, int(pin), clipboard, int(visible))


def test_notification_privacy_preferences(tmp_path):
    _run_tk_case("_check_notification_privacy", tmp_path)


def test_performance_and_browser_settings(tmp_path):
    _run_tk_case("_check_performance_settings", tmp_path)


def test_troubleshooting_options_snapshot(tmp_path):
    _run_tk_case("_check_troubleshooting", tmp_path)


def test_activity_history_and_view(tmp_path):
    _run_tk_case("_check_activity_history", tmp_path)


def test_offline_help_window(tmp_path):
    _run_tk_case("_check_offline_help", tmp_path)


def test_localized_text_editor(tmp_path):
    _run_tk_case("_check_localized_text_editor", tmp_path)


def _check_localized_text_editor(_directory):
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    dialog_class = gui.text_dialog.TextDialog
    original = dialog_class.buttonbox
    observed = []
    errors = []

    def buttonbox(dialog):
        original(dialog)
        buttons = [widget for frame in dialog.winfo_children() for widget in frame.winfo_children()
                   if widget.winfo_class() == "TButton"]

        def exercise():
            observed.append(tuple(button.cget("text") for button in buttons))
            try:
                dialog.entry.focus_force()
                dialog.update()
                assert dialog.grab_current() is dialog and dialog.focus_get() is dialog.entry
                dialog.entry.event_generate("<F1>")
                dialog.update_idletasks()
                assert dialog.grab_current() is dialog and dialog.focus_get() is dialog.entry
                assert dialog.entry.get() == "draft"
                assert buttons[-1].cget("text") == i18n.t("help.hide")
            except AssertionError as error:
                errors.append(error)
                dialog.cancel()
                return
            if len(observed) % 2:
                dialog.ok()
            else:
                dialog.cancel()

        dialog.after(50, exercise)

    try:
        with mock.patch.object(dialog_class, "buttonbox", buttonbox):
            for language in i18n.LANGUAGES:
                i18n.set_language(language)
                for expected in ("draft", None):
                    result = gui.text_dialog.ask_text("Fixture", "Fixture", initialvalue="draft", parent=root)
                    if errors:
                        raise errors[0]
                    assert result == expected
                    assert observed[-1] == (i18n.t("gui.dialog_ok"), i18n.t("gui.dialog_cancel"), i18n.t("help.label"))
    finally:
        root.destroy()


def _check_offline_help(directory):
    from tkinter import font

    config = Path(directory) / "help-settings.json"
    config.write_text('{"preferences":{"clipboard":false}}', encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        app = gui.ScribdDownloaderGUI(root)
        root.geometry("840x560+0+0")
        root.update()
        app.help_btn.focus_force()
        app.help_btn.invoke()
        root.update()
        window = app._help_window
        assert window.winfo_viewable() and root.grab_current() is None
        body_spec = window.text.cget("font")
        heading_spec = window.text.tag_cget("heading", "font")
        body_font = font.Font(root=window, font=body_spec)
        heading_font = font.Font(root=window, font=heading_spec)
        assert body_font.actual("size") >= 12
        assert not body_font.metrics("fixed")
        assert heading_font.actual("size") > body_font.actual("size")
        assert heading_font.actual("weight") == "bold"
        assert window.text.cget("wrap") == "word"
        assert window.text.winfo_pixels(window.text.cget("spacing2")) > 0
        tips = app._help_tips
        from scribd_dwlder.gui.help_topics import TIPS, TOPICS, control_labels, title

        app.pdf_actions_btn.event_generate("<Enter>")
        assert tips.target is app.pdf_actions_btn and tips.timer is not None
        root.after_cancel(tips.timer)
        tips._show(app.pdf_actions_btn, TIPS["pdf"])
        assert tips.window is not None and root.grab_current() is None
        assert tips.escape(app.pdf_actions_btn) == "break" and tips.window is None
        app.pdf_actions_btn.event_generate("<FocusIn>")
        assert tips.timer is not None
        window.related.current(2)
        window.related.event_generate("<<ComboboxSelected>>")
        assert window.topic == "pdf" and "1-3,5,8-" in window.text.get("1.0", "end")
        window.navigation.current(0)
        window.navigation.event_generate("<<ComboboxSelected>>")
        assert window.topic == "home"
        window.geometry("390x240")
        for language in i18n.LANGUAGES:
            window.show("home")
            app.set_language(language)
            assert tips.timer is None and tips.window is None
            root.update()
            assert i18n.t("help.home") in window.text.get("1.0", "end")
            for index, topic in enumerate(TOPICS):
                window.navigation.current(index)
                window.navigation.event_generate("<<ComboboxSelected>>")
                body = window.text.get("1.0", "end")
                assert window.topic == topic and body.startswith(title(topic))
                assert "heading" in window.text.tag_names("1.0")
                assert all(label in body for label in control_labels(topic))
            window.show("settings")
            window.text.focus_force()
            root.update()
            first, last = window.text.yview()
            assert first == 0.0 and 0.0 < last < 1.0
            window.text.event_generate("<Next>")
            assert window.text.yview()[0] > first
        for theme in ("light", "dark"):
            app.set_theme(theme)
            assert window.text.cget("bg") == app._palette()["entry_bg"]
            assert window.text.cget("fg") == app._palette()["text"]
            assert window.text.cget("font") == body_spec
            assert window.text.tag_cget("heading", "font") == heading_spec
        app.help_btn.invoke()
        assert app._help_window is window
        window.navigation.focus_force()
        root.update()
        window.navigation.event_generate("<Escape>")
        root.update()
        assert not window.winfo_exists()
        assert root.focus_get() is app.help_btn
        for widget, topic in ((app.tree, "actions"), (app.advanced_toggle_btn, "settings"),
                              (app.pdf_actions_btn, "review"), (app.queue_transfer_btn, "transfer")):
            widget.focus_force()
            root.update()
            widget.event_generate("<F1>")
            root.update()
            assert app._help_window.topic == topic
            app._help_window.close()
        app.links_text.insert("1.0", "123")
        app._set_busy(True)
        app.help_btn.invoke()
        assert app._help_window is not window
        assert app.busy and app.links_text.get("1.0", "end-1c") == "123"
        assert root.grab_current() is None
        app._set_busy(False)
    finally:
        root.destroy()


def _check_activity_history(directory):
    from scribd_dwlder.gui import activity

    config = Path(directory) / "settings.json"
    config.write_text(json.dumps({"queue": [{"id": 11, "url": "123"}, {"id": 22, "url": "456"}]}),
                      encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"), mock.patch.object(
            root, "winfo_fpixels", return_value=144,
        ):
            app = gui.ScribdDownloaderGUI(root)
        root.geometry("840x560+0+0")
        app.activity_toggle_btn.invoke()
        root.update()
        def rendered():
            return app.log_text.get("1.0", "end-1c")
        app._append_log_key("gui.cancelled_log", run_id=1, task_id=11, id=11)
        app._append_log("Contacting https://www.scribd.com/document/9341934/private", run_id=1, task_id=22)
        app._append_log("Failure: /home/Private Person/file.pdf", "error", run_id=2, task_id=11)
        app._append_log("second row failure", "error", run_id=2, task_id=22)
        before = rendered()
        for language in i18n.LANGUAGES:
            app.set_language(language)
            root.update()
            assert rendered().startswith(before)
            assert app.activity_errors_check.cget("text") == i18n.t("gui.activity_errors_only")
            assert app.activity_export_help.winfo_ismapped()
            assert app.activity_export_help.cget("text") == i18n.t("gui.activity_export_help")
            for widget in (app.redact_log_btn, app.activity_run_combo, app.activity_errors_check,
                           app.activity_selected_check, app.activity_follow_check):
                assert widget.winfo_ismapped()
                assert widget.winfo_width() >= widget.winfo_reqwidth()
                assert widget.winfo_rootx() + widget.winfo_width() <= root.winfo_rootx() + root.winfo_width()
        app.activity_run_combo.current(2)
        app.activity_run_combo.event_generate("<<ComboboxSelected>>")
        assert "Contacting" in rendered() and "Failure" not in rendered()
        app.activity_run_combo.current(0)
        app.activity_run_combo.event_generate("<<ComboboxSelected>>")
        app.activity_errors_check.invoke()
        app.tree.selection_set("11")
        app.activity_selected_check.invoke()
        assert "Failure" in rendered() and "second row failure" not in rendered()
        app.tree.selection_set("22")
        app._on_tree_select()
        assert "Failure" not in rendered() and "second row failure" in rendered()
        app.tree.selection_set("11", "22")
        app._on_tree_select()
        assert not rendered()
        with mock.patch.object(root, "clipboard_append") as clipboard, mock.patch.object(root, "clipboard_clear"):
            app.copy_log_btn.invoke()
            assert "9341934" in clipboard.call_args.args[0]
            app.redact_log_btn.invoke()
            assert "9341934" not in clipboard.call_args.args[0]
            assert "Private Person" not in clipboard.call_args.args[0]
            assert "second row failure" in clipboard.call_args.args[0]
            assert i18n.t("gui.activity_redacted_copied") in app._activity_history.text()
        saved = Path(directory) / "activity.txt"
        with mock.patch.object(gui.filedialog, "asksaveasfilename", return_value=str(saved)):
            app.save_log_btn.invoke()
        assert "9341934" in saved.read_text(encoding="utf-8")
        app.activity_selected_check.invoke()
        app.activity_errors_check.invoke()
        for number in range(48):
            app._append_log(f"activity line {number}", run_id=3)
        root.update()
        assert app.log_text.yview()[1] == 1.0
        app.log_text.yview_moveto(0.2)
        root.update()
        first_visible = app.log_text.get("@0,0 linestart", "@0,0 lineend")
        with mock.patch.object(activity, "MAX_ENTRIES", len(app._activity_history.entries)):
            app._append_log("new line while reading", run_id=3)
            root.update()
            assert app.log_text.yview()[1] < 1.0
            assert app.log_text.get("@0,0 linestart", "@0,0 lineend") == first_visible
        app.activity_follow_check.invoke()
        app.log_text.see("end")
        app._append_log("stay where the reader was", run_id=3)
        root.update()
        assert app.log_text.yview()[1] < 1.0
        app.activity_follow_check.invoke()
        root.update()
        assert app.log_text.yview()[1] == 1.0
        app.activity_run_combo.current(3)
        app.activity_run_combo.event_generate("<<ComboboxSelected>>")
        with mock.patch.object(activity, "MAX_ENTRIES", 1):
            app._append_log("only retained entry", run_id=4)
        assert app.activity_run_combo.current() == 0
        assert rendered().strip().endswith("only retained entry")
        app._clear_log()
        assert not rendered() and app.activity_run_combo.current() == 0
    finally:
        root.destroy()


def _check_troubleshooting(directory):
    config = Path(directory) / "settings.json"
    config.write_text(json.dumps({"advanced": {"retries": -2, "timeout": "bad", "render_timeout": True},
                                  "queue": [{"url": "123"}]}), encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    root.withdraw()
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        app.shared_folder_var.set(directory)
        app._toggle_advanced()
        app._toggle_troubleshooting()
        assert (app.retries_var.get(), app.timeout_var.get(), app.render_timeout_var.get()) == ("3", "60", "300")
        for invalid in ("0", "-1", "nan", "4.5", "999999999999", ""):
            app.retries_var.set(invalid)
            assert "retries" in app._performance_errors()
            assert app.download_btn.cget("state") == "disabled"
            assert "(!)" in app.troubleshooting_toggle_btn.cget("text")
        app.reset_troubleshooting_btn.invoke()
        app.retries_var.set("2")
        app.timeout_var.set("9")
        app.render_timeout_var.set("17")
        with mock.patch("scribd_dwlder.gui.controller.threading.Thread") as thread:
            app.start_download()
            check = thread.call_args.kwargs
            app.timeout_var.set("22")
            check["target"](*check["args"])
            app._dispatch_events()
        active = thread.call_args.kwargs["args"][2]
        assert (active.retries, active.timeout, active.render_timeout) == (2, 9, 17)
        assert active.timeout == 9
        assert app._collect_settings()["advanced"]["timeout"] == 22
        assert app.item_cancel_events[1].is_set() is False
    finally:
        root.destroy()


def _check_performance_settings(directory):
    config = Path(directory) / "settings.json"
    config.write_text('{"advanced": {"workers": 6}, "queue": [{"url": "123"}]}', encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    root.withdraw()
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        assert app._advanced_options().workers == 6
        for invalid in ("", "0", "999", "2.5", "paste"):
            app.parallel_var.set(invalid)
            assert "parallel" in app._performance_errors()
            assert app.download_btn.cget("state") == "disabled"
            assert app._collect_settings()["advanced"]["parallel"] == 2
        app.low_memory_btn.invoke()
        low = app._advanced_options()
        assert (low.max_parallel, low.workers, low.batch_size) == (1, 4, 20)
        app._set_busy(True)
        app.balanced_btn.invoke()
        assert app.download_btn.cget("state") == "disabled" and low.workers == 4
        app._set_busy(False)
        assert app._advanced_options().workers == 8
        app.reset_performance_btn.invoke()
        assert app._advanced_options().workers == 6
        browser = config.with_suffix(".exe")
        with mock.patch.object(gui, "find_browser", return_value=None):
            app._toggle_advanced()
            assert app.test_browser_btn.instate(["disabled"])
            assert app.download_btn.cget("state") == "normal"
        with mock.patch.object(gui, "find_browser", return_value=str(browser)) as detected:
            app.browser_var.set(str(config))
            assert str(browser) in app.detected_browser_label.cget("text")
            app.auto_browser_btn.invoke()
            detected.assert_called_with(None)
            assert app._advanced_options().browser_path is None
            with mock.patch.object(app, "_start_pdf_operation") as start:
                app.test_browser_btn.invoke()
                assert start.call_args.args[0] == "browser_check"
                with mock.patch("scribd_dwlder.renderer.check_local_render") as render:
                    assert start.call_args.args[1]() == browser
                    render.assert_called_once_with(str(browser))
    finally:
        root.destroy()


def _check_notification_privacy(directory):
    folder = Path(directory)
    config = folder / "settings.json"
    backup = config.with_name("settings.json.bak")
    pdf = folder / "kept.pdf"
    pdf.write_bytes(b"kept")
    config.write_text(json.dumps({
        "notify_finished": True, "open_when_finished": True,
        "preferences": {"clipboard": False},
        "queue": [{"url": "123", "status": "Done", "result_path": str(pdf)}],
    }), encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    root.withdraw()
    try:
        with mock.patch.object(root, "clipboard_get", return_value="999") as read:
            app = gui.ScribdDownloaderGUI(root)
            read.assert_not_called()
            assert app.sound_var.get() and app.flash_var.get() and app.open_when_finished_var.get()
            assert app.summary_var.get() == "never" and len(app.tasks) == 1
            app.clipboard_var.set(True)
            app._prefill_from_clipboard()
            assert not app._clipboard_suggestion
            app._paste_links()
            assert app.links_text.get("1.0", "end-1c") == "999"
            read.return_value = "777\nhttps://scribd.com/doc/123\nhttps://scribd.com/doc/456"
            app._prefill_from_clipboard()
            assert len(app._clipboard_suggestion) == 1
            app.dismiss_clipboard_btn.invoke()
            assert not app._clipboard_suggestion and app.links_text.get("1.0", "end-1c") == "999"
        app.summary_combo.current(1)
        app._select_summary_preference()
        app.set_language("ro")
        assert app.summary_var.get() == "errors" and app.summary_display_var.get() == i18n.t("gui.summary_errors")
        app.quiet_completion_btn.invoke()
        assert not (app.sound_var.get() or app.flash_var.get() or app.open_when_finished_var.get())
        assert app.summary_var.get() == "never" and len(app.tasks) == 1
        with mock.patch.object(gui.messagebox, "askyesno", return_value=True):
            app.clear_history_btn.invoke()
        saved = json.loads(config.read_text(encoding="utf-8"))
        old = json.loads(backup.read_text(encoding="utf-8"))
        assert saved["queue"] == [] and saved["preferences"]["remember_queue"] is False
        assert "queue" not in old and len(app.tasks) == 1 and pdf.read_bytes() == b"kept"
        assert not app._activity_history.entries
        with mock.patch.object(gui.messagebox, "askyesno") as conflict:
            assert app._save_settings()
            conflict.assert_not_called()
    finally:
        root.destroy()


def _check_restored_input(directory, pin, clipboard, visible):
    config = Path(directory) / "settings.json"
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    config.write_text(json.dumps({
        "pin_input": bool(int(pin)), "queue": [{"url": "123"}],
        "activity_visible": True, "activity_height": 999999,
    }))
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    root.withdraw()
    try:
        with mock.patch.object(root, "clipboard_get", return_value=clipboard):
            app = gui.ScribdDownloaderGUI(root)
        assert app.activity_visible and app.activity_height == 480
        assert app.input_visible == bool(int(visible))
        assert app.pin_input_var.get() == bool(int(pin))
        assert bool(app._clipboard_suggestion) == bool(clipboard)
        assert not app.links_text.get("1.0", "end-1c")
        if clipboard:
            app.accept_clipboard_btn.invoke()
            assert app.input_visible and not app._clipboard_suggestion
        if not app.input_visible:
            app.input_toggle_btn.invoke()
        app._append_draft("456")
        draft = app.links_text.get("1.0", "end-1c")
        app.input_toggle_btn.invoke()
        app.input_toggle_btn.invoke()
        assert app.links_text.get("1.0", "end-1c") == draft
        app._add_links_clicked()
        assert app.input_visible == bool(int(pin))
        assert len(app.tasks) == 2 + bool(clipboard)
    finally:
        root.destroy()


def test_keyboard_workflow(tmp_path):
    _run_tk_case("_check_keyboard", tmp_path)


def test_pdf_export_preview_and_result_actions(tmp_path):
    _run_tk_case("_check_export_preview", tmp_path)


def test_merge_review_order_and_bookmarks(tmp_path):
    _run_tk_case("_check_merge_review", tmp_path)


def _check_merge_review(directory):
    import time

    import pymupdf

    from scribd_dwlder.gui import controller
    from scribd_dwlder.gui.pdf_dialogs import MergeDialog
    from scribd_dwlder.gui_state import QueueTask

    folder = Path(directory)
    os.environ["SCRIBD_CONFIG_PATH"] = str(folder / "settings.json")
    a, b, missing, invalid, output = (folder / name for name in (
        "a.pdf", "b.pdf", "missing.pdf", "invalid.pdf", "merged.pdf",
    ))
    invalid.write_text("not a readable PDF", encoding="utf-8")
    for path, marker, width in ((a, "First", 380), (b, "Second", 420)):
        with pymupdf.open() as pdf:
            for n in (1, 2):
                pdf.new_page(width=width, height=600).insert_text((60, 60), f"{marker} {n}")
            pdf[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(55, 45, 110, 66),
                                "page": 1, "to": pymupdf.Point(0, 0)})
            pdf.set_toc([[1, f"{marker} chapter", 1], [2, f"{marker} subsection", 2]])
            if path == a:
                pdf.set_metadata({"title": "  First title  "})
            pdf.save(path)
    original = (a.read_bytes(), b.read_bytes(), invalid.read_bytes())
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    errors = []
    cancel = True

    class Review(MergeDialog):
        def buttonbox(self):
            super().buttonbox()
            self.after(20, self.exercise)

        def exercise(self):
            try:
                assert [(row.row_id, row.bookmark) for row in self.sources] == [(10, "First title"), (20, "b")]
                assert [(row.row_id, reason) for row, reason in self.preview.skipped] == [
                    (30, "gui.merge_skip_duplicate"), (40, "gui.merge_skip_missing"),
                    (50, "gui.merge_skip_invalid"), (60, "gui.merge_skip_unsaved"),
                ]
                assert self.up.instate(["disabled"]) and self.save.instate(["disabled"])
                self.down.invoke()
                assert self.rows.get_children() == ("20", "10") and self.down.instate(["disabled"])
                self.browse.invoke()
                assert self.save.instate(["disabled"]) and i18n.t("pdf.source_alias") in self.feedback.cget("text")
                self.browse.invoke()
                assert str(output) in self.feedback.cget("text") and self.save.instate(["!disabled"])
                assert self.winfo_reqwidth() < 730
                if cancel:
                    self.cancel()
                else:
                    self.save.invoke()
            except Exception as exc:
                errors.append(exc)
                self.cancel()

    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        app.tasks = [QueueTask(n, str(n), status=status, result_path=path) for n, status, path in (
            (10, "Done", a), (20, "Done", b), (30, "Done", a), (40, "Missing", missing),
            (50, "Done", invalid), (60, "Pending", None),
        )]
        for row in app.tasks:
            app._insert_task_row(row)
        app.tree.move("20", "", 0)
        app.tree.selection_set(*app.tree.get_children())
        queue_before = app.queue_state.to_records()
        app._update_queue_controls()
        for language in i18n.LANGUAGES:
            app.set_language(language)
            cancel = language != "de"
            with (mock.patch.object(controller, "MergeDialog", Review), mock.patch.object(
                gui.filedialog, "asksaveasfilename", side_effect=[str(invalid), str(output)],
            )):
                app.merge_btn.invoke()
                deadline = time.monotonic() + 10
                while app._pdf_operation_busy and time.monotonic() < deadline:
                    app._dispatch_events()
                    time.sleep(0.005)
            if errors:
                raise errors[0]
            assert not app._pdf_operation_busy
            assert app.queue_state.to_records() == queue_before
            assert output.exists() is (not cancel)
        with pymupdf.open(output) as pdf:
            assert [page.get_text().strip() for page in pdf] == ["Second 1", "Second 2", "First 1", "First 2"]
            assert [page.rect.width for page in pdf] == [420, 420, 380, 380]
            assert [pdf[i].get_links()[0]["page"] for i in (0, 2)] == [1, 3]
            assert pdf.get_toc() == [[1, "b", 1], [2, "Second chapter", 1], [3, "Second subsection", 2],
                                     [1, "First title", 3], [2, "First chapter", 3], [3, "First subsection", 4]]
        assert (a.read_bytes(), b.read_bytes(), invalid.read_bytes()) == original
    finally:
        root.destroy()


def _check_export_preview(directory):
    import time

    import pymupdf

    from scribd_dwlder.gui import controller
    from scribd_dwlder.gui.pdf_dialogs import PageRangeDialog
    from scribd_dwlder.gui_state import QueueTask

    folder = Path(directory)
    os.environ["SCRIBD_CONFIG_PATH"] = str(folder / "settings.json")
    source, output = folder / "source.pdf", folder / "result.pdf"
    with pymupdf.open() as pdf:
        for number in range(1, 13):
            pdf.new_page().insert_text((50, 50), f"Page {number}")
        pdf.save(source)
    original = source.read_bytes()
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    errors = []

    class Preview(PageRangeDialog):
        def buttonbox(self):
            super().buttonbox()
            self.after(20, self.exercise)

        def exercise(self):
            try:
                assert self.source == source and self.page_count == 12
                self.spec.set("1-3,5,8-")
                assert self.feedback.cget("text") == i18n.t("gui.pages_selection_count", count=9)
                self.spec.set("13")
                assert self.save.instate(["disabled"])
                assert self.feedback.cget("text") == i18n.t("pages.out_of_range", page=13, count=12)
                self.ok()
                assert self.result is None
                self.spec.set("5,2,5")
                assert self.feedback.cget("text") == i18n.t("gui.pages_selection_count", count=3)
                self.save.invoke()
            except Exception as exc:
                errors.append(exc)
                self.cancel()

    def finish_worker(app):
        deadline = time.monotonic() + 10
        while app._pdf_operation_busy and time.monotonic() < deadline:
            app._dispatch_events()
            time.sleep(0.005)
        assert not app._pdf_operation_busy

    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        task = QueueTask(1, "123", status="Done", result_path=source, page_count=2)
        other = QueueTask(2, "456")
        app.tasks = [task, other]
        for item in app.tasks:
            app._insert_task_row(item)
        app.tree.selection_set("1", "2")
        app._update_queue_controls()
        assert app.export_pages_btn not in app._selection_controls
        app.tree.selection_set("1")
        app._update_queue_controls()
        assert app.export_pages_btn in app._selection_controls
        for language in i18n.LANGUAGES:
            app.set_language(language)
            assert app.export_pages_btn.cget("text") == i18n.t("gui.export_pages")

        with (mock.patch.object(controller, "PageRangeDialog", Preview),
              mock.patch.object(gui.filedialog, "asksaveasfilename", return_value=str(output)) as choose):
            app.export_pages_btn.invoke()
            assert app.export_pages_btn.instate(["disabled"])
            finish_worker(app)
            if errors:
                raise errors[0]
            choose.assert_called_once()

        app.tree.selection_set("2")
        app._update_queue_controls()
        result = app._pdf_result_dialog
        with (mock.patch.object(gui, "_open_path") as opened,
              mock.patch.object(app, "_show_folder") as reveal):
            result.open_btn.invoke()
            result.reveal_btn.invoke()
            opened.assert_called_once_with(output)
            reveal.assert_called_once_with(folder, output)
        result.close_btn.invoke()
        assert not result.window.winfo_exists()
        with pymupdf.open(output) as pdf:
            assert [page.get_text().strip() for page in pdf] == ["Page 5", "Page 2", "Page 5"]
        assert task.result_path == source and source.read_bytes() == original

        with (mock.patch.object(controller, "PageRangeDialog", return_value=mock.Mock(result="1")),
              mock.patch.object(gui.filedialog, "asksaveasfilename", return_value=str(source)),
              mock.patch.object(gui.messagebox, "showerror") as error):
            app._choose_pages(source, 12)
            finish_worker(app)
            error.assert_called_once()
        assert source.read_bytes() == original

        with (mock.patch.object(controller, "PageRangeDialog", return_value=mock.Mock(result=None)),
              mock.patch.object(gui.filedialog, "asksaveasfilename") as choose):
            app._choose_pages(source, 12)
            choose.assert_not_called()

        def choose_after_source_changed(**_kwargs):
            replacement = folder / "replacement.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page()
                pdf.save(replacement)
            replacement.replace(source)
            return str(folder / "must-not-exist.pdf")

        with (mock.patch.object(controller, "PageRangeDialog", return_value=mock.Mock(result="12")),
              mock.patch.object(gui.filedialog, "asksaveasfilename", side_effect=choose_after_source_changed),
              mock.patch.object(gui.messagebox, "showerror") as error):
            app._choose_pages(source, 12)
            finish_worker(app)
            assert error.call_args.args[1] == i18n.t("pages.out_of_range", page=12, count=1)
        assert not (folder / "must-not-exist.pdf").exists()
    finally:
        root.destroy()


def _check_keyboard(directory):
    import time

    import pymupdf

    folder = Path(directory)
    os.environ["SCRIBD_CONFIG_PATH"] = str(folder / "settings.json")
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)

    def key(widget, sequence):
        assert root.focus_get() == widget, (sequence, root.focus_get(), widget)
        widget.event_generate(sequence)
        root.update()

    def choose(label):
        # Native popup navigation is OS-owned. Exercise Tk's actual command.
        menu = app.tree_menu
        for i in range(menu.index("end") + 1):
            if menu.type(i) == "command" and menu.entrycget(i, "label") == i18n.t(label):
                assert menu.entrycget(i, "state") == "normal"
                menu.invoke(i)
                root.update()
                return
        raise AssertionError(label)

    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        root.geometry("840x560+0+0")
        root.update()
        editor, tree = app.links_text, app.tree
        editor.focus_force()
        editor.insert("1.0", "101")
        root.update()
        key(editor, "<Return>")
        editor.insert("insert", "102")
        key(editor, "<Delete>")
        key(editor, "<Tab>")
        assert root.focus_get() != editor
        key(root.focus_get(), "<Shift-Tab>")
        assert editor.get("1.0", "end-1c") == "101\n102"
        key(editor, "<Control-Return>")
        assert len(app.tasks) == 2 and tree.focus() == "1"
        with mock.patch.object(gui.text_dialog, "ask_text", return_value="Lecture"):
            key(tree, "<F2>")
        assert app.tasks[0].custom_name == "Lecture"
        with mock.patch.object(gui.filedialog, "askdirectory", return_value="") as dialog:
            key(tree, "<Return>")
            dialog.assert_called_once()
        for target in (app.theme_check, tree):
            for _ in range(50):
                if root.focus_get() == target:
                    break
                key(root.focus_get(), "<Tab>")
            assert root.focus_get() == target
            if target == app.theme_check:
                assert target.cget("text") == i18n.t("gui.theme_dark")
                assert target.cget("highlightcolor") != target.cget("highlightbackground")
                key(target, "<space>")
                assert app.theme_var.get() == app.theme_name == "light"
                key(target, "<Return>")
                assert app.theme_var.get() == app.theme_name == "dark"
        task = app.tasks[0]
        task.result_path = folder / "source.pdf"
        with pymupdf.open() as pdf:
            pdf.new_page()
            pdf.new_page().insert_text((50, 50), "second page")
            pdf.save(task.result_path)
        task.status = "Done"
        app._refresh_task_row(task)
        with mock.patch.object(gui, "_open_path") as opened:
            key(tree, "<Return>")
            opened.assert_called_once_with(task.result_path)
        output = folder / "page.pdf"
        from scribd_dwlder.gui import controller

        with mock.patch.object(app.tree_menu, "tk_popup") as popup, mock.patch.object(
            controller, "PageRangeDialog", return_value=mock.Mock(result="2")
        ), mock.patch.object(gui.filedialog, "asksaveasfilename", return_value=str(output)), \
                mock.patch.object(app, "_show_pdf_result") as show_result:
            key(tree, "<Shift-F10>")
            popup.assert_called_once()
            choose("gui.export_pages")
            deadline = time.monotonic() + 10
            while app._pdf_operation_busy and time.monotonic() < deadline:
                root.update()
                root.after(5)
            show_result.assert_called_once()
            with pymupdf.open(output) as result:
                assert len(result) == 1 and "second page" in result[0].get_text()
            key(tree, "<Down>")
            assert tree.selection() == ("2",)
            app.item_cancel_events = {2: threading.Event()}
            app._set_busy(True)
            key(tree, "<App>" if sys.platform == "win32" else "<Menu>")
            assert popup.call_count == 2
            choose("gui.cancel_this_document")
            assert app.item_cancel_events[2].is_set()
            key(tree, "<Delete>")
            assert len(app.tasks) == 2
            app._set_busy(False)
        key(tree, "<Delete>")
        assert tree.focus() == "1" and not tree.selection()
        key(tree, "<Delete>")
        assert len(app.tasks) == 1  # A neighbouring row was focused, never auto-selected.
        key(tree, "<space>")
        assert tree.selection() == ("1",), tree.focus()
        key(tree, "<Delete>")
        assert root.focus_get() == app.input_toggle_btn and not app.tasks, root.focus_get()
        assert task.result_path.is_file()
    finally:
        root.destroy()


def test_undo_queue_cleanup(tmp_path):
    _run_tk_case("_check_undo", tmp_path)


def test_batch_outcome_actions(tmp_path):
    _run_tk_case("_check_batch_outcome", tmp_path)


def _check_batch_outcome(directory):
    from scribd_dwlder.gui_state import QueueTask

    folder = Path(directory)
    os.environ["SCRIBD_CONFIG_PATH"] = str(folder / "settings.json")
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"), mock.patch.object(
            root, "winfo_fpixels", return_value=144
        ):
            app = gui.ScribdDownloaderGUI(root)
        root.geometry("840x560+0+0")
        other = folder / "other"
        other.mkdir()
        paths = [folder / "first.pdf", folder / "second.pdf", other / "third.pdf"]
        for path in paths:
            path.write_bytes(b"offline fixture")
        app.tasks = [
            *(QueueTask(i, str(i * 111), status="Done", result_path=path)
              for i, path in enumerate(paths, start=1)),
            QueueTask(4, "444", status="Failed", error="Offline error"),
            QueueTask(5, "555", status="Cancelled"),
        ]
        for task in app.tasks:
            app._insert_task_row(task)
        app.open_when_finished_var.set(True)
        app._run_id = 1
        with mock.patch.object(gui, "_open_path") as opened:
            app._complete_batch([1, 2, 3, 4, 5], app.tasks)
            opened.assert_not_called()
            app.tree.selection_set("1")
            app._set_status_key("gui.ready_status")
            for language in i18n.LANGUAGES:
                app.set_language(language)
                root.update()
                assert app.batch_outcome_label.cget("text") == app._batch_outcome.caption()
                for key, button, _ in app.batch_outcome_buttons:
                    assert button.cget("text") == i18n.t(key)
                    assert button.winfo_ismapped() and button.winfo_width() >= button.winfo_reqwidth(), (
                        language, key, button.winfo_ismapped(), button.winfo_width(), button.winfo_reqwidth(),
                        app.batch_outcome_frame.winfo_geometry(), app.batch_outcome_actions.winfo_geometry(),
                    )
                    assert button.winfo_rootx() + button.winfo_width() <= root.winfo_rootx() + root.winfo_width()
            pdfs, folders, failures = [menu for _, _, menu in app.batch_outcome_buttons]
            assert folders.entrycget(0, "label").endswith("(2)")
            assert folders.entrycget(1, "label").endswith("(1)")
            folders.invoke(1)
            pdfs.invoke(2)
            assert [call.args[0] for call in opened.call_args_list] == [other, paths[2]]
            failures.invoke(0)
            assert app.tree.selection() == ("4",)
            assert app.details is not None
    finally:
        root.destroy()


def _check_undo(directory):
    folder = Path(directory)
    config = folder / "settings.json"
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    pdf = folder / "saved.pdf"
    pdf.write_bytes(b"untouched fixture")
    config.write_text(json.dumps({"queue": [
        {"id": 11, "url": "111", "custom_name": "Notes", "custom_dir": directory},
        {"id": 15, "url": "222", "status": "Failed", "error": "offline", "progress": 42},
        {"id": 20, "url": "333", "status": "Done", "result_path": str(pdf), "page_count": 7},
        {"id": 33, "url": "444", "status": "Cancelled"},
        {"id": 40, "url": "555", "status": "Missing", "result_path": str(folder / "lost.pdf")},
    ]}))
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"), mock.patch.object(
            root, "winfo_fpixels", return_value=144
        ):
            app = gui.ScribdDownloaderGUI(root)
        root.geometry("840x560+0+0")
        root.update()
        tree, undo = app.tree, app.undo_cleanup_btn
        original = app.queue_state.to_records()
        chosen = ("11", "20", "40")
        tree.selection_set(*chosen)
        tree.focus("20")
        app._update_queue_controls()
        app.remove_btn.invoke()
        root.update()
        assert tree.get_children() == ("15", "33") and undo.winfo_ismapped()
        assert pdf.read_bytes() == b"untouched fixture"
        for lang in i18n.LANGUAGES:
            app.set_language(lang)
            root.update_idletasks()
            assert undo.cget("text") == i18n.t("gui.undo_cleanup", count=3)
            assert app.cleanup_help_label.cget("text") == i18n.t("gui.cleanup_before")
            assert app.cleanup_help_label.winfo_ismapped()
            assert undo.winfo_width() >= undo.winfo_reqwidth()
            assert undo.winfo_rootx() + undo.winfo_width() <= root.winfo_rootx() + root.winfo_width()
        undo.invoke()
        root.update_idletasks()
        assert not undo.winfo_ismapped()
        assert tree.selection() == chosen and tree.focus() == "20"
        assert app.queue_state.to_records() == original
        for button in (app.remove_btn, app.remove_finished_btn, app.clear_btn):
            button.invoke()
            root.update_idletasks()
            assert app._last_removal and len(app.tasks) < 5
            if button == app.clear_btn:
                assert not app._collect_settings()["queue"]
            if button == app.remove_finished_btn:
                assert all(row.status != "Done" for row in app.tasks)
            assert pdf.read_bytes() == b"untouched fixture"
            app._set_busy(True)
            undo.invoke()
            assert app._last_removal
            app._set_busy(False)
            undo.invoke()
            root.update_idletasks()
            assert tree.get_children() == ("11", "15", "20", "33", "40")
            assert tree.selection() == chosen and tree.focus() == "20"
            assert app.queue_state.to_records() == original
        tree.selection_set("11")
        app._remove_selected()
        app._append_draft("111")
        app._add_links_clicked()
        undo.invoke()
        root.update_idletasks()
        assert [task.id for task in app.tasks] == [11, 15, 20, 33, 40, 41]
        assert app.status_label.cget("text") == i18n.t("gui.undo_duplicates", count=1)
        app._remove_selected()
        app._clear_tasks()
        undo.invoke()
        app._undo_removal()
        assert [task.id for task in app.tasks] == [15, 20, 33, 40, 41]
        assert pdf.read_bytes() == b"untouched fixture"
    finally:
        root.destroy()


def test_missing_pdf_recovery(tmp_path):
    _run_tk_case("_check_missing_pdf", tmp_path)


def _check_missing_pdf(directory):
    import time

    import pymupdf

    folder = Path(directory)
    config = folder / "settings.json"
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    original = folder / "old.pdf"
    moved = folder / "moved.pdf"
    broken = folder / "broken.pdf"
    broken.write_bytes(b"not a PDF")
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.new_page()
        pdf.save(original)
    config.write_text(json.dumps({"queue": [
        {"id": 4, "url": "123", "status": "Done", "result_path": str(original),
         "custom_name": "Book", "custom_dir": directory, "page_count": 7, "size_mb": 3.5},
        {"id": 6, "url": "456"},
    ]}))
    original.rename(moved)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)

    def finish_pdf():
        deadline = time.monotonic() + 10
        while app._pdf_operation_busy and time.monotonic() < deadline:
            root.update()
            root.after(5)
        assert not app._pdf_operation_busy

    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        root.update()
        task, other = app.tasks
        assert task.status == "Missing" and task.result_path == original
        assert app._download_targets() == [other]
        app.tree.selection_set("4")
        root.update()
        assert not app._download_targets(selected=True)
        app._activate_selected()
        root.update()
        details = app.details
        assert str(original) in details.text.get("1.0", "end")
        assert app.tree.set("4", "progress") == "—"
        for language in i18n.LANGUAGES:
            app.set_language(language)
            root.update()
            assert app.tree.set("4", "status") == i18n.t("gui.status_missing")
            for key in ("locate_pdf", "download_again"):
                button = details.buttons[key]
                assert button.winfo_ismapped() and button.winfo_width() >= button.winfo_reqwidth()
        app.tree.selection_set("6")
        with mock.patch.object(gui.filedialog, "askopenfilename", side_effect=[
            "", str(broken), str(moved),
        ]), mock.patch.object(gui.messagebox, "showerror") as error:
            locate = details.buttons["locate_pdf"]
            locate.invoke()
            assert not app._pdf_operation_busy
            locate.invoke()
            assert app._pdf_operation_busy
            finish_pdf()
            error.assert_called_once()
            assert task.status == "Missing" and task.result_path == original
            locate.invoke()
            finish_pdf()
            assert task.status == "Done" and app.last_pdf == task.result_path == moved
            assert task.page_count == 2 and task.size_mb == moved.stat().st_size / (1024 * 1024)
            assert task.custom_name == "Book" and task.custom_dir == directory
            assert other.status == "Pending" and app.tree.selection() == ("6",)
            app._set_busy(True)
            moved.unlink()
            details.buttons["open_pdf"].invoke()
            assert task.status == "Missing" and app.last_pdf is None
            assert details.buttons["download_again"].instate(["disabled"])
            app._set_busy(False)
            with mock.patch.object(app, "_start_tasks") as start:
                details.buttons["download_again"].invoke()
                start.assert_called_once_with([task])
    finally:
        root.destroy()


def test_failure_recovery(tmp_path):
    _run_tk_case("_check_repair", tmp_path)


def _check_repair(directory):
    config = Path(directory) / "settings.json"
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    config.write_text(json.dumps({"queue": [
        {"id": 19, "url": "101", "status": "Failed", "error": "Stored failure\nfull reason",
         "progress": 57, "custom_name": "Notes", "custom_dir": directory},
        {"id": 27, "url": "102"},
    ]}))
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"), mock.patch.object(
            root, "winfo_fpixels", return_value=144
        ):
            app = gui.ScribdDownloaderGUI(root)
        root.update()
        _, top, _, height = app.tree.bbox("19")
        app._on_tree_double_click(mock.Mock(y=top + height // 2))
        root.update()
        details = app.details
        failed, other = app.tasks
        assert failed.error in details.text.get("1.0", "end")
        app.tree.selection_set("27")
        for language in i18n.LANGUAGES:
            app.set_language(language)
            root.update()
            for key in ("copy_failure", "edit_link", "repair_folder", "retry_one"):
                button = details.buttons[key]
                assert button.winfo_ismapped() and button.winfo_width() >= button.winfo_reqwidth()
                assert button.cget("text") == i18n.t("gui." + key)
        with mock.patch.object(details.window, "clipboard_clear"), mock.patch.object(
            details.window, "clipboard_append"
        ) as copy, mock.patch.object(gui.messagebox, "showerror") as error:
            details.buttons["copy_failure"].invoke()
            copy.assert_called_once_with(failed.error)
            copy.side_effect = gui.tk.TclError("clipboard busy")
            details.buttons["copy_failure"].invoke()
            error.assert_called_once()
        before = app.queue_state.to_records()
        with mock.patch.object(gui.text_dialog, "ask_text", side_effect=[
            "not a link", "https://fr.scribd.com/doc/102", None,
        ]), mock.patch.object(gui.messagebox, "showerror") as error:
            for _ in range(3):
                details.buttons["edit_link"].invoke()
            assert error.call_count == 2
            assert app.queue_state.to_records() == before
        app.item_cancel_events = {27: threading.Event()}
        app.run_task_ids = [19, 27]
        app._set_busy(True)
        target = Path(directory) / "other"
        with mock.patch.object(gui.text_dialog, "ask_text", return_value="303"), mock.patch.object(
            gui.filedialog, "askdirectory", return_value=str(target)
        ), mock.patch.object(app, "_start_tasks") as start:
            details.buttons["edit_link"].invoke()
            assert failed.custom_dir == directory and failed.url.endswith("/303")
            details.buttons["repair_folder"].invoke()
            assert failed.progress == 0 and failed.custom_name == "Notes"
            assert failed.custom_dir == str(target) and failed.status == "Failed" and failed.error
            assert app.tree.get_children() == ("19", "27")
            assert app.queue_state.to_records()[1] == before[1]
            assert app.run_task_ids == [19, 27] and not app.item_cancel_events[27].is_set()
            details.buttons["retry_one"].invoke()
            start.assert_not_called()
            app._finalize_running_tasks()
            app._set_busy(False)
            details.buttons["retry_one"].invoke()
            start.assert_called_once_with([failed])
            assert app._selected_tasks() == [other]
    finally:
        root.destroy()


def test_selection_actions_and_details(tmp_path):
    _run_tk_case("_check_details", tmp_path)


def _check_details(directory):
    import pymupdf

    folder = Path(directory)
    os.environ["SCRIBD_CONFIG_PATH"] = str(folder / "settings.json")
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        app.set_language("en")
        root.geometry("840x560+0+0")
        app._append_draft("101\n102\n103\n104\n105")
        app._add_links_clicked()
        tree = app.tree
        for task in app.tasks[:2]:
            task.result_path = folder / f"saved {task.id}.pdf"
            with pymupdf.open() as pdf:
                for _ in range(2):
                    pdf.new_page()
                pdf.save(task.result_path)
            task.status, task.progress = "Done", 100
            task.page_count, task.size_mb = 2, 0.25
            app._refresh_task_row(task)
        first, second, pending = app.tasks[:3]
        tree.selection_set(*tree.get_children())
        root.update()
        assert app.merge_btn.cget("text") == "Merge… (2)"
        assert app.download_selected_btn.cget("text") == "Download selected (3)"
        for button in (app.merge_btn, app.download_selected_btn, app.remove_btn):
            assert button.winfo_ismapped() and button.instate(["!disabled"])
            assert button.winfo_rootx() + button.winfo_width() <= root.winfo_rootx() + 840
        assert not app.open_pdf_btn.winfo_ismapped() and not app.open_folder_btn.winfo_ismapped()
        with mock.patch.object(gui, "_open_path") as opened, mock.patch.object(
            app, "_show_folder"
        ) as reveal:
            app._open_pdf()
            app._open_folder()
            opened.assert_not_called()
            reveal.assert_not_called()
            tree.selection_set("1")
            root.update()
            app.details_btn.invoke()
            root.update()
            details = app.details
            content = details.text.get("1.0", "end-1c")
            for value in (first.url, str(first.result_path), "Document ID · 101",
                          "Saved", "100%", "Pages: 2 · 0.25 MiB"):
                assert value in content, content
            assert str(details.text.cget("state")) == "disabled"
            details.text.tag_add("sel", "3.0", "3.end")
            first.message = "fixture message"
            app._refresh_task_row(first)
            assert details.text.get("sel.first", "sel.last") == first.url
            assert first.message in details.text.get("1.0", "end")
            tree.selection_set("2")
            app.set_theme("light")
            app.set_language("de")
            root.update()
            assert details.buttons["copy_link"].cget("text") == i18n.t("gui.copy_link")
            assert details.text.cget("bg") == app._palette()["entry_bg"]
            with mock.patch.object(details.window, "clipboard_clear"), mock.patch.object(
                details.window, "clipboard_append"
            ) as copied:
                details.buttons["copy_link"].invoke()
                details.buttons["copy_path"].invoke()
                assert copied.call_args_list == [mock.call(first.url), mock.call(str(first.result_path))]
            details.buttons["open_pdf"].invoke()
            details.buttons["reveal"].invoke()
            opened.assert_called_once_with(first.result_path)
            reveal.assert_called_once_with(folder, first.result_path)
        first.result_path.unlink()
        with mock.patch.object(gui.messagebox, "showerror") as error:
            details.buttons["open_pdf"].invoke()
            details.buttons["reveal"].invoke()
            error.assert_called_once()
            assert first.status == "Missing" and details.buttons["reveal"].instate(["disabled"])
        app.last_pdf = first.result_path
        tree.selection_remove(*tree.selection())
        root.update()
        assert app.last_pdf == second.result_path
        tree.selection_set("1")
        app._remove_selected()
        assert app.details is None and not details.window.winfo_exists()
        pending.custom_name, pending.custom_dir = "example", str(folder)
        tree.selection_set("3")
        root.update()
        app.folder_menu.invoke(1)
        app.name_menu.invoke(1)
        assert pending.custom_name is None and pending.custom_dir is None
        app._show_details()
        app.shared_folder_var.set(str(folder))
        assert str(folder) in app.details.text.get("1.0", "end")
        assert app.details.buttons["copy_path"].instate(["disabled"])
        app._handle_item_progress(pending.id, 61, "fixture render progress")
        assert tree.set("3", "status") == i18n.t("gui.stage_render")
        assert "fixture render progress" in app.details.text.get("1.0", "end")
        assert not tree.tag_configure("running", "foreground")
        app.set_language("ro")
        assert tree.set("3", "status") == i18n.t("gui.stage_render")
        assert i18n.t("gui.stage_render") in app.details.text.get("1.0", "end")
        app._clear_tasks()
        root.update()
        assert app.details is None and app.last_pdf is None
        assert second.result_path.is_file() and not app.open_pdf_btn.winfo_ismapped()
    finally:
        root.destroy()


@pytest.mark.parametrize("dpi", [96, 120, 144])
def test_translated_controls_fit(tmp_path, dpi):
    _run_tk_case("_check_translated_fit", tmp_path, dpi)


def _check_translated_fit(directory, dpi):
    from tkinter import font

    os.environ["SCRIBD_CONFIG_PATH"] = str(Path(directory) / "settings.json")
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        with mock.patch.object(root, "winfo_fpixels", return_value=dpi), mock.patch.object(
            gui.ScribdDownloaderGUI, "_prefill_from_clipboard"
        ):
            app = gui.ScribdDownloaderGUI(root)
        root.geometry("840x560+0+0")
        app._append_draft("101\n102\n103")
        app._add_links_clicked()
        for task in app.tasks[:2]:
            task.result_path = Path(directory) / f"layout-{task.id}.pdf"
            task.result_path.touch()
            task.status = "Done"
            app._refresh_task_row(task)
        app.tree.selection_set("1", "2", "3")
        app._toggle_advanced()
        app._toggle_troubleshooting()
        app.input_toggle_btn.invoke()
        root.update()
        for language in i18n.LANGUAGES:
            app.set_language(language)
            root.update()
            tree = app.tree
            assert app.workspace_view.xview() == (0, 1)
            heading = font.Font(root=root, font=app.style.lookup("Queue.Treeview.Heading", "font"))
            body = font.Font(root=root, font=app.style.lookup("Queue.Treeview", "font"))
            assert tree.bbox("1")[3] >= body.metrics("linespace") + 8
            widths = []
            for key in tree["columns"]:
                width = tree.column(key, "width")
                widths.append(width)
                label = tree.heading(key, "text")
                assert width >= heading.measure(label) + 16, (language, dpi, label, width)
            assert sum(widths) <= tree.winfo_width(), (language, dpi, widths, tree.winfo_width())
            for button in (
                app.advanced_browse_btn, app.merge_btn, app.browse_btn, app.add_btn,
                app.paste_btn, app.download_selected_btn, app.remove_btn, app.load_links_btn,
                app.clear_draft_btn, app.clear_btn, app.remove_finished_btn, app.queued_only_btn,
                app.advanced_toggle_btn, app.help_btn, app.copy_log_btn, app.save_log_btn, app.pause_btn,
                app.cancel_btn, app.input_toggle_btn, app.set_name_btn, app.set_folder_btn,
                app.redact_log_btn,
                app.troubleshooting_toggle_btn, app.reset_troubleshooting_btn,
            ):
                label = button.cget("text")
                description = (language, dpi, label, button.winfo_geometry())
                assert button.winfo_ismapped(), description
                button_font = font.Font(root=root, font=app.style.lookup(button.winfo_class(), "font"))
                assert button.winfo_width() >= button_font.measure(label) + 20, description
                assert button.winfo_width() >= button.winfo_reqwidth(), description
                left = button.winfo_rootx() - root.winfo_rootx()
                assert 0 <= left <= root.winfo_width() - button.winfo_width(), description
            for label in (
                app.title_label, app.queue_label, app.shared_folder_label, app.advanced_workers_label,
                app.advanced_batch_label, app.advanced_parallel_label, app.advanced_browser_label,
                app.advanced_keep_temp_check, app.sound_check, app.open_when_finished_check,
                app.flash_check, app.clipboard_check, app.remember_queue_check, app.clear_history_btn,
                app.summary_label, app.summary_combo, app.quiet_completion_btn,
                *(app._performance_labels[key][0] for key in ("retries", "timeout", "render_timeout")),
            ):
                assert label.winfo_width() >= label.winfo_reqwidth(), (language, dpi, label["text"])
                left = label.winfo_rootx() - root.winfo_rootx()
                assert 0 <= left <= root.winfo_width() - label.winfo_width(), (language, label["text"])
    finally:
        root.destroy()


@pytest.mark.parametrize("dpi", [96, 120, 144])
def test_display_matrix(tmp_path, dpi):
    _run_tk_case("_check_display_matrix", tmp_path, dpi)


def _check_display_matrix(directory, dpi):
    config = Path(directory) / "settings.json"
    config.write_text(json.dumps({
        "window": {"width": 840, "height": 560},
        "queue": [{"url": str(n)} for n in range(101, 111)],
    }))
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        with mock.patch.object(root, "winfo_fpixels", return_value=dpi), mock.patch.object(
            gui.ScribdDownloaderGUI, "_prefill_from_clipboard"
        ):
            app = gui.ScribdDownloaderGUI(root)
        root.update()
        assert (root.winfo_width(), root.winfo_height()) == (840, 560)
        assert not app.input_visible and not app.activity_visible
        tree = app.tree
        tree.selection_set("10")
        tree.focus("10")
        root.update()
        for language in i18n.LANGUAGES:
            app.set_language(language)
            for theme in ("dark", "light"):
                app.set_theme(theme)
                for width, height in ((840, 560), (1000, 688), (1280, 800), (1000, 1000)):
                    root.geometry(f"{width}x{height}+0+0")
                    root.update()
                    # Xvfb has no window manager to restore focus on a moved
                    # window. Establish focus in the mapped client, then check
                    # that both Settings transitions preserve it.
                    tree.focus_force()
                    _settle_workspace_layout(root, tree)
                    case = (language, theme, dpi, root.winfo_width(), root.winfo_height())
                    normal = _measure_display(app, case)
                    app._toggle_advanced()
                    _settle_workspace_layout(root, tree)
                    advanced = _measure_display(app, case)
                    app._toggle_advanced()
                    _settle_workspace_layout(root, tree)
                    restored = _measure_display(app, case)
                    assert restored == normal, (case, normal, restored)
                    print(*case, normal, advanced, flush=True)
    finally:
        root.destroy()


def _measure_display(app, case):
    from tkinter import font

    language, theme, dpi, width, height = case
    root, tree, view = app.root, app.tree, app.workspace_view
    assert view.xview() == (0, 1), case
    assert tree.selection() == ("10",) and tree.focus() == "10", case
    assert root.focus_get() == tree, (case, root.focus_get())
    offset = tree.winfo_rooty() - view.winfo_rooty()
    visible = []
    for iid in tree.get_children():
        box = tree.bbox(iid)
        if box:
            _, y, _, h = box
            if 0 <= offset + y <= view.winfo_height() - h and y + h <= tree.winfo_height():
                visible.append(iid)
    assert "10" in visible, (case, visible, offset, view.winfo_height(), tree.bbox("10"))
    assert len(visible) >= 3, (case, visible)
    if int(dpi) == 96 and width >= 1000 and height >= 1000 and not app.advanced_visible:
        # Persistent guidance and longer translations consume more of a short
        # window. A taller window must still expand the queue beyond its minimum.
        assert len(visible) >= 6, (case, visible)
    for widget in (app.download_btn, app.queued_only_btn, app.pdf_actions_btn, app.pause_btn,
                   app.cancel_btn, app.activity_toggle_btn, app.copy_log_btn, app.redact_log_btn,
                   app.save_log_btn, *app._selection_controls):
        left, top = widget.winfo_rootx() - root.winfo_rootx(), widget.winfo_rooty() - root.winfo_rooty()
        label = widget.cget("text")
        info = (case, label, widget.winfo_geometry(), left, top)
        assert widget.winfo_ismapped(), info
        assert 0 <= left <= width - widget.winfo_width(), info
        assert 0 <= top <= height - widget.winfo_height(), info
        assert widget.winfo_width() >= widget.winfo_reqwidth(), info
        spec = (widget.cget("font") if "font" in widget.keys() else
                app.style.lookup(widget.cget("style") or widget.winfo_class(), "font"))
        assert font.Font(root=root, font=spec).measure(label) <= widget.winfo_width(), info
    return len(visible)


def _settle_workspace_layout(root, *widgets):
    # A native Map or Configure can arrive after the first Tk update on Windows.
    # Keep the workspace assertions authoritative if the layout never settles.
    deadline = time.monotonic() + 0.3
    previous = None
    while True:
        root.update()
        if all(widget.winfo_ismapped() for widget in widgets):
            geometry = tuple(
                (widget.winfo_rootx(), widget.winfo_rooty(), widget.winfo_geometry())
                for widget in (root, *widgets)
            )
            if geometry == previous:
                return
            previous = geometry
        else:
            previous = None
        if time.monotonic() >= deadline:
            return
        time.sleep(0.02)


def _check_workspace(directory, language, theme, dpi):
    config = Path(directory) / "config.json"
    config.write_text(json.dumps({"window": {"width": 3000, "height": 2000}}))
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    previous = i18n.get_language()
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        with (
            mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"),
            mock.patch.object(root, "winfo_screenheight", return_value=768),
            mock.patch.object(root, "winfo_screenwidth", return_value=1040),
            mock.patch.object(root, "winfo_fpixels", return_value=dpi),
        ):
            app = gui.ScribdDownloaderGUI(root)
        root.update()
        assert root.winfo_height() <= 688 and root.winfo_width() <= 1000
        app.set_language(language)
        app.set_theme(theme)
        palette = app._palette()
        for widget in (app.links_text, app.log_text):
            assert widget.cget("selectforeground") == palette["accent_fg"]
        for menu in (app.tree_menu, app.folder_menu, app.name_menu):
            assert str(menu.cget("activeforeground")) == palette["accent_fg"]
        assert app.download_btn.cget("disabledforeground") == palette["accent_disabled_fg"]
        assert app.style.lookup("TEntry", "selectforeground", ("focus",)) == palette["accent_fg"]
        assert app.style.lookup("TEntry", "selectforeground") == palette["tree_select_fg"]
        assert app.style.lookup("TEntry", "selectbackground") == palette["tree_select_bg"]
        assert app.style.lookup("TMenubutton", "bordercolor", ("focus",)) == palette["accent"]
        root.update()
        assert app.links_scroll.winfo_ismapped()
        app.links_text.insert("1.0", "123")
        app._add_links_from_box()
        root.update()
        assert app.shared_entry.winfo_ismapped() and not app.links_text.winfo_ismapped()
        assert app.download_btn.cget("fg") == palette["accent_fg"]
        app._hover_download(True)
        assert app.download_btn.cget("bg") == palette["accent_hover"]
        assert app.download_btn.cget("activeforeground") == palette["accent_fg"]
        app._hover_download(False)
        app.input_toggle_btn.invoke()
        root.update()
        assert app.links_text.winfo_ismapped()
        app.input_toggle_btn.invoke()
        app.tree.selection_set("1")
        view = app.workspace_view
        buttons = (app.download_btn, app.pdf_actions_btn, app.download_selected_btn, app.pause_btn,
                   app.cancel_btn, app.details_btn, app.set_folder_btn)
        for width, height in ((1000, 688), (1100, 900), (1400, 1000), (1000, 688)):
            root.geometry(f"{width}x{height}+0+0")
            _settle_workspace_layout(root, view, app.tree, *buttons)
            # Window managers cap oversized requests on small hosted desktops.
            # Check against the mapped client area before and after toggling.
            width, height = root.winfo_width(), root.winfo_height()
            for _ in range(2):
                app._toggle_advanced()
                _settle_workspace_layout(root, view, app.tree, *buttons)
                assert root.winfo_height() == height
                assert app.tree.selection() == ("1",)
                x, y, _, h = app.tree.bbox("1")
                top = app.tree.winfo_rooty() - view.winfo_rooty()
                assert 0 <= top < top + y + h <= view.winfo_height()
                assert app.tree.identify_row(y + h // 2) == "1"
                for button in buttons:
                    left = button.winfo_rootx() - root.winfo_rootx()
                    top = button.winfo_rooty() - root.winfo_rooty()
                    assert button.winfo_ismapped(), (
                        button.cget("text"), width, height, button.winfo_manager(),
                        app.selection_bar.winfo_geometry(), app.tree.selection(),
                    )
                    assert 0 <= left < left + button.winfo_width() <= width
                    assert 0 <= top < top + button.winfo_height() <= height, (
                        button.cget("text"), top, button.winfo_height(), height, view.yview()
                    )
        assert not app.log_scroll.winfo_ismapped()
        app._append_log("test error\ntrace", tag="error")
        assert app.activity_preview.cget("text") == "test error"
        app.activity_toggle_btn.invoke()
        root.update()
        assert app.log_scroll.winfo_ismapped()
        assert app.log_text.winfo_rooty() >= view.winfo_rooty() + view.winfo_height()
        assert app.log_text.winfo_rooty() + app.log_text.winfo_height() <= (
            app.download_btn.winfo_rooty()
        )
        app._resize_activity(-1000)
        root.update()
        assert app.activity_body.winfo_height() == 64
        app.activity_preview.event_generate("<Button-1>", y=20)
        app.activity_preview.event_generate("<B1-Motion>", y=-20)
        root.update()
        assert app.activity_body.winfo_height() == 104
        assert app._collect_settings()["activity_height"] == 104
        app.activity_toggle_btn.invoke()
        root.update()
        assert app.tree.selection() == ("1",)
        assert not app.log_scroll.winfo_ismapped()
        app.tree.event_generate("<FocusIn>")
        root.update()
        assert app.tree.winfo_rooty() >= view.winfo_rooty()
        _check_queue_actions(app, root)
        _check_run_counts(app)
        if language == "en" and int(dpi) == 96:
            _check_row_capacity(app, root)
    finally:
        i18n.set_language(previous)
        root.destroy()


def _check_row_capacity(app, root):
    app._set_busy(False)
    app._clear_tasks()
    app._append_draft("\n".join(str(n) for n in range(100, 120)))
    app._add_links_clicked()
    view = app.workspace_view
    tree = app.tree
    last = tree.get_children()[-1]
    tree.selection_set(last)
    tree.focus(last)
    for width, height in ((1000, 688), (840, 560), (1000, 688)):
        root.geometry(f"{width}x{height}+0+0")
        root.update()
        assert view.xview() == (0.0, 1.0), (width, view.bbox("all"), tree.winfo_reqwidth())
        offset = tree.winfo_rooty() - view.winfo_rooty()
        complete = []
        for iid in tree.get_children():
            bounds = tree.bbox(iid)
            if bounds:
                _, y, _, h = bounds
                if y + h <= tree.winfo_height() and 0 <= offset + y <= view.winfo_height() - h:
                    complete.append(iid)
        assert tree.selection() == (last,) and last in complete
        if root.winfo_height() >= 688:
            assert len(complete) >= 6, (width, height, complete)


def _check_queue_actions(app, root):
    app.links_text.insert("1.0", "456\n789")
    app._add_links_clicked()
    app.tasks[0].status = "Failed"
    app.tasks[1].status = "Cancelled"
    app.tree.selection_set("1", "2", "3")
    app._update_queue_controls()
    _check_start_scope(app, root)
    with mock.patch.object(app, "_start_tasks") as start:
        app.retry_failed_btn.invoke()
        app.restart_cancelled_btn.invoke()
        assert start.call_args_list == [mock.call([app.tasks[0]]), mock.call([app.tasks[1]])]
    app.tasks[0].status = "Running"
    app.item_cancel_events = {1: threading.Event()}
    app._set_busy(True)
    root.update()
    assert app.cancel_selected_btn.winfo_ismapped()
    assert app.cancel_selected_btn.cget("text") == i18n.t("gui.cancel_selected") + " (1)"
    assert not app.remove_btn.winfo_ismapped()
    assert app.retry_failed_btn.instate(["disabled"])
    assert app.restart_cancelled_btn.instate(["disabled"])
    app.cancel_selected_btn.invoke()
    app._handle_item_progress(1, 70, "late progress")
    assert app.tree.item("1", "values")[-2] == i18n.t("gui.cancelling")
    assert app.cancel_selected_btn.instate(["disabled"])
    app._handle_item_result(1, BatchDownloadItem("123", ".", cancelled=True))
    assert app.tree.item("1", "values")[-2] == i18n.t("gui.status_cancelled")
    app._set_busy(False)
    root.update()
    assert app.remove_btn.winfo_ismapped()
    assert app.retry_failed_btn.instate(["disabled"])
    assert app.restart_cancelled_btn.cget("text").endswith(" (2)")


def _check_start_scope(app, root):
    failed, cancelled, pending = app.tasks
    with mock.patch.object(app, "_start_tasks") as start:
        app.download_btn.invoke()
        start.assert_called_once_with([pending])
        start.reset_mock()
        for text in ("bad link", "123", "789\ninvalid"):
            app.links_text.insert("1.0", text)
            root.update()
            assert str(app.download_btn.cget("state")) == "disabled"
            with mock.patch.object(gui.messagebox, "showwarning"):
                app.start_download()
            start.assert_not_called()
            _settle_workspace_layout(root, app.queued_only_btn)
            assert app.queued_only_btn.winfo_ismapped()
            app.queued_only_btn.invoke()
            app.download_selected_btn.invoke()
            assert start.call_args_list == [mock.call([pending]), mock.call(app.tasks)]
            assert app.links_text.get("1.0", "end-1c") == text
            app.clear_draft_btn.invoke()
            start.reset_mock()
        pending.status = "Done"
        app._update_queue_controls()
        assert str(app.download_btn.cget("state")) == "disabled"
        assert app.download_selected_btn.cget("text").endswith(" (2)")
        app.download_selected_btn.invoke()
        start.assert_called_once_with([failed, cancelled])
        start.reset_mock()
        pending.status = "Pending"
        app.links_text.insert("1.0", "999\n999\n123\nneeds editing")
        root.update()
        assert app.download_btn.cget("text").endswith(" (2)")
        app.download_btn.invoke()
        start.assert_called_once_with([pending, app.tasks[-1]])
        assert app.tasks[-1].url.endswith("/999")
        assert app.links_text.get("1.0", "end-1c") == "needs editing"
        app.clear_draft_btn.invoke()


def _check_run_counts(app):
    # Exclude the cancelled row from this run even though it remains in the queue.
    app.run_task_ids = [2, 3, 4]
    for task in app.tasks[1:]:
        task.status = "Pending"
    app.item_cancel_events = {key: threading.Event() for key in app.run_task_ids}
    app._set_busy(True)
    app._handle_item_status(2, "start")
    app._handle_item_progress(3, 25, "page")
    app.toggle_pause()
    app._handle_batch_progress(-1)
    assert float(app.progress["value"]) == 0
    assert app.status_label.cget("text") == i18n.t(
        "gui.run_paused", active=2, waiting=1, saved=0, failed=0, cancelled=0
    )
    app._handle_item_result(2, BatchDownloadItem("456", ".", error="fixture"))
    assert app.status_label.cget("text") == i18n.t(
        "gui.run_paused", active=1, waiting=1, saved=0, failed=1, cancelled=0
    )
    app.toggle_pause()
    app._handle_item_result(3, BatchDownloadItem("789", ".", cancelled=True))
    app._handle_item_result(4, BatchDownloadItem("999", ".", error="fixture"))
    app._handle_batch_progress(110)
    assert app.status_label.cget("text") == i18n.t(
        "gui.run_counts", active=0, waiting=0, saved=0, failed=2, cancelled=1
    )
    assert app.percent_label.cget("text") == i18n.t("gui.processed", percent=i18n.format_percent(100))
    app.cancel_download()
    app._handle_batch_progress(100)
    assert app.status_label.cget("text").startswith(i18n.t("gui.cancelling"))


def test_upgrade_recovery_across_sessions(tmp_path):
    import pymupdf

    moved = tmp_path / "relocated.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((60, 60), "Recovery fixture")
        pdf.save(moved)
    config = tmp_path / "settings.json"
    backup = config.with_suffix(".json.bak")
    legacy = {"language": "de", "theme": "light", "shared_folder": str(tmp_path),
              "notify_finished": True, "open_when_finished": True,
              "advanced": {"workers": 4, "retries": "broken"}, "next_task_id": 57,
              "queue": [{"id": 10, "url": "123", "status": "Done",
                         "result_path": str(tmp_path / "old.pdf"), "page_count": 1},
                        {"id": 20, "url": "456", "status": "Failed", "error": "offline",
                         "custom_dir": str(tmp_path), "custom_name": "Recovered"}]}
    config.write_text(json.dumps(legacy), encoding="utf-8")
    _run_tk_case("_check_recovery_session", tmp_path, "upgrade")
    assert json.loads(backup.read_text(encoding="utf-8")) == legacy
    recovered = json.loads(config.read_text(encoding="utf-8"))
    assert [(row["id"], row["status"]) for row in recovered["queue"]] == [(10, "Done"), (20, "Done")]
    assert recovered["queue"][1]["custom_name"] == "Recovered"
    assert recovered["next_task_id"] == 57 and recovered["advanced"]["timeout"] == 17
    restored = tmp_path / "backup-profile.json"
    restored.write_bytes(config.read_bytes())
    original_pdf = moved.read_bytes()
    _run_tk_case("_check_recovery_session", tmp_path, "privacy")
    assert json.loads(config.read_text(encoding="utf-8"))["queue"] == []
    assert "queue" not in json.loads(backup.read_text(encoding="utf-8"))
    _run_tk_case("_check_recovery_session", tmp_path, "reopen")
    assert moved.read_bytes() == original_pdf
    # Reopen the separate recovery copy without affecting the privacy profile.
    _run_tk_case("_check_recovery_session", tmp_path, "backup")


def _check_recovery_session(directory, stage):
    import time

    from scribd_dwlder.models import DownloadResult

    folder = Path(directory)
    config = folder / ("backup-profile.json" if stage == "backup" else "settings.json")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    root.withdraw()
    moved = folder / "relocated.pdf"
    app = None
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        if stage == "upgrade":
            missing, failed = app.tasks
            assert (missing.status, failed.status, failed.error) == ("Missing", "Failed", "offline")
            assert app.sound_var.get() and app.flash_var.get() and app.open_when_finished_var.get()
            assert app._advanced_options().retries == 3 and app._advanced_options().workers == 4
            app.timeout_var.set("17")
            app._locate_pdf(missing, moved)
            deadline = time.monotonic() + 10
            while app._pdf_operation_busy and time.monotonic() < deadline:
                app._dispatch_events()
                time.sleep(0.005)
            assert missing.status == "Done" and missing.result_path == moved
            app.queue_state.correct_failed_link(failed, "789")
            result = DownloadResult(moved, "Recovery fixture", 1, 0.1, 0, 1)
            release = threading.Event()

            def download(*_args, **_kwargs):
                # One dispatch can both start and finalize a fast worker.
                assert release.wait(10)
                return result

            with mock.patch("scribd_dwlder.core.download_document", side_effect=download) as fetch:
                try:
                    app._quiet_completion()
                    app._retry_failed()
                    worker = _await_download_worker(app)
                finally:
                    release.set()
                worker.join(10)
                assert not worker.is_alive()
                app._dispatch_events()
                assert fetch.call_count == 1 and fetch.call_args.args[0].endswith("/789")
            assert failed.status == "Done" and app._activity_history.run_ids() == (1,)
        elif stage in ("privacy", "backup"):
            assert [task.status for task in app.tasks] == ["Done", "Done"]
            assert app._advanced_options().timeout == 17 and app._activity_history.run_ids() == ()
            if stage == "privacy":
                with mock.patch.object(gui.messagebox, "askyesno", return_value=True):
                    app._clear_saved_history()
                assert len(app.tasks) == 2 and not app._activity_history.entries
        else:
            assert not app.tasks and not app.remember_queue_var.get()
            assert app._advanced_options().timeout == 17
        app._on_close()
        assert app._destroyed
    finally:
        if app is None or not app._destroyed:
            root.destroy()


def test_close_waits_for_pdf_and_keeps_window_open_on_save_failure(tmp_path):
    _run_tk_case("_check_close_during_pdf", tmp_path)


def _check_close_during_pdf(directory):
    import time

    import pymupdf

    from scribd_dwlder.pdf import extract_pdf_pages

    folder = Path(directory)
    config = folder / "settings.json"
    previous = '{"language": "en", "theme": "light"}'
    config.write_text(previous, encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    source, output = folder / "source.pdf", folder / "export.pdf"
    with pymupdf.open() as pdf:
        for marker in ("First", "Second"):
            pdf.new_page().insert_text((30, 30), marker)
        pdf.save(source)
    source_before = source.read_bytes()
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    root.withdraw()
    released = threading.Event()
    app = None

    def export():
        assert released.wait(10)
        return extract_pdf_pages(source, output, "2")

    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        app._start_pdf_operation("pages", export, {"spec": "2"}, sources=(source,))
        app._on_close()
        assert app._closing and not app._destroyed and not output.exists()
        replace = gui.settings_store.os.replace

        def unavailable(temporary, destination):
            if Path(destination) == config:
                raise PermissionError("settings destination is unavailable")
            return replace(temporary, destination)

        with (mock.patch.object(app, "_show_pdf_result") as show_result,
              mock.patch.object(gui.messagebox, "showerror") as error,
              mock.patch.object(gui.settings_store.os, "replace", side_effect=unavailable)):
            released.set()
            deadline = time.monotonic() + 10
            while app._pdf_operation_busy and time.monotonic() < deadline:
                app._dispatch_events()
                time.sleep(0.005)
            show_result.assert_not_called()
            error.assert_called_once()
        assert not app._closing and not app._destroyed and not app._pdf_operation_busy
        assert config.read_text(encoding="utf-8") == previous
        assert not list(folder.glob("settings.json.*.tmp"))
        with pymupdf.open(output) as pdf:
            assert len(pdf) == 1 and pdf[0].get_text().strip() == "Second"
        assert source.read_bytes() == source_before
        app._on_close()
        assert app._destroyed and app._poll_after_id is None
        assert json.loads(config.read_text(encoding="utf-8"))["theme"] == "light"
    finally:
        released.set()
        if app is None or not app._destroyed:
            root.destroy()


def test_download_lifecycle(tmp_path):
    _run_tk_case("_check_download_lifecycle", tmp_path)


def _check_download_lifecycle(directory):
    """Real Tk, scheduler and event queue with no network or desktop actions."""
    from scribd_dwlder.gui_state import BatchProgressEvent, ItemProgressEvent
    from scribd_dwlder.models import CancelledError, DownloadError, DownloadResult

    tmp_path = Path(directory)
    config = tmp_path / "settings.json"
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    previous = i18n.get_language()
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    root.withdraw()
    started = threading.Event()
    release = threading.Event()
    retrying = threading.Event()
    stop = threading.Event()
    calls = []
    worker = None

    def download(url, folder, **kwargs):
        number = url.split("/")[-1]
        calls.append(number)
        kwargs["progress"](25, "fixture")
        if number == "111":
            if len(calls) == 1:
                raise DownloadError("fixture failure")
            retrying.set()
            assert stop.wait(10) and kwargs["cancel_event"].is_set()
            raise CancelledError("stopped")
        if number == "333":
            started.set()
            assert release.wait(10)
        path = folder / f"{number}.pdf"
        path.write_bytes(b"fixture")
        return DownloadResult(path, "Sample", 2, 0.5, 2, 0)

    try:
        with (
            mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"),
            mock.patch("scribd_dwlder.core.download_document", side_effect=download),
            mock.patch.object(gui, "_open_path") as opened,
            mock.patch.object(gui.messagebox, "showwarning"),
            mock.patch.object(gui.messagebox, "showinfo"),
            mock.patch.object(gui.messagebox, "askyesno", return_value=True),
        ):
            app = gui.ScribdDownloaderGUI(root)
            app.shared_folder_var.set(str(tmp_path))
            app.parallel_var.set("1")
            app.links_text.insert("1.0", "111\n222\n333\n444\n444\nfix me")
            root.update()
            app.download_btn.invoke()
            worker = _await_download_worker(app, started.is_set)
            app.start_download()
            assert worker is app.worker
            app._dispatch_events()
            assert [row.status for row in app.tasks] == ["Failed", "Done", "Running", "Pending"]
            assert app.links_text.get("1.0", "end-1c") == "fix me"
            app.tree.selection_set("2")
            app._on_tree_select()
            app.open_pdf_btn.invoke()
            assert opened.call_args.args[0].samefile(tmp_path / "222.pdf")
            app.pause_btn.invoke()
            app.tree.selection_set("1", "2", "4")
            app._on_tree_select()
            app.cancel_selected_btn.invoke()
            release.set()
            worker.join(10)
            assert not worker.is_alive()
            app._dispatch_events()
            assert not app.busy
            assert [row.status for row in app.tasks] == ["Failed", "Done", "Done", "Cancelled"]
            assert float(app.progress["value"]) == 100
            old_run = app._run_id
            app.queue.put(BatchProgressEvent(old_run, 12, 1, 4, "late"))
            app._dispatch_events()
            assert float(app.progress["value"]) == 100
            app.retry_failed_btn.invoke()
            worker = _await_download_worker(app, retrying.is_set)
            app.queue.put(ItemProgressEvent(old_run, 1, 99, "late"))
            app._dispatch_events()
            assert app.tasks[0].progress == 25
            assert app.run_task_ids == [1]
            app._on_close()
            assert app._closing and not app._destroyed
            stop.set()
            worker.join(10)
            assert not worker.is_alive()
            app._dispatch_events()
            assert app._destroyed and app._poll_after_id is None
            assert calls == ["111", "222", "333", "111"]
            records = json.loads(config.read_text(encoding="utf-8"))["queue"]
            assert [r["status"] for r in records] == ["Cancelled", "Done", "Done", "Cancelled"]
    finally:
        release.set()
        stop.set()
        if worker:
            worker.join(10)
        i18n.set_language(previous)
        try:
            root.destroy()
        except gui.tk.TclError:
            pass
