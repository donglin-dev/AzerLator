import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import azerlator

ROOT = Path(__file__).resolve().parents[1]


def load_check_release_tag():
    spec = importlib.util.spec_from_file_location("check_release_tag", ROOT / "tools/check_release_tag.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_release_tag = load_check_release_tag()


class TagProblemTests(unittest.TestCase):
    def test_matching_tag_has_no_problem(self):
        self.assertIsNone(check_release_tag.tag_problem("v0.4.1", "0.4.1"))

    def test_other_tags_are_problems(self):
        for tag in ("v0.4.2", "0.4.1", "v0.4.1-rc1", "V0.4.1", "v0.4.1 ", "", "refs/tags/v0.4.1", "v0.4"):
            with self.subTest(tag=tag):
                problem = check_release_tag.tag_problem(tag, "0.4.1")
                self.assertIn("v0.4.1", problem)
                self.assertIn(repr(tag), problem)


class SourceVersionTests(unittest.TestCase):
    def test_reads_the_version_of_this_repository(self):
        self.assertEqual(check_release_tag.source_version(ROOT), azerlator.__version__)

    def test_missing_version_is_an_error(self):
        with tempfile.TemporaryDirectory() as root:
            package = Path(root) / "src" / "azerlator"
            package.mkdir(parents=True)
            (package / "__init__.py").write_text("name = 'x'\n", encoding="utf-8")
            with self.assertRaises(check_release_tag.TagError):
                check_release_tag.source_version(Path(root))


class MainTests(unittest.TestCase):
    def run_main(self, arguments):
        output = io.StringIO()
        with redirect_stdout(output):
            code = check_release_tag.main(arguments)
        return code, output.getvalue()

    def test_matching_tag_exits_with_zero(self):
        code, output = self.run_main(["--tag", f"v{azerlator.__version__}"])
        self.assertEqual(code, 0)
        self.assertIn(azerlator.__version__, output)

    def test_mismatched_tag_exits_with_one(self):
        code, output = self.run_main(["--tag", "v99.0.0"])
        self.assertEqual(code, 1)
        self.assertIn("v99.0.0", output)

    def test_tag_is_required(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            check_release_tag.main([])


class CommandLineTests(unittest.TestCase):
    def run_script(self, tag):
        return subprocess.run(
            [sys.executable, str(ROOT / "tools/check_release_tag.py"), "--tag", tag],
            env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            capture_output=True,
            check=False,
        )

    def test_reports_in_utf8_whatever_the_console_encoding_is(self):
        matching = self.run_script(f"v{azerlator.__version__}")
        self.assertEqual(matching.returncode, 0, matching.stderr)
        self.assertIn("一致", matching.stdout.decode("utf-8"))
        mismatched = self.run_script("v99.0.0")
        self.assertEqual(mismatched.returncode, 1, mismatched.stderr)
        self.assertIn("标签应当是", mismatched.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
