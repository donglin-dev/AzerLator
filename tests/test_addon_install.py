import contextlib
import hashlib
import json
import os
import stat
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from azerlator import addon_install
from azerlator.addon_install import (
    AddonState,
    CopyResult,
    InstallRecord,
    InstallRecordStore,
)
from azerlator.languages import UILanguage
from azerlator.runtime import ADDON_FILES


def any_drive_is_fixed(letter):
    return True


def no_drive_is_fixed(letter):
    return False


def digest_of(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class AddonTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.game = self.root / "游戏 目录"
        self.addons = self.game / "_forever_" / "Interface" / "AddOns"
        self.addons.mkdir(parents=True)
        self.source = self.root / "source"
        self.source.mkdir()
        for index, name in enumerate(ADDON_FILES):
            (self.source / name).write_bytes(f"内容 {index}".encode())
        self.target = addon_install.addon_directory(self.game)

    def make_junction(self, link, target):
        if not os.path.lexists(target):
            Path(target).mkdir(parents=True)
        completed = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            self.skipTest("cannot create a junction")

    def installed_files(self, directory):
        return sorted(item.name for item in Path(directory).iterdir())

    @contextlib.contextmanager
    def recording_opens(self):
        opened = []
        real_open = Path.open
        real_read_bytes = Path.read_bytes

        def recording_open(path, *args, **kwargs):
            opened.append(Path(path))
            return real_open(path, *args, **kwargs)

        def recording_read_bytes(path):
            opened.append(Path(path))
            return real_read_bytes(path)

        with (
            patch.object(Path, "open", recording_open),
            patch.object(Path, "read_bytes", recording_read_bytes),
        ):
            yield opened

    def fill_target(self):
        self.target.mkdir(parents=True, exist_ok=True)
        for name in ADDON_FILES:
            (self.target / name).write_bytes((self.source / name).read_bytes())


class AddonDirectoryTests(AddonTestCase):
    def test_path_is_below_forever_interface_addons(self):
        self.assertEqual(self.target, self.addons / "AzerLator")


class CompareTests(AddonTestCase):
    def compare(self, is_fixed_drive=any_drive_is_fixed):
        return addon_install.compare(self.game, self.source, is_fixed_drive=is_fixed_drive)

    def test_nothing_installed_is_missing(self):
        self.assertEqual(self.compare(), AddonState.MISSING)

    def test_same_content_is_same(self):
        self.fill_target()
        self.assertEqual(self.compare(), AddonState.SAME)

    def test_changed_file_is_different(self):
        self.fill_target()
        (self.target / "AzerLator.lua").write_bytes(b"old")
        self.assertEqual(self.compare(), AddonState.DIFFERENT)

    def test_partly_installed_is_different(self):
        self.fill_target()
        (self.target / "AzerLator.tga").unlink()
        self.assertEqual(self.compare(), AddonState.DIFFERENT)

    def test_unrelated_files_are_ignored(self):
        self.fill_target()
        (self.target / "Other.txt").write_bytes(b"x")
        self.assertEqual(self.compare(), AddonState.SAME)

    def test_oversized_file_is_different_without_being_read(self):
        self.fill_target()
        big = self.target / "AzerLator.lua"
        with big.open("wb") as file:
            file.seek(addon_install.MAX_ADDON_FILE_BYTES)
            file.write(b"x")
        with self.recording_opens() as opened:
            result = self.compare()
        self.assertEqual(result, AddonState.DIFFERENT)
        self.assertNotIn(big, opened)
        self.assertIn(self.source / "AzerLator.toc", opened)

    def test_linked_file_is_different_without_being_read(self):
        self.fill_target()
        linked = self.target / "AzerLator.lua"
        real_lstat = os.lstat
        reparse = types.SimpleNamespace(
            st_mode=stat.S_IFREG | 0o644,
            st_size=10,
            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
        )

        def lstat(path, *args, **kwargs):
            if Path(path) == linked:
                return reparse
            return real_lstat(path, *args, **kwargs)

        with (
            patch.object(addon_install.os, "lstat", side_effect=lstat),
            self.recording_opens() as opened,
        ):
            result = self.compare()
        self.assertEqual(result, AddonState.DIFFERENT)
        self.assertNotIn(linked, opened)
        self.assertIn(self.source / "AzerLator.toc", opened)

    def test_directory_in_place_of_a_file_is_different(self):
        self.fill_target()
        (self.target / "AzerLator.lua").unlink()
        (self.target / "AzerLator.lua").mkdir()
        self.assertEqual(self.compare(), AddonState.DIFFERENT)


class LinkLevelTests(AddonTestCase):
    def test_addons_junction_to_a_local_directory_is_followed(self):
        shutil_target = self.root / "Elsewhere"
        self.addons.rmdir()
        self.make_junction(self.addons, shutil_target)
        self.assertEqual(
            addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed),
            CopyResult.COPIED,
        )
        self.assertEqual(self.installed_files(shutil_target / "AzerLator"), sorted(ADDON_FILES))
        self.assertEqual(
            addon_install.compare(self.game, self.source, is_fixed_drive=any_drive_is_fixed),
            AddonState.SAME,
        )
        self.assertTrue(addon_install.remove(self.game, is_fixed_drive=any_drive_is_fixed))
        self.assertEqual(self.installed_files(shutil_target), [])

    def test_missing_levels_are_created(self):
        game = self.root / "Fresh"
        game.mkdir()
        result = addon_install.copy(game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(result, CopyResult.COPIED)
        self.assertEqual(self.installed_files(addon_install.addon_directory(game)), sorted(ADDON_FILES))

    def test_addon_directory_junction_is_linked_for_all_three(self):
        real = self.root / "Real"
        real.mkdir()
        (real / "Keep.txt").write_bytes(b"keep")
        for name in ADDON_FILES:
            (real / name).write_bytes(b"old")
        self.make_junction(self.target, real)
        self.assertEqual(
            addon_install.compare(self.game, self.source, is_fixed_drive=any_drive_is_fixed),
            AddonState.LINKED,
        )
        self.assertEqual(
            addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed),
            CopyResult.LINKED,
        )
        self.assertFalse(addon_install.remove(self.game, is_fixed_drive=any_drive_is_fixed))
        self.assertEqual(self.installed_files(real), sorted([*ADDON_FILES, "Keep.txt"]))
        for name in ADDON_FILES:
            self.assertEqual((real / name).read_bytes(), b"old")

    def test_addon_directory_junction_to_empty_target_gets_no_new_files(self):
        real = self.root / "Real"
        self.make_junction(self.target, real)
        self.assertEqual(
            addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed),
            CopyResult.LINKED,
        )
        self.assertEqual(self.installed_files(real), [])

    def test_junction_to_a_non_fixed_drive_is_linked_for_all_three(self):
        real = self.root / "Elsewhere"
        self.addons.rmdir()
        self.make_junction(self.addons, real)
        self.assertEqual(
            addon_install.compare(self.game, self.source, is_fixed_drive=no_drive_is_fixed),
            AddonState.LINKED,
        )
        self.assertEqual(
            addon_install.copy(self.game, self.source, is_fixed_drive=no_drive_is_fixed),
            CopyResult.LINKED,
        )
        self.assertFalse(addon_install.remove(self.game, is_fixed_drive=no_drive_is_fixed))
        self.assertEqual(self.installed_files(real), [])

    def test_nothing_below_a_rejected_level_is_touched(self):
        real = self.root / "Elsewhere"
        self.addons.rmdir()
        self.make_junction(self.addons, real)
        real_lstat = os.lstat
        touched = []

        def lstat(path, *args, **kwargs):
            touched.append(Path(path))
            return real_lstat(path, *args, **kwargs)

        with patch.object(addon_install.os, "lstat", side_effect=lstat):
            addon_install.compare(self.game, self.source, is_fixed_drive=no_drive_is_fixed)
            addon_install.copy(self.game, self.source, is_fixed_drive=no_drive_is_fixed)
            addon_install.remove(self.game, is_fixed_drive=no_drive_is_fixed)
        below = [path for path in touched if self.addons in path.parents or real in path.parents]
        self.assertEqual(below, [])

    def test_forever_junction_to_a_non_fixed_drive_is_linked(self):
        real = self.root / "RealForever"
        real.mkdir()
        shutil_forever = self.game / "_forever_"
        (shutil_forever / "Interface" / "AddOns").rmdir()
        (shutil_forever / "Interface").rmdir()
        shutil_forever.rmdir()
        self.make_junction(shutil_forever, real)
        self.assertEqual(
            addon_install.copy(self.game, self.source, is_fixed_drive=no_drive_is_fixed),
            CopyResult.LINKED,
        )
        self.assertEqual(self.installed_files(real), [])


