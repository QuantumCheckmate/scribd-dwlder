from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from scribd_dwlder import network, renderer

ROOT = Path(__file__).resolve().parents[1]
BUILD_PATH = ROOT / "packaging" / "windows" / "build.py"
SPEC = importlib.util.spec_from_file_location("windows_release_build", BUILD_PATH)
assert SPEC is not None and SPEC.loader is not None
BUILD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD)
SMOKE_SPEC = importlib.util.spec_from_file_location(
    "windows_release_smoke", ROOT / "packaging" / "windows" / "smoke_test.py"
)
assert SMOKE_SPEC is not None and SMOKE_SPEC.loader is not None
SMOKE = importlib.util.module_from_spec(SMOKE_SPEC)
SMOKE_SPEC.loader.exec_module(SMOKE)
VALIDATE_SPEC = importlib.util.spec_from_file_location(
    "windows_release_validate", ROOT / "packaging" / "windows" / "validate_release.py"
)
assert VALIDATE_SPEC is not None and VALIDATE_SPEC.loader is not None
VALIDATE = importlib.util.module_from_spec(VALIDATE_SPEC)
VALIDATE_SPEC.loader.exec_module(VALIDATE)


class WindowsArchiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.bundle = self.base / BUILD.BUNDLE_NAME
        (self.bundle / "_internal").mkdir(parents=True)
        for name in (
            BUILD.GUI_EXECUTABLE,
            BUILD.CLI_EXECUTABLE,
            "README-Windows.txt",
            "ARCHITECTURE.md",
            "THIRD_PARTY_NOTICES.md",
            "LICENSE",
            "BUILD-INFO.json",
            "native-inventory.json",
        ):
            (self.bundle / name).write_bytes(name.encode("ascii"))
        (self.bundle / "licenses" / "native").mkdir(parents=True)
        (self.bundle / "licenses" / "native" / "sources.json").write_text(
            "{}", encoding="utf-8"
        )
        (self.bundle / "_internal" / "runtime.dat").write_bytes(b"runtime")

    def test_archive_has_one_top_level_folder_and_detached_checksum(self) -> None:
        archive, checksum = BUILD.create_release_archive(
            self.bundle, self.base / "dist", "1.2.3"
        )

        self.assertEqual(
            archive.name, "ScribdPDFDownloader-v1.2.3-Windows-x64.zip"
        )
        self.assertEqual(checksum.name, archive.name + ".sha256")
        self.assertEqual(
            checksum.read_text(encoding="ascii"),
            f"{BUILD.sha256_file(archive)}  {archive.name}\n",
        )
        with zipfile.ZipFile(archive) as zipped:
            self.assertEqual(
                set(zipped.namelist()),
                {
                    f"{BUILD.BUNDLE_NAME}/{BUILD.GUI_EXECUTABLE}",
                    f"{BUILD.BUNDLE_NAME}/{BUILD.CLI_EXECUTABLE}",
                    f"{BUILD.BUNDLE_NAME}/README-Windows.txt",
                    f"{BUILD.BUNDLE_NAME}/ARCHITECTURE.md",
                    f"{BUILD.BUNDLE_NAME}/THIRD_PARTY_NOTICES.md",
                    f"{BUILD.BUNDLE_NAME}/LICENSE",
                    f"{BUILD.BUNDLE_NAME}/BUILD-INFO.json",
                    f"{BUILD.BUNDLE_NAME}/native-inventory.json",
                    f"{BUILD.BUNDLE_NAME}/licenses/native/sources.json",
                    f"{BUILD.BUNDLE_NAME}/_internal/runtime.dat",
                },
            )

    def test_release_validator_rechecks_hash_crc_layout_and_tag(self) -> None:
        (self.bundle / "_internal" / "python312.dll").write_bytes(b"runtime")
        inventory = [
            {"path": path.relative_to(self.bundle).as_posix(), "sha256": BUILD.sha256_file(path),
             "size": path.stat().st_size}
            for path in self.bundle.rglob("*") if path.suffix in {".exe", ".dll"}
        ]
        (self.bundle / "native-inventory.json").write_text(json.dumps(inventory), encoding="utf-8")
        notices = self.bundle / "licenses" / "native"
        shutil.copytree(BUILD.WINDOWS_DIR / "notices", notices, dirs_exist_ok=True)
        info = {"version": "1.2.3", "source_revision": "abc",
                "native_notice_sources_sha256": BUILD.sha256_file(notices / "sources.json")}
        (self.bundle / "BUILD-INFO.json").write_text(
            json.dumps(info), encoding="utf-8"
        )
        archive, checksum = BUILD.create_release_archive(
            self.bundle, self.base / "dist", "1.2.3"
        )
        (self.base / "dist" / "release-metadata.json").write_text(
            json.dumps(
                {
                    "version": "1.2.3",
                    "tag": "v1.2.3",
                    "archive": archive.name,
                    "checksum": checksum.name,
                }
            ),
            encoding="utf-8",
        )
        self.assertEqual(
            VALIDATE.validate_release(self.base / "dist", "v1.2.3", "abc"), "1.2.3"
        )
        with self.assertRaisesRegex(RuntimeError, "revision"):
            VALIDATE.validate_release(self.base / "dist", "v1.2.3", "wrong")
        with self.assertRaisesRegex(RuntimeError, "tag"):
            VALIDATE.validate_release(self.base / "dist", "v9.9.9")

        with archive.open("ab") as output:
            output.write(b"modified after upload")
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            VALIDATE.validate_release(self.base / "dist", "v1.2.3")

        notice = notices / "curl-8.23.0" / "COPYING"
        notice.write_bytes(b"changed")
        BUILD.create_release_archive(self.bundle, self.base / "dist", "1.2.3")
        with self.assertRaisesRegex(RuntimeError, "notice hash"):
            VALIDATE.validate_release(self.base / "dist")

        (self.bundle / BUILD.GUI_EXECUTABLE).write_bytes(b"changed")
        BUILD.create_release_archive(self.bundle, self.base / "dist", "1.2.3")
        with self.assertRaisesRegex(RuntimeError, "inventory"):
            VALIDATE.validate_release(self.base / "dist")
        (self.bundle / "_internal" / "python312.dll").unlink()
        BUILD.create_release_archive(self.bundle, self.base / "dist", "1.2.3")
        with self.assertRaisesRegex(RuntimeError, "runtime"):
            VALIDATE.validate_release(self.base / "dist")

    def test_incomplete_bundle_cannot_be_archived(self) -> None:
        (self.bundle / BUILD.CLI_EXECUTABLE).unlink()

        with self.assertRaisesRegex(RuntimeError, "ScribdDownloaderCLI.exe"):
            BUILD.validate_bundle(self.bundle)


