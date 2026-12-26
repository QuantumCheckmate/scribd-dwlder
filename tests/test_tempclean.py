import os
import stat
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scribd_dwlder import tempclean


class ReparsePointDetectionTests(unittest.TestCase):
    def test_stat_does_not_follow_links_and_checks_reparse_attribute(self):
        path = os.path.join("root", "link")
        flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x00000400)
        info = SimpleNamespace(st_file_attributes=flag)

        with mock.patch.object(tempclean.os, "stat", return_value=info) as stat_call:
            self.assertTrue(tempclean._is_reparse_point(path))

        stat_call.assert_called_once_with(path, follow_symlinks=False)

    def test_plain_file_is_not_a_reparse_point(self):
        info = SimpleNamespace(st_file_attributes=0)
        with mock.patch.object(tempclean.os, "stat", return_value=info):
            self.assertFalse(tempclean._is_reparse_point("plain"))

    def test_stat_failure_is_best_effort(self):
        with mock.patch.object(tempclean.os, "stat", side_effect=OSError):
            self.assertFalse(tempclean._is_reparse_point("missing"))


@unittest.skipUnless(hasattr(tempclean, "_rmtree_win"), "Windows cleanup only")
class WindowsCleanupTests(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join("temp", "profile")

    def test_on_error_retries_link_without_chmod_or_dacl_changes(self):
        link = os.path.join(self.root, "link")

        def fail_initial_rmtree(_path, onerror):
            onerror(tempclean.os.unlink, link, None)

        with (
            mock.patch.object(tempclean.shutil, "rmtree", side_effect=fail_initial_rmtree),
            mock.patch.object(tempclean.os.path, "exists", return_value=False),
            mock.patch.object(tempclean.os, "unlink") as unlink,
            mock.patch.object(tempclean, "_is_reparse_point", return_value=True),
            mock.patch.object(tempclean, "_make_writable") as make_writable,
            mock.patch.object(tempclean, "_reset_dacl") as reset_dacl,
        ):
            tempclean._rmtree_win(self.root)

        unlink.assert_called_once_with(link)
        make_writable.assert_not_called()
        reset_dacl.assert_not_called()

    def test_on_error_preserves_writable_and_dacl_retries_for_real_file(self):
        path = os.path.join(self.root, "readonly")

        def fail_initial_rmtree(_path, onerror):
            onerror(tempclean.os.unlink, path, None)

        with (
            mock.patch.object(tempclean.shutil, "rmtree", side_effect=fail_initial_rmtree),
            mock.patch.object(tempclean.os.path, "exists", return_value=False),
            mock.patch.object(tempclean.os, "unlink", side_effect=[OSError, None]) as unlink,
            mock.patch.object(tempclean, "_is_reparse_point", return_value=False),
            mock.patch.object(tempclean, "_make_writable") as make_writable,
            mock.patch.object(tempclean, "_reset_dacl", return_value=True) as reset_dacl,
        ):
            tempclean._rmtree_win(self.root)

        make_writable.assert_called_once_with(path)
        reset_dacl.assert_called_once_with(path)
        self.assertEqual(unlink.call_args_list, [mock.call(path), mock.call(path)])

    def test_bottom_up_skips_permissions_on_links_but_cleans_real_entries(self):
        file_link = os.path.join(self.root, "file-link")
        directory_link = os.path.join(self.root, "directory-link")
        real_file = os.path.join(self.root, "real-file")
        real_directory = os.path.join(self.root, "real-directory")
        links = {file_link, directory_link}
        walk = [(
            self.root,
            ["directory-link", "real-directory"],
            ["file-link", "real-file"],
        )]

        with (
            mock.patch.object(tempclean.shutil, "rmtree"),
            mock.patch.object(tempclean.os.path, "exists", return_value=True),
            mock.patch.object(tempclean.os, "walk", return_value=walk),
            mock.patch.object(tempclean.os, "unlink") as unlink,
            mock.patch.object(tempclean.os, "rmdir") as rmdir,
            mock.patch.object(
                tempclean, "_is_reparse_point", side_effect=lambda path: path in links
            ),
            mock.patch.object(tempclean, "_make_writable") as make_writable,
            mock.patch.object(tempclean, "_reset_dacl") as reset_dacl,
            mock.patch.object(tempclean, "_remove_reparse_point") as remove_link,
        ):
            tempclean._rmtree_win(self.root)

        self.assertEqual(
            make_writable.call_args_list,
            [mock.call(real_file), mock.call(real_directory)],
        )
        self.assertEqual(
            reset_dacl.call_args_list,
            [mock.call(real_file), mock.call(real_directory)],
        )
        remove_calls = remove_link.call_args_list
        self.assertIn(mock.call(file_link, directory=False), remove_calls)
        self.assertIn(mock.call(directory_link, directory=True), remove_calls)
        unlink.assert_called_once_with(real_file)
        self.assertEqual(
            rmdir.call_args_list,
            [mock.call(real_directory), mock.call(self.root)],
        )

    def test_remove_reparse_point_uses_link_removal_and_best_effort_fallback(self):
        with (
            mock.patch.object(tempclean.os, "rmdir", side_effect=[OSError, None]) as rmdir,
            mock.patch.object(tempclean.os, "unlink", side_effect=[None, OSError]) as unlink,
        ):
            tempclean._remove_reparse_point("directory-link", directory=True)
            tempclean._remove_reparse_point("file-link", directory=False)

        self.assertEqual(
            rmdir.call_args_list,
            [mock.call("directory-link"), mock.call("file-link")],
        )
        self.assertEqual(
            unlink.call_args_list,
            [mock.call("directory-link"), mock.call("file-link")],
        )

    def test_reset_dacl_returns_before_calling_windows_api_for_link(self):
        with (
            mock.patch.object(tempclean, "_is_reparse_point", return_value=True),
            mock.patch.object(
                tempclean._advapi32,
                "ConvertStringSecurityDescriptorToSecurityDescriptorW",
            ) as convert,
        ):
            self.assertFalse(tempclean._reset_dacl("link"))

        convert.assert_not_called()


@unittest.skipUnless(hasattr(tempclean, "_rmtree_win"), "Windows cleanup only")
class RealSymlinkTests(unittest.TestCase):
    def make_symlink(self, target, link, *, directory=False):
        try:
            os.symlink(target, link, target_is_directory=directory)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"symbolic links are not available: {exc}")

    def test_file_symlink_is_removed_without_making_target_writable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = os.path.join(temporary, "root")
            os.mkdir(root)
            target = os.path.join(temporary, "target")
            link = os.path.join(root, "link")
            with open(target, "w", encoding="utf-8") as stream:
                stream.write("keep")
            os.chmod(target, stat.S_IREAD)
            self.addCleanup(
                lambda: os.path.exists(target)
                and os.chmod(target, stat.S_IREAD | stat.S_IWRITE)
            )
            self.make_symlink(target, link)

            with mock.patch.object(tempclean.shutil, "rmtree"):
                tempclean._rmtree_win(root)

            self.assertFalse(os.path.lexists(link))
            with open(target, encoding="utf-8") as stream:
                self.assertEqual(stream.read(), "keep")
            self.assertFalse(os.stat(target).st_mode & stat.S_IWRITE)

    def test_directory_symlink_is_removed_without_touching_target_tree(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = os.path.join(temporary, "root")
            target = os.path.join(temporary, "target")
            os.mkdir(root)
            os.mkdir(target)
            sentinel = os.path.join(target, "keep.txt")
            with open(sentinel, "w", encoding="utf-8") as stream:
                stream.write("keep")
            link = os.path.join(root, "link")
            self.make_symlink(target, link, directory=True)

            with mock.patch.object(tempclean.shutil, "rmtree"):
                tempclean._rmtree_win(root)

            self.assertFalse(os.path.lexists(link))
            with open(sentinel, encoding="utf-8") as stream:
                self.assertEqual(stream.read(), "keep")


@unittest.skipUnless(os.name == "nt", "Windows junctions are required")
class RealJunctionCleanupTests(unittest.TestCase):
    def test_junction_target_survives_preflight_and_retry_walks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = os.path.join(temporary, "root")
            target = os.path.join(temporary, "target")
            os.mkdir(root)
            os.mkdir(target)
            sentinel = os.path.join(target, "keep.txt")
            with open(sentinel, "w", encoding="utf-8") as stream:
                stream.write("keep")
            link = os.path.join(root, "junction")
            result = subprocess.run(
                ["cmd", "/c", "mklink", "/J", link, target],
                capture_output=True,
                text=True,
            )
            if result.returncode:
                self.skipTest(f"junctions are not available: {result.stderr}")
            try:
                tempclean.rmtree_force(root)
                self.assertFalse(os.path.lexists(link))
                with open(sentinel, encoding="utf-8") as stream:
                    self.assertEqual(stream.read(), "keep")
            finally:
                if os.path.lexists(link):
                    os.rmdir(link)


class RealCleanupIntegrationTests(unittest.TestCase):
    def test_read_only_tree_is_removed_without_mocked_rmtree(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = os.path.join(temporary, "root")
            os.mkdir(root)
            target = os.path.join(root, "readonly.txt")
            with open(target, "w", encoding="utf-8") as stream:
                stream.write("owned")
            os.chmod(target, stat.S_IREAD)
            self.addCleanup(
                lambda: os.path.exists(target)
                and os.chmod(target, stat.S_IREAD | stat.S_IWRITE)
            )

            tempclean.rmtree_force(root)

            self.assertFalse(os.path.exists(root))

    def test_root_symlink_is_unlinked_without_touching_target(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = os.path.join(temporary, "target")
            root = os.path.join(temporary, "root-link")
            os.mkdir(target)
            sentinel = os.path.join(target, "keep.txt")
            with open(sentinel, "w", encoding="utf-8") as stream:
                stream.write("keep")
            try:
                os.symlink(target, root, target_is_directory=True)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"symbolic links are not available: {exc}")

            tempclean.rmtree_force(root)

            self.assertFalse(os.path.lexists(root))
            with open(sentinel, encoding="utf-8") as stream:
                self.assertEqual(stream.read(), "keep")


if __name__ == "__main__":
    unittest.main()
