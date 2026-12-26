"""Build and validate the wheel and source distribution in isolated folders."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SDIST_FILES = (
    "run.py",
    ".gitattributes",
    "Scribd Downloader.vbs",
    "requirements.txt",
    "constraints.txt",
    "ARCHITECTURE.md",
    "CONTRIBUTING.md",
    "packaging/windows/build.py",
    ".github/workflows/windows-release.yml",
    "tests/test_launcher.py",
    "tests/test_windows_packaging.py",
)


def run(command: list[str], **kwargs) -> None:
    subprocess.run(command, check=True, **kwargs)


def extract_sdist(archive: Path, destination: Path) -> Path:
    destination = destination.resolve()
    with tarfile.open(archive, "r:gz") as source:
        for member in source.getmembers():
            target = destination / member.name
            if destination not in target.resolve().parents:
                raise RuntimeError(f"Unsafe sdist member: {member.name}")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.extractfile(member) as input_file, target.open("wb") as output_file:
                    shutil.copyfileobj(input_file, output_file)
            else:
                raise RuntimeError(f"Unsupported sdist member: {member.name}")
    roots = [path for path in destination.iterdir() if path.is_dir()]
    if len(roots) != 1:
        raise RuntimeError("The sdist must contain one top-level source folder.")
    return roots[0]


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="scribd_dist_check_") as temporary:
        base = Path(temporary)
        output = base / "packages"
        run([sys.executable, "-m", "build", "--outdir", str(output), str(ROOT)], cwd=ROOT)
        wheels = list(output.glob("*.whl"))
        sdists = list(output.glob("*.tar.gz"))
        if len(wheels) != 1 or len(sdists) != 1:
            raise RuntimeError("Expected exactly one wheel and one sdist.")

        source_root = extract_sdist(sdists[0], base / "source")
        missing = [name for name in REQUIRED_SDIST_FILES if not (source_root / name).is_file()]
        if missing:
            raise RuntimeError(f"Incomplete sdist; missing: {', '.join(missing)}")
        run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
            cwd=source_root,
        )

        with zipfile.ZipFile(wheels[0]) as wheel:
            metadata_name = next(
                name for name in wheel.namelist() if name.endswith(".dist-info/METADATA")
            )
            metadata = wheel.read(metadata_name).decode("utf-8")
            if "License-Expression: AGPL-3.0-only" not in metadata:
                raise RuntimeError("Wheel SPDX license metadata is missing.")
            if not any(name.endswith(".dist-info/licenses/LICENSE") for name in wheel.namelist()):
                raise RuntimeError("Wheel license text is missing.")

        environment = base / "environment"
        run([sys.executable, "-m", "venv", "--system-site-packages", str(environment)])
        windows = sys.platform.startswith("win")
        python = environment / ("Scripts/python.exe" if windows else "bin/python")
        command = environment / (
            "Scripts/scribd-downloader.exe" if windows else "bin/scribd-downloader"
        )
        run([str(python), "-m", "pip", "install", "--no-deps", str(wheels[0])])
        run([str(command), "--version"], cwd=base)
        print("Wheel, sdist contents, extracted tests, and installed CLI validated.")


if __name__ == "__main__":
    main()
