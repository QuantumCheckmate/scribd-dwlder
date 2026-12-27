"""PyInstaller single-file build for the companion command-line interface."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).resolve().parents[1]

binaries = collect_dynamic_libs("curl_cffi")
datas = collect_data_files("curl_cffi")

a = Analysis(
    [str(ROOT / "packaging" / "windows" / "cli_entry.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest", "ruff", "mypy", "coverage", "tkinter", "numpy", "cryptography", "fontTools", "yaml",
        "psutil", "lxml",
    ],
    noarchive=False,
    optimize=1,
)
forbidden = {"mypy", "coverage", "pytest", "ruff", "tkinter", "_tkinter"}
unexpected = {entry[0].split(".")[0] for entry in a.pure} & forbidden
if unexpected:
    raise RuntimeError(f"Unexpected bundled modules: {sorted(unexpected)}")
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ScribdDownloaderCLI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