class AddonsFolderTests(AddonTestCase):
    def folder(self, game=None, is_fixed_drive=any_drive_is_fixed):
        return addon_install.addons_folder(self.game if game is None else game, is_fixed_drive=is_fixed_drive)

    @contextlib.contextmanager
    def interface_linked_to_unc(self):
        interface = self.game / "_forever_" / "Interface"
        real_lstat = os.lstat
        real_readlink = os.readlink
        touched = []
        reparse = types.SimpleNamespace(
            st_mode=stat.S_IFDIR | 0o755,
            st_size=0,
            st_file_attributes=stat.FILE_ATTRIBUTE_DIRECTORY | stat.FILE_ATTRIBUTE_REPARSE_POINT,
        )

        def lstat(path, *args, **kwargs):
            touched.append(Path(path))
            if Path(path) == interface:
                return reparse
            return real_lstat(path, *args, **kwargs)

        def readlink(path, *args, **kwargs):
            if Path(path) == interface:
                return "\\\\?\\UNC\\server\\share"
            return real_readlink(path, *args, **kwargs)

        with (
            patch.object(addon_install.os, "lstat", side_effect=lstat),
            patch.object(addon_install.os, "readlink", side_effect=readlink),
        ):
            yield interface, touched

    def test_existing_addons_folder_is_returned(self):
        self.assertEqual(self.folder(), self.addons)

    def test_missing_levels_give_the_deepest_existing_level(self):
        self.addons.rmdir()
        self.assertEqual(self.folder(), self.game / "_forever_" / "Interface")
        (self.game / "_forever_" / "Interface").rmdir()
        self.assertEqual(self.folder(), self.game / "_forever_")
        (self.game / "_forever_").rmdir()
        self.assertEqual(self.folder(), self.game)

    def test_level_linked_to_a_network_share_gives_none_without_looking_below(self):
        with self.interface_linked_to_unc() as (interface, touched):
            self.assertIsNone(self.folder())
        self.assertIn(interface, touched)
        self.assertEqual([path for path in touched if interface in path.parents], [])

    def test_addons_junction_to_a_local_directory_gives_the_target(self):
        elsewhere = self.root / "Elsewhere"
        self.addons.rmdir()
        self.make_junction(self.addons, elsewhere)
        self.assertEqual(self.folder(), elsewhere)

    def test_junction_to_a_non_fixed_drive_gives_none(self):
        self.addons.rmdir()
        self.make_junction(self.addons, self.root / "Elsewhere")
        self.assertIsNone(self.folder(is_fixed_drive=FirstUseCounter([True, False])))

    def test_game_that_is_not_on_a_fixed_drive_gives_none_without_touching_the_file_system(self):
        for game, is_fixed_drive in (
            (Path(r"\\host\share\WoW"), any_drive_is_fixed),
            (Path("relative"), any_drive_is_fixed),
            (Path(r"Z:\WoW"), no_drive_is_fixed),
        ):
            with self.subTest(game=game), patch.object(
                addon_install.os, "lstat", side_effect=AssertionError("touched")
            ):
                self.assertIsNone(self.folder(game, is_fixed_drive))

    def test_unreadable_level_or_missing_game_gives_none(self):
        real_lstat = os.lstat

        def lstat(path, *args, **kwargs):
            if Path(path) == self.addons:
                raise PermissionError("denied")
            return real_lstat(path, *args, **kwargs)

        with patch.object(addon_install.os, "lstat", side_effect=lstat):
            self.assertIsNone(self.folder())
        self.assertIsNone(self.folder(self.root / "Gone"))


