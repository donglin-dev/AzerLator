import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from azerlator import runtime


class RuntimeTests(unittest.TestCase):
    def test_frozen_install_directory_is_the_executable_folder(self):
        with (
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "executable", r"X:\App\AzerLator.exe"),
        ):
            self.assertTrue(runtime.is_frozen())
            self.assertEqual(runtime.install_directory(), Path(r"X:\App"))
            self.assertEqual(runtime.bundled_addon_directory(), Path(r"X:\App\addon\AzerLator"))

    def installed_with(self, content: bytes | None) -> str:
        with tempfile.TemporaryDirectory() as directory:
            if content is not None:
                (Path(directory) / runtime.INSTALL_LANGUAGE_FILE).write_bytes(content)
            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "executable", str(Path(directory) / "AzerLator.exe")),
            ):
                return runtime.installer_language()

    def test_installer_language_is_read_from_the_file_next_to_the_program(self):
        self.assertEqual(runtime.INSTALL_LANGUAGE_FILE, "install-language.txt")
        self.assertEqual(self.installed_with(b"ja"), "ja")
        self.assertEqual(self.installed_with(b"zh-Hant\r\n"), "zh-Hant")

    def test_missing_or_unusable_installer_language_file_gives_nothing(self):
        self.assertEqual(self.installed_with(None), "")
        self.assertEqual(self.installed_with(bytes([255, 254, 0])), "")
        self.assertEqual(self.installed_with(b"ja" + b" " * 5000), "")

    def test_source_run_has_no_installer_language(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / runtime.INSTALL_LANGUAGE_FILE).write_text("ja", encoding="utf-8")
            with patch.object(runtime, "install_directory", return_value=Path(directory)):
                self.assertEqual(runtime.installer_language(), "")

    def test_source_run_is_not_frozen(self):
        self.assertFalse(runtime.is_frozen())

    def test_source_run_bundled_addon_has_every_addon_file(self):
        self.assertEqual(runtime.ADDON_FILES, ("AzerLator.lua", "AzerLator.toc", "AzerLator.tga"))
        for name in runtime.ADDON_FILES:
            with self.subTest(name=name):
                self.assertTrue((runtime.bundled_addon_directory() / name).is_file())

    def test_data_directory_follows_localappdata(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": r"X:\Local"}):
            self.assertEqual(runtime.data_directory(), Path(r"X:\Local\AzerLator"))

    def test_frozen_icon_path_is_in_the_bundle_folder(self):
        with (
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "_MEIPASS", r"X:\App\_internal", create=True),
        ):
            self.assertEqual(runtime.icon_path(), Path(r"X:\App\_internal\azerlator.ico"))

    def test_source_run_icon_path_is_the_repository_icon(self):
        repository = Path(runtime.__file__).parents[2]
        self.assertEqual(runtime.icon_path(), repository / "assets" / "icon" / "azerlator.ico")
        self.assertTrue(runtime.icon_path().is_file())


class OpenFolderTests(unittest.TestCase):
    def test_opens_only_an_existing_folder(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            file = folder / "note.txt"
            file.write_text("x")
            with patch.object(os, "startfile", create=True) as startfile:
                self.assertFalse(runtime.open_folder(file))
                self.assertFalse(runtime.open_folder(folder / "missing"))
                startfile.assert_not_called()
                self.assertTrue(runtime.open_folder(folder))
                startfile.assert_called_once_with(folder, "explore")


class OpenLogFolderTests(unittest.TestCase):
    def test_creates_the_log_folder_and_opens_it_with_the_given_opener(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"LOCALAPPDATA": root}):
            opened = []
            self.assertTrue(runtime.open_log_folder(lambda path: opened.append(path) or True))
            expected = Path(root) / "AzerLator" / "logs"
            self.assertTrue(expected.is_dir())
            self.assertEqual(opened, [expected])

    def test_failed_mkdir_neither_raises_nor_opens(self):
        opened = []
        with (
            tempfile.TemporaryDirectory() as root,
            patch.dict(os.environ, {"LOCALAPPDATA": root}),
            patch.object(Path, "mkdir", side_effect=PermissionError("denied")),
            self.assertLogs("azerlator.runtime", "WARNING"),
        ):
            self.assertFalse(runtime.open_log_folder(opened.append))
        self.assertEqual(opened, [])


if __name__ == "__main__":
    unittest.main()
