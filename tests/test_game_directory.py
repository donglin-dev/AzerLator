import contextlib
import os
import stat
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from azerlator import game_directory
from azerlator.game_directory import Rejection

NETWORK_LINK_TARGET = r"\\host\share"


def any_drive_is_fixed(letter):
    return True


def no_drive_is_fixed(letter):
    return False


def fail_if_called(letter):
    raise AssertionError("is_fixed_drive was called")


def make_game(parent, name="World of Warcraft"):
    root = Path(parent) / name
    (root / "_forever_" / "Interface" / "AddOns").mkdir(parents=True)
    (root / "_forever_" / "Wow.exe").write_bytes(b"")
    return root


def returning(value):
    return lambda: value


def no_running_game():
    return None


def no_drives():
    return []


class NormalizeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = make_game(self.temp.name)

    def normalize(self, chosen, is_fixed_drive=any_drive_is_fixed):
        return game_directory.normalize(chosen, is_fixed_drive=is_fixed_drive)

    def test_root_forever_and_addons_all_give_the_root(self):
        for chosen in (
            self.root,
            self.root / "_forever_",
            self.root / "_forever_" / "Interface" / "AddOns",
        ):
            with self.subTest(chosen=chosen):
                self.assertEqual(self.normalize(chosen), self.root)

    def test_chinese_and_spaces_in_the_name(self):
        root = make_game(self.temp.name, "魔兽 世界 测试")
        self.assertEqual(self.normalize(root), root)

    def test_without_wow_exe_is_not_game(self):
        empty = Path(self.temp.name) / "empty"
        empty.mkdir()
        self.assertEqual(self.normalize(empty), Rejection.NOT_GAME)

    def test_four_levels_below_the_root_is_not_game(self):
        deep = self.root / "_forever_" / "Interface" / "AddOns" / "Other"
        deep.mkdir()
        self.assertEqual(self.normalize(deep), Rejection.NOT_GAME)

    def test_unc_path_is_network_without_touching_the_file_system(self):
        with patch.object(game_directory.os, "lstat", side_effect=AssertionError("touched")):
            result = self.normalize(Path(r"\\host\share\WoW"), is_fixed_drive=fail_if_called)
        self.assertEqual(result, Rejection.NETWORK)

    def test_non_fixed_drive_is_network_without_touching_the_file_system(self):
        with patch.object(game_directory.os, "lstat", side_effect=AssertionError("touched")):
            result = self.normalize(Path(r"Z:\WoW"), is_fixed_drive=no_drive_is_fixed)
        self.assertEqual(result, Rejection.NETWORK)

    def test_relative_path_is_network_without_touching_the_file_system(self):
        with patch.object(game_directory.os, "lstat", side_effect=AssertionError("touched")):
            result = self.normalize(Path("WoW"), is_fixed_drive=fail_if_called)
        self.assertEqual(result, Rejection.NETWORK)

    def test_drive_letter_is_passed_to_the_fixed_drive_check(self):
        seen = []

        def record(letter):
            seen.append(letter)
            return True

        self.normalize(self.root, is_fixed_drive=record)
        self.assertEqual(seen, [str(self.root)[0]])

    def make_junction(self, link, target):
        completed = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            self.skipTest("cannot create a junction")

    def test_forever_linked_to_network_is_not_game_without_probing_wow_exe(self):
        real_lstat = os.lstat
        reparse = types.SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)

        def lstat(path, *args, **kwargs):
            if Path(path).name == "_forever_":
                return reparse
            return real_lstat(path, *args, **kwargs)

        probed = []

        def recording_lstat(path, *args, **kwargs):
            probed.append(Path(path))
            return lstat(path, *args, **kwargs)

        with (
            patch.object(game_directory.os, "lstat", side_effect=recording_lstat),
            patch.object(game_directory.os, "readlink", return_value=NETWORK_LINK_TARGET),
        ):
            result = self.normalize(self.root)
        self.assertEqual(result, Rejection.NOT_GAME)
        self.assertEqual([path for path in probed if path.name == "Wow.exe"], [])

    def test_forever_linked_to_a_local_fixed_drive_passes(self):
        real = Path(self.temp.name) / "Real"
        (real / "_forever_").mkdir(parents=True)
        (real / "_forever_" / "Wow.exe").write_bytes(b"")
        linked = Path(self.temp.name) / "Linked"
        linked.mkdir()
        self.make_junction(linked / "_forever_", real / "_forever_")
        self.assertEqual(self.normalize(linked), linked)

    def test_candidate_linked_to_network_is_not_game(self):
        reparse = types.SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with (
            patch.object(game_directory.os, "lstat", return_value=reparse),
            patch.object(game_directory.os, "readlink", return_value=NETWORK_LINK_TARGET),
        ):
            result = self.normalize(self.root)
        self.assertEqual(result, Rejection.NOT_GAME)

    def test_unreadable_probe_counts_as_missing(self):
        real_lstat = os.lstat

        def lstat(path, *args, **kwargs):
            if Path(path).name == "Wow.exe":
                raise PermissionError("denied")
            return real_lstat(path, *args, **kwargs)

        with patch.object(game_directory.os, "lstat", side_effect=lstat):
            self.assertEqual(self.normalize(self.root), Rejection.NOT_GAME)

    def test_wow_exe_that_is_a_reparse_point_counts_as_missing(self):
        real_lstat = os.lstat
        reparse = types.SimpleNamespace(
            st_mode=stat.S_IFREG | 0o644,
            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
        )

        def lstat(path, *args, **kwargs):
            if Path(path).name == "Wow.exe":
                return reparse
            return real_lstat(path, *args, **kwargs)

        with patch.object(game_directory.os, "lstat", side_effect=lstat):
            self.assertEqual(self.normalize(self.root), Rejection.NOT_GAME)

    def test_wow_exe_that_is_a_symlink_counts_as_missing(self):
        other = Path(self.temp.name) / "other.exe"
        other.write_bytes(b"")
        game = Path(self.temp.name) / "Linked Exe"
        (game / "_forever_").mkdir(parents=True)
        try:
            os.symlink(other, game / "_forever_" / "Wow.exe")
        except OSError:
            self.skipTest("cannot create a symbolic link")
        self.assertEqual(self.normalize(game), Rejection.NOT_GAME)

    def test_second_hop_to_a_non_fixed_drive_is_not_game(self):
        final = Path(self.temp.name) / "Final"
        (final / "_forever_").mkdir(parents=True)
        (final / "_forever_" / "Wow.exe").write_bytes(b"")
        middle = Path(self.temp.name) / "Middle"
        self.make_junction(middle, final)
        game = Path(self.temp.name) / "Hopped"
        game.mkdir()
        self.make_junction(game / "_forever_", middle / "_forever_")
        answers = iter([True, True, False])
        result = self.normalize(game, is_fixed_drive=lambda letter: next(answers))
        self.assertEqual(result, Rejection.NOT_GAME)


class CandidatesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.missing_db = Path(self.temp.name) / "missing.db"

    def candidates(self, running_game=no_running_game, product_db=None, drives=no_drives):
        return list(
            game_directory.candidates(
                running_game=running_game,
                product_db=product_db or self.missing_db,
                drives=drives,
            )
        )

    def test_running_game_goes_up_two_levels(self):
        result = self.candidates(running_game=lambda: Path(r"D:\Games\WoW\_retail_\Wow.exe"))
        self.assertEqual(result, [Path(r"D:\Games\WoW")])

    def test_running_game_with_too_few_levels_is_skipped(self):
        for executable in (Path("C:\\"), Path(r"C:\Wow.exe"), Path("Wow.exe")):
            with self.subTest(executable=executable):
                self.assertEqual(self.candidates(running_game=returning(executable)), [])

    def test_product_db_paths_use_backslashes(self):
        db = Path(self.temp.name) / "product.db"
        db.write_bytes(b"\x00\x01junk\x00" + "E:/游戏/魔兽 世界".encode() + b"\x00\xff\xfe")
        self.assertEqual(self.candidates(product_db=db), [Path(r"E:\游戏\魔兽 世界")])

    def test_missing_product_db_gives_nothing(self):
        self.assertEqual(self.candidates(), [])

    def test_garbage_product_db_gives_nothing(self):
        db = Path(self.temp.name) / "product.db"
        db.write_bytes(bytes(range(32)) * 10 + b"\xff\xfe\xfd")
        self.assertEqual(self.candidates(product_db=db), [])

    def test_unreadable_product_db_is_skipped(self):
        self.assertEqual(self.candidates(product_db=Path(self.temp.name)), [])

    def test_common_locations_on_each_fixed_drive(self):
        result = self.candidates(drives=lambda: ["C", "D"])
        self.assertEqual(
            result,
            [
                Path(r"C:\Program Files (x86)\World of Warcraft"),
                Path(r"C:\Program Files\World of Warcraft"),
                Path(r"C:\World of Warcraft"),
                Path(r"D:\Program Files (x86)\World of Warcraft"),
                Path(r"D:\Program Files\World of Warcraft"),
                Path(r"D:\World of Warcraft"),
            ],
        )

    def test_order_is_running_game_then_database_then_common_locations(self):
        db = Path(self.temp.name) / "product.db"
        db.write_bytes(b"\x00F:\\DbGame\x00")
        result = self.candidates(
            running_game=lambda: Path(r"D:\Run\_retail_\Wow.exe"),
            product_db=db,
            drives=lambda: ["C"],
        )
        self.assertEqual(result[0], Path(r"D:\Run"))
        self.assertEqual(result[1], Path(r"F:\DbGame"))
        self.assertEqual(result[2], Path(r"C:\Program Files (x86)\World of Warcraft"))


class FindTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.missing_db = Path(self.temp.name) / "missing.db"

    def find(self, **overrides):
        arguments = {
            "running_game": no_running_game,
            "product_db": self.missing_db,
            "drives": no_drives,
            "is_fixed_drive": any_drive_is_fixed,
        }
        arguments.update(overrides)
        return game_directory.find(**arguments)

    def test_second_candidate_is_used_when_the_first_is_invalid(self):
        root = make_game(self.temp.name, "Second")
        db = Path(self.temp.name) / "product.db"
        db.write_bytes(b"\x00" + str(root).encode() + b"\x00")
        result = self.find(
            running_game=lambda: Path(self.temp.name) / "Nothing" / "_retail_" / "Wow.exe",
            product_db=db,
        )
        self.assertEqual(result, root)

    def test_nothing_found_gives_none(self):
        self.assertIsNone(self.find())

    def test_missing_programdata_skips_the_database(self):
        environment = {key: value for key, value in os.environ.items() if key != "PROGRAMDATA"}
        with patch.dict(os.environ, environment, clear=True):
            self.assertIsNone(game_directory.default_product_db())
            self.assertIsNone(
                game_directory.find(
                    running_game=no_running_game,
                    drives=no_drives,
                    is_fixed_drive=any_drive_is_fixed,
                )
            )

    def test_default_running_game_finds_nothing(self):
        self.assertIsNone(game_directory.default_running_game())


class FindLoggingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.missing_db = Path(self.temp.name) / "missing.db"

    def assert_no_path_in(self, logs):
        for record in logs.records:
            message = record.getMessage()
            self.assertNotIn("某某", message)
            self.assertNotIn("Games", message)
            self.assertNotIn(self.temp.name, message)

    def find(self, **overrides):
        arguments = {
            "running_game": no_running_game,
            "product_db": self.missing_db,
            "drives": no_drives,
            "is_fixed_drive": any_drive_is_fixed,
        }
        arguments.update(overrides)
        return game_directory.find(**arguments)

    def test_database_success_logs_source_without_path(self):
        root = make_game(self.temp.name, "某某")
        db = Path(self.temp.name) / "product.db"
        db.write_bytes(b"\x00" + str(root).encode() + b"\x00")
        with self.assertLogs("azerlator.game_directory", level="INFO") as logs:
            result = self.find(product_db=db)
        self.assertEqual(result, root)
        self.assertEqual(
            [record.getMessage() for record in logs.records],
            ["Game folder: from the Battle.net data file, accepted"],
        )
        self.assert_no_path_in(logs)

    def test_running_game_success_logs_source_without_path(self):
        root = make_game(self.temp.name, "某某")
        with self.assertLogs("azerlator.game_directory", level="INFO") as logs:
            self.find(running_game=lambda: root / "_forever_" / "Wow.exe")
        self.assertEqual(
            [record.getMessage() for record in logs.records],
            ["Game folder: from the running game, accepted"],
        )
        self.assert_no_path_in(logs)

    def test_common_location_success_logs_source_without_path(self):
        make_game(self.temp.name, "某某")
        with (
            patch.object(game_directory, "COMMON_LOCATIONS", ("某某",)),
            patch.object(game_directory, "drive_root", return_value=self.temp.name),
            self.assertLogs("azerlator.game_directory", level="INFO") as logs,
        ):
            result = self.find(drives=lambda: ["C"])
        self.assertEqual(result, Path(self.temp.name) / "某某")
        self.assertEqual(
            [record.getMessage() for record in logs.records],
            ["Game folder: from a common location, accepted"],
        )
        self.assert_no_path_in(logs)

    def test_failure_logs_without_path(self):
        db = Path(self.temp.name) / "product.db"
        db.write_bytes(b"\x00D:\\Games\\\xe6\x9f\x90\xe6\x9f\x90\x00")
        with self.assertLogs("azerlator.game_directory", level="INFO") as logs:
            result = self.find(
                running_game=lambda: Path("D:\\Games\\某某\\_retail_\\Wow.exe"),
                product_db=db,
            )
        self.assertIsNone(result)
        self.assertEqual([record.getMessage() for record in logs.records], ["Game folder: not found"])
        self.assert_no_path_in(logs)


class ResolveLinkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    @contextlib.contextmanager
    def fake_links(self, targets):
        reparse = types.SimpleNamespace(
            st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT
        )
        plain = types.SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0)
        links = {Path(link): target for link, target in targets.items()}

        def lstat(path, *args, **kwargs):
            return reparse if Path(path) in links else plain

        def readlink(path):
            target = links[Path(path)]
            if isinstance(target, Exception):
                raise target
            return target

        with (
            patch.object(game_directory.os, "lstat", side_effect=lstat),
            patch.object(game_directory.os, "readlink", side_effect=readlink),
        ):
            yield

    def fake_link(self, target):
        return self.fake_links({r"C:\link": target})

    def resolve(self, is_fixed_drive=any_drive_is_fixed):
        return game_directory.resolve_link(Path(r"C:\link"), is_fixed_drive=is_fixed_drive)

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

    def test_plain_directory_is_returned_unchanged(self):
        plain = Path(self.temp.name) / "plain"
        plain.mkdir()
        result = game_directory.resolve_link(plain, is_fixed_drive=fail_if_called)
        self.assertEqual(result, plain)

    def test_missing_path_gives_none(self):
        missing = Path(self.temp.name) / "missing"
        self.assertIsNone(game_directory.resolve_link(missing, is_fixed_drive=any_drive_is_fixed))

    def test_network_path_gives_none_without_touching_the_file_system(self):
        with patch.object(game_directory.os, "lstat", side_effect=AssertionError("touched")):
            result = game_directory.resolve_link(Path(r"\\host\share\x"), is_fixed_drive=any_drive_is_fixed)
        self.assertIsNone(result)

    def test_junction_to_a_local_directory_gives_its_target(self):
        target = Path(self.temp.name) / "target"
        link = Path(self.temp.name) / "link"
        self.make_junction(link, target)
        result = game_directory.resolve_link(link, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(os.path.normcase(str(result)), os.path.normcase(str(target)))

    def test_two_real_junctions_give_the_final_directory(self):
        final = Path(self.temp.name) / "final"
        middle = Path(self.temp.name) / "middle"
        link = Path(self.temp.name) / "link"
        self.make_junction(middle, final)
        self.make_junction(link, middle)
        result = game_directory.resolve_link(link, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(os.path.normcase(str(result)), os.path.normcase(str(final)))

    def test_second_real_hop_is_checked(self):
        final = Path(self.temp.name) / "final"
        middle = Path(self.temp.name) / "middle"
        link = Path(self.temp.name) / "link"
        self.make_junction(middle, final)
        self.make_junction(link, middle)
        answers = iter([True, False])
        result = game_directory.resolve_link(link, is_fixed_drive=lambda letter: next(answers))
        self.assertIsNone(result)

    def test_link_in_the_ancestors_of_the_target_is_checked(self):
        final = Path(self.temp.name) / "final"
        (final / "sub").mkdir(parents=True)
        middle = Path(self.temp.name) / "middle"
        link = Path(self.temp.name) / "link"
        self.make_junction(middle, final)
        self.make_junction(link, middle / "sub")
        answers = iter([True, False])
        self.assertIsNone(game_directory.resolve_link(link, is_fixed_drive=lambda letter: next(answers)))
        result = game_directory.resolve_link(link, is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(os.path.normcase(str(result)), os.path.normcase(str(final / "sub")))

    def test_link_in_the_ancestors_of_the_path_is_followed(self):
        with self.fake_links({r"C:\a": r"D:\Real"}):
            result = game_directory.resolve_link(Path(r"C:\a\b\c"), is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(result, Path(r"D:\Real\b\c"))

    def test_second_hop_to_the_network_gives_none(self):
        with self.fake_links({r"C:\link": r"D:\mid", r"D:\mid": NETWORK_LINK_TARGET}):
            self.assertIsNone(self.resolve())

    def test_cycle_gives_none(self):
        with self.fake_links({r"C:\a": r"C:\b", r"C:\b": r"C:\a"}):
            result = game_directory.resolve_link(Path(r"C:\a"), is_fixed_drive=any_drive_is_fixed)
        self.assertIsNone(result)

    def test_real_cycle_gives_none(self):
        first = Path(self.temp.name) / "first"
        second = Path(self.temp.name) / "second"
        self.make_junction(first, second)
        second.rmdir()
        self.make_junction(second, first)
        self.assertIsNone(game_directory.resolve_link(first, is_fixed_drive=any_drive_is_fixed))

    def chain(self, length):
        names = [rf"C:\chain{index}" for index in range(length)]
        links = {names[index]: names[index + 1] for index in range(length - 1)}
        links[names[-1]] = r"C:\end"
        return names, links

    def test_chain_at_the_hop_limit_is_resolved(self):
        names, links = self.chain(game_directory.MAX_LINK_HOPS)
        with self.fake_links(links):
            result = game_directory.resolve_link(Path(names[0]), is_fixed_drive=any_drive_is_fixed)
        self.assertEqual(result, Path(r"C:\end"))

    def test_chain_over_the_hop_limit_gives_none(self):
        names, links = self.chain(game_directory.MAX_LINK_HOPS + 1)
        with self.fake_links(links):
            result = game_directory.resolve_link(Path(names[0]), is_fixed_drive=any_drive_is_fixed)
        self.assertIsNone(result)

    def test_prefixed_local_target_loses_the_prefix(self):
        with self.fake_link(r"\\?\D:\Games\WoW"):
            self.assertEqual(self.resolve(), Path(r"D:\Games\WoW"))

    def test_network_target_gives_none(self):
        with self.fake_link(r"\\host\share"):
            self.assertIsNone(self.resolve())

    def test_prefixed_unc_target_gives_none(self):
        with self.fake_link(r"\\?\UNC\host\share\WoW"):
            self.assertIsNone(self.resolve())

    def test_target_on_a_non_fixed_drive_gives_none(self):
        with self.fake_link(r"Z:\WoW"):
            self.assertIsNone(self.resolve(no_drive_is_fixed))

    def test_unreadable_target_gives_none(self):
        with self.fake_link(OSError("denied")):
            self.assertIsNone(self.resolve())


class DefaultDriveQueryTests(unittest.TestCase):
    def test_system_drive_is_fixed(self):
        letter = os.environ["SystemDrive"][0]
        self.assertTrue(game_directory.windows_is_fixed_drive(letter))

    def test_listed_drives_include_the_system_drive(self):
        letter = os.environ["SystemDrive"][0].upper()
        listed = [item.upper() for item in game_directory.windows_fixed_drives()]
        self.assertIn(letter, listed)


if __name__ == "__main__":
    unittest.main()
