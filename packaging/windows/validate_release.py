"""Validate a Windows release archive and its metadata before publication."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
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


def _verify_inventory(zipped: zipfile.ZipFile, names: set[str]) -> None:
    prefix = BUNDLE_NAME + "/"
    native = {name[len(prefix):] for name in names if name.lower().endswith((".exe", ".dll", ".pyd"))}
    if not any(re.fullmatch(r"_internal/python3\d+\.dll", path, re.I) for path in native):
        raise RuntimeError("Missing embedded Python runtime")
    inventory = json.loads(zipped.read(prefix + "native-inventory.json"))
    if len(inventory) != len(native) or {item["path"] for item in inventory} != native:
        raise RuntimeError("Native inventory does not match archive contents")
    for item in inventory:
        info = zipped.getinfo(prefix + item["path"])
        digest = hashlib.sha256()
        with zipped.open(info) as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != item["sha256"] or info.file_size != item["size"]:
            raise RuntimeError(f"Native inventory mismatch: {info.filename}")


def _verify_notices(zipped: zipfile.ZipFile, build_info: dict) -> None:
    prefix = f"{BUNDLE_NAME}/licenses/native/"
    manifest = zipped.read(prefix + "sources.json")
    reviewed = Path(__file__).with_name("notices") / "sources.json"
    if manifest != reviewed.read_bytes() or (
        hashlib.sha256(manifest).hexdigest() != build_info.get("native_notice_sources_sha256")
    ):
        raise RuntimeError("Native notice manifest differs from the reviewed source")
    for name, source in json.loads(manifest).items():
        try:
            payload = zipped.read(prefix + name)
        except KeyError as exc:
            raise RuntimeError(f"Missing native notice: {name}") from exc
        if hashlib.sha256(payload).hexdigest() != source["sha256"]:
            raise RuntimeError(f"Native notice hash mismatch: {name}")


def validate_release(
    directory: Path, expected_tag: str | None = None, expected_revision: str | None = None
) -> str:
    metadata = json.loads((directory / "release-metadata.json").read_text(encoding="utf-8"))
    version = metadata["version"]
    tag = metadata["tag"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or tag != f"v{version}" or (expected_tag is not None and tag != expected_tag):
        raise RuntimeError("Release tag does not match the application version.")
    archive = directory / f"{BUNDLE_NAME}-{tag}-Windows-x64.zip"
    checksum = directory / (archive.name + ".sha256")
    if metadata["archive"] != archive.name or metadata["checksum"] != checksum.name:
        raise RuntimeError("Unexpected release filenames")
    if checksum.read_text(encoding="ascii").split() != [sha256_file(archive), archive.name]:
        raise RuntimeError("Release archive checksum mismatch.")

    with zipfile.ZipFile(archive) as zipped:
        corrupt = zipped.testzip()
        if corrupt is not None:
            raise RuntimeError(f"Corrupt release archive member: {corrupt}")
        names = set(zipped.namelist())
        if len(names) != len(zipped.infolist()):
            raise RuntimeError("Duplicate archive member")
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
        if expected_revision and build_info.get("source_revision") != expected_revision:
            raise RuntimeError("Source revision does not match checkout")
        _verify_inventory(zipped, names)
        _verify_notices(zipped, build_info)
    if build_info.get("version") != version:
        raise RuntimeError("Bundle and release versions do not match.")
    return version


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--tag")
    parser.add_argument("--revision")
    arguments = parser.parse_args()
    version = validate_release(arguments.directory, arguments.tag, arguments.revision)
    print(f"Validated release archive for v{version}.")


if __name__ == "__main__":
    main()
