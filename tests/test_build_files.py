import ast
import re
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

from azerlator.mouse_process import HELPER_ARGUMENT

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
FORBIDDEN_PACKAGES = ("pillow", "resvg", "lupa", "ruff", "pip-tools", "pip-audit")


def requirement_blocks(text: str) -> list[str]:
    blocks = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0].isspace() and blocks:
            blocks[-1] += "\n" + line
        else:
            blocks.append(line)
    return blocks


class PythonVersionFileTests(unittest.TestCase):
    def test_python_version_is_three_numbers(self):
        text = (PACKAGING / "python-version.txt").read_text(encoding="utf-8")
        self.assertRegex(text.strip(), r"^\d+\.\d+\.\d+$")
        self.assertEqual(text.strip(), "3.14.10")

    def packaging_major_minor(self) -> tuple[str, str]:
        major, minor, _ = (PACKAGING / "python-version.txt").read_text(encoding="utf-8").strip().split(".")
        return major, minor

    def project_settings(self) -> dict:
        return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def test_lowest_supported_python_is_the_packaging_python(self):
        major, minor = self.packaging_major_minor()
        self.assertEqual(self.project_settings()["project"]["requires-python"], f">={major}.{minor}")

    def test_ruff_targets_the_packaging_python(self):
        major, minor = self.packaging_major_minor()
        self.assertEqual(self.project_settings()["tool"]["ruff"]["target-version"], f"py{major}{minor}")


class RequirementsInputTests(unittest.TestCase):
    def test_input_lists_runtime_and_build_tools(self):
        lines = (PACKAGING / "requirements-build.in").read_text(encoding="utf-8").split()
        self.assertEqual(lines, ["httpx>=0.28,<1", "pyinstaller", "build", "setuptools>=77"])


class RequirementsLockTests(unittest.TestCase):
    def setUp(self):
        self.text = (PACKAGING / "requirements-build.txt").read_text(encoding="utf-8")
        self.blocks = requirement_blocks(self.text)

    def test_every_package_is_pinned_with_a_hash(self):
        self.assertTrue(self.blocks)
        for block in self.blocks:
            with self.subTest(block=block.splitlines()[0]):
                self.assertRegex(block.splitlines()[0], r"^[A-Za-z0-9._-]+==[^\s\\]+")
                self.assertRegex(block, r"--hash=sha256:[0-9a-f]{64}")

    def test_lock_contains_build_tools(self):
        names = {block.split("==")[0].lower() for block in self.blocks}
        self.assertTrue({"httpx", "pyinstaller", "build", "setuptools"} <= names, names)

    def test_lock_has_no_development_tools(self):
        lowered = self.text.lower()
        for name in FORBIDDEN_PACKAGES:
            with self.subTest(name=name):
                self.assertNotIn(name, lowered)

    def test_lock_header_has_no_absolute_path(self):
        self.assertIsNone(re.search(r"[A-Za-z]:[\\/]", self.text))


