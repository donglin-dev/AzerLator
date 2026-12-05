import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from azerlingo import cleanup
from azerlingo.addon_install import (
    LANGUAGE_FILE,
    InstallRecord,
    InstallRecordStore,
    addon_directory,
)
from azerlingo.diagnostics import BACKUP_COUNT, LOG_FILE
from azerlingo.runtime import ADDON_FILES

LINK_WORD = "链接"


def any_drive_is_fixed(letter):
    return True


class FakeRunKey:
    def __init__(self, failure=None):
        self.value = "\"AzerLingo.exe\" --background"
        self.failure = failure

    def read(self):
        return self.value

    def write(self, value):
        self.value = value

    def delete(self):
        if self.failure is not None:
            raise self.failure
        self.value = None


def make_game(root: Path, name: str = "WoW") -> Path:
    game = root / name
    (game / "_forever_").mkdir(parents=True)
    (game / "_forever_" / "Wow.exe").write_bytes(b"exe")
    target = addon_directory(game)
    target.mkdir(parents=True)
    for file_name in ADDON_FILES:
        (target / file_name).write_bytes(b"x")
    (target / "Other.txt").write_bytes(b"keep")
    return game


def make_junction(link: Path, target: Path) -> bool:
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, check=False
    )
    return result.returncode == 0


class CleanupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.data = self.root / "data"
        self.data.mkdir()
        self.records = InstallRecordStore(self.data)
        self.key = FakeRunKey()

    def run_cleanup(self, *, delete_data=False, key=None):
        return cleanup.run(
            delete_data=delete_data,
            run_key=key if key is not None else self.key,
            records=self.records,
            data=self.data,
            is_fixed_drive=any_drive_is_fixed,
        )

    def fill_data(self):
        for name in cleanup.KNOWN_DATA_FILES:
            (self.data / name).write_bytes(b"data")
        logs = self.data / "logs"
        logs.mkdir()
        (logs / "azerlingo.log").write_bytes(b"log")
        (logs / "azerlingo.log.1").write_bytes(b"log")
        return logs

    def test_known_data_files(self):
        self.assertEqual(
            cleanup.KNOWN_DATA_FILES,
            ("settings.json", "api-key.dpapi", "api-key.lock", "addon-installs.json", "usage.json"),
        )

    def test_removes_run_key_and_addon_files_only(self):
        game = make_game(self.root)
        self.records.save(InstallRecord(current=game, installed=(game,)))
        self.assertTrue(self.run_cleanup())
        self.assertIsNone(self.key.value)
        target = addon_directory(game)
        for name in ADDON_FILES:
            self.assertFalse((target / name).exists())
        self.assertTrue((target / "Other.txt").exists())
        self.assertTrue(self.records.path.exists())

    def test_language_file_is_removed_with_the_color_block(self):
        game = make_game(self.root)
        target = addon_directory(game)
        (target / "Other.txt").unlink()
        (target / LANGUAGE_FILE).write_bytes(b'local _, addon = ...\naddon.language = "ja"\n')
        self.records.save(InstallRecord(current=game, installed=(game,)))
        self.assertTrue(self.run_cleanup())
        self.assertFalse(target.exists())

    def test_installed_and_current_directories_are_all_cleaned(self):
        first = make_game(self.root, "First")
        second = make_game(self.root, "Second")
        self.records.save(InstallRecord(current=second, installed=(first,)))
        self.assertTrue(self.run_cleanup())
        for game in (first, second):
            self.assertFalse((addon_directory(game) / ADDON_FILES[0]).exists())

    def test_keeps_data_by_default(self):
        self.fill_data()
        self.assertTrue(self.run_cleanup())
        for name in cleanup.KNOWN_DATA_FILES:
            self.assertTrue((self.data / name).exists())
        self.assertTrue((self.data / "logs" / "azerlingo.log").exists())

    def test_delete_data_removes_known_files_and_logs(self):
        self.fill_data()
        (self.data / "notes.txt").write_bytes(b"mine")
        self.assertTrue(self.run_cleanup(delete_data=True))
        for name in cleanup.KNOWN_DATA_FILES:
            self.assertFalse((self.data / name).exists())
        self.assertFalse((self.data / "logs").exists())
        self.assertTrue((self.data / "notes.txt").exists())
        self.assertTrue(self.data.exists())

    def test_delete_data_removes_empty_data_directory(self):
        self.fill_data()
        self.assertTrue(self.run_cleanup(delete_data=True))
        self.assertFalse(self.data.exists())

    def test_logs_directory_with_other_files_is_kept(self):
        logs = self.fill_data()
        (logs / "other.txt").write_bytes(b"mine")
        self.assertTrue(self.run_cleanup(delete_data=True))
        self.assertFalse((logs / "azerlingo.log").exists())
        self.assertTrue((logs / "other.txt").exists())

    def test_delete_data_with_nothing_to_delete(self):
        self.assertTrue(self.run_cleanup(delete_data=True))

    def test_missing_game_directory_is_skipped(self):
        missing = self.root / "Gone"
        self.records.save(InstallRecord(current=missing, installed=(missing,)))
        self.assertTrue(self.run_cleanup())
        self.assertIsNone(self.key.value)

    def test_directory_that_is_not_a_game_is_skipped(self):
        other = self.root / "Other"
        target = addon_directory(other)
        target.mkdir(parents=True)
        (target / ADDON_FILES[0]).write_bytes(b"x")
        self.records.save(InstallRecord(current=other, installed=(other,)))
        self.assertTrue(self.run_cleanup())
        self.assertTrue((target / ADDON_FILES[0]).exists())

    def test_run_key_failure_does_not_stop_other_steps(self):
        game = make_game(self.root)
        self.fill_data()
        self.records.save(InstallRecord(current=game, installed=(game,)))
        key = FakeRunKey(failure=PermissionError("denied"))
        self.assertFalse(self.run_cleanup(delete_data=True, key=key))
        self.assertFalse((addon_directory(game) / ADDON_FILES[0]).exists())
        self.assertFalse((self.data / "settings.json").exists())

    def test_network_record_is_skipped_without_touching_it(self):
        network = Path("\\\\host\\share\\WoW")
        self.records.save(InstallRecord(current=network, installed=(network,)))
        touched = []
        real_lstat = os.lstat
        real_stat = os.stat

        def recording_lstat(path, *args, **kwargs):
            touched.append(str(path))
            return real_lstat(path, *args, **kwargs)

        def recording_stat(path, *args, **kwargs):
            touched.append(str(path))
            return real_stat(path, *args, **kwargs)

        with patch("os.lstat", recording_lstat), patch("os.stat", recording_stat):
            self.assertTrue(self.run_cleanup())
        self.assertEqual([path for path in touched if path.startswith("\\\\host")], [])

    def test_logs_do_not_contain_game_path(self):
        game = make_game(self.root, "某某")
        self.records.save(InstallRecord(current=game, installed=(game,)))
        with self.assertLogs(level="INFO") as captured:
            self.run_cleanup(delete_data=True)
        text = "\n".join(captured.output)
        self.assertNotIn("某某", text)
        self.assertNotIn(str(game), text)
        self.assertNotIn(str(self.root), text)

    def test_linked_known_file_is_not_followed(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_bytes(b"keep")
        if not make_junction(self.data / "settings.json", outside):
            self.skipTest("cannot create junction")
        (self.data / "api-key.dpapi").write_bytes(b"data")
        self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertTrue((outside / "keep.txt").exists())
        self.assertTrue((self.data / "settings.json").exists())
        self.assertFalse((self.data / "api-key.dpapi").exists())

    def test_linked_logs_directory_is_skipped(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "azerlingo.log").write_bytes(b"log")
        if not make_junction(self.data / "logs", outside):
            self.skipTest("cannot create junction")
        self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertTrue((outside / "azerlingo.log").exists())

    def test_linked_log_entry_is_not_followed(self):
        logs = self.fill_data()
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_bytes(b"keep")
        if not make_junction(logs / "azerlingo.log.2", outside):
            self.skipTest("cannot create junction")
        self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertTrue((outside / "keep.txt").exists())
        self.assertTrue((logs / "azerlingo.log.2").exists())
        self.assertFalse((logs / "azerlingo.log").exists())

    def test_second_status_error_on_data_directory_returns_false(self):
        self.fill_data()
        real_lstat = os.lstat
        seen = []

        def failing_second_time(path, *args, **kwargs):
            if str(path) == str(self.data):
                seen.append(path)
                if len(seen) > 1:
                    raise PermissionError("denied")
            return real_lstat(path, *args, **kwargs)

        with patch("os.lstat", failing_second_time):
            self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertIsNone(self.key.value)

    def test_remove_failure_does_not_stop_data_cleanup(self):
        game = make_game(self.root)
        self.fill_data()
        self.records.save(InstallRecord(current=game, installed=(game,)))
        with patch.object(cleanup, "remove", side_effect=PermissionError("denied")):
            self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertFalse((self.data / "settings.json").exists())

    def test_normalize_failure_does_not_stop_data_cleanup(self):
        game = make_game(self.root)
        self.fill_data()
        self.records.save(InstallRecord(current=game, installed=(game,)))
        with patch.object(cleanup.game_directory, "normalize", side_effect=PermissionError("denied")):
            self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertFalse((self.data / "settings.json").exists())

    def test_record_load_failure_does_not_stop_other_steps(self):
        self.fill_data()

        class BrokenRecords:
            def load(self):
                raise PermissionError("denied")

        result = cleanup.run(
            delete_data=True,
            run_key=self.key,
            records=BrokenRecords(),
            data=self.data,
            is_fixed_drive=any_drive_is_fixed,
        )
        self.assertFalse(result)
        self.assertIsNone(self.key.value)
        self.assertFalse((self.data / "settings.json").exists())

    def test_data_path_that_is_a_file_is_not_called_a_link(self):
        file_as_data = self.root / "data-file"
        file_as_data.write_bytes(b"x")
        self.data = file_as_data
        with self.assertLogs(level="INFO") as captured:
            self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertNotIn(LINK_WORD, " ".join(captured.output))
        self.assertTrue(file_as_data.exists())

    def test_same_directory_in_current_and_installed_is_handled_once(self):
        game = make_game(self.root)
        self.records.save(InstallRecord(current=game, installed=(game,)))
        with patch.object(cleanup, "remove", wraps=cleanup.remove) as spy:
            self.assertTrue(self.run_cleanup())
        self.assertEqual(spy.call_count, 1)

    def test_path_with_nul_character_counts_as_a_failure_and_the_rest_continues(self):
        game = make_game(self.root)
        self.fill_data()

        class RecordsWithNul:
            def load(self):
                return InstallRecord(current=game, installed=(Path("C:\\bad\x00path"),))

        result = cleanup.run(
            delete_data=True,
            run_key=self.key,
            records=RecordsWithNul(),
            data=self.data,
            is_fixed_drive=any_drive_is_fixed,
        )
        self.assertFalse(result)
        self.assertFalse((addon_directory(game) / ADDON_FILES[0]).exists())
        self.assertFalse((self.data / "settings.json").exists())

    def test_log_names_follow_the_rotation_setting(self):
        self.assertEqual(
            cleanup.log_file_names(),
            [LOG_FILE, *(f"{LOG_FILE}.{index}" for index in range(1, BACKUP_COUNT + 1))],
        )

    def test_only_the_rotated_log_names_are_removed(self):
        logs = self.fill_data()
        last_backup = f"azerlingo.log.{BACKUP_COUNT}"
        (logs / last_backup).write_bytes(b"log")
        kept = ["azerlingo.log.old", "azerlingo.logx", f"azerlingo.log.{BACKUP_COUNT + 1}", "azerlingo.log.0"]
        for name in kept:
            (logs / name).write_bytes(b"mine")
        self.assertTrue(self.run_cleanup(delete_data=True))
        for name in ("azerlingo.log", "azerlingo.log.1", last_backup):
            self.assertFalse((logs / name).exists(), name)
        self.assertEqual(sorted(path.name for path in logs.iterdir()), sorted(kept))

    def test_known_name_that_is_a_plain_directory_is_kept(self):
        (self.data / "settings.json").mkdir()
        (self.data / "api-key.dpapi").write_bytes(b"data")
        self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertTrue((self.data / "settings.json").is_dir())
        self.assertFalse((self.data / "api-key.dpapi").exists())

    def fill_history(self):
        history = self.data / "history"
        history.mkdir()
        for name in ("2026-11-28.dpapi", "2026-11-29.dpapi"):
            (history / name).write_bytes(b"line\n")
        return history

    def test_delete_data_removes_history_and_then_the_data_directory(self):
        self.fill_data()
        history = self.fill_history()
        self.assertTrue(self.run_cleanup(delete_data=True))
        self.assertFalse(history.exists())
        self.assertFalse(self.data.exists())

    def test_history_is_kept_by_default(self):
        history = self.fill_history()
        self.assertTrue(self.run_cleanup())
        self.assertEqual(len(list(history.iterdir())), 2)

    def test_history_directory_with_other_files_is_kept(self):
        history = self.fill_history()
        for name in ("notes.txt", "2026-11-29.dpapi.bak", "2026-13-45.dpapi"):
            (history / name).write_bytes(b"mine")
        self.assertTrue(self.run_cleanup(delete_data=True))
        self.assertEqual(sorted(path.name for path in history.iterdir()),
                         ["2026-11-29.dpapi.bak", "2026-13-45.dpapi", "notes.txt"])

    def test_linked_history_directory_is_skipped(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "2026-11-29.dpapi").write_bytes(b"line\n")
        if not make_junction(self.data / "history", outside):
            self.skipTest("cannot create junction")
        self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertTrue((outside / "2026-11-29.dpapi").exists())

    def test_linked_history_entry_is_not_followed(self):
        history = self.fill_history()
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_bytes(b"keep")
        if not make_junction(history / "2026-11-27.dpapi", outside):
            self.skipTest("cannot create junction")
        self.assertFalse(self.run_cleanup(delete_data=True))
        self.assertTrue((outside / "keep.txt").exists())
        self.assertTrue((history / "2026-11-27.dpapi").exists())
        self.assertFalse((history / "2026-11-29.dpapi").exists())

    def test_history_cleanup_logs_no_file_names(self):
        self.fill_history()
        with self.assertLogs("azerlingo.cleanup", "INFO") as logs:
            self.run_cleanup(delete_data=True)
        self.assertNotIn("2026-11", "\n".join(logs.output))
