import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD_NAME = b"azerlingo"
FILES_THAT_MAY_HOLD_THE_OLD_NAME = frozenset({
    "docs/adr/0013-rename-to-azerlator.md",
    "tests/test_other_addon_folder.py",
    "tests/test_old_name.py",
})


def tracked_files() -> list[str]:
    try:
        completed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise unittest.SkipTest(f"git ls-files is not available: {error}") from error
    return [name for name in completed.stdout.decode("utf-8").split("\0") if name]


def holds_old_name(content: bytes) -> bool:
    return OLD_NAME in content.lower()


class OldNameTests(unittest.TestCase):
    def setUp(self):
        self.names = [name for name in tracked_files() if (ROOT / name).is_file()]

    def test_no_tracked_path_holds_the_old_name(self):
        found = [name for name in self.names if holds_old_name(name.encode("utf-8"))]

        self.assertEqual(found, [])

    def test_only_listed_files_hold_the_old_name(self):
        found = {name for name in self.names if holds_old_name((ROOT / name).read_bytes())}

        self.assertEqual(sorted(found - FILES_THAT_MAY_HOLD_THE_OLD_NAME), [])

    def test_every_listed_file_still_holds_the_old_name(self):
        for name in sorted(FILES_THAT_MAY_HOLD_THE_OLD_NAME):
            with self.subTest(name=name):
                self.assertTrue(holds_old_name((ROOT / name).read_bytes()))


if __name__ == "__main__":
    unittest.main()
