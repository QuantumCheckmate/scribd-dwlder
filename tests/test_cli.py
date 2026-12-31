"""Network-free tests for command-line parsing and result handling."""

from __future__ import annotations

import argparse
import io
import signal
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from scribd_dwlder import cli, filesystem
from scribd_dwlder.i18n import get_language, set_language


class _OwnedLock:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.owner: int | None = None

    def __enter__(self) -> _OwnedLock:
        self.lock.acquire()
        self.owner = threading.get_ident()
        return self

    def __exit__(self, *_args: object) -> None:
        self.owner = None
        self.lock.release()

    def assert_held(self) -> None:
        if self.owner != threading.get_ident():
            raise AssertionError("terminal write without the shared lock")


class _LockCheckingStream(io.StringIO):
    def __init__(self, output_lock: _OwnedLock, tty: bool) -> None:
        super().__init__()
        self.output_lock = output_lock
        self.tty = tty
        self.check_lock = False

    def isatty(self) -> bool:
        return self.tty

    def write(self, text: str) -> int:
        if self.check_lock:
            self.output_lock.assert_held()
        return super().write(text)

    def flush(self) -> None:
        if self.check_lock:
            self.output_lock.assert_held()
        super().flush()


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.language = get_language()
        self.argparse_gettext = argparse._

    def tearDown(self) -> None:
        set_language(self.language)
        argparse._ = self.argparse_gettext

    def run_main(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            patch.object(cli, "default_download_dir", return_value="."),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            return_code = cli.main(argv)
        return return_code, stdout.getvalue(), stderr.getvalue()

    def test_one_url_merge_is_rejected_before_downloading(self) -> None:
        with (
            patch.object(cli, "download_document") as download_one,
            patch.object(cli, "download_documents") as download_many,
        ):
            return_code, _stdout, stderr = self.run_main(
                ["https://www.scribd.com/document/1", "--merge", "merged.pdf"]
            )

        self.assertEqual(return_code, 1)
        self.assertIn(cli.t("merge.need_two"), stderr)
        download_one.assert_not_called()
        download_many.assert_not_called()

    def test_merge_with_fewer_than_two_successes_is_clear(self) -> None:
        for success_count in (0, 1):
            with self.subTest(success_count=success_count):
                items = []
                for index in range(2):
                    if index < success_count:
                        path = Mock()
                        path.stat.return_value.st_size = 1024
                        result = SimpleNamespace(
                            path=path,
                            page_count=1,
                            elapsed=0.1,
                        )
                        items.append(
                            SimpleNamespace(
                                ok=True,
                                result=result,
                                cancelled=False,
                                url=f"url-{index}",
                                error=None,
                            )
                        )
                    else:
                        items.append(
                            SimpleNamespace(
                                ok=False,
                                result=None,
                                cancelled=False,
                                url=f"url-{index}",
                                error="download failed",
                            )
                        )
                summary = SimpleNamespace(
                    succeeded=items[:success_count],
                    items=items,
                    cancelled=False,
                    ok=False,
                    elapsed=0.2,
                )
                with (
                    patch.object(
                        cli, "download_documents", return_value=summary
                    ),
                    patch.object(cli, "merge_pdfs") as merge,
                ):
                    return_code, _stdout, stderr = self.run_main(
                        ["url-0", "url-1", "--merge", "merged.pdf", "--quiet"]
                    )

                self.assertEqual(return_code, 1)
                self.assertIn(cli.t("merge.need_two"), stderr)
                merge.assert_not_called()

    def test_destination_and_name_parsing_validation(self) -> None:
        self.assertEqual(
            cli._parse_destinations(["1=first", '2="second folder"'], 2),
            {1: "first", 2: "second folder"},
        )
        self.assertEqual(
            cli._parse_names(["1=First", "2=Second"], 2),
            {1: "First", 2: "Second"},
        )
        self.assertEqual(cli._parse_names(["Single title"], 1), {1: "Single title"})
        for destinations in (["missing-equals"], ["0=out"], ["3=out"], ["1="]):
            with self.subTest(destinations=destinations):
                with self.assertRaises(cli.DownloadError):
                    cli._parse_destinations(destinations, 2)
        with self.assertRaises(cli.DownloadError):
            cli._parse_names(["Unindexed"], 2)
        with self.assertRaises(cli.DownloadError):
            cli._parse_names(["3=Out of range"], 2)

    def test_page_exports_are_merged_in_download_order(self) -> None:
        paths = [cli.Path("first.pdf"), cli.Path("second.pdf")]
        exported = [cli.Path("first-pages.pdf"), cli.Path("second-pages.pdf")]
        with (
            patch.object(cli, "export_pages_auto", side_effect=exported) as extract,
            patch.object(cli, "merge_pdfs", return_value=cli.Path("merged.pdf")) as merge,
            redirect_stdout(io.StringIO()),
        ):
            result = cli._apply_output_actions(paths, "merged.pdf", "1-2")
        self.assertEqual(result, 0)
        self.assertEqual(
            [call.args[0] for call in extract.call_args_list], paths
        )
        merge.assert_called_once_with(exported, "merged.pdf")

    def test_combined_actions_reject_original_and_hard_link_before_export(self) -> None:
        import os
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as folder:
            first, second, alias = (cli.Path(folder) / f"{name}.pdf" for name in ("a", "b", "alias"))
            first.write_bytes(b"first original")
            second.write_bytes(b"second original")
            os.link(first, alias)
            for target in (first, alias):
                with self.subTest(target=target), redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(cli._apply_output_actions([first, second], str(target), "1"), 1)
                    self.assertIn(cli.t("pdf.source_alias"), stderr.getvalue())
            self.assertEqual(first.read_bytes(), b"first original")
            self.assertEqual(second.read_bytes(), b"second original")
            self.assertEqual(set(cli.Path(folder).iterdir()), {first, second, alias})

    def test_nonpositive_numeric_options_are_argparse_errors(self) -> None:
        for option in ("--parallel", "--workers", "--batch-size"):
            for value in ("0", "-1"):
                with self.subTest(option=option, value=value):
                    stderr = io.StringIO()
                    with redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
                        cli.build_parser().parse_args(["url", option, value])
                    self.assertEqual(raised.exception.code, 2)
                    self.assertIn(option, stderr.getvalue())

    def test_numeric_validation_uses_display_language(self) -> None:
        from scribd_dwlder import i18n

        previous = i18n.get_language()
        try:
            for language in i18n.LANGUAGES:
                i18n.set_language(language)
                for option in ("--parallel", "--workers", "--batch-size"):
                    for value in ("0", "-1", "invalid"):
                        with self.subTest(language=language, option=option, value=value):
                            stderr = io.StringIO()
                            with redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
                                cli._parse_args(["123", option, value])
                            self.assertEqual(raised.exception.code, 2)
                            self.assertIn(i18n.t("cli.positive_integer", value=repr(value)), stderr.getvalue())
        finally:
            i18n.set_language(previous)

    def test_positive_numeric_options_retain_their_values(self) -> None:
        args = cli.build_parser().parse_args(
            [
                "url",
                "--parallel",
                "3",
                "--workers",
                "4",
                "--batch-size",
                "5",
            ]
        )
        self.assertEqual((args.parallel, args.workers, args.batch_size), (3, 4, 5))

    def test_language_pre_scan_uses_the_last_option(self) -> None:
        cases = (
            (["--lang", "ro", "--lang", "fr", "--help"], "fr"),
            (["-l", "de", "--lang=ro", "--help"], "ro"),
            (["--lang=fr", "-l", "de", "--help"], "de"),
            (["-lfr", "--help"], "fr"),
            (["-l=de", "--help"], "de"),
            (["--la", "ro", "--help"], "ro"),
            (["--l=fr", "--help"], "fr"),
            (["--lang", "ro", "--", "--lang", "fr"], "ro"),
        )
        for argv, expected in cases:
            with self.subTest(argv=argv):
                self.assertEqual(cli._peek_language(argv), expected)

    def test_repeated_language_controls_help_localization(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout), self.assertRaises(SystemExit) as raised:
            cli.main(["--lang", "ro", "--lang", "fr", "--help"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("Téléchargez des documents Scribd publics", stdout.getvalue())

    def test_argparse_language_forms_control_help_localization(self) -> None:
        cases = (
            ["-lfr", "--help"],
            ["-l=fr", "--help"],
            ["--l=fr", "--help"],
            ["--la", "fr", "--help"],
            ["--lan=fr", "--help"],
        )
        for argv in cases:
            with self.subTest(argv=argv):
                stdout = io.StringIO()
                with redirect_stdout(stdout), self.assertRaises(SystemExit) as raised:
                    cli.main(argv)
                self.assertEqual(raised.exception.code, 0)
                self.assertIn(
                    "Téléchargez des documents Scribd publics", stdout.getvalue()
                )

    def test_argparse_translation_patch_is_restored(self) -> None:
        self.assertIsNot(argparse._, cli._argparse_gettext)
        for argv in (["--help"], ["url", "--workers", "0"]):
            with self.subTest(argv=argv):
                previous = argparse._
                with (
                    redirect_stdout(io.StringIO()),
                    redirect_stderr(io.StringIO()),
                    self.assertRaises(SystemExit),
                ):
                    cli.main(argv)
                self.assertIs(argparse._, previous)

    def test_progress_finish_writes_exactly_one_tty_newline(self) -> None:
        stdout = _LockCheckingStream(_OwnedLock(), tty=True)
        with redirect_stdout(stdout):
            printer = cli._ProgressPrinter()
            printer(25.0, "working")
            printer.finish()
            printer.finish()

        self.assertEqual(stdout.getvalue().count("\n"), 1)
        self.assertTrue(stdout.getvalue().endswith("\n"))

    def test_quiet_progress_printer_never_writes(self) -> None:
        stdout = _LockCheckingStream(_OwnedLock(), tty=True)
        with redirect_stdout(stdout):
            printer = cli._ProgressPrinter(enabled=False)
            printer(100.0, "hidden")
            printer.finish()
            printer.finish()

        self.assertEqual(stdout.getvalue(), "")

    def test_interrupt_and_quiet_paths_finalize_progress_correctly(self) -> None:
        cases = (
            ("download_document", ["url"], False, "\n"),
            ("download_document", ["url", "--quiet"], True, ""),
            ("download_documents", ["url-0", "url-1", "--quiet"], True, ""),
        )
        for download_name, argv, quiet, expected_stdout in cases:
            with self.subTest(download_name=download_name, quiet=quiet):
                stdout = _LockCheckingStream(_OwnedLock(), tty=True)
                stderr = io.StringIO()
                with (
                    patch.object(cli, "default_download_dir", return_value="."),
                    patch.object(
                        cli, download_name, side_effect=KeyboardInterrupt
                    ),
                    redirect_stdout(stdout),
                    redirect_stderr(stderr),
                ):
                    return_code = cli.main(argv)

                self.assertEqual(return_code, 130)
                self.assertEqual(stdout.getvalue(), expected_stdout)
                self.assertIn(cli.t("cli.cancelled"), stderr.getvalue())

    def test_batch_progress_and_logs_share_one_terminal_lock(self) -> None:
        for tty in (False, True):
            with self.subTest(tty=tty):
                output_lock = _OwnedLock()
                stdout = _LockCheckingStream(output_lock, tty)
                stderr = io.StringIO()
                printer = cli._ProgressPrinter()
                printer.tty = tty
                printer.lock = output_lock
                summary = SimpleNamespace(
                    succeeded=[],
                    items=[],
                    cancelled=False,
                    ok=True,
                    elapsed=0.1,
                )

                def download_concurrently(
                    *_args: object, stdout=stdout, summary=summary, **kwargs: object
                ) -> SimpleNamespace:
                    progress = kwargs["progress"]
                    log = kwargs["log"]
                    barrier = threading.Barrier(2)

                    def report_progress() -> None:
                        barrier.wait()
                        for percent in (0.0, 25.0, 50.0, 100.0):
                            progress(1, 2, percent, "working")

                    def report_logs() -> None:
                        barrier.wait()
                        for index in (1, 2):
                            log(index, "working")

                    stdout.check_lock = True
                    try:
                        with ThreadPoolExecutor(max_workers=2) as executor:
                            futures = [
                                executor.submit(report_progress),
                                executor.submit(report_logs),
                            ]
                            for future in futures:
                                future.result()
                    finally:
                        stdout.check_lock = False
                    return summary

                with (
                    patch.object(cli, "default_download_dir", return_value="."),
                    patch.object(cli, "_ProgressPrinter", return_value=printer),
                    patch.object(
                        cli,
                        "download_documents",
                        side_effect=download_concurrently,
                    ),
                    redirect_stdout(stdout),
                    redirect_stderr(stderr),
                ):
                    return_code = cli.main(["url-0", "url-1"])

                self.assertEqual(return_code, 0, stderr.getvalue())
                self.assertIn("[1] working", stdout.getvalue())
                self.assertIn("[2] working", stdout.getvalue())

    def _assert_sigint_cancels_before_unwind(
        self, download_name: str, argv: list[str]
    ) -> None:
        previous_handler = object()
        registered_handlers = []
        cancel_states = []

        def install_handler(_signum: int, handler: object) -> object:
            registered_handlers.append(handler)
            return previous_handler

        def interrupt_download(*_args: object, **kwargs: object) -> None:
            cancel = kwargs["cancel_event"]
            self.assertIsInstance(cancel, cli.threading.Event)
            self.assertFalse(cancel.is_set())
            try:
                registered_handlers[0](signal.SIGINT, None)
            except KeyboardInterrupt:
                cancel_states.append(cancel.is_set())
                raise

        with (
            patch.object(cli.signal, "getsignal", return_value=previous_handler),
            patch.object(
                cli.signal, "signal", side_effect=install_handler
            ) as signal_call,
            patch.object(cli, download_name, side_effect=interrupt_download),
        ):
            return_code, _stdout, stderr = self.run_main(argv)

        self.assertEqual(return_code, 130)
        self.assertEqual(cancel_states, [True])
        self.assertIn(cli.t("cli.cancelled"), stderr)
        self.assertEqual(
            signal_call.call_args_list,
            [
                call(signal.SIGINT, registered_handlers[0]),
                call(signal.SIGINT, previous_handler),
            ],
        )

    def test_single_sigint_cancels_before_unwind_and_restores_handler(self) -> None:
        self._assert_sigint_cancels_before_unwind("download_document", ["url"])

    def test_batch_sigint_cancels_before_unwind_and_restores_handler(self) -> None:
        self._assert_sigint_cancels_before_unwind(
            "download_documents", ["url-0", "url-1"]
        )

    def test_single_result_stat_oserror_uses_zero_size(self) -> None:
        path = Mock()
        path.stat.side_effect = OSError("file unavailable")
        result = SimpleNamespace(
            path=path,
            page_count=3,
            text_pages=2,
            image_pages=1,
            elapsed=1.25,
        )
        with patch.object(cli, "download_document", return_value=result):
            return_code, stdout, stderr = self.run_main(["url", "--quiet"])

        self.assertEqual(return_code, 0)
        self.assertIn("0.0 MiB", stdout)
        self.assertEqual(stderr, "")


if __name__ == "__main__":
    unittest.main()


def test_post_action_interruption_stops_later_work_and_restores_signal(tmp_path):
    paths = [tmp_path / "one.pdf", tmp_path / "two.pdf"]
    previous = signal.getsignal(signal.SIGINT)
    with patch.object(cli, "export_pages_auto", side_effect=KeyboardInterrupt) as extract, \
         patch.object(cli, "merge_pdfs", side_effect=KeyboardInterrupt) as merge:
        assert cli._apply_output_actions(paths, "merged.pdf", "1") == 130
        extract.assert_called_once()
        merge.assert_not_called()
        assert cli._apply_output_actions(paths, "merged.pdf", None) == 130
    assert signal.getsignal(signal.SIGINT) == previous


def test_reserved_merge_name_and_late_export_collision(tmp_path, monkeypatch):
    import pymupdf

    from scribd_dwlder import i18n

    monkeypatch.chdir(tmp_path)
    sources = [tmp_path / "1.pdf", tmp_path / "2.pdf"]
    for path in sources:
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((50, 50), path.name)
            pdf.save(path)
    before = [p.read_bytes() for p in sources]
    publish = filesystem._publish_download_no_replace
    previous = i18n.get_language()
    try:
        for lang in ("en", "ro", "fr", "de"):
            i18n.set_language(lang)
            target = cli.Path(cli.t("pages.export_name", stem="1"))
            second = target.with_stem(target.stem + " (2)")
            second.write_bytes(b"already present")
            late = []

            def collide(part, output, *, late=late):
                if not late:
                    output.write_bytes(b"late arrival")
                    late.append(output)
                return publish(part, output)

            with patch.object(filesystem, "_publish_download_no_replace", side_effect=collide):
                assert cli._apply_output_actions(sources, str(target), "1") == 0
            assert second.read_bytes() == b"already present"
            assert late[0].read_bytes() == b"late arrival"
            assert [p.read_bytes() for p in sources] == before
            with pymupdf.open(target) as merged:
                assert [p.get_text().strip() for p in merged] == ["1.pdf", "2.pdf"]
    finally:
        i18n.set_language(previous)
