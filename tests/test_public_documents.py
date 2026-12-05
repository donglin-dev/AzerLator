import importlib.util
import re
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
INLINE_LINK = re.compile(r"\]\(\s*([^)\s]+)(?:\s+\"[^\"]*\")?\s*\)")
REFERENCE_LINK = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(\S+)", re.MULTILINE)
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
RULE_FILES = frozenset({
    "AGENTS.md",
    "docs/development.md",
    "tools/pre_push_check.py",
    "tests/test_pre_push_check.py",
    "tests/test_public_documents.py",
})
BINARY_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".ico", ".tga", ".ttf")


def load_pre_push_check():
    spec = importlib.util.spec_from_file_location("pre_push_check", ROOT / "tools/pre_push_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


NON_PUBLIC_PATHS = load_pre_push_check().NON_PUBLIC_PATHS


def tracked_files() -> list[str]:
    try:
        completed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise unittest.SkipTest(f"git ls-files is not available: {error}") from error
    names = [name for name in completed.stdout.decode("utf-8").split("\0") if name]
    if not names:
        raise unittest.SkipTest("git tracks no files here")
    return [name for name in names if (ROOT / name).is_file()]


def is_non_public(name: str) -> bool:
    lowered = name.lower()
    return any(lowered == path or lowered.startswith(path + "/") for path in NON_PUBLIC_PATHS)


def link_targets(markdown: str) -> list[str]:
    prose = INLINE_CODE.sub("", FENCE.sub("", markdown))
    return [*INLINE_LINK.findall(prose), *REFERENCE_LINK.findall(prose)]


def broken_links(name: str, markdown: str) -> list[str]:
    broken = []
    for target in link_targets(markdown):
        path = unquote(target.split("#", 1)[0])
        if not path or SCHEME.match(target):
            continue
        resolved = (ROOT / name).parent.joinpath(path).resolve()
        if resolved.is_relative_to(ROOT) and not resolved.exists():
            broken.append(target)
    return broken


class NonPublicPathTests(unittest.TestCase):
    def test_the_list_names_the_development_process_documents(self):
        self.assertEqual(
            sorted(NON_PUBLIC_PATHS),
            [
                "docs/adr-zh-hans", "docs/development.zh-hans.md", "docs/first-push-checklist.md",
                "docs/observed-issues.md", "docs/security", "docs/superpowers", "docs/translation-glossary.md",
                "docs/v1-requirements.md", "docs/v2-requirements.md", "docs/v3-requirements.md", "docs/verification",
            ],
        )

    def test_non_public_paths_do_not_exist_in_this_repository(self):
        for path in NON_PUBLIC_PATHS:
            with self.subTest(path=path):
                self.assertFalse((ROOT / path).exists(), f"{path} 属于内部仓库，不放在本仓库")

    def test_no_tracked_file_is_under_a_non_public_path(self):
        self.assertEqual([name for name in tracked_files() if is_non_public(name)], [])

    def test_public_files_do_not_mention_non_public_paths(self):
        for name in tracked_files():
            if name in RULE_FILES or name.lower().endswith(BINARY_SUFFIXES):
                continue
            text = (ROOT / name).read_bytes().decode("utf-8", "replace").lower().replace("\\", "/")
            for path in NON_PUBLIC_PATHS:
                with self.subTest(file=name, path=path):
                    self.assertNotIn(path, text)

    def test_files_that_state_the_rule_exist(self):
        for name in RULE_FILES:
            with self.subTest(file=name):
                self.assertTrue((ROOT / name).is_file())


class MarkdownLinkTests(unittest.TestCase):
    def test_relative_links_in_tracked_markdown_point_to_existing_files(self):
        names = [name for name in tracked_files() if name.lower().endswith(".md")]
        self.assertGreater(len(names), 10)
        for name in names:
            with self.subTest(file=name):
                self.assertEqual(broken_links(name, (ROOT / name).read_text(encoding="utf-8")), [])

    def test_inline_and_reference_links_are_found_outside_code(self):
        markdown = (
            "见[一](a.md)和[二](b.md \"标题\")，以及 `[三](c.md)`。\n\n"
            "```text\n[四](d.md)\n```\n\n[五]: e.md#节\n"
        )
        self.assertEqual(link_targets(markdown), ["a.md", "b.md", "e.md#节"])

    def test_missing_file_is_reported_and_site_links_are_not(self):
        markdown = "[有](README.md) [无](docs/no-such-file.md#x) [站内](../../releases) [网](https://example.com/a) [节](#x)"
        self.assertEqual(broken_links("README.md", markdown), ["docs/no-such-file.md#x"])

    def test_links_are_resolved_from_the_folder_of_the_file(self):
        self.assertEqual(broken_links("docs/development.md", "[一](../README.md) [二](README.md)"), ["README.md"])


if __name__ == "__main__":
    unittest.main()
