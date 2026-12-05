import importlib.util
import io
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

if importlib.util.find_spec("PyInstaller") is None:
    raise unittest.SkipTest("PyInstaller is not installed")

from PyInstaller.archive import writers

ROOT = Path(__file__).resolve().parents[1]
USER_NAME = "Tester"
VERSION = "0.3.0"
CLEAN_MODULES = {
    "azerlator": ("__init__.py", f'__version__ = "{VERSION}"\n'),
    "azerlator.panel": ("panel.py", "def show():\n    return 'shown'\n"),
    "httpx": ("__init__.py", "__version__ = '0.29.0'\n"),
    "ntpath": ("ntpath.py", "'''Paths like Users\\\\Public and a task-force note.'''\nsep = '\\\\'\n"),
    "pyimod02_importers": ("pyimod02_importers.py", "x = 1\n"),
    "_pyi_rth_utils": ("__init__.py", "x = 1\n"),
}


def load_artifact_check():
    spec = importlib.util.spec_from_file_location("artifact_check", ROOT / "tools/artifact_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


artifact_check = load_artifact_check()


def write_pyz(path: Path, modules: dict[str, tuple[str, str]]) -> None:
    entries = []
    code_dict = {}
    for name, (file_name, source) in modules.items():
        entries.append((name, file_name, "PYMODULE"))
        code_dict[name] = compile(source, file_name, "exec")
    writers.ZlibArchiveWriter(str(path), entries, code_dict)


def build_dist(root: Path, modules: dict[str, tuple[str, str]] | None = None) -> Path:
    dist = root / "AzerLator"
    internal = dist / "_internal"
    (dist / "addon" / "AzerLator").mkdir(parents=True)
    (internal / "azerlator" / "fonts").mkdir(parents=True)
    (internal / "httpx-0.29.0.dist-info").mkdir()
    (internal / "certifi").mkdir()
    (dist / "AzerLator.exe").write_bytes(b"MZ not an archive")
    for name in ("AzerLator.lua", "AzerLator.toc", "AzerLator.tga", "Language.lua"):
        (dist / "addon" / "AzerLator" / name).write_bytes(b"addon")
    (internal / "azerlator" / "fonts" / "NotoSansSC-VF.ttf").write_bytes(b"font")
    (internal / "azerlator" / "fonts" / "OFL.txt").write_text("SIL Open Font License")
    (internal / "azerlator.ico").write_bytes(b"icon")
    (internal / "httpx-0.29.0.dist-info" / "METADATA").write_text("Name: httpx\n")
    (internal / "certifi" / "cacert.pem").write_text("certificates")
    (internal / "_ssl.pyd").write_bytes(b"MZ ssl")
    for name in artifact_check.expected_dlls(sys.version_info):
        (internal / name).write_bytes("C:\\Windows\\Users\\ task-force".encode("utf-16-le"))
    licenses = dist / "licenses"
    for name in ("LICENSE.txt", "THIRD-PARTY-NOTICES.txt", "python/LICENSE.txt", "python/incorporated-software.txt"):
        (licenses / name).parent.mkdir(parents=True, exist_ok=True)
        (licenses / name).write_text("license text")
    for name in ("httpx", "certifi", "pyinstaller"):
        (licenses / "packages" / name).mkdir(parents=True)
        (licenses / "packages" / name / "LICENSE").write_text("license text")
    write_pyz(internal / "PYZ.pyz", CLEAN_MODULES if modules is None else modules)
    return dist


class ArtifactCheckTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.dist = build_dist(Path(self.directory.name))

    def findings(self, user_name: str = USER_NAME, version: str = VERSION):
        return artifact_check.check(self.dist, user_name=user_name, version=version)

    def assert_one_finding(self, path_part: str):
        findings = self.findings()
        self.assertEqual(len(findings), 1, findings)
        self.assertIn(path_part, findings[0].path)
        return findings[0]

    def test_clean_dist_has_no_findings(self):
        self.assertEqual(self.findings(), [])

    def test_third_party_packages_of_clean_dist(self):
        self.assertEqual(artifact_check.third_party_packages(self.dist), {"httpx", "certifi"})

    def test_allowed_packages_are_the_httpx_family(self):
        self.assertEqual(
            artifact_check.ALLOWED_PACKAGES,
            frozenset({"httpx", "httpcore", "h11", "certifi", "idna", "anyio", "typing_extensions"}),
        )

    def test_expected_dlls_follow_the_python_version(self):
        self.assertEqual(
            artifact_check.expected_dlls((3, 14, 10, "final", 0)),
            frozenset({
                "python314.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll", "libcrypto-3.dll", "libssl-3.dll",
                "libffi-8.dll", "libtommath.dll", "tcl90.dll", "tcl9tk90.dll", "zlib1.dll",
            }),
        )
        self.assertIn("python315.dll", artifact_check.expected_dlls((3, 15, 0, "final", 0)))

    def test_unexpected_dll_is_reported(self):
        (self.dist / "_internal" / "sqlite3.dll").write_bytes(b"MZ")
        finding = self.assert_one_finding("_internal/sqlite3.dll")
        self.assertIn("清单", finding.reason)

    def test_dll_outside_the_contents_directory_is_reported(self):
        (self.dist / "helper.dll").write_bytes(b"MZ")
        self.assert_one_finding("helper.dll")

    def test_missing_dll_is_reported(self):
        (self.dist / "_internal" / "libssl-3.dll").unlink()
        finding = self.assert_one_finding("_internal/libssl-3.dll")
        self.assertIn("缺少", finding.reason)

    def test_dll_names_are_compared_without_case(self):
        (self.dist / "_internal" / "VCRUNTIME140.dll").rename(self.dist / "_internal" / "vcruntime140.DLL")
        self.assertEqual(self.findings(), [])

    def test_missing_license_files_are_reported(self):
        for name in ("LICENSE.txt", "THIRD-PARTY-NOTICES.txt", "python/LICENSE.txt", "python/incorporated-software.txt"):
            with self.subTest(name=name):
                path = self.dist / "licenses" / name
                text = path.read_text()
                path.unlink()
                self.assert_one_finding(f"licenses/{name}")
                path.write_text(text)

    def test_bundled_package_without_license_text_is_reported(self):
        (self.dist / "licenses" / "packages" / "certifi" / "LICENSE").unlink()
        finding = self.assert_one_finding("licenses/packages/certifi")
        self.assertIn("许可证", finding.reason)

    def test_pyinstaller_license_text_is_required(self):
        (self.dist / "licenses" / "packages" / "pyinstaller" / "LICENSE").unlink()
        self.assert_one_finding("licenses/packages/pyinstaller")

    def test_unlisted_package_directory_is_reported(self):
        (self.dist / "_internal" / "cryptography").mkdir()
        (self.dist / "_internal" / "cryptography" / "__init__.pyc").write_bytes(b"x")
        finding = self.assert_one_finding("cryptography")
        self.assertIn("cryptography", finding.reason)

    def test_unlisted_dist_info_and_pyd_are_reported(self):
        (self.dist / "_internal" / "sniffio-1.3.1.dist-info").mkdir()
        (self.dist / "_internal" / "_cffi_backend.cp313-win_amd64.pyd").write_bytes(b"MZ")
        self.assertEqual(
            artifact_check.third_party_packages(self.dist), {"httpx", "certifi", "sniffio", "_cffi_backend"}
        )
        self.assertEqual(len(self.findings()), 2)

    def test_unlisted_pyz_module_is_reported(self):
        modules = dict(CLEAN_MODULES)
        modules["rich"] = ("__init__.py", "x = 1\n")
        write_pyz(self.dist / "_internal" / "PYZ.pyz", modules)
        finding = self.assert_one_finding("rich")
        self.assertIn("rich", finding.reason)

    def test_user_name_in_a_file_is_reported_ignoring_case(self):
        (self.dist / "_internal" / "notes.txt").write_text("built by TESTER today")
        finding = self.assert_one_finding("_internal/notes.txt")
        self.assertNotIn("TESTER", finding.reason)

    def test_user_name_in_utf16_is_reported(self):
        (self.dist / "_internal" / "tcl9tk90.dll").write_bytes("home tester".encode("utf-16-le"))
        self.assert_one_finding("_internal/tcl9tk90.dll")

    def test_empty_user_name_is_not_searched(self):
        self.assertEqual(self.findings(user_name=""), [])

    def test_users_path_in_co_filename_is_reported(self):
        modules = dict(CLEAN_MODULES)
        modules["azerlator.leak"] = ("C:\\Users\\someone\\x.py", "def f():\n    return 1\n")
        with patch.object(writers, "replace_filename_in_code_object", lambda code, filename: code):
            write_pyz(self.dist / "_internal" / "PYZ.pyz", modules)
        self.assert_one_finding("azerlator.leak")

    def test_users_path_with_forward_slash_in_constant_is_reported(self):
        modules = dict(CLEAN_MODULES)
        modules["azerlator.paths"] = ("paths.py", "HOME = 'd:/Users/someone/data'\n")
        write_pyz(self.dist / "_internal" / "PYZ.pyz", modules)
        self.assert_one_finding("azerlator.paths")

    def test_users_path_in_utf16_is_reported(self):
        (self.dist / "_internal" / "tcl90.dll").write_bytes("C:\\Users\\someone".encode("utf-16-le"))
        self.assert_one_finding("_internal/tcl90.dll")

    def test_users_path_with_escaped_separators_is_reported(self):
        (self.dist / "_internal" / "record.json").write_text('{"path": "C:\\\\Users\\\\someone\\\\x"}')
        self.assert_one_finding("_internal/record.json")

    def test_users_path_with_escaped_separators_in_utf16_is_reported(self):
        (self.dist / "_internal" / "tcl9tk90.dll").write_bytes("D://Users//someone".encode("utf-16-le"))
        self.assert_one_finding("_internal/tcl9tk90.dll")

    def test_extra_user_names_are_searched(self):
        (self.dist / "_internal" / "notes.txt").write_text("home of tester.pc")
        findings = artifact_check.check(
            self.dist, user_name="nobody", version=VERSION, extra_user_names=("Tester.PC",)
        )
        self.assertEqual([finding.path for finding in findings], ["_internal/notes.txt"])

    def test_broken_zip_is_reported(self):
        (self.dist / "_internal" / "base_library.zip").write_bytes(b"not a zip")
        finding = self.assert_one_finding("_internal/base_library.zip")
        self.assertIn("zip", finding.reason)

    def test_zip_content_without_the_zip_suffix_is_checked(self):
        with zipfile.ZipFile(self.dist / "_internal" / "bundle.bin", "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("inner/notes.txt", "built by tester " * 50)
        self.assertNotIn(b"tester", (self.dist / "_internal" / "bundle.bin").read_bytes())
        self.assert_one_finding("_internal/bundle.bin:inner/notes.txt")

    def test_user_data_file_names_are_reported(self):
        names = ["settings.json", "api-key.dpapi", "api-key.lock", "addon-installs.json", "azerlator.log",
                 "Other.LOG"]
        places = ["", "_internal/", "_internal/certifi/"]
        expected = []
        for index, name in enumerate(names):
            path = f"{places[index % len(places)]}{name}"
            (self.dist / path).write_bytes(b"x")
            expected.append(path)
        findings = self.findings()
        self.assertEqual(sorted(finding.path for finding in findings), sorted(expected))
        for finding in findings:
            self.assertIn("不该出现在产物里", finding.reason)

    def test_user_data_file_names_inside_a_zip_are_reported(self):
        with zipfile.ZipFile(self.dist / "_internal" / "base_library.zip", "w") as archive:
            archive.writestr("data/addon-installs.json", "{}")
            archive.writestr("data/clean.py", "x = 1")
        finding = self.assert_one_finding("_internal/base_library.zip:data/addon-installs.json")
        self.assertIn("不该出现在产物里", finding.reason)

    def test_similar_names_are_not_reported(self):
        for name in ("settings.json.txt", "logging.py", "catalog", "api-key.md"):
            (self.dist / "_internal" / name).write_bytes(b"x")
        self.assertEqual(self.findings(), [])

    def test_api_key_in_a_file_is_reported(self):
        (self.dist / "_internal" / "config.json").write_text('{"key": "sk-' + "a1B2_c3-D4" * 2 + 'zZ9y"}')
        finding = self.assert_one_finding("_internal/config.json")
        self.assertNotIn("sk-", finding.reason)

    def test_short_sk_text_is_not_reported(self):
        (self.dist / "_internal" / "words.txt").write_text("task-force sk-short")
        self.assertEqual(self.findings(), [])

    def test_direct_url_json_is_reported(self):
        dist_info = self.dist / "_internal" / "azerlator-0.3.0.dist-info"
        dist_info.mkdir()
        (dist_info / "METADATA").write_text("Name: azerlator\n")
        (dist_info / "direct_url.json").write_text('{"url": "file:///build"}')
        self.assert_one_finding("direct_url.json")

    def test_version_mismatch_is_reported(self):
        findings = self.findings(version="9.9.9")
        self.assertEqual(len(findings), 1, findings)
        self.assertIn("0.3.0", findings[0].reason)
        self.assertIn("9.9.9", findings[0].reason)

    def test_missing_azerlator_package_is_reported(self):
        modules = {name: value for name, value in CLEAN_MODULES.items() if not name.startswith("azerlator")}
        write_pyz(self.dist / "_internal" / "PYZ.pyz", modules)
        self.assertEqual(len(self.findings()), 1)

    def test_missing_pyz_is_reported(self):
        (self.dist / "_internal" / "PYZ.pyz").unlink()
        findings = self.findings()
        self.assertTrue(any("PYZ" in finding.reason for finding in findings), findings)

    def test_missing_required_files_are_reported(self):
        required = [
            "AzerLator.exe",
            "addon/AzerLator/AzerLator.lua",
            "addon/AzerLator/AzerLator.toc",
            "addon/AzerLator/AzerLator.tga",
            "addon/AzerLator/Language.lua",
            "_internal/azerlator/fonts/NotoSansSC-VF.ttf",
            "_internal/azerlator/fonts/OFL.txt",
            "_internal/azerlator.ico",
        ]
        for relative in required:
            (self.dist / relative).unlink()
        self.assertEqual(sorted(finding.path for finding in self.findings()), sorted(required))

    def test_main_prints_findings_and_returns_one(self):
        (self.dist / "_internal" / "notes.txt").write_text("tester")
        output = io.StringIO()
        with redirect_stdout(output):
            code = artifact_check.main([str(self.dist), "--user-name", USER_NAME, "--version", VERSION])
        self.assertEqual(code, 1)
        self.assertIn("_internal/notes.txt", output.getvalue())

    def test_main_survives_a_console_without_chinese(self):
        (self.dist / "_internal" / "notes.txt").write_text("tester")
        buffer = io.BytesIO()
        stream = io.TextIOWrapper(buffer, encoding="ascii")
        with patch.object(sys, "stdout", stream):
            code = artifact_check.main([str(self.dist), "--user-name", USER_NAME, "--version", VERSION])
            stream.flush()
        self.assertEqual(code, 1)
        self.assertIn(b"_internal/notes.txt", buffer.getvalue())

    def test_main_returns_zero_for_clean_dist(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = artifact_check.main([str(self.dist), "--user-name", USER_NAME, "--version", VERSION])
        self.assertEqual(code, 0)

    def test_main_searches_every_user_name(self):
        (self.dist / "_internal" / "notes.txt").write_text("built in someone.pc")
        output = io.StringIO()
        with redirect_stdout(output):
            code = artifact_check.main(
                [str(self.dist), "--user-name", USER_NAME, "--user-name", "Someone.PC", "--version", VERSION]
            )
        self.assertEqual(code, 1)
        self.assertEqual(output.getvalue().count("_internal/notes.txt"), 1)

    def test_main_without_a_user_name_exits_with_an_error(self):
        for arguments in ([], ["--user-name", ""]):
            with self.subTest(arguments=arguments), redirect_stdout(io.StringIO()), \
                    patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit) as raised:
                artifact_check.main([str(self.dist), *arguments, "--version", VERSION])
            self.assertNotEqual(raised.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
