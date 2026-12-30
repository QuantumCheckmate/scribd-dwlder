from __future__ import annotations

import builtins
import json
import os
from itertools import repeat
from pathlib import Path

import pytest

from scribd_dwlder.gui_queue_transfer import (
    MAX_QUEUE_TRANSFER_BYTES,
    MAX_QUEUE_TRANSFER_ROWS,
    MAX_TRANSFER_DIRECTORY_CHARS,
    MAX_TRANSFER_NAME_BYTES,
    MAX_TRANSFER_NAME_CHARS,
    MAX_TRANSFER_URL_CHARS,
    QUEUE_TRANSFER_FORMAT,
    QUEUE_TRANSFER_VERSION,
    QueueTransferEntry,
    QueueTransferError,
    decode_queue_transfer,
    encode_queue_transfer,
    preview_queue_transfer,
)
from scribd_dwlder.gui_state import QueueState, QueueTask


def _transfer(*rows: object, **overrides: object) -> bytes:
    envelope = {
        "format": QUEUE_TRANSFER_FORMAT,
        "version": QUEUE_TRANSFER_VERSION,
        "rows": rows,
        **overrides,
    }
    return json.dumps(envelope).encode("utf-8")


def test_round_trip_preserves_order_and_only_the_transfer_fields() -> None:
    ready = QueueTask(30, "https://fr.scribd.com/document/900/Guide", r"Z:\équipe", "Résumé 漢字")
    saved = QueueTask(
        12, "http://scribd.com/read/123/Examples?secret=yes#view", "/home/guide files",
        status="Done", progress=100, result_path=Path("private.pdf"), page_count=10,
        size_mb=1.2, error="private log", message="private detail",
    )
    failed = QueueTask(2, "567", custom_name="Sons &amp; filles", status="Failed")

    encoded = encode_queue_transfer(task for task in (ready, saved, failed))
    entries = decode_queue_transfer(b"\xef\xbb\xbf" + encoded)
    assert entries == (
        QueueTransferEntry(ready.url, "900", ready.custom_dir, ready.custom_name),
        QueueTransferEntry("https://www.scribd.com/read/123/Examples", "123", saved.custom_dir),
        QueueTransferEntry("https://www.scribd.com/document/567", "567", None, failed.custom_name),
    )
    assert encode_queue_transfer(entries) == encoded
    assert json.loads(encoded) == {
        "format": QUEUE_TRANSFER_FORMAT,
        "version": 1,
        "rows": [
            {"url": row.url, "custom_dir": row.custom_dir, "custom_name": row.custom_name}
            for row in entries
        ],
    }


def test_empty_transfer_and_omitted_overrides() -> None:
    assert decode_queue_transfer(encode_queue_transfer(())) == ()
    assert decode_queue_transfer(_transfer({"url": "123"})) == (
        QueueTransferEntry("https://www.scribd.com/document/123", "123"),
    )


def test_exact_field_limits_and_url_normalization() -> None:
    prefix = "https://www.scribd.com/document/123/"
    fields = {
        "url": prefix + "x" * (MAX_TRANSFER_URL_CHARS - len(prefix)),
        "custom_dir": "/" + "x" * (MAX_TRANSFER_DIRECTORY_CHARS - 1),
        "custom_name": "é" * 80 + "a" * (MAX_TRANSFER_NAME_CHARS - 80),
    }
    (entry,) = decode_queue_transfer(_transfer(fields))
    assert entry.pending_fields(use_imported_directory=True) == tuple(fields.values())
    assert decode_queue_transfer(encode_queue_transfer([entry])) == (entry,)

    (quoted,) = decode_queue_transfer(_transfer({"url": prefix + "slug'?tracking=one"}))
    assert quoted.url == prefix + "slug"
    assert decode_queue_transfer(encode_queue_transfer([quoted])) == (quoted,)


