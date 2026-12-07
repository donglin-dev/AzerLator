import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
READMES = {
    "zh-Hans": "README.zh-Hans.md",
    "zh-Hant": "README.zh-Hant.md",
    "ja": "README.ja.md",
    "en": "README.md",
}
USER_GUIDES = {
    "zh-Hans": "docs/user-guide.zh-Hans.md",
    "zh-Hant": "docs/user-guide.zh-Hant.md",
    "ja": "docs/user-guide.ja.md",
    "en": "docs/user-guide.md",
}
ENGLISH_ONLY_DOCUMENTS = ("docs/development.md",)
ADR_FOLDER = "docs/adr"
FENCE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
EAST_ASIAN = re.compile(r"[ᄀ-ᇿ⺀-鿿가-힯豈-﫿＀-￯]")
HEADING = re.compile(r"^(#{1,6}) ", re.MULTILINE)
TABLE_ROW = re.compile(r"^\s*\|", re.MULTILINE)
ORDERED_ITEM = re.compile(r"^\s*\d+\. ", re.MULTILINE)
BULLET_ITEM = re.compile(r"^\s*- ", re.MULTILINE)
README_TOPICS = {
    "zh-Hans": (
        "Releases", "SHA256", "Get-FileHash", "API Key", "微软翻译、谷歌翻译", "色块", "小窗", "主窗口",
        "韩文、西班牙文和葡萄牙文", "没有懂这些语言的人核对",
        "简体中文、繁體中文、日本語、English", "한국어、Español、Português (Brasil)",
        "SECURITY.md", "LICENSE", "THIRD-PARTY-NOTICES",
    ),
    "zh-Hant": (
        "Releases", "SHA256", "Get-FileHash", "API Key", "微軟翻譯、Google 翻譯", "色塊", "小視窗", "主視窗",
        "韓文、西班牙文和葡萄牙文", "沒有懂這些語言的人核對",
        "简体中文、繁體中文、日本語、English", "한국어、Español、Português (Brasil)",
        "SECURITY.md", "LICENSE", "THIRD-PARTY-NOTICES",
    ),
    "ja": (
        "Releases", "SHA256", "Get-FileHash", "APIキー", "Microsoft 翻訳、Google 翻訳", "カラーブロック", "オーバーレイ", "メインウィンドウ",
        "韓国語、スペイン語、ポルトガル語", "確認していません",
        "简体中文、繁體中文、日本語、English", "한국어、Español、Português (Brasil)",
        "SECURITY.md", "LICENSE", "THIRD-PARTY-NOTICES",
    ),
    "en": (
        "Releases", "SHA256", "Get-FileHash", "API key", "Microsoft Translator and Google Translate", "color block", "overlay", "main window",
        "Korean, Spanish and Portuguese", "has not been checked",
        "简体中文, 繁體中文, 日本語, English", "한국어, Español, Português (Brasil)",
        "SECURITY.md", "LICENSE", "THIRD-PARTY-NOTICES",
    ),
}
README_DROPPED = {
    "zh-Hans": ("非官方", "封号", "使用前须知"),
    "zh-Hant": ("非官方", "停權", "使用前須知"),
    "ja": ("非公式", "アカウント停止"),
    "en": ("unofficial", "suspended or banned", "Before you use it"),
}
IMAGE_REFERENCE = re.compile(r"""(?:!\[[^\]]*\]\(|<img[^>]*src=")([^)"\s]+)""")
IMAGE_WITH_ALT = re.compile(r"""!\[[^\]]+\]\([^)]+\)|<img[^>]*alt="[^"]+"[^>]*>""")
ANY_IMAGE = re.compile(r"""!\[[^\]]*\]\([^)]+\)|<img[^>]*>""")
MINIMUM_README_IMAGES = 6
IMAGE_FOLDER = "docs/images"
LOCALIZED_IMAGES = ("hero.{}.png", "live-translation.{}.gif", "reply.{}.png", "how-it-works.{}.svg", "main-window.{}.png")
SHARED_IMAGES = frozenset({"color-block.png"})


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