class FirstUseCounter:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = 0

    def __call__(self, letter):
        index = min(self.calls, len(self.answers) - 1)
        self.calls += 1
        return self.answers[index]


class MultiHopTests(AddonTestCase):
    def build_chain(self):
        self.addons.rmdir()
        self.final = self.root / "Final"
        self.middle = self.root / "Middle"
        self.make_junction(self.middle, self.final)
        self.make_junction(self.addons, self.middle)

    def test_second_hop_rejected_is_linked_for_all_three(self):
        self.build_chain()
        (self.final / "AzerLator").mkdir()
        for name in ADDON_FILES:
            (self.final / "AzerLator" / name).write_bytes(b"old")

        def reject_second():
            return FirstUseCounter([True, True, False])

        self.assertEqual(
            addon_install.compare(self.game, self.source, is_fixed_drive=reject_second()),
            AddonState.LINKED,
        )
        self.assertEqual(
            addon_install.copy(self.game, self.source, is_fixed_drive=reject_second()),
            CopyResult.LINKED,
        )
        self.assertFalse(addon_install.remove(self.game, is_fixed_drive=reject_second()))
        self.assertEqual(self.installed_files(self.final / "AzerLator"), sorted(ADDON_FILES))
        for name in ADDON_FILES:
            self.assertEqual((self.final / "AzerLator" / name).read_bytes(), b"old")

    def test_second_hop_rejected_writes_nothing_into_the_final_directory(self):
        self.build_chain()
        answers = FirstUseCounter([True, True, False])
        result = addon_install.copy(self.game, self.source, is_fixed_drive=answers)
        self.assertEqual(result, CopyResult.LINKED)
        self.assertEqual(answers.calls, 3)
        self.assertEqual(self.installed_files(self.final), [])

    def test_two_local_hops_are_followed(self):
        self.build_chain()
        result = addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(result, CopyResult.COPIED)
        self.assertEqual(self.installed_files(self.final / "AzerLator"), sorted(ADDON_FILES))

    def test_link_in_the_ancestors_of_the_target_is_checked(self):
        self.addons.rmdir()
        final = self.root / "Final"
        (final / "Sub").mkdir(parents=True)
        middle = self.root / "Middle"
        self.make_junction(middle, final)
        self.make_junction(self.addons, middle / "Sub")
        rejected = addon_install.copy(self.game, self.source, is_fixed_drive=FirstUseCounter([True, True, False]))
        self.assertEqual(rejected, CopyResult.LINKED)
        self.assertEqual(self.installed_files(final / "Sub"), [])
        accepted = addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(accepted, CopyResult.COPIED)
        self.assertEqual(self.installed_files(final / "Sub" / "AzerLator"), sorted(ADDON_FILES))

    def test_cyclic_junctions_are_linked(self):
        self.addons.rmdir()
        other = self.root / "Other"
        self.make_junction(self.addons, other)
        other.rmdir()
        self.make_junction(other, self.addons)
        self.assertEqual(
            addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed),
            CopyResult.LINKED,
        )
        self.assertEqual(
            addon_install.compare(self.game, self.source, is_fixed_drive=any_drive_is_fixed),
            AddonState.LINKED,
        )
        self.assertFalse(addon_install.remove(self.game, is_fixed_drive=any_drive_is_fixed))


