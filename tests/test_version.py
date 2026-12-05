import re
import tomllib
import unittest
from pathlib import Path

import azerlingo
from azerlingo import diagnostics
from azerlingo.chat_source import MAX_ADDON_VERSION

ROOT = Path(__file__).resolve().parents[1]


class VersionTests(unittest.TestCase):
    def test_version_is_three_numbers_that_fit_in_the_color_block(self):
        self.assertRegex(azerlingo.__version__, r"^\d+\.\d+\.\d+$")
        numbers = tuple(int(part) for part in azerlingo.__version__.split("."))
        self.assertTrue(all(number <= limit for number, limit in zip(numbers, MAX_ADDON_VERSION, strict=True)))

    def test_addon_toc_matches_program_version(self):
        toc = (ROOT / "addon/AzerLingo/AzerLingo.toc").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^## Version: (.*)$", toc, re.MULTILINE), [azerlingo.__version__])

    def test_user_guide_examples_show_program_version(self):
        guides = {
            "docs/user-guide.md": "“AzerLingo {}”|“Color block in the game {}”",
            "docs/user-guide.zh-Hans.md": "「AzerLingo {}」|「游戏里的色块 {}」",
            "docs/user-guide.zh-Hant.md": "「AzerLingo {}」|「遊戲裡的色塊 {}」",
            "docs/user-guide.ja.md": "「AzerLingo {}」|「ゲーム内のカラーブロック {}」",
        }
        number = r"(\d+\.\d+\.\d+)"
        for name, quoted in guides.items():
            guide = (ROOT / name).read_text(encoding="utf-8")
            examples = re.findall(rf"AzerLingo-{number}-setup\.exe|" + quoted.replace("{}", number), guide)
            shown = [version for example in examples for version in example if version]
            with self.subTest(guide=name):
                self.assertEqual(shown, [azerlingo.__version__] * 3)

    def test_pyproject_reads_version_from_package(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertNotIn("version", project["project"])
        self.assertEqual(project["project"]["dynamic"], ["version"])
        self.assertEqual(project["tool"]["setuptools"]["dynamic"]["version"], {"attr": "azerlingo.__version__"})

    def test_log_reports_program_version(self):
        self.assertEqual(diagnostics._program_version(), azerlingo.__version__)