class WindowsNativeNoticeTests(unittest.TestCase):
    def test_native_components_are_classified_and_unknown_nested_files_fail(self) -> None:
        cases = {
            "_internal/curl_cffi.libs/libcurl.dll": "curl",
            "_internal/pymupdf/mupdfcpp64.dll": "mupdf",
            "_internal/PIL/_imaging.pyd": "pillow",
            "_internal/_brotli.pyd": "brotli",
            "_internal/_cffi_backend.pyd": "cffi",
            "_internal/libcrypto-3.dll": "openssl",
            "_internal/zlib1.dll": "zlib",
            "_internal/tcl86t.dll": "tcl-tk",
            "_internal/MSVCP140.dll": "microsoft",
            "_internal/python312.dll": "python",
            "ScribdPDFDownloader.exe": "pyinstaller",
        }
        for relative, component in cases.items():
            with self.subTest(relative=relative):
                self.assertEqual(BUILD._native_component(relative), component)
        with self.assertRaisesRegex(RuntimeError, "Unclassified"):
            BUILD._native_component("_internal/unknown/custom.dll")
        with self.assertRaises(RuntimeError):
            BUILD._native_component("_internal/internal/custom.dll")

    def test_native_notice_sources_match_their_reviewed_hashes(self) -> None:
        root = ROOT / "packaging" / "windows" / "notices"
        sources = json.loads((root / "sources.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(sources), 29)
        attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("packaging/windows/notices/** text eol=lf", attributes)
        for relative, provenance in sources.items():
            with self.subTest(relative=relative):
                self.assertEqual(BUILD.sha256_file(root / relative), provenance["sha256"])
                self.assertTrue(provenance["url"].startswith("https://"))


class WindowsLicenseCollectionTests(unittest.TestCase):
    def test_absent_optional_transitive_distribution_is_skipped(self) -> None:
        error = BUILD.metadata.PackageNotFoundError("typing-extensions")
        with (
            mock.patch.object(BUILD, "RUNTIME_DISTRIBUTIONS", ("typing-extensions",)),
            mock.patch.object(BUILD.metadata, "distribution", side_effect=error),
        ):
            BUILD._copy_distribution_licenses(Path("unused-licenses"))

    def test_missing_required_distribution_fails_the_build(self) -> None:
        error = BUILD.metadata.PackageNotFoundError("curl-cffi")
        with (
            mock.patch.object(BUILD, "RUNTIME_DISTRIBUTIONS", ("curl-cffi",)),
            mock.patch.object(BUILD.metadata, "distribution", side_effect=error),
            self.assertRaises(BUILD.metadata.PackageNotFoundError),
        ):
            BUILD._copy_distribution_licenses(Path("unused-licenses"))


class WindowsSmokeConfigurationTests(unittest.TestCase):
    def test_incomplete_bundle_and_failed_render_block_smoke(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(SMOKE.sys, "platform", "win32"):
            bundle = Path(directory)
            cli = bundle / "ScribdDownloaderCLI.exe"
            cli.touch()
            with self.assertRaisesRegex(RuntimeError, "ScribdPDFDownloader.exe"):
                SMOKE.smoke_test(bundle)
            for status, payload in ((1, b"%PDF"), (0, b"")):
                failed = mock.Mock(returncode=status, stdout=payload, stderr=b"missing renderer")
                with mock.patch.object(SMOKE.subprocess, "run", return_value=failed):
                    with self.assertRaisesRegex(RuntimeError, "missing renderer"):
                        SMOKE._check_frozen_pdf(cli, bundle, {})

    def test_smoke_version_comes_from_bundle_not_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            (bundle / "BUILD-INFO.json").write_text(
                '{"version": "9.8.7"}', encoding="utf-8"
            )
            self.assertEqual(SMOKE._bundle_version(bundle), "9.8.7")

    def test_missing_or_invalid_bundle_version_fails_clearly(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            with self.assertRaisesRegex(RuntimeError, "BUILD-INFO"):
                SMOKE._bundle_version(bundle)
            (bundle / "BUILD-INFO.json").write_text('{"version": 7}', encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "BUILD-INFO"):
                SMOKE._bundle_version(bundle)


class WindowsPackagingConfigurationTests(unittest.TestCase):
    def test_gui_and_cli_have_distinct_build_modes(self) -> None:
        gui = (ROOT / "packaging" / "windows" / "gui.spec").read_text(
            encoding="utf-8"
        )
        cli = (ROOT / "packaging" / "windows" / "cli.spec").read_text(
            encoding="utf-8"
        )

        self.assertIn('name="ScribdPDFDownloader"', gui)
        self.assertIn("console=False", gui)
        self.assertIn("COLLECT", gui)
        self.assertIn('name="ScribdDownloaderCLI"', cli)
        self.assertIn("console=True", cli)
        self.assertNotIn("COLLECT", cli)

    def test_release_inputs_are_pinned_and_hash_locked(self) -> None:
        for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
            text = workflow.read_text(encoding="utf-8")
            for line in text.splitlines():
                if "uses: actions/" in line:
                    reference = line.split("uses:", 1)[1].split("#", 1)[0].strip()
                    self.assertRegex(reference.split("@", 1)[1], r"^[0-9a-f]{40}$")
        lock = (ROOT / "packaging" / "windows" / "requirements-release.lock").read_text(
            encoding="utf-8"
        )
        self.assertIn("pymupdf==", lock)
        self.assertIn("pyinstaller==", lock)
        self.assertGreaterEqual(lock.count("--hash=sha256:"), 40)
        workflow = (ROOT / ".github" / "workflows" / "windows-release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("--require-hashes", workflow)
        build, publish = workflow.split("  publish:", 1)
        before_upload = build.split("uses: actions/upload-artifact", 1)[0]
        self.assertEqual(before_upload.count("python packaging/windows/smoke_test.py"), 2)
        self.assertIn("smoke_test.py --bundle", before_upload)
        self.assertIn("needs: build", publish)

    def test_script_workflow_remains_available(self) -> None:
        self.assertTrue((ROOT / "run.py").is_file())
        self.assertTrue((ROOT / "Scribd Downloader.vbs").is_file())
        self.assertIn(
            'scribd-downloader = "scribd_dwlder.cli:main"',
            (ROOT / "pyproject.toml").read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()


def test_offline_pdf_diagnostic_uses_generated_content(tmp_path):
    import runpy

    import pytest


    if not renderer.find_browser():
        pytest.skip("No Chromium on test host")
    entry = runpy.run_path(str(ROOT / "packaging/windows/cli_entry.py"))
    with mock.patch.object(network, "_http_get", side_effect=AssertionError("unexpected HTTP")):
        SMOKE._verify_pdf(entry["offline_pdf"]())