class LicenseTests(unittest.TestCase):
    def test_license_is_mit_held_by_the_contributors(self):
        text = read("LICENSE")
        self.assertTrue(text.startswith("MIT License\n"))
        self.assertRegex(text, r"Copyright \(c\) \d{4} AzerLator contributors\n")
        self.assertIn("Permission is hereby granted, free of charge, to any person obtaining a copy", text)
        self.assertIn('THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND', text)

    def test_pyproject_declares_the_license(self):
        project = tomllib.loads(read("pyproject.toml"))["project"]
        self.assertEqual(project["license"], "MIT")
        self.assertEqual(project["license-files"], ["LICENSE"])

    def test_addon_toc_declares_the_license(self):
        self.assertEqual(re.findall(r"^## X-License: (.*)$", read("addon/AzerLator/AzerLator.toc"), re.MULTILINE), ["MIT"])

    def test_third_party_inventory_names_every_bundled_component(self):
        inventory = read("docs/third-party-licenses.md")
        notices = read("packaging/THIRD-PARTY-NOTICES.txt")
        for name in (
            "Python", "OpenSSL", "Tcl/Tk", "libffi", "bzip2", "zlib", "Expat", "libmpdec", "XZ Utils",
            "PyInstaller", "httpx", "httpcore", "h11", "anyio", "idna", "certifi", "typing_extensions",
            "Noto Sans SC", "Inno Setup",
        ):
            with self.subTest(component=name):
                self.assertIn(name, inventory)
                self.assertIn(name, notices)


class SecurityPolicyTests(unittest.TestCase):
    def test_reports_go_through_private_vulnerability_reporting(self):
        text = read("SECURITY.md")
        self.assertIn("私密漏洞报告", text)
        self.assertIn("Report a vulnerability", text)
        self.assertIn("security/advisories/new", text)
        self.assertEqual(EMAIL.findall(text), [])

    def test_policy_says_how_players_learn_about_fixes(self):
        text = read("SECURITY.md")
        self.assertIn("Releases", text)
        self.assertIn("没有自动更新", text)


class IssueTemplateTests(unittest.TestCase):
    TEMPLATES = ROOT / ".github/ISSUE_TEMPLATE"

    def forms(self):
        return sorted(path for path in self.TEMPLATES.glob("*.yml") if path.name != "config.yml")

    def test_blank_issues_are_disabled(self):
        self.assertIn("blank_issues_enabled: false", read(".github/ISSUE_TEMPLATE/config.yml"))

    def test_every_form_warns_about_private_content(self):
        forms = self.forms()
        self.assertGreaterEqual(len(forms), 2)
        for path in forms:
            text = path.read_text(encoding="utf-8")
            with self.subTest(form=path.name):
                for phrase in ("API Key", "日志", "截图", "其他玩家", "色块", "SECURITY.md"):
                    self.assertIn(phrase, text)
                for phrase in ("API key", "logs", "screenshots", "other players", "color block"):
                    self.assertIn(phrase, text)
                self.assertRegex(text, r"required: true")

    def test_templates_have_no_comments(self):
        for path in self.TEMPLATES.glob("*.yml"):
            for line in path.read_text(encoding="utf-8").splitlines():
                with self.subTest(form=path.name, line=line):
                    self.assertFalse(line.lstrip().startswith("#"))


