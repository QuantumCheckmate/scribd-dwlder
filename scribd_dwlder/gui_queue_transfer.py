"""Versioned queue lists for GUI import and export without filesystem access.

The order of the JSON rows is significant. A transfer carries proposed inputs
for new pending tasks. It cannot carry settings, task IDs or recovery state.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from io import BytesIO
from typing import Literal, NoReturn, Protocol

from .filesystem import sanitize_filename
from .models import DownloadError
from .parsing import normalize_scribd_url

QUEUE_TRANSFER_FORMAT = "scribd-dwlder-queue"
QUEUE_TRANSFER_VERSION = 1
MAX_QUEUE_TRANSFER_BYTES = 4 * 1024 * 1024
MAX_QUEUE_TRANSFER_ROWS = 10_000
MAX_TRANSFER_URL_CHARS = 4096
MAX_TRANSFER_DIRECTORY_CHARS = 4096
MAX_TRANSFER_NAME_CHARS = 120
MAX_TRANSFER_NAME_BYTES = 200

_HEADER = (
    f'{{"format":"{QUEUE_TRANSFER_FORMAT}","version":{QUEUE_TRANSFER_VERSION},"rows":[\n'
).encode("ascii")
_FOOTER = b"\n]}\n"
_ROW_KEYS = {"url", "custom_dir", "custom_name"}
_JSON_MARKER = re.compile(r'["\\{}\[\]]')
_MAX_JSON_DEPTH = 16
_UNSAFE_TEXT = re.compile(
    r"[\x00-\x1f\x7f-\x9f\ud800-\udfff\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069]"
)
_INVALID_NAME_CHARS = re.compile(r'[<>:"/\\|?*]')
_WINDOWS_DEVICE_NAME = re.compile(
    r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])", re.I,
)

TransferErrorCode = Literal[
    "too_large", "too_many_rows", "invalid_json", "invalid_format", "unsupported_version",
    "invalid_row", "invalid_url", "invalid_directory", "invalid_name",
]
TransferConflict = Literal["existing", "duplicate"]


class QueueTransferError(ValueError):
    """An error with a stable reason and optional one-based row for the UI."""

    def __init__(self, code: TransferErrorCode, *, row_number: int | None = None) -> None:
        self.code = code
        self.row_number = row_number
        location = "queue transfer" if row_number is None else f"queue transfer row {row_number}"
        super().__init__(f"{location} ({code})")


class _TransferSource(Protocol):
    @property
    def url(self) -> str: ...

    @property
    def custom_dir(self) -> str | None: ...

    @property
    def custom_name(self) -> str | None: ...


@dataclass(frozen=True)
class QueueTransferEntry:
    """Decoded transfer data, with an untrusted directory suggestion."""

    url: str
    document_id: str
    custom_dir: str | None = None
    custom_name: str | None = None

    def pending_fields(
        self, *, use_imported_directory: bool = False,
    ) -> tuple[str, str | None, str | None]:
        """Return arguments for QueueState.add after confirmation in the UI."""
        return self.url, self.custom_dir if use_imported_directory else None, self.custom_name


@dataclass(frozen=True)
class QueueTransferRow:
    row_number: int
    entry: QueueTransferEntry
    conflict: TransferConflict | None


def _valid_text(value: str, max_chars: int) -> bool:
    return len(value) <= max_chars and bool(value.strip()) and _UNSAFE_TEXT.search(value) is None


def _is_device_name(name: str) -> bool:
    return _WINDOWS_DEVICE_NAME.fullmatch(name.partition(".")[0].rstrip()) is not None


def _valid_name(name: str) -> bool:
    if (
        not _valid_text(name, MAX_TRANSFER_NAME_CHARS)
        or len(name.encode("utf-8")) > MAX_TRANSFER_NAME_BYTES
        or _INVALID_NAME_CHARS.search(name) is not None
        or name != name.strip(" .")
        or _is_device_name(name)
    ):
        return False
    # The downloader applies its normal filename rules on use, including
    # HTML entity decoding. Keep the literal override for export/preview.
    effective = sanitize_filename(name, "")
    return _valid_text(effective, MAX_TRANSFER_NAME_CHARS) and not _is_device_name(effective)


def _validated_entry(
    url: object, directory: object, name: object, *, row_number: int,
) -> QueueTransferEntry:
    if not isinstance(url, str) or not _valid_text(url, MAX_TRANSFER_URL_CHARS):
        raise QueueTransferError("invalid_url", row_number=row_number)
    try:
        normalized, document_id = normalize_scribd_url(url)
        # Normalization can expose trailing quotes when it drops a query or
        # fragment. Make the value stable for the next encode/decode pass.
        normalized, document_id = normalize_scribd_url(normalized)
    except DownloadError:
        raise QueueTransferError("invalid_url", row_number=row_number) from None
    if len(normalized) > MAX_TRANSFER_URL_CHARS or any(c in normalized for c in '\\<>"'):
        raise QueueTransferError("invalid_url", row_number=row_number)

    if directory is not None:
        if not isinstance(directory, str) or not _valid_text(directory, MAX_TRANSFER_DIRECTORY_CHARS):
            raise QueueTransferError("invalid_directory", row_number=row_number)
        # Reject Windows device namespaces lexically on all platforms. Keep
        # ordinary UNC, relative and absolute directories as opaque text.
        if directory.lstrip().replace("\\", "/").startswith(("//?/", "//./", "/??/")):
            raise QueueTransferError("invalid_directory", row_number=row_number)

    if name is not None and (not isinstance(name, str) or not _valid_name(name)):
        raise QueueTransferError("invalid_name", row_number=row_number)
    return QueueTransferEntry(normalized, document_id, directory, name)


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise QueueTransferError("invalid_json")
        result[key] = value
    return result


def _version_number(value: str) -> int:
    # Only the version field can hold an integer. Bound conversion even on
    # Python versions without a builtin integer string limit.
    return int(value) if len(value) <= 9 else -1


def _invalid_number(_value: str) -> NoReturn:
    raise QueueTransferError("invalid_json")


def _check_json_depth(document: str) -> None:
    # The transfer schema needs only three levels. Bound nesting before the
    # decoder so rejection is independent of the interpreter's recursion limit.
    depth = position = 0
    quoted = False
    while match := _JSON_MARKER.search(document, position):
        marker = match[0]
        position = match.end()
        if marker == '"':
            quoted = not quoted
        elif quoted:
            position += marker == "\\"
        elif marker in "[{":
            depth += 1
            if depth > _MAX_JSON_DEPTH:
                raise QueueTransferError("invalid_json")
        else:
            depth -= 1


def decode_queue_transfer(data: bytes) -> tuple[QueueTransferEntry, ...]:
    """Decode a bounded UTF-8 document, failing the entire file on invalid data.

    Callers reading a file should cap the read at MAX_QUEUE_TRANSFER_BYTES + 1
    and use the returned entries only for review until the user confirms.
    """
    if len(data) > MAX_QUEUE_TRANSFER_BYTES:
        raise QueueTransferError("too_large")
    try:
        source = data.decode("utf-8-sig")
        _check_json_depth(source)
        document = json.loads(
            source, object_pairs_hook=_unique_keys,
            parse_int=_version_number, parse_float=_invalid_number, parse_constant=_invalid_number,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise QueueTransferError("invalid_json") from None
    if not isinstance(document, dict) or document.get("format") != QUEUE_TRANSFER_FORMAT:
        raise QueueTransferError("invalid_format")
    version = document.get("version")
    if type(version) is not int or version != QUEUE_TRANSFER_VERSION:
        raise QueueTransferError("unsupported_version")
    if document.keys() != {"format", "version", "rows"} or not isinstance(document["rows"], list):
        raise QueueTransferError("invalid_format")
    rows = document["rows"]
    if len(rows) > MAX_QUEUE_TRANSFER_ROWS:
        raise QueueTransferError("too_many_rows")

    entries = []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or "url" not in row or not row.keys() <= _ROW_KEYS:
            raise QueueTransferError("invalid_row", row_number=index)
        entries.append(_validated_entry(
            row["url"], row.get("custom_dir"), row.get("custom_name"), row_number=index,
        ))
    return tuple(entries)


def encode_queue_transfer(sources: Iterable[_TransferSource]) -> bytes:
    """Encode ordered task inputs, ignoring any runtime or settings attributes."""
    with BytesIO() as buffer:
        buffer.write(_HEADER)
        for index, source in enumerate(sources, 1):
            if index > MAX_QUEUE_TRANSFER_ROWS:
                raise QueueTransferError("too_many_rows")
            entry = _validated_entry(source.url, source.custom_dir, source.custom_name, row_number=index)
            row = json.dumps(
                {"url": entry.url, "custom_dir": entry.custom_dir, "custom_name": entry.custom_name},
                ensure_ascii=False, separators=(",", ":"),
            ).encode("utf-8")
            separator = b",\n" if index > 1 else b""
            if buffer.tell() + len(separator) + len(row) + len(_FOOTER) > MAX_QUEUE_TRANSFER_BYTES:
                raise QueueTransferError("too_large")
            buffer.write(separator)
            buffer.write(row)
        buffer.write(_FOOTER)
        return buffer.getvalue()


def preview_queue_transfer(
    entries: Iterable[QueueTransferEntry], *, existing_document_ids: Iterable[str] = (),
) -> tuple[QueueTransferRow, ...]:
    """Annotate decoded rows in file order, keeping the first new document ID.

    Supply IDs from both the main queue and staged rows. Recheck current IDs
    immediately before applying a preview if the queue can change meanwhile.
    """
    existing = set(existing_document_ids)
    seen: set[str] = set()
    rows = []
    for index, entry in enumerate(entries, 1):
        conflict: TransferConflict | None = None
        if entry.document_id in existing:
            conflict = "existing"
        elif entry.document_id in seen:
            conflict = "duplicate"
        seen.add(entry.document_id)
        rows.append(QueueTransferRow(index, entry, conflict))
    return tuple(rows)