class LinkedAncestorOfGameTests(AddonTestCase):
    def build(self, create_game):
        self.real = self.root / "Real"
        self.junction = self.root / "J"
        self.make_junction(self.junction, self.real)
        self.linked_game = self.junction / "WoW"
        if create_game:
            (self.real / "WoW" / "_forever_" / "Interface" / "AddOns").mkdir(parents=True)

    @contextlib.contextmanager
    def recording_lstat(self):
        real_lstat = os.lstat
        touched = []

        def lstat(path, *args, **kwargs):
            touched.append(Path(path))
            return real_lstat(path, *args, **kwargs)

        with patch.object(addon_install.os, "lstat", side_effect=lstat):
            yield touched

    def assert_rejected(self, create_game):
        self.build(create_game)
        before = sorted(str(item) for item in self.real.rglob("*"))
        with self.recording_lstat() as touched:
            self.assertEqual(
                addon_install.copy(self.linked_game, self.source, is_fixed_drive=FirstUseCounter([True, False])),
                CopyResult.LINKED,
            )
            self.assertEqual(
                addon_install.compare(self.linked_game, self.source, is_fixed_drive=FirstUseCounter([True, False])),
                AddonState.LINKED,
            )
            self.assertFalse(
                addon_install.remove(self.linked_game, is_fixed_drive=FirstUseCounter([True, False]))
            )
        self.assertEqual(sorted(str(item) for item in self.real.rglob("*")), before)
        self.assertEqual([path for path in touched if self.linked_game in (path, *path.parents)], [])

    def test_missing_game_below_a_rejected_link_is_linked_and_untouched(self):
        self.assert_rejected(create_game=False)

    def test_existing_game_below_a_rejected_link_is_linked_and_untouched(self):
        self.assert_rejected(create_game=True)

    def test_missing_game_below_an_accepted_link_is_not_created(self):
        self.build(create_game=False)
        self.assertEqual(
            addon_install.copy(self.linked_game, self.source, is_fixed_drive=any_drive_is_fixed),
            CopyResult.NOT_WRITABLE,
        )
        self.assertEqual(
            addon_install.compare(self.linked_game, self.source, is_fixed_drive=any_drive_is_fixed),
            AddonState.MISSING,
        )
        self.assertTrue(addon_install.remove(self.linked_game, is_fixed_drive=any_drive_is_fixed))
        self.assertEqual(self.installed_files(self.real), [])

    def test_existing_game_below_an_accepted_link_is_copied_into_the_target(self):
        self.build(create_game=True)
        result = addon_install.copy(self.linked_game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(result, CopyResult.COPIED)
        installed = addon_install.addon_directory(self.real / "WoW")
        self.assertEqual(self.installed_files(installed), sorted(ADDON_FILES))


class GameGuardTests(AddonTestCase):
    def test_game_that_is_not_on_a_fixed_drive_is_linked_without_touching_the_file_system(self):
        for game, is_fixed_drive in (
            (Path(r"\\host\share\WoW"), any_drive_is_fixed),
            (Path("relative"), any_drive_is_fixed),
            (Path(r"Z:\WoW"), no_drive_is_fixed),
        ):
            with self.subTest(game=game), patch.object(
                addon_install.os, "lstat", side_effect=AssertionError("touched")
            ):
                self.assertEqual(
                    addon_install.compare(game, self.source, is_fixed_drive=is_fixed_drive),
                    AddonState.LINKED,
                )
                self.assertEqual(
                    addon_install.copy(game, self.source, is_fixed_drive=is_fixed_drive),
                    CopyResult.LINKED,
                )
                self.assertFalse(addon_install.remove(game, is_fixed_drive=is_fixed_drive))


class UnreadableLevelTests(AddonTestCase):
    @contextlib.contextmanager
    def denied_addons(self):
        real_lstat = os.lstat

        def lstat(path, *args, **kwargs):
            if Path(path) == self.addons:
                raise PermissionError("denied")
            return real_lstat(path, *args, **kwargs)

        with patch.object(addon_install.os, "lstat", side_effect=lstat):
            yield

    def test_copy_is_not_writable_and_creates_nothing(self):
        with self.denied_addons():
            result = addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(result, CopyResult.NOT_WRITABLE)
        self.assertEqual(self.installed_files(self.addons), [])

    def test_compare_is_different(self):
        with self.denied_addons():
            result = addon_install.compare(self.game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(result, AddonState.DIFFERENT)

    def test_remove_gives_false(self):
        self.fill_target()
        with self.denied_addons():
            self.assertFalse(addon_install.remove(self.game, is_fixed_drive=any_drive_is_fixed))
        self.assertEqual(self.installed_files(self.target), sorted(ADDON_FILES))


class CopyTests(AddonTestCase):
    def copy(self):
        return addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed)

    def test_hashes_match_and_unrelated_files_stay(self):
        self.target.mkdir()
        (self.target / "Other.txt").write_bytes(b"keep")
        (self.target / "AzerLator.lua").write_bytes(b"old")
        self.assertEqual(self.copy(), CopyResult.COPIED)
        for name in ADDON_FILES:
            self.assertEqual(digest_of(self.target / name), digest_of(self.source / name))
        self.assertEqual((self.target / "Other.txt").read_bytes(), b"keep")
        self.assertEqual(self.installed_files(self.target), sorted([*ADDON_FILES, "Other.txt"]))

    def test_chinese_path_is_copied(self):
        self.assertIn("游戏", str(self.target))
        self.assertEqual(self.copy(), CopyResult.COPIED)
        self.assertEqual(self.installed_files(self.target), sorted(ADDON_FILES))

    def test_only_the_three_files_are_copied(self):
        (self.source / "Extra.txt").write_bytes(b"x")
        self.copy()
        self.assertEqual(self.installed_files(self.target), sorted(ADDON_FILES))

    def test_replace_failure_on_the_second_file_is_not_writable_and_leaves_no_temporary(self):
        real_replace = os.replace
        calls = []

        def failing(source, destination):
            calls.append(destination)
            if len(calls) == 2:
                raise PermissionError("in use")
            real_replace(source, destination)

        with patch.object(addon_install.os, "replace", failing):
            result = self.copy()
        self.assertEqual(result, CopyResult.NOT_WRITABLE)
        leftovers = [name for name in self.installed_files(self.target) if name.endswith(".azerlator-tmp")]
        self.assertEqual(leftovers, [])

    def test_target_directory_that_is_a_file_is_not_writable(self):
        self.target.write_bytes(b"file")
        self.assertEqual(self.copy(), CopyResult.NOT_WRITABLE)

    def test_stale_temporary_file_does_not_block_copy(self):
        self.target.mkdir()
        (self.target / "AzerLator.lua.azerlator-tmp").write_bytes(b"stale")
        self.assertEqual(self.copy(), CopyResult.COPIED)
        self.assertEqual(self.installed_files(self.target), sorted(ADDON_FILES))


class LoggingTests(AddonTestCase):
    def messages(self, logs):
        return [record.getMessage() for record in logs.records]

    def assert_no_path_in(self, logs):
        for message in self.messages(logs):
            self.assertNotIn("某某", message)
            self.assertNotIn("游戏", message)
            self.assertNotIn(self.temp.name, message)

    def test_success_logs_result_only(self):
        with self.assertLogs("azerlator.addon_install", level="INFO") as logs:
            addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(self.messages(logs), ["Copy color block: copied"])
        self.assert_no_path_in(logs)

    def test_failure_logs_without_path(self):
        game = self.root / "某某"
        game.mkdir()
        target = addon_install.addon_directory(game)
        target.parent.mkdir(parents=True)
        target.write_bytes(b"file")
        with self.assertLogs("azerlator.addon_install", level="INFO") as logs:
            result = addon_install.copy(game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(result, CopyResult.NOT_WRITABLE)
        self.assertEqual(self.messages(logs), ["Copy color block: the folder is not writable"])
        self.assert_no_path_in(logs)

    def test_link_logs_without_path(self):
        self.addons.rmdir()
        self.make_junction(self.addons, self.root / "某某")
        with self.assertLogs("azerlator.addon_install", level="INFO") as logs:
            result = addon_install.copy(self.game, self.source, is_fixed_drive=no_drive_is_fixed)
        self.assertEqual(result, CopyResult.LINKED)
        self.assertEqual(self.messages(logs)[-1], "Copy color block: the target is a link, nothing written")
        self.assert_no_path_in(logs)


class RemoveTests(AddonTestCase):
    def remove(self):
        return addon_install.remove(self.game, is_fixed_drive=any_drive_is_fixed)

    def test_keeps_other_files_and_the_directory(self):
        self.fill_target()
        (self.target / "Other.txt").write_bytes(b"keep")
        self.assertTrue(self.remove())
        self.assertEqual(self.installed_files(self.target), ["Other.txt"])

    def test_removes_the_directory_when_only_own_files_were_there(self):
        self.fill_target()
        (self.target / "AzerLator.lua.azerlator-tmp").write_bytes(b"stale")
        self.assertTrue(self.remove())
        self.assertFalse(self.target.exists())
        self.assertTrue(self.addons.is_dir())

    def test_nothing_installed_is_still_true(self):
        self.assertTrue(self.remove())

    def test_unremovable_file_gives_false(self):
        self.fill_target()
        real_unlink = Path.unlink

        def unlink(path, missing_ok=False):
            if path.name == "AzerLator.toc":
                raise PermissionError("in use")
            return real_unlink(path, missing_ok=missing_ok)

        with patch.object(Path, "unlink", unlink):
            self.assertFalse(self.remove())
        self.assertTrue((self.target / "AzerLator.toc").exists())


class LanguageFileTests(AddonTestCase):
    def write(self, language=UILanguage.JA, game=None, is_fixed_drive=any_drive_is_fixed):
        return addon_install.write_language(game or self.game, language, is_fixed_drive=is_fixed_drive)

    def language_file(self):
        return self.target / addon_install.LANGUAGE_FILE

    def test_content_sets_the_private_language(self):
        for language in UILanguage:
            with self.subTest(language=language.value):
                self.assertEqual(addon_install.language_file_content(language),
                                 f'local _, addon = ...\naddon.language = "{language.value}"\n'.encode())

    def test_writes_into_an_existing_color_block_folder(self):
        self.fill_target()
        self.assertTrue(self.write())
        self.assertEqual(self.language_file().read_bytes(), addon_install.language_file_content(UILanguage.JA))
        self.assertEqual(self.installed_files(self.target), sorted([*ADDON_FILES, addon_install.LANGUAGE_FILE]))

    def test_overwrites_a_different_language(self):
        self.fill_target()
        self.language_file().write_bytes(b"broken")
        self.assertTrue(self.write(UILanguage.EN))
        self.assertEqual(self.language_file().read_bytes(), addon_install.language_file_content(UILanguage.EN))

    def test_same_content_is_not_written_again(self):
        self.fill_target()
        self.write()
        with patch.object(addon_install.os, "replace") as replace:
            self.assertTrue(self.write())
        replace.assert_not_called()

    def test_missing_color_block_folder_is_not_created(self):
        self.assertFalse(self.write())
        self.assertFalse(self.target.exists())

    def test_missing_game_folder_is_skipped(self):
        self.assertFalse(self.write(game=self.root / "不存在"))

    def test_linked_color_block_folder_is_skipped(self):
        self.make_junction(self.target, self.root / "别处")
        self.assertFalse(self.write())
        self.assertFalse((self.root / "别处" / addon_install.LANGUAGE_FILE).exists())

    def test_folder_that_is_a_file_is_skipped(self):
        self.target.write_bytes(b"file")
        self.assertFalse(self.write())

    def test_unwritable_folder_leaves_no_temporary(self):
        self.fill_target()
        with patch.object(addon_install.os, "replace", side_effect=PermissionError("in use")):
            self.assertFalse(self.write())
        self.assertEqual(self.installed_files(self.target), sorted(ADDON_FILES))

    def test_compare_ignores_the_language_file(self):
        addon_install.copy(self.game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.write()
        state = addon_install.compare(self.game, self.source, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(state, AddonState.SAME)

    def test_remove_deletes_the_language_file_and_the_folder(self):
        self.fill_target()
        self.write()
        (self.target / (addon_install.LANGUAGE_FILE + ".azerlator-tmp")).write_bytes(b"stale")
        self.assertTrue(addon_install.remove(self.game, is_fixed_drive=any_drive_is_fixed))
        self.assertFalse(self.target.exists())

    def test_logs_without_path(self):
        self.fill_target()
        with self.assertLogs("azerlator.addon_install", level="INFO") as logs:
            self.write()
            self.write(game=self.root / "不存在")
        messages = [record.getMessage() for record in logs.records]
        self.assertEqual(messages, ["Color block language: written",
                                    "Color block language: no color block folder, nothing written"])
        for message in messages:
            self.assertNotIn(self.temp.name, message)


class WriteLanguageEverywhereTests(AddonTestCase):
    def test_writes_every_recorded_game_folder(self):
        other = self.root / "别处"
        addon_install.addon_directory(other).mkdir(parents=True)
        self.fill_target()
        missing = self.root / "没有色块"
        (missing / "_forever_").mkdir(parents=True)
        for game in (self.game, other, missing):
            (game / "_forever_" / "Wow.exe").write_bytes(b"exe")
        records = InstallRecordStore(self.root / "数据")
        records.save(InstallRecord(current=other, installed=(self.game, missing, other)))
        addon_install.write_language_everywhere(records, UILanguage.ZH_HANT, is_fixed_drive=any_drive_is_fixed)
        expected = addon_install.language_file_content(UILanguage.ZH_HANT)
        for game in (self.game, other):
            with self.subTest(game=game.name):
                path = addon_install.addon_directory(game) / addon_install.LANGUAGE_FILE
                self.assertEqual(path.read_bytes(), expected)
        self.assertFalse(addon_install.addon_directory(missing).exists())

    def test_network_folder_is_not_touched(self):
        records = InstallRecordStore(self.root / "数据")
        records.save(InstallRecord(installed=(Path(r"\\server\share\World of Warcraft"),)))
        with patch.object(addon_install, "write_language") as write:
            addon_install.write_language_everywhere(records, UILanguage.JA, is_fixed_drive=any_drive_is_fixed)
        write.assert_not_called()

    def test_unreadable_record_writes_nothing(self):
        records = InstallRecordStore(self.root / "数据")
        records.path.parent.mkdir(parents=True)
        records.path.write_text("not json", encoding="utf-8")
        with patch.object(addon_install, "write_language") as write:
            addon_install.write_language_everywhere(records, UILanguage.JA, is_fixed_drive=any_drive_is_fixed)
        write.assert_not_called()

    def test_places_lists_installed_then_current_once(self):
        record = InstallRecord(current=self.game, installed=(self.root / "甲", self.game))
        self.assertEqual(record.places(), (self.root / "甲", self.game))


class InstallRecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "数据"
        self.store = InstallRecordStore(self.directory)

    def write(self, content):
        self.directory.mkdir(exist_ok=True)
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        (self.directory / "addon-installs.json").write_bytes(data)

    def test_missing_file_is_an_empty_record(self):
        self.assertEqual(self.store.load(), InstallRecord())

    def test_unusable_contents_are_an_empty_record(self):
        for content in (
            "",
            "[]",
            "not json",
            b"\xff\xfe\x00",
            '{"installed": 3}',
            '{"current": 3}',
            '{"installed": [1]}',
            '{"installed": ["C:\\\\a", 2]}',
            '{"current": "C:\\\\a", "installed": {"x": 1}}',
        ):
            with self.subTest(content=content):
                self.write(content)
                self.assertEqual(self.store.load(), InstallRecord())

    def test_load_does_not_validate_paths(self):
        self.write(json.dumps({"current": r"\\host\share", "installed": ["relative", r"Z:\x"]}))
        self.assertEqual(
            self.store.load(),
            InstallRecord(current=Path(r"\\host\share"), installed=(Path("relative"), Path(r"Z:\x"))),
        )

    def test_entries_with_nul_characters_are_dropped_one_by_one(self):
        self.write(json.dumps({"current": "C:\\a\u0000b", "installed": ["D:\\x\u0000", r"E:\WoW", "\u0000"]}))
        self.assertEqual(self.store.load(), InstallRecord(current=None, installed=(Path(r"E:\WoW"),)))
        self.write(json.dumps({"current": r"E:\WoW", "installed": ["F:\\\u0000"]}))
        self.assertEqual(self.store.load(), InstallRecord(current=Path(r"E:\WoW"), installed=()))

    def test_missing_keys_use_defaults(self):
        self.write("{}")
        self.assertEqual(self.store.load(), InstallRecord())

    def test_round_trip(self):
        record = InstallRecord(
            current=Path(r"D:\游戏\魔兽 世界"),
            installed=(Path(r"D:\游戏\魔兽 世界"), Path(r"E:\WoW")),
        )
        self.store.save(record)
        self.assertEqual(self.store.load(), record)

    def test_round_trip_without_current(self):
        record = InstallRecord(current=None, installed=(Path(r"E:\WoW"),))
        self.store.save(record)
        self.assertEqual(self.store.load(), record)

    def test_file_content_shape(self):
        self.store.save(InstallRecord(current=None, installed=(Path(r"E:\WoW"),)))
        content = json.loads((self.directory / "addon-installs.json").read_text(encoding="utf-8"))
        self.assertEqual(content, {"current": None, "installed": ["E:\\WoW"]})

    def test_save_leaves_no_temporary_file(self):
        self.store.save(InstallRecord())
        self.assertEqual([item.name for item in self.directory.iterdir()], ["addon-installs.json"])

    def test_default_directory_is_the_data_directory(self):
        with patch.object(addon_install, "data_directory", return_value=self.directory):
            store = InstallRecordStore()
        self.assertEqual(store.path, self.directory / "addon-installs.json")


if __name__ == "__main__":
    unittest.main()
