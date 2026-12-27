"""Exercise real Tk widgets where a display is available."""

import json
import sys
from unittest import mock

import pytest

from scribd_dwlder import gui, i18n


def test_queue_theme_language_and_save_with_real_widgets(tmp_path, monkeypatch):
    config = tmp_path / "settings.json"
    config.write_text('{"theme": [], "advanced": {"workers": 4}}', encoding="utf-8")
    monkeypatch.setenv("SCRIBD_CONFIG_PATH", str(config))
    previous = i18n.get_language()
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32":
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
        app.set_theme("light")
        app.set_language("fr")
        app._toggle_advanced()
        root.update_idletasks()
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