def test_preview_marks_conflicts_in_canonical_transfer_order() -> None:
    entries = decode_queue_transfer(_transfer(
        {"url": "900"}, {"url": "800", "custom_name": "Keep me"},
        {"url": "https://es.scribd.com/read/800/Some-slug", "custom_name": "Duplicate"},
        {"url": "https://www.scribd.com/embeds/900"}, {"url": "100"},
    ))
    ids = {"900"}
    preview = preview_queue_transfer(entries, existing_document_ids=ids)
    assert [row.row_number for row in preview] == [1, 2, 3, 4, 5]
    assert [row.entry for row in preview] == list(entries)
    assert [row.conflict for row in preview] == ["existing", None, "duplicate", "existing", None]
    assert ids == {"900"}
    refreshed = preview_queue_transfer(entries, existing_document_ids=ids | {"800"})
    assert [row.conflict for row in refreshed] == ["existing", "existing", "existing", "existing", None]


def test_directory_suggestions_are_inert_and_tasks_start_pending(monkeypatch) -> None:
    directories = (r"\\unreachable\share\folder", r"Z:\other-machine", "~/Downloads", "../relative")
    document = _transfer(*(
        {"url": str(901 + index), "custom_dir": path, "custom_name": "Example"}
        for index, path in enumerate(directories)
    ))
    queue = QueueState(next_task_id=40)

    def unexpected_io(*_args, **_kwargs):
        pytest.fail("Transfer accessed the filesystem")

    with monkeypatch.context() as isolated:
        isolated.setattr(builtins, "open", unexpected_io)
        for method in ("open", "stat", "resolve", "expanduser", "mkdir", "is_dir", "is_file"):
            isolated.setattr(Path, method, unexpected_io)
        for method in ("stat", "lstat", "getcwd", "mkdir", "scandir", "readlink", "open"):
            isolated.setattr(os, method, unexpected_io)
        entries = decode_queue_transfer(document)
        assert decode_queue_transfer(encode_queue_transfer(entries)) == entries
        assert [row.entry.custom_dir for row in preview_queue_transfer(entries)] == list(directories)
        assert queue.tasks == []
        for index, entry in enumerate(entries):
            # Controller applies the reviewed options by explicitly calling add.
            queue.add(*entry.pending_fields(use_imported_directory=index == 0))

    assert [task.id for task in queue.tasks] == [40, 41, 42, 43]
    assert [task.custom_dir for task in queue.tasks] == [directories[0], None, None, None]
    assert all(task.status == "Pending" and task.result_path is None for task in queue.tasks)
    assert all(task.progress == 0 and task.custom_name == "Example" for task in queue.tasks)


@pytest.mark.parametrize(("data", "code"), [
    (b"\xff", "invalid_json"),
    (b"{", "invalid_json"),
    (b"{} {}", "invalid_json"),
    (b"[" * 10_000 + b"]" * 10_000, "invalid_json"),
    (b'{"rows":' + b"[" * 16 + b"]" * 16 + b"}", "invalid_json"),
    (b'{"version":1,"version":2}', "invalid_json"),
    (_transfer({"url": "123"}).replace(b'"url": "123"', b'"url":"123","url":"456"'), "invalid_json"),
    (_transfer().replace(b'"version": 1', b'"version": NaN'), "invalid_json"),
    (_transfer().replace(b'"version": 1', b'"version": ' + b"9" * 5000), "unsupported_version"),
    (_transfer(version=True), "unsupported_version"),
    (_transfer(version="1"), "unsupported_version"),
    (_transfer(version=2), "unsupported_version"),
    (_transfer(version=1.0), "invalid_json"),
    (_transfer(rows={}), "invalid_format"),
    (_transfer(format="other-queue"), "invalid_format"),
    (_transfer(autostart=True), "invalid_format"),
    (b"[]", "invalid_format"),
])
def test_rejects_invalid_document(data, code) -> None:
    with pytest.raises(QueueTransferError) as exc:
        decode_queue_transfer(data)
    assert (exc.value.code, exc.value.row_number) == (code, None)


def test_folder_text_does_not_count_toward_nesting() -> None:
    folder = 'C:\\Folder\\' + '[' * 20 + '"' + '{' * 20
    [entry] = decode_queue_transfer(_transfer({"url": "123", "custom_dir": folder}))
    assert entry.custom_dir == folder


