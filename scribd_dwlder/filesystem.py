"""Destination naming, reservation and atomic publication."""

from __future__ import annotations

import html as html_mod
import os
import re
import tempfile
import threading
from collections.abc import Sequence
from pathlib import Path

from .i18n import t
from .models import (
    Cancellation,
    DownloadError,
    _check_cancel,
)

_RESERVED_WINDOWS_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(title: str, fallback: str) -> str:
    """Turn a document title into a safe file name (without extension)."""
    name = html_mod.unescape(title or "").strip()
    name = re.sub(r"(?i)\.pdf\s*$", "", name)
    name = _INVALID_FILENAME_CHARS.sub(" ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        name = fallback
    if name.split(".")[0].upper() in _RESERVED_WINDOWS_NAMES:
        name = "_" + name
    if len(name) > 120:
        name = name[:120].rstrip(" .")
    # Leave room for collision and temporary suffixes on byte-limited filesystems.
    name = name.encode("utf-8")[:200].decode("utf-8", errors="ignore").rstrip(" .")
    return name or fallback


def default_download_dir() -> str:
    """Best default output folder for this machine."""
    home = Path.home()
    for candidate in (home / "Downloads", home / "Documents"):
        try:
            if candidate.is_dir():
                return str(candidate)
        except OSError:
            pass
    return str(home)


_OUTPUT_NAME_LOCK = threading.Lock()


_ACTIVE_OUTPUT_NAMES: set[str] = set()


def _output_name_key(path: Path) -> str:
    return os.path.normcase(str(path))


def _release_output_path(path: Path) -> None:
    """Release this process's reservation for a download output path."""
    with _OUTPUT_NAME_LOCK:
        _ACTIVE_OUTPUT_NAMES.discard(_output_name_key(path))


def _unique_output_path(
    output_dir: Path,
    title: str,
    doc_id: str,
    reserved_names: set[str] | None = None,
    output_name: str | None = None,
    cancel: Cancellation | None = None,
) -> Path:
    """Pick a non-existing PDF path, reserving it for parallel downloads.

    By default the document title is used.  When ``output_name`` is given,
    that user-chosen name is sanitized and used instead.
    """
    if reserved_names is None:
        reserved_names = set()
    default_name = sanitize_filename(title, f"scribd-document-{doc_id}")
    if output_name is not None and str(output_name).strip():
        name = sanitize_filename(str(output_name), default_name)
    else:
        name = default_name
    with _OUTPUT_NAME_LOCK:
        candidate = output_dir / f"{name}.pdf"
        counter = 2
        while (
            os.path.lexists(candidate)
            or _output_name_key(candidate) in reserved_names
            or _output_name_key(candidate) in _ACTIVE_OUTPUT_NAMES
        ):
            if cancel is not None:
                _check_cancel(cancel)
            candidate = output_dir / f"{name} ({counter}).pdf"
            counter += 1
        key = _output_name_key(candidate)
        reserved_names.add(key)
        # Keep the reservation until the completed temporary PDF is published.
        # A shared set supplied by a batch cannot protect separate direct calls.
        _ACTIVE_OUTPUT_NAMES.add(key)
        return candidate


def _create_sibling_temp(output_path: Path) -> Path:
    """Exclusively create a unique temporary file beside ``output_path``."""
    fd, name = tempfile.mkstemp(
        dir=str(output_path.parent),
        prefix=".scribd-",
        suffix=".part",
    )
    os.close(fd)
    return Path(name)


def _cleanup_owned_temp(path: Path | None) -> None:
    """Remove only a temporary path created by this operation."""
    if path is None:
        return
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


def _paths_alias(first: Path, second: Path) -> bool:
    """Return whether two paths name the same file, including hard links."""
    try:
        if os.path.normcase(str(first.resolve(strict=False))) == os.path.normcase(
            str(second.resolve(strict=False))
        ):
            return True
    except (OSError, RuntimeError):
        pass
    try:
        return first.samefile(second)
    except (OSError, ValueError):
        return False


def _reject_source_aliases(
    output_path: Path,
    sources: Sequence[Path],
    temp_path: Path | None = None,
) -> None:
    """Do not let an output or its temporary file replace any source PDF."""
    targets = [output_path] if temp_path is None else [output_path, temp_path]
    if any(_paths_alias(source, target) for source in sources for target in targets):
        raise DownloadError(t("pdf.source_alias"))


def _publish_download_no_replace(temp_path: Path, final_path: Path) -> bool:
    """Atomically publish a complete download without clobbering a new file.

    A hard link gives an atomic create-if-absent operation on the same filesystem.
    Windows rename is a no-replace fallback for filesystems without hard links.
    ``False`` means another file won the destination name.
    """
    try:
        os.link(temp_path, final_path)
    except FileExistsError:
        return False
    except OSError:
        if os.name != "nt":
            raise
        try:
            os.rename(temp_path, final_path)
        except FileExistsError:
            return False
        return True
    try:
        temp_path.unlink()
    except OSError:
        # The complete final link already exists; cleanup remains best-effort.
        pass
    return True


def _check_output_dir(output_dir: str | os.PathLike) -> Path:
    out_dir = Path(output_dir).expanduser()
    try:
        out_dir = out_dir.resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise DownloadError(
            t("doc.output_error", path=out_dir, error=exc)
        ) from exc
    if not out_dir.is_dir():
        raise DownloadError(t("doc.output_not_folder", path=out_dir))
    return out_dir


def publish_replacement(part: Path, target: Path, sources: Sequence[Path]) -> None:
    """Recheck aliases immediately before replacing a user-chosen destination."""
    _reject_source_aliases(target, sources, part)
    os.replace(part, target)