class ReadmeTests(unittest.TestCase):
    def test_each_readme_links_to_the_other_three(self):
        for language, name in READMES.items():
            text = read(name)
            for other_language, other in READMES.items():
                if other_language == language:
                    continue
                with self.subTest(readme=name, other=other):
                    self.assertIn(f"]({other})", text)

    def test_each_readme_covers_the_required_topics(self):
        for language, name in READMES.items():
            text = read(name)
            for topic in README_TOPICS[language]:
                with self.subTest(readme=name, topic=topic):
                    self.assertIn(topic, text)

    def test_readmes_reach_the_repository_pages_with_relative_links(self):
        for name in READMES.values():
            text = read(name)
            with self.subTest(readme=name):
                self.assertIn("](../../releases", text)
                self.assertNotRegex(text, r"github\.com/[^/\s)]+/AzerLator")

    def test_readmes_have_the_same_sections(self):
        counts = {name: len(re.findall(r"^## ", read(name), re.MULTILINE)) for name in READMES.values()}
        self.assertEqual(len(set(counts.values())), 1, counts)

    def test_readmes_have_the_same_number_of_headings_at_every_level(self):
        counts = {
            name: tuple(len(re.findall(rf"^{'#' * level} ", read(name), re.MULTILINE)) for level in (1, 2, 3))
            for name in READMES.values()
        }
        self.assertEqual(len(set(counts.values())), 1, counts)

    def test_readmes_leave_out_the_dropped_warnings(self):
        for language, name in READMES.items():
            text = read(name)
            for phrase in README_DROPPED[language]:
                with self.subTest(readme=name, phrase=phrase):
                    self.assertNotIn(phrase, text)

    def test_every_image_in_a_readme_exists(self):
        for name in READMES.values():
            references = IMAGE_REFERENCE.findall(read(name))
            with self.subTest(readme=name):
                self.assertGreaterEqual(len(references), MINIMUM_README_IMAGES)
            for reference in references:
                with self.subTest(readme=name, image=reference):
                    self.assertTrue((ROOT / reference).is_file())

    def test_each_readme_shows_the_images_made_for_its_language(self):
        for language, name in READMES.items():
            shown = {
                reference.removeprefix(IMAGE_FOLDER + "/")
                for reference in IMAGE_REFERENCE.findall(read(name)) if reference.startswith(IMAGE_FOLDER + "/")
            }
            expected = {template.format(language) for template in LOCALIZED_IMAGES} | SHARED_IMAGES
            with self.subTest(readme=name):
                self.assertEqual(shown, expected)

    def test_image_folder_holds_only_images_that_a_readme_shows(self):
        shown = {
            reference for name in READMES.values()
            for reference in IMAGE_REFERENCE.findall(read(name)) if reference.startswith(IMAGE_FOLDER + "/")
        }
        stored = {f"{IMAGE_FOLDER}/{path.name}" for path in (ROOT / IMAGE_FOLDER).iterdir()}
        self.assertEqual(stored, shown)

    def test_every_image_in_a_readme_has_alt_text(self):
        for name in READMES.values():
            text = read(name)
            with self.subTest(readme=name):
                self.assertEqual(len(IMAGE_WITH_ALT.findall(text)), len(ANY_IMAGE.findall(text)))

    def test_readmes_show_the_same_number_of_images(self):
        counts = {name: len(ANY_IMAGE.findall(read(name))) for name in READMES.values()}
        self.assertEqual(len(set(counts.values())), 1, counts)

    def test_pyproject_uses_the_default_readme(self):
        self.assertEqual(tomllib.loads(read("pyproject.toml"))["project"]["readme"], "README.md")


def prose(markdown: str) -> str:
    return INLINE_CODE.sub("", FENCE.sub("", markdown))


def structure(markdown: str) -> dict[str, object]:
    outside_fences = FENCE.sub("", markdown)
    return {
        "headings": [len(marks) for marks in HEADING.findall(outside_fences)],
        "fences": len(FENCE.findall(markdown)),
        "table rows": len(TABLE_ROW.findall(outside_fences)),
        "ordered items": len(ORDERED_ITEM.findall(outside_fences)),
        "bullet items": len(BULLET_ITEM.findall(outside_fences)),
    }


