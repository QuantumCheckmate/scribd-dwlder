"""Smoke-test the packaged Windows CLI and GUI without network access."""

from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from scribd_dwlder import __version__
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
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)
        raise RuntimeError("The packaged GUI did not close after WM_CLOSE.")
    if process.returncode != 0:
        raise RuntimeError(f"Packaged GUI exited with code {process.returncode}.")


def smoke_test(bundle_dir: Path = BUNDLE_DIR) -> None:
    cli = bundle_dir / "ScribdDownloaderCLI.exe"
    gui = bundle_dir / "ScribdPDFDownloader.exe"
    if not sys.platform.startswith("win"):
        raise RuntimeError("Packaged Windows smoke tests require Windows.")
    for executable in (cli, gui):
        if not executable.is_file():
            raise RuntimeError(f"Packaged executable not found: {executable}")

    with tempfile.TemporaryDirectory(prefix="scribd_package_smoke_") as temporary:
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
        expected = f"{APP_NAME} {__version__}"
        if result.returncode != 0 or expected not in result.stdout:
            raise RuntimeError(
                "Packaged CLI smoke test failed:\n"
                f"exit={result.returncode}\nstdout={result.stdout}\nstderr={result.stderr}"
            )
        print(result.stdout.strip())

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
