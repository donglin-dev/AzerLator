import ast
import re
import string
import unittest
from pathlib import Path

from azerlator import desktop_text, error_text, interface_text, panel_text
from azerlator.interface_text import Text, catalog
from azerlator.languages import UILanguage

SOURCE = Path(interface_text.__file__).parent
TEXT_MODULES = (panel_text, desktop_text, error_text)
TEXT_MODULE_NAMES = {module.__name__ for module in TEXT_MODULES}
OTHER_FILES_WITH_CJK = {"abbreviations.py", "languages.py", "message_language.py", "typefaces.py"}
CJK = re.compile("[　-ヿ㐀-鿿가-힯＀-￯]")
GLOSSARY_LINE = re.compile(r'^\s*\(r"[^"]*", "[^"]*"\),$')


def placeholders(value: str) -> list[str]:
    return sorted(
        f"{name}:{spec}!{conversion}"
        for _, name, spec, conversion in string.Formatter().parse(value) if name is not None
    )


class TextTests(unittest.TestCase):
    def tearDown(self) -> None:
        interface_text.use(UILanguage.ZH_HANS)

    def test_text_needs_all_four_languages(self) -> None:
        with self.assertRaises(TypeError):
            Text("重试", "重試", "再試行")

    def test_catalog_reads_the_current_language(self) -> None:
        text = catalog({"RETRY": Text("重试", "重試", "再試行", "Retry"), "OTHER": 3})
        self.assertEqual(text.RETRY, "重试")
        for language, expected in zip(UILanguage, ("重试", "重試", "再試行", "Retry"), strict=True):
            interface_text.use(language)
            self.assertEqual(text.RETRY, expected)
            self.assertIs(interface_text.current(), language)

    def test_catalog_rejects_unknown_names(self) -> None:
        text = catalog({"RETRY": Text("重试", "重試", "再試行", "Retry"), "OTHER": 3})
        self.assertFalse(hasattr(text, "OTHER"))
        self.assertFalse(hasattr(text, "MISSING"))

    def test_default_language_is_simplified_chinese(self) -> None:
        self.assertIs(interface_text.current(), UILanguage.ZH_HANS)


class CompletenessTests(unittest.TestCase):
    def entries(self):
        for module in TEXT_MODULES:
            for name, value in vars(module).items():
                if name.isupper():
                    yield module.__name__, name, value

    def test_every_constant_is_a_text(self) -> None:
        for module, name, value in self.entries():
            with self.subTest(module=module, name=name):
                self.assertIsInstance(value, Text)

    def test_every_module_exposes_its_catalog(self) -> None:
        for module in TEXT_MODULES:
            names = {name for name in vars(module) if name.isupper()}
            self.assertEqual(set(module.text.names()), names, module.__name__)
            self.assertTrue(names, module.__name__)

    def test_every_language_is_filled_in(self) -> None:
        for module, name, value in self.entries():
            for language in UILanguage:
                with self.subTest(module=module, name=name, language=language.value):
                    rendered = value.in_language(language)
                    lines = rendered if isinstance(rendered, tuple) else (rendered,)
                    self.assertTrue(lines)
                    for line in lines:
                        self.assertIsInstance(line, str)
                        self.assertTrue(line.strip())

    def test_shape_and_placeholders_match_across_languages(self) -> None:
        for module, name, value in self.entries():
            base = value.in_language(UILanguage.ZH_HANS)
            for language in UILanguage:
                with self.subTest(module=module, name=name, language=language.value):
                    rendered = value.in_language(language)
                    self.assertIs(type(rendered), type(base))
                    if isinstance(base, tuple):
                        self.assertEqual(len(rendered), len(base))
                        pairs = tuple(zip(rendered, base, strict=True))
                    else:
                        pairs = ((rendered, base),)
                    for ours, theirs in pairs:
                        self.assertEqual(placeholders(ours), placeholders(theirs))

    def test_other_source_files_hold_no_cjk_text(self) -> None:
        allowed = {Path(module.__file__).name for module in TEXT_MODULES} | OTHER_FILES_WITH_CJK
        offending = []
        for path in sorted(SOURCE.glob("*.py")):
            if path.name in allowed:
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not CJK.search(line):
                    continue
                if path.name == "game_glossary.py" and GLOSSARY_LINE.match(line):
                    continue
                offending.append(f"{path.name}:{number}")
        self.assertEqual(offending, [])

    def test_no_function_hides_a_catalog_it_reads(self) -> None:
        offending = []
        for path in sorted(SOURCE.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            catalogs = {
                alias.asname or alias.name
                for node in tree.body if isinstance(node, ast.ImportFrom) and node.module in TEXT_MODULE_NAMES
                for alias in node.names if alias.name == "text"
            }
            for function in ast.walk(tree):
                if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
                    continue
                arguments = function.args
                local = {
                    argument.arg
                    for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)
                }
                body = function.body if isinstance(function.body, list) else [function.body]
                inside = [node for statement in body for node in ast.walk(statement)]
                local |= {node.id for node in inside if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}
                for node in inside:
                    if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                            and node.value.id in catalogs & local and node.attr.isupper()):
                        offending.append(f"{path.name}:{node.lineno}")
        self.assertEqual(offending, [])


if __name__ == "__main__":
    unittest.main()
