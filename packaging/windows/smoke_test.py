"""Smoke-test the packaged Windows CLI and GUI without network access."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from scribd_dwlder.core import APP_NAME

ROOT = Path(__file__).resolve().parents[2]
BUNDLE_DIR = ROOT / "dist" / "windows" / "ScribdPDFDownloader"


def _isolated_environment(base: Path) -> dict[str, str]:
    environment = os.environ.copy()
    environment["APPDATA"] = str(base / "roaming")
    environment["LOCALAPPDATA"] = str(base / "local")
    environment["SCRIBD_CONFIG_PATH"] = str(base / "config" / "settings.json")
    environment["SCRIBD_LANG"] = "en"
    return environment


def _window_handle(process_id: int) -> int | None:
    user32 = ctypes.windll.user32
    handles: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(
        ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p
    )

    def visit(handle: int, _data: int) -> bool:
        owner = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        if owner.value == process_id and user32.IsWindowVisible(handle):
            length = user32.GetWindowTextLengthW(handle)
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(handle, buffer, len(buffer))
            if buffer.value == APP_NAME:
                handles.append(handle)
                return False
        return True

    user32.EnumWindows(callback_type(visit), 0)
    return handles[0] if handles else None


def _close_gui(process: subprocess.Popen[bytes], handle: int) -> None:
    ctypes.windll.user32.PostMessageW(handle, 0x0010, 0, 0)
    try:
        process.wait(timeout=20)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait(timeout=10)
        raise RuntimeError("The packaged GUI did not close after WM_CLOSE.") from exc
    if process.returncode != 0:
        raise RuntimeError(f"Packaged GUI exited with code {process.returncode}.")


def _bundle_version(bundle_dir: Path) -> str:
    try:
        metadata = json.loads((bundle_dir / "BUILD-INFO.json").read_text(encoding="utf-8"))
        version = metadata["version"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("The bundle has no valid BUILD-INFO.json version.") from exc
    if not isinstance(version, str) or not version.strip():
        raise RuntimeError("The bundle has no valid BUILD-INFO.json version.")
    return version.strip()


def _verify_pdf(payload: bytes) -> None:
    import pymupdf

    with pymupdf.open(stream=payload, filetype="pdf") as doc:
        if len(doc) != 2:
            raise RuntimeError("Expected a scan followed by a text page")
        scan, text = doc[0], doc[1]
        images = scan.get_images()
        if (not images or images[0][2:4] != (320, 240) or scan.get_text()
                or scan.get_pixmap().pixel(120, 90)[2] < 220
                or scan.get_pixmap().pixel(120, 90)[0] > 40):
            raise RuntimeError("Frozen scan is missing or invalid")
        if "Offline PDF marker" not in text.get_text():
            raise RuntimeError("Frozen browser text is missing")
        if scan.rect != pymupdf.Rect(0, 0, 240, 180) or text.rect != pymupdf.Rect(0, 0, 300, 225):
            raise RuntimeError("Incorrect PDF dimensions")


def _check_frozen_pdf(cli, base, environment):
    result = subprocess.run([str(cli), "--offline-pdf-smoke"], cwd=base, env=environment,
                            capture_output=True, timeout=120)
    if result.returncode or not result.stdout.startswith(b"%PDF"):
        raise RuntimeError(f"Frozen offline PDF failed ({result.returncode}): "
                           + result.stderr[-3000:].decode(errors="replace"))
    _verify_pdf(result.stdout)
    print("Frozen scan and browser PDF verified.")


def _check_settings_upgrade(gui: Path, base: Path) -> None:
    import pymupdf

    environment = _isolated_environment(base)
    config = Path(environment["SCRIBD_CONFIG_PATH"])
    config.parent.mkdir(parents=True)
    saved_pdf = base / "saved.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((24, 24), "Saved fixture")
        pdf.save(saved_pdf)
    initial_pdf = saved_pdf.read_bytes()
    previous = {"language": "de", "theme": "dark", "notify_finished": True,
                "advanced": {"workers": 4, "retries": "bad"}, "next_task_id": 99,
                "queue": [
                    {"id": 10, "url": "123", "status": "Done", "result_path": str(saved_pdf)},
                    {"id": 20, "url": "456", "status": "Done", "result_path": str(base / "old.pdf")},
                    {"id": 30, "url": "789", "status": "Failed", "error": "Offline fixture"},
                ]}
    config.write_text(json.dumps(previous), encoding="utf-8")
    _check_gui(gui, base, environment)
    migrated = json.loads(config.read_bytes())
    if ([(row["id"], row["status"]) for row in migrated["queue"]] != [(10, "Done"), (20, "Missing"), (30, "Failed")]
            or migrated["next_task_id"] != 99 or migrated["advanced"]["retries"] != 3
            or migrated["advanced"]["workers"] != 4 or migrated["language"] != "de"
            or not migrated["preferences"]["sound"] or not migrated["preferences"]["flash"]):
        raise RuntimeError("Frozen GUI did not migrate the legacy profile as expected.")
    backup = config.with_suffix(".json.bak")
    if json.loads(backup.read_bytes()) != previous:
        raise RuntimeError("Frozen GUI did not preserve the pre-upgrade backup.")
    migrated["preferences"]["remember_queue"] = False
    migrated["preferences"]["clipboard"] = False
    config.write_text(json.dumps(migrated), encoding="utf-8")
    _check_gui(gui, base, environment)
    disabled = json.loads(config.read_bytes())
    if (disabled["queue"] or disabled["preferences"]["remember_queue"]
            or "queue" in json.loads(backup.read_bytes()) or saved_pdf.read_bytes() != initial_pdf):
        raise RuntimeError("Frozen GUI did not retain the privacy choice or preserve the generated PDF.")
    print("Frozen settings migration, backup and disabled retention verified.")


def smoke_test(bundle_dir: Path = BUNDLE_DIR) -> None:
    cli = bundle_dir / "ScribdDownloaderCLI.exe"
    gui = bundle_dir / "ScribdPDFDownloader.exe"
    if not sys.platform.startswith("win"):
        raise RuntimeError("Packaged Windows smoke tests require Windows.")
    for executable in (cli, gui):
        if not executable.is_file():
            raise RuntimeError(f"Packaged executable not found: {executable}")

    with tempfile.TemporaryDirectory(prefix="scribd smoke \u00e9 ") as temporary:
        base = Path(temporary)
        environment = _isolated_environment(base)
        result = subprocess.run(
            [str(cli), "--version"],
            cwd=base,
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        expected = f"{APP_NAME} {_bundle_version(bundle_dir)}"
        if result.returncode != 0 or result.stdout.strip() != expected:
            raise RuntimeError(
                "Packaged CLI smoke test failed:\n"
                f"exit={result.returncode}\nstdout={result.stdout}\nstderr={result.stderr}"
            )
        print(result.stdout.strip())

        for arguments, expected_code, required_text in (
            (["--help"], 0, "usage:"),
            (["--definitely-invalid"], 2, ""),
            (["123", "--merge", "combined.pdf"], 1, ""),
        ):
            checked = subprocess.run(
                [str(cli), *arguments],
                cwd=base,
                env=environment,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            output = checked.stdout + checked.stderr
            if checked.returncode != expected_code or required_text not in output.lower():
                raise RuntimeError(
                    f"Packaged CLI check failed for {arguments}:\n"
                    f"exit={checked.returncode}\n{output}"
                )
        print("Packaged CLI help and argument validation passed without network access.")

        _check_frozen_pdf(cli, base, environment)
        for theme in ("dark", "light"):
            settings = Path(environment["SCRIBD_CONFIG_PATH"])
            settings.parent.mkdir(parents=True, exist_ok=True)
            settings.write_text(json.dumps({"theme": theme, "language": "en"}), encoding="utf-8")
            _check_gui(gui, base, environment)
            saved = json.loads(settings.read_text(encoding="utf-8"))
            if saved.get("theme") != theme or "queue" not in saved:
                raise RuntimeError(f"Packaged GUI did not save the {theme} theme and queue.")
        _check_settings_upgrade(gui, base / "legacy")


def _check_gui(gui: Path, base: Path, environment: dict[str, str]) -> None:
    process = subprocess.Popen(
        [str(gui)],
        cwd=base,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 60
        handle = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(
                    f"Packaged GUI exited during startup with code {process.returncode}."
                )
            handle = _window_handle(process.pid)
            if handle is not None:
                break
            time.sleep(0.25)
        if handle is None:
            raise RuntimeError("The packaged GUI did not show its main window.")
        print("Packaged GUI started and displayed its main window.")
        _close_gui(process, handle)
        settings = Path(environment["SCRIBD_CONFIG_PATH"])
        if not settings.is_file():
            raise RuntimeError("The packaged GUI did not persist isolated settings.")
        print("Packaged GUI closed cleanly and saved isolated user settings.")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bundle",
        type=Path,
        default=BUNDLE_DIR,
        help="Program folder or an extracted release folder to test.",
    )
    arguments = parser.parse_args()
    smoke_test(arguments.bundle)