@pytest.mark.parametrize(("row", "code"), [
    (False, "invalid_row"),
    ({}, "invalid_row"),
    ({"url": "123", "id": 9}, "invalid_row"),
    ({"url": "123", "status": "Running"}, "invalid_row"),
    ({"url": "123", "result_path": "private.pdf"}, "invalid_row"),
    ({"url": "123", "autostart": True}, "invalid_row"),
    ({"url": 123}, "invalid_url"),
    ({"url": "https://scribd.com.example.org/document/123"}, "invalid_url"),
    ({"url": "https://scribd.com@example.org/document/123"}, "invalid_url"),
    ({"url": "https://www.scribd.com/document/123/with\\separator"}, "invalid_url"),
    ({"url": "123\n456"}, "invalid_url"),
    ({"url": "123\ud800"}, "invalid_url"),
    ({"url": "1" * MAX_TRANSFER_URL_CHARS}, "invalid_url"),
    ({"url": "123", "custom_dir": []}, "invalid_directory"),
    ({"url": "123", "custom_dir": " "}, "invalid_directory"),
    ({"url": "123", "custom_dir": "wrong\u0000folder"}, "invalid_directory"),
    ({"url": "123", "custom_dir": "wrong\u202efolder"}, "invalid_directory"),
    ({"url": "123", "custom_dir": r"\\?\GLOBALROOT\Device"}, "invalid_directory"),
    ({"url": "123", "custom_dir": "//./PhysicalDrive0"}, "invalid_directory"),
    ({"url": "123", "custom_dir": "x" * (MAX_TRANSFER_DIRECTORY_CHARS + 1)}, "invalid_directory"),
    ({"url": "123", "custom_name": True}, "invalid_name"),
    ({"url": "123", "custom_name": "../elsewhere"}, "invalid_name"),
    ({"url": "123", "custom_name": "COM¹.pdf"}, "invalid_name"),
    ({"url": "123", "custom_name": "CONOUT$"}, "invalid_name"),
    ({"url": "123", "custom_name": "CONIN&#36;"}, "invalid_name"),
    ({"url": "123", "custom_name": "&#46;pdf"}, "invalid_name"),
    ({"url": "123", "custom_name": "dot."}, "invalid_name"),
    ({"url": "123", "custom_name": "a" * (MAX_TRANSFER_NAME_CHARS + 1)}, "invalid_name"),
    ({"url": "123", "custom_name": "é" * (MAX_TRANSFER_NAME_BYTES // 2 + 1)}, "invalid_name"),
])
def test_rejects_entire_file_and_reports_one_based_row(row, code) -> None:
    with pytest.raises(QueueTransferError) as exc:
        decode_queue_transfer(_transfer({"url": "401"}, row))
    assert (exc.value.code, exc.value.row_number) == (code, 2)
    assert str(exc.value) == f"queue transfer row 2 ({code})"


def test_export_validates_source_rows() -> None:
    with pytest.raises(QueueTransferError) as exc:
        encode_queue_transfer([QueueTask(1, "123"), QueueTask(2, "456", custom_name="invalid/name")])
    assert (exc.value.code, exc.value.row_number) == ("invalid_name", 2)


def test_byte_limit_on_input_and_output() -> None:
    empty = encode_queue_transfer(())
    maximum = empty.ljust(MAX_QUEUE_TRANSFER_BYTES, b" ")
    assert decode_queue_transfer(maximum) == ()
    with pytest.raises(QueueTransferError) as exc:
        decode_queue_transfer(maximum + b" ")
    assert exc.value.code == "too_large"

    large = QueueTask(1, "123", "/" + "é" * (MAX_TRANSFER_DIRECTORY_CHARS - 1))
    with pytest.raises(QueueTransferError) as exc:
        encode_queue_transfer(repeat(large, MAX_QUEUE_TRANSFER_ROWS))
    assert exc.value.code == "too_large"


def test_row_limit_on_input_and_output() -> None:
    task = QueueTask(1, "123")
    encoded = encode_queue_transfer(repeat(task, MAX_QUEUE_TRANSFER_ROWS))
    assert len(decode_queue_transfer(encoded)) == MAX_QUEUE_TRANSFER_ROWS
    with pytest.raises(QueueTransferError) as exc:
        encode_queue_transfer(repeat(task, MAX_QUEUE_TRANSFER_ROWS + 1))
    assert exc.value.code == "too_many_rows"
    with pytest.raises(QueueTransferError) as exc:
        decode_queue_transfer(_transfer(*repeat({"url": "123"}, MAX_QUEUE_TRANSFER_ROWS + 1)))
    assert exc.value.code == "too_many_rows"
