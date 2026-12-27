"""Build and validate the wheel and source distribution in isolated folders."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SDIST_FILES = (
    "LICENSE",
    "pyproject.toml",
    "MANIFEST.in",
    "run.py",
    ".gitattributes",
    "Scribd Downloader.vbs",
    "requirements.txt",
    "constraints.txt",
    "ARCHITECTURE.md",
    "CONTRIBUTING.md",
    "docs/RELEASING.md",
    "packaging/windows/build.py",
    ".github/workflows/windows-release.yml",
    "tests/test_launcher.py",
    "tests/test_windows_packaging.py",
    "packaging/windows/requirements-release.lock",
    "packaging/windows/THIRD_PARTY_NOTICES.md",
    "packaging/windows/gui.spec",
    "packaging/windows/cli.spec",
    "packaging/windows/notices/sources.json",
)


def members(*patterns: str) -> set[str]:
    return {path.relative_to(ROOT).as_posix() for pattern in patterns
            for path in ROOT.glob(pattern) if path.is_file()}


def check_members(label: str, actual: set[str], required: set[str]) -> None:
    if missing := sorted(required - actual):
        raise RuntimeError(f"Incomplete {label}, missing {', '.join(missing)}")


INSTALLED_CHECK = """
import importlib
import importlib.metadata
import sys
from pathlib import Path
import scribd_dwlder as package

for name in sys.argv[1:]:
    module = importlib.import_module(name)
    if not Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError(f"Unexpected import location for {name}: {module.__file__}")
assert package.__version__ == importlib.metadata.version("scribd-pdf-downloader")
assert callable(package.download_documents)
print(package.APP_NAME, package.__version__)
"""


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
    with tempfile.TemporaryDirectory(prefix="scribd dist \u00e9 ") as temporary:
        base = Path(temporary)
        output = base / "packages"
        run([sys.executable, "-m", "build", "--outdir", str(output), str(ROOT)], cwd=ROOT)
        wheels = list(output.glob("*.whl"))
        sdists = list(output.glob("*.tar.gz"))
        if len(wheels) != 1 or len(sdists) != 1:
            raise RuntimeError("Expected exactly one wheel and one sdist.")

        source_root = extract_sdist(sdists[0], base / "source")
        modules = members("scribd_dwlder/**/*.py")
        required = set(REQUIRED_SDIST_FILES) | modules | members(
            "packaging/**/*.py", "packaging/windows/notices/**/*", "tests/**/*.py",
            ".github/workflows/*.yml",
        )
        check_members("sdist", {p.relative_to(source_root).as_posix()
                               for p in source_root.rglob("*") if p.is_file()}, required)
        run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
            cwd=source_root,
        )

        with zipfile.ZipFile(wheels[0]) as wheel:
            check_members("wheel", set(wheel.namelist()), modules)
            if any(name.startswith(("tests/", "packaging/", ".github/")) for name in wheel.namelist()):
                raise RuntimeError("Development files in runtime wheel")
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
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        run([str(python), "-I", "-m", "pip", "install", "--ignore-installed", "--no-deps",
             str(wheels[0])], cwd=base, env=env)
        names = sorted(name[:-3].replace("/", ".").removesuffix(".__init__")
                       for name in modules if not name.endswith("/__main__.py"))

        def output_of(*args: str) -> str:
            return subprocess.check_output(args, cwd=base, env=env, text=True).strip()

        expected = output_of(str(python), "-I", "-c", INSTALLED_CHECK, *names)
        for invocation in ([str(command)], [str(python), "-I", "-m", "scribd_dwlder"]):
            version = output_of(*invocation, "--version")
            if version != expected:
                raise RuntimeError(f"Expected {expected}, got {version}")
        print(f"{expected} validated in sdist, wheel, installed modules and CLI.")


if __name__ == "__main__":
    main()
