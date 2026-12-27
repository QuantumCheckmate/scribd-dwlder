"""Exercise real Tk widgets where a display is available."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

from scribd_dwlder import i18n
from scribd_dwlder.gui import application as gui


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
        app.links_text.insert("1.0", "123\n456\n123")
        assert app._add_links_from_box() == 2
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
        assert app.tree.item("1", "values")[-2] == i18n.t("gui.queued")
        app._on_close()
        saved = json.loads(config.read_text(encoding="utf-8"))
        assert saved["language"] == "fr" and saved["theme"] == "light"
        assert len(saved["queue"]) == 2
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
    # A fresh Tcl interpreter per scale prevents stale Windows theme handles
    # and keeps native widget teardown out of unrelated worker threads.
    result = subprocess.run(
        [sys.executable, "-c", "import runpy, sys; "
         "runpy.run_path(sys.argv[1])['_check_workspace'](*sys.argv[2:])",
         str(Path(__file__).resolve()), str(tmp_path), language, theme, str(dpi)],
        timeout=60,
    )
    if result.returncode == 77:
        pytest.skip("No Tk display")
    result.check_returncode()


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
        app.links_text.insert("1.0", "123")
        app._add_links_from_box()
        app.tree.selection_set("1")
        view = app.workspace_view
        for width, height in ((1000, 688), (1100, 900), (1400, 1000), (1000, 688)):
            root.geometry(f"{width}x{height}+0+0")
            root.update()
            # Window managers cap oversized requests on small hosted desktops.
            # Check against the mapped client area before and after toggling.
            width, height = root.winfo_width(), root.winfo_height()
            for _ in range(2):
                app._toggle_advanced()
                root.update()
                assert root.winfo_height() == height
                assert app.tree.selection() == ("1",)
                x, y, _, h = app.tree.bbox("1")
                top = app.tree.winfo_rooty() - view.winfo_rooty()
                assert 0 <= top < top + y + h <= view.winfo_height()
                assert app.tree.identify_row(y + h // 2) == "1"
                for button in (app.download_btn, app.download_selected_btn, app.pause_btn,
                               app.cancel_btn, app.merge_btn, app.set_folder_btn):
                    left = button.winfo_rootx() - root.winfo_rootx()
                    top = button.winfo_rooty() - root.winfo_rooty()
                    assert button.winfo_ismapped()
                    assert 0 <= left < left + button.winfo_width() <= width
                    assert 0 <= top < top + button.winfo_height() <= height
        view.yview_moveto(1)
        root.update()
        assert app.log_scroll.winfo_ismapped()
        assert app.log_text.winfo_rooty() >= view.winfo_rooty()
        assert app.log_text.winfo_rooty() + app.log_text.winfo_height() <= (
            view.winfo_rooty() + view.winfo_height()
        )
        app.tree.event_generate("<FocusIn>")
        root.update()
        assert app.tree.winfo_rooty() >= view.winfo_rooty()
    finally:
        i18n.set_language(previous)
        root.destroy()
