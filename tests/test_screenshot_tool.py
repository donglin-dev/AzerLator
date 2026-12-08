import ast
import unittest
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = ROOT / "tools" / "desktop_window_screenshots.py"


def assigned_values(tree: ast.Module) -> dict[str, ast.expr]:
    return {
        target.id: node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }


class ScreenshotToolTests(unittest.TestCase):
    def setUp(self):
        self.tree = ast.parse(TOOL_PATH.read_text(encoding="utf-8"))
        self.values = assigned_values(self.tree)

    def test_version_comes_from_the_package(self):
        imported = {
            (node.module, alias.name)
            for node in self.tree.body
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        }
        self.assertIn(("azerlator", "__version__"), imported)
        value = self.values["VERSION"]
        self.assertIsInstance(value, ast.Name)
        self.assertEqual(value.id, "__version__")

    def test_legacy_status_is_shot_for_a_missing_block_and_a_missing_game_directory(self):
        text = TOOL_PATH.read_text(encoding="utf-8")
        self.assertIn('("24-status-legacy-missing", Presence.LEGACY, BlockSection(BlockView.MISSING, GAME)),', text)
        self.assertIn('("25-status-legacy-not-found", Presence.LEGACY, BlockSection(BlockView.NOT_FOUND, None)),', text)

    def test_example_executable_is_in_the_per_user_install_directory(self):
        call = self.values["EXECUTABLE"]
        self.assertIsInstance(call, ast.Call)
        self.assertEqual(len(call.args), 1)
        self.assertIsInstance(call.args[0], ast.Constant)
        path = PureWindowsPath(call.args[0].value)
        self.assertEqual(path.parts[-5:], ("AppData", "Local", "Programs", "AzerLator", "AzerLator.exe"))
        self.assertEqual(path.parts[1], "Users")


class ScreenshotOutputTests(unittest.TestCase):
    TOOLS = ("desktop_window_screenshots.py", "history_screenshots.py", "settings_screenshots.py")

    def test_screenshot_tools_write_only_where_the_command_line_says(self):
        for name in self.TOOLS:
            text = (ROOT / "tools" / name).read_text(encoding="utf-8")
            with self.subTest(tool=name):
                self.assertIn('OUTPUT_FLAG = "--output="', text)
                self.assertNotIn('"docs"', text)
                self.assertNotIn('"verification"', text)

    def test_settings_tool_shoots_services_chosen_by_channel(self):
        text = (ROOT / "tools" / "settings_screenshots.py").read_text(encoding="utf-8")
        for name in ("service-1-no-key", "service-2-key-fields", "service-3-usable-key", "channels-no-key", "channels",
                     "overlay-one-stopped", "overlay-two-stopped"):
            with self.subTest(name=name):
                self.assertIn(f'"{name}"', text)

    def test_missing_output_folder_is_an_error(self):
        for name in self.TOOLS:
            tree = ast.parse((ROOT / "tools" / name).read_text(encoding="utf-8"))
            functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
            with self.subTest(tool=name):
                self.assertIn("output_folder", functions)
                raised = [node for node in ast.walk(functions["output_folder"]) if isinstance(node, ast.Raise)]
                self.assertEqual(len(raised), 1)


if __name__ == "__main__":
    unittest.main()