class SpecTests(unittest.TestCase):
    def setUp(self):
        self.text = (PACKAGING / "azerlator.spec").read_text(encoding="utf-8")

    def test_spec_builds_a_windowed_folder_without_upx(self):
        self.assertIn("upx=False", self.text)
        self.assertIn("console=False", self.text)
        self.assertNotIn("onefile", self.text.lower())
        self.assertIn('name="AzerLator"', self.text)
        self.assertIn("launch.py", self.text)
        self.assertIn("azerlator.ico", self.text)

    def left_out_prefixes(self) -> tuple[str, ...]:
        for node in ast.parse(self.text).body:
            if isinstance(node, ast.Assign) and node.targets[0].id == "C_RUNTIME_THAT_WINDOWS_HAS":
                return ast.literal_eval(node.value)
        self.fail("the spec does not name the C runtime files it leaves out")

    def test_spec_leaves_out_the_c_runtime_that_windows_already_has(self):
        prefixes = self.left_out_prefixes()
        for name in ("ucrtbase.dll", "api-ms-win-crt-runtime-l1-1-0.dll", "api-ms-win-core-file-l1-2-0.dll"):
            self.assertTrue(name.startswith(prefixes), name)
        for name in ("python314.dll", "vcruntime140.dll", "tcl90.dll", "libssl-3.dll", "_tkinter.pyd"):
            self.assertFalse(name.startswith(prefixes), name)
        self.assertIn("Path(entry[0]).name.lower().startswith(C_RUNTIME_THAT_WINDOWS_HAS)", self.text)

    def test_spec_collects_only_the_binaries_that_ship(self):
        collect = self.text[self.text.index("COLLECT(") :]
        self.assertIn("ships_with_azerlator", collect)
        self.assertNotRegex(collect, r"(?m)^\s*analysis\.binaries,")

    def test_spec_has_no_comments_and_no_source_path(self):
        self.assertNotRegex(self.text, r"(?m)^\s*#")
        self.assertNotRegex(self.text, r"pathex\s*=\s*\[\s*[^\]\s]")

    def test_spec_builds_a_folder_without_upx_or_elevation(self):
        self.assertRegex(self.text, r"exclude_binaries\s*=\s*True")
        self.assertIn("COLLECT(", self.text)
        self.assertNotIn("uac_admin", self.text)
        exe_block = self.text[self.text.index("EXE(") : self.text.index("COLLECT(")]
        collect_block = self.text[self.text.index("COLLECT(") :]
        self.assertEqual(exe_block.count("upx=False"), 1)
        self.assertEqual(collect_block.count("upx=False"), 1)
        self.assertEqual(self.text.count("upx="), 2)

    def test_launch_script_imports_the_program_or_the_mouse_helper(self):
        text = (PACKAGING / "launch.py").read_text(encoding="utf-8")
        self.assertIn("from azerlator.__main__ import main", text)
        self.assertIn("from azerlator.mouse_helper import main", text)
        self.assertNotIn("#", text)


class LaunchScriptTests(unittest.TestCase):
    def setUp(self):
        self.path = PACKAGING / "launch.py"
        self.tree = ast.parse(self.path.read_text(encoding="utf-8"))

    def main_guard(self) -> ast.If:
        guards = [
            node for node in self.tree.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "__name__"
        ]
        self.assertEqual(len(guards), 1)
        return guards[0]

    def test_main_result_becomes_the_exit_code(self):
        self.assertIn("sys", {alias.name for node in self.tree.body if isinstance(node, ast.Import) for alias in node.names})
        body = self.main_guard().body
        self.assertEqual(len(body), 1)
        statement = body[0]
        self.assertIsInstance(statement, ast.Expr)
        call = statement.value
        self.assertIsInstance(call, ast.Call)
        self.assertIsInstance(call.func, ast.Attribute)
        self.assertEqual((call.func.value.id, call.func.attr), ("sys", "exit"))
        self.assertEqual(len(call.args), 1)
        inner = call.args[0]
        self.assertIsInstance(inner, ast.Call)
        self.assertIsInstance(inner.func, ast.Name)
        self.assertEqual(inner.func.id, "main")
        self.assertEqual((inner.args, inner.keywords), ([], []))

    def test_mouse_helper_argument_runs_the_helper_without_the_program(self):
        program = "; ".join((
            "import runpy, sys, azerlator.mouse_helper as helper",
            f"sys.argv = ['AzerLator.exe', {HELPER_ARGUMENT!r}]",
            "helper.main = lambda: 7 if 'tkinter' not in sys.modules else 8",
            f"runpy.run_path({str(self.path)!r}, run_name='__main__')",
        ))
        finished = subprocess.run([sys.executable, "-c", program], check=False, timeout=60)
        self.assertEqual(finished.returncode, 7)

    def test_running_the_script_with_an_unknown_argument_exits_with_two(self):
        program = (
            "import runpy, sys\n"
            f"sys.argv = [{str(self.path)!r}, '--exit-code-probe']\n"
            f"runpy.run_path({str(self.path)!r}, run_name='__main__')\n"
        )
        completed = subprocess.run(
            [sys.executable, "-c", program], cwd=ROOT, capture_output=True, timeout=60, check=False
        )
        self.assertEqual(completed.returncode, 2, completed.stderr.decode("utf-8", "replace"))


class GitignoreTests(unittest.TestCase):
    def test_build_outputs_are_ignored(self):
        lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("/build/", lines)
        self.assertIn("/dist/", lines)


if __name__ == "__main__":
    unittest.main()
