import re
import tomllib
import unittest
from pathlib import Path

import azerlator
from azerlator import diagnostics
from azerlator.chat_source import MAX_ADDON_VERSION

ROOT = Path(__file__).resolve().parents[1]


class VersionTests(unittest.TestCase):
    def test_version_is_three_numbers_that_fit_in_the_color_block(self):
        self.assertRegex(azerlator.__version__, r"^\d+\.\d+\.\d+$")
        numbers = tuple(int(part) for part in azerlator.__version__.split("."))
        self.assertTrue(all(number <= limit for number, limit in zip(numbers, MAX_ADDON_VERSION, strict=True)))

    def test_addon_toc_matches_program_version(self):
        toc = (ROOT / "addon/AzerLator/AzerLator.toc").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^## Version: (.*)$", toc, re.MULTILINE), [azerlator.__version__])

    def test_user_guide_examples_show_program_version(self):
        guides = {
            "docs/user-guide.md": "“AzerLator {}”|“Color block in the game {}”",
            "docs/user-guide.zh-Hans.md": "「AzerLator {}」|「游戏里的色块 {}」",
            "docs/user-guide.zh-Hant.md": "「AzerLator {}」|「遊戲裡的色塊 {}」",
            "docs/user-guide.ja.md": "「AzerLator {}」|「ゲーム内のカラーブロック {}」",
        }
        number = r"(\d+\.\d+\.\d+)"
        for name, quoted in guides.items():
            guide = (ROOT / name).read_text(encoding="utf-8")
            examples = re.findall(rf"AzerLator-{number}-setup\.exe|" + quoted.replace("{}", number), guide)
            shown = [version for example in examples for version in example if version]
            with self.subTest(guide=name):
                self.assertEqual(shown, [azerlator.__version__] * 3)

    def test_pyproject_reads_version_from_package(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertNotIn("version", project["project"])
        self.assertEqual(project["project"]["dynamic"], ["version"])
        self.assertEqual(project["tool"]["setuptools"]["dynamic"]["version"], {"attr": "azerlator.__version__"})

    def test_log_reports_program_version(self):
        self.assertEqual(diagnostics._program_version(), azerlator.__version__)
