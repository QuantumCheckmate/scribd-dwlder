"""Network-free tests for command-line parsing and result handling."""

from __future__ import annotations

import argparse
import io
import signal
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from scribd_dwlder import cli
from scribd_dwlder.i18n import get_language, set_language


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

    def test_nonpositive_numeric_options_are_argparse_errors(self) -> None:
        for option in ("--parallel", "--workers", "--batch-size"):
            for value in ("0", "-1"):
                with self.subTest(option=option, value=value):
                    stderr = io.StringIO()
                    with redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
                        cli.build_parser().parse_args(["url", option, value])
                    self.assertEqual(raised.exception.code, 2)
                    self.assertIn(option, stderr.getvalue())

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
        self.assertIn("0.0 MB", stdout)
        self.assertEqual(stderr, "")


if __name__ == "__main__":
    unittest.main()
