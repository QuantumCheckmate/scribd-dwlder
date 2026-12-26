"""Build and archive the Windows GUI and CLI distribution.

Run from any directory with the build dependencies installed:
    python packaging/windows/build.py
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from importlib import metadata
from pathlib import Path

from scribd_dwlder import __version__

ROOT = Path(__file__).resolve().parents[2]
WINDOWS_DIR = ROOT / "packaging" / "windows"
DIST_DIR = ROOT / "dist" / "windows"
BUNDLE_NAME = "ScribdPDFDownloader"
BUNDLE_DIR = DIST_DIR / BUNDLE_NAME
GUI_EXECUTABLE = f"{BUNDLE_NAME}.exe"
CLI_EXECUTABLE = "ScribdDownloaderCLI.exe"
SOURCE_URL = "https://github.com/QuantumCheckmate/scribd-dwlder"
RUNTIME_DISTRIBUTIONS = (
    "curl-cffi",
    "PyMuPDF",
    "requests",
    "pillow",
    "certifi",
    "cffi",
    "charset-normalizer",
    "idna",
    "pycparser",
    "urllib3",
    "typing-extensions",
    "pyinstaller",
    "numpy",
    "lxml",
    "cryptography",
    "psutil",
    "setuptools",
)
OPTIONAL_RUNTIME_DISTRIBUTIONS = {
    "typing-extensions",
    "numpy",
    "lxml",
    "cryptography",
    "psutil",
}


def release_stem(version: str = __version__) -> str:
    return f"ScribdPDFDownloader-v{version}-Windows-x64"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_bundle(bundle_dir: Path) -> None:
    required = (
        GUI_EXECUTABLE,
        CLI_EXECUTABLE,
        "_internal",
        "README-Windows.txt",
        "ARCHITECTURE.md",
        "THIRD_PARTY_NOTICES.md",
        "LICENSE",
        "BUILD-INFO.json",
    )
    missing = [name for name in required if not (bundle_dir / name).exists()]
    if missing:
        raise RuntimeError(
            f"Incomplete Windows bundle; missing: {', '.join(missing)}"
        )


def create_release_archive(
    bundle_dir: Path, output_dir: Path, version: str = __version__
) -> tuple[Path, Path]:
    """Create a ZIP with one top-level folder and its detached checksum."""
    validate_bundle(bundle_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    archive = output_dir / f"{release_stem(version)}.zip"
    checksum = output_dir / f"{archive.name}.sha256"
    with tempfile.NamedTemporaryFile(
        dir=output_dir, suffix=".zip", delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with zipfile.ZipFile(
            temporary_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9
        ) as zipped:
            for path in sorted(bundle_dir.rglob("*")):
                if path.is_file():
                    relative = path.relative_to(bundle_dir)
                    zipped.write(path, Path(bundle_dir.name) / relative)
        os.replace(temporary_path, archive)
    finally:
        temporary_path.unlink(missing_ok=True)
    checksum.write_text(
        f"{sha256_file(archive)}  {archive.name}\n", encoding="ascii"
    )
    return archive, checksum


def _run_pyinstaller(spec: Path, work_name: str) -> None:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            str(DIST_DIR),
            "--workpath",
            str(ROOT / "build" / "windows" / work_name),
            str(spec),
        ],
        cwd=ROOT,
        check=True,
    )


def _copy_license_file(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / source.name
    counter = 2
    while target.exists():
        target = destination / f"{source.stem}-{counter}{source.suffix}"
        counter += 1
    shutil.copyfile(source, target)


def _copy_distribution_licenses(licenses_dir: Path) -> None:
    for distribution_name in RUNTIME_DISTRIBUTIONS:
        try:
            distribution = metadata.distribution(distribution_name)
        except metadata.PackageNotFoundError:
            if distribution_name in OPTIONAL_RUNTIME_DISTRIBUTIONS:
                continue
            raise
        destination = licenses_dir / distribution.metadata["Name"]
        for item in distribution.files or ():
            parts = tuple(part.lower() for part in item.parts)
            name = item.name.upper()
            is_license = name.startswith(("LICENSE", "COPYING", "NOTICE"))
            in_license_dir = "licenses" in parts or "license" in parts
            if not (is_license or in_license_dir):
                continue
            source = Path(distribution.locate_file(item))
            if source.is_file() and source.stat().st_size <= 2 * 1024 * 1024:
                _copy_license_file(source, destination)


def _copy_interpreter_licenses(licenses_dir: Path) -> None:
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        _copy_license_file(python_license, licenses_dir / "Python")
    tcl_root = Path(sys.base_prefix) / "tcl"
    for runtime in ("tcl8.6", "tk8.6"):
        source = tcl_root / runtime / "license.terms"
        if source.is_file():
            _copy_license_file(source, licenses_dir / runtime)


def _source_revision() -> str:
    revision = os.environ.get("GITHUB_SHA", "").strip()
    if revision:
        return revision
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return result.stdout.strip()


def _copy_distribution_documents(bundle_dir: Path) -> None:
    for name in ("README.md", "LICENSE", "CONTRIBUTING.md", "ARCHITECTURE.md"):
        shutil.copy2(ROOT / name, bundle_dir / name)
    for name in ("README-Windows.txt", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(WINDOWS_DIR / name, bundle_dir / name)
    build_info = {
        "application": "Scribd PDF Downloader",
        "version": __version__,
        "source_repository": SOURCE_URL,
        "source_revision": _source_revision(),
        "python": platform.python_version(),
        "architecture": "x64",
    }
    (bundle_dir / "BUILD-INFO.json").write_text(
        json.dumps(build_info, indent=2) + "\n", encoding="utf-8"
    )
    licenses_dir = bundle_dir / "licenses"
    _copy_distribution_licenses(licenses_dir)
    _copy_interpreter_licenses(licenses_dir)


def build() -> tuple[Path, Path]:
    if not sys.platform.startswith("win"):
        raise RuntimeError("The Windows package must be built on Windows.")
    if struct.calcsize("P") * 8 != 64 or platform.machine().lower() not in {
        "amd64",
        "x86_64",
    }:
        raise RuntimeError("The Windows-x64 package requires 64-bit AMD64 Python.")

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    if BUNDLE_DIR.exists():
        shutil.rmtree(BUNDLE_DIR)
    (DIST_DIR / CLI_EXECUTABLE).unlink(missing_ok=True)

    _run_pyinstaller(WINDOWS_DIR / "gui.spec", "gui")
    _run_pyinstaller(WINDOWS_DIR / "cli.spec", "cli")
    shutil.move(str(DIST_DIR / CLI_EXECUTABLE), str(BUNDLE_DIR / CLI_EXECUTABLE))
    _copy_distribution_documents(BUNDLE_DIR)
    validate_bundle(BUNDLE_DIR)

    archive, checksum = create_release_archive(BUNDLE_DIR, DIST_DIR)
    shutil.copy2(WINDOWS_DIR / "RELEASE_NOTES.md", DIST_DIR / "RELEASE_NOTES.md")
    release_info = {
        "version": __version__,
        "tag": f"v{__version__}",
        "archive": archive.name,
        "checksum": checksum.name,
    }
    (DIST_DIR / "release-metadata.json").write_text(
        json.dumps(release_info, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Windows bundle: {BUNDLE_DIR}")
    print(f"Release archive: {archive}")
    print(f"SHA-256: {sha256_file(archive)}")
    return archive, checksum


if __name__ == "__main__":
    build()
