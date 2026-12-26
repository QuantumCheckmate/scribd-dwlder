"""Validate a Windows release archive and its metadata before publication."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

BUNDLE_NAME = "ScribdPDFDownloader"
REQUIRED_MEMBERS = {
    f"{BUNDLE_NAME}/ScribdPDFDownloader.exe",
    f"{BUNDLE_NAME}/ScribdDownloaderCLI.exe",
    f"{BUNDLE_NAME}/BUILD-INFO.json",
    f"{BUNDLE_NAME}/LICENSE",
    f"{BUNDLE_NAME}/THIRD_PARTY_NOTICES.md",
    f"{BUNDLE_NAME}/ARCHITECTURE.md",
    f"{BUNDLE_NAME}/native-inventory.json",
    f"{BUNDLE_NAME}/licenses/native/sources.json",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_release(directory: Path, expected_tag: str | None = None) -> str:
    metadata = json.loads((directory / "release-metadata.json").read_text(encoding="utf-8"))
    version = metadata["version"]
    tag = metadata["tag"]
    if tag != f"v{version}" or (expected_tag is not None and tag != expected_tag):
        raise RuntimeError("Release tag does not match the application version.")
    archive = directory / metadata["archive"]
    checksum = directory / metadata["checksum"]
    expected_hash = checksum.read_text(encoding="ascii").split()[0].lower()
    if sha256_file(archive) != expected_hash:
        raise RuntimeError("Release archive checksum mismatch.")

    with zipfile.ZipFile(archive) as zipped:
        corrupt = zipped.testzip()
        if corrupt is not None:
            raise RuntimeError(f"Corrupt release archive member: {corrupt}")
        names = set(zipped.namelist())
        missing = sorted(REQUIRED_MEMBERS - names)
        if missing:
            raise RuntimeError(f"Incomplete release archive: {', '.join(missing)}")
        for name in names:
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or not path.parts:
                raise RuntimeError(f"Unsafe release archive member: {name}")
            if path.parts[0] != BUNDLE_NAME:
                raise RuntimeError(f"Unexpected top-level archive member: {name}")
        build_info = json.loads(
            zipped.read(f"{BUNDLE_NAME}/BUILD-INFO.json").decode("utf-8")
        )
    if build_info.get("version") != version:
        raise RuntimeError("Bundle and release versions do not match.")
    return version


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--tag")
    arguments = parser.parse_args()
    version = validate_release(arguments.directory, arguments.tag)
    print(f"Validated release archive for v{version}.")


if __name__ == "__main__":
    main()