class UserGuideTests(unittest.TestCase):
    def test_each_guide_links_to_the_other_three(self):
        for language, name in USER_GUIDES.items():
            text = read(name)
            for other_language, other in USER_GUIDES.items():
                if other_language == language:
                    continue
                with self.subTest(guide=name, other=other):
                    self.assertIn(f"]({Path(other).name})", text)

    def test_each_guide_links_to_the_readme_in_its_language(self):
        for language, name in USER_GUIDES.items():
            text = read(name)
            for other_language, readme in READMES.items():
                with self.subTest(guide=name, readme=readme):
                    self.assertEqual(f"](../{readme})" in text, other_language == language)

    def test_each_readme_links_to_the_guide_in_its_language(self):
        for language, readme in READMES.items():
            text = read(readme)
            for other_language, guide in USER_GUIDES.items():
                with self.subTest(readme=readme, guide=guide):
                    self.assertEqual(f"]({guide})" in text, other_language == language)

    def test_guides_have_the_same_structure(self):
        expected = structure(read(USER_GUIDES["zh-Hans"]))
        self.assertGreater(len(expected["headings"]), 15)
        for name in USER_GUIDES.values():
            with self.subTest(guide=name):
                self.assertEqual(structure(read(name)), expected)

    def test_structure_counts_headings_fences_tables_and_lists_outside_code(self):
        markdown = "# 一\n\n## 二\n\n1. 甲\n- 乙\n\n| 丙 |\n| --- |\n\n```text\n# 不算\n- 不算\n```\n"
        self.assertEqual(
            structure(markdown),
            {"headings": [1, 2], "fences": 1, "table rows": 2, "ordered items": 1, "bullet items": 1},
        )


class EnglishDocumentTests(unittest.TestCase):
    def documents(self):
        records = sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / ADR_FOLDER).glob("*.md"))
        return [*ENGLISH_ONLY_DOCUMENTS, *records]

    def test_decision_records_are_numbered_without_gaps(self):
        numbers = [int(Path(name).name[:4]) for name in self.documents() if name.startswith(ADR_FOLDER)]
        self.assertGreaterEqual(len(numbers), 12)
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))

    def test_development_guide_and_decision_records_are_english_outside_code(self):
        for name in self.documents():
            with self.subTest(document=name):
                self.assertEqual(sorted(set(EAST_ASIAN.findall(prose(read(name))))), [])

    def test_quoted_interface_text_in_code_is_not_reported(self):
        self.assertEqual(EAST_ASIAN.findall(prose("The switch reads `已暂停`.\n\n```text\n色块\n```\n")), [])
        self.assertEqual(EAST_ASIAN.findall(prose("The switch reads 「オン」.")), ["「", "オ", "ン", "」"])

    def test_readmes_do_not_say_these_documents_are_chinese_only(self):
        for name in READMES.values():
            for line in read(name).splitlines():
                if "user-guide" in line or "development.md" in line:
                    with self.subTest(readme=name, line=line):
                        self.assertNotRegex(line, "Simplified Chinese|简体中文|簡體中文|簡体字中国語")


class RepositorySettingsTests(unittest.TestCase):
    def test_gitignore_covers_local_data(self):
        lines = read(".gitignore").splitlines()
        for pattern in (".claude/", "*.dpapi", "*.log", ".env", "/dist-installer/"):
            with self.subTest(pattern=pattern):
                self.assertIn(pattern, lines)

    def test_gitignore_makes_no_exception_for_logs(self):
        self.assertEqual([line for line in read(".gitignore").splitlines() if line.startswith("!")], [])

    def test_addon_files_are_stored_byte_for_byte(self):
        self.assertIn("addon/** -text", read(".gitattributes").splitlines())

    def test_addon_text_files_use_line_feeds_only(self):
        for name in ("AzerLator.lua", "AzerLator.toc"):
            with self.subTest(file=name):
                self.assertNotIn(b"\r", (ROOT / "addon/AzerLator" / name).read_bytes())

    def test_dependabot_watches_python_packages_and_actions(self):
        text = read(".github/dependabot.yml")
        self.assertEqual(sorted(re.findall(r"package-ecosystem: (\S+)", text)), ["github-actions", "pip", "pip"])
        for expected in ('directory: "/packaging"', 'directory: "/"'):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)
        for line in text.splitlines():
            with self.subTest(line=line):
                self.assertNotIn("#", line)


if __name__ == "__main__":
    unittest.main()
