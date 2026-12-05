import hashlib
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from azerlator import cli

ROOT = Path(__file__).resolve().parents[1]


def load_build_installer():
    spec = importlib.util.spec_from_file_location("build_installer", ROOT / "tools/build_installer.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = load_build_installer()


class PythonVersionTests(unittest.TestCase):
    def test_reads_required_version_from_file(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "python-version.txt"
            path.write_text("3.13.17\n", encoding="utf-8")
            self.assertEqual(build.required_python_version(path), "3.13.17")

    def test_running_version_text_has_three_parts(self):
        self.assertEqual(build.running_python_version((3, 13, 13, "final", 0)), "3.13.13")

    def test_version_check_requires_exact_match(self):
        self.assertIsNone(build.python_version_problem("3.13.17", (3, 13, 17, "final", 0)))
        problem = build.python_version_problem("3.13.17", (3, 13, 13, "final", 0))
        self.assertIn("3.13.13", problem)
        self.assertIn("3.13.17", problem)


class GitStatusTests(unittest.TestCase):
    def test_clean_status_has_no_paths(self):
        self.assertEqual(build.dirty_paths(""), [])
        self.assertEqual(build.dirty_paths("\n"), [])

    def test_dirty_status_lists_paths(self):
        output = " M tools/build_installer.py\n?? notes.txt\nR  old.py -> new.py\n"
        self.assertEqual(build.dirty_paths(output), ["tools/build_installer.py", "notes.txt", "old.py -> new.py"])

    def test_tracked_files_split_on_nul(self):
        self.assertEqual(build.tracked_files(b"a.py\0dir/b b.txt\0"), ["a.py", "dir/b b.txt"])


class SourceVersionTests(unittest.TestCase):
    def test_reads_version_without_importing(self):
        self.assertEqual(build.source_version('__version__ = "0.3.0"\n'), "0.3.0")

    def test_missing_version_is_an_error(self):
        with self.assertRaises(build.BuildError):
            build.source_version("name = 'x'\n")


class OutputNameTests(unittest.TestCase):
    def test_release_names(self):
        self.assertEqual(build.installer_base_name("0.3.0", dev=False), "AzerLator-0.3.0-setup")
        self.assertEqual(build.sha256sums_name(dev=False), "SHA256SUMS.txt")
        self.assertEqual(build.installed_files_name(dev=False), "installed-files.sha256")

    def test_dev_names_carry_suffix(self):
        self.assertEqual(build.installer_base_name("0.3.0", dev=True), "AzerLator-0.3.0-dev-setup")
        self.assertEqual(build.sha256sums_name(dev=True), "SHA256SUMS-dev.txt")
        self.assertEqual(build.installed_files_name(dev=True), "installed-files-dev.sha256")


class HashListTests(unittest.TestCase):
    def test_installed_files_are_sorted_with_forward_slashes(self):
        with tempfile.TemporaryDirectory() as root:
            dist = Path(root) / "AzerLator"
            (dist / "_internal" / "b").mkdir(parents=True)
            (dist / "AzerLator.exe").write_bytes(b"exe")
            (dist / "_internal" / "b" / "c.txt").write_bytes(b"c")
            (dist / "_internal" / "a.dll").write_bytes(b"a")
            target = Path(root) / "installed-files.sha256"
            build.write_installed_files(dist, target)
            lines = target.read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            lines,
            [
                f"{hashlib.sha256(b'exe').hexdigest()}  AzerLator.exe",
                f"{hashlib.sha256(b'a').hexdigest()}  _internal/a.dll",
                f"{hashlib.sha256(b'c').hexdigest()}  _internal/b/c.txt",
            ],
        )

    def test_sha256sums_names_the_installer(self):
        with tempfile.TemporaryDirectory() as root:
            installer = Path(root) / "AzerLator-0.3.0-setup.exe"
            installer.write_bytes(b"setup")
            target = Path(root) / "SHA256SUMS.txt"
            build.write_sha256sums(installer, target)
            text = target.read_text(encoding="utf-8")
        self.assertEqual(text, f"{hashlib.sha256(b'setup').hexdigest()}  AzerLator-0.3.0-setup.exe\n")


class WorkDirectoryTests(unittest.TestCase):
    def test_clean_removes_only_named_subdirectories(self):
        with tempfile.TemporaryDirectory() as root:
            work = Path(root)
            for name in build.WORK_SUBDIRECTORIES:
                (work / name / "inner").mkdir(parents=True)
                (work / name / "inner" / "file.txt").write_text("x")
            (work / "other").mkdir()
            (work / "keep.txt").write_text("keep")
            (work / build.WORK_MARKER).write_text("")
            build.clean_work(work)
            self.assertEqual(
                sorted(path.name for path in work.iterdir()), sorted(["keep.txt", "other", build.WORK_MARKER])
            )

    def test_clean_refuses_an_unmarked_directory(self):
        with tempfile.TemporaryDirectory() as root:
            work = Path(root)
            (work / "dist").mkdir()
            with self.assertRaises(build.BuildError):
                build.clean_work(work)
            self.assertTrue((work / "dist").is_dir())

    def test_export_copies_listed_files_only(self):
        with tempfile.TemporaryDirectory() as root:
            repository = Path(root) / "repo"
            (repository / "src" / "pkg").mkdir(parents=True)
            (repository / "src" / "pkg" / "a.py").write_text("current")
            (repository / "untracked.txt").write_text("x")
            target = Path(root) / "source"
            build.export_source(repository, ["src/pkg/a.py"], target)
            self.assertEqual((target / "src" / "pkg" / "a.py").read_text(), "current")
            self.assertFalse((target / "untracked.txt").exists())

    def test_addon_files_are_copied_next_to_the_executable(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "source"
            (source / "addon" / "AzerLator").mkdir(parents=True)
            for name in build.ADDON_FILES:
                (source / "addon" / "AzerLator" / name).write_text(name)
            (source / "addon" / "AzerLator" / "extra.txt").write_text("x")
            dist = Path(root) / "dist"
            dist.mkdir()
            build.copy_addon_files(source, dist)
            copied = sorted(path.name for path in (dist / "addon" / "AzerLator").iterdir())
        self.assertEqual(build.ADDON_FILES, ("AzerLator.lua", "AzerLator.toc", "AzerLator.tga", "Language.lua"))
        self.assertEqual(copied, sorted(build.ADDON_FILES))


class EnvironmentTests(unittest.TestCase):
    def environment(self):
        return build.child_environment(
            {
                "Path": "x",
                "SystemRoot": r"C:\Windows",
                "TEMP": r"T:\temp",
                "USERNAME": "someone",
                "PYTHONPATH": r"C:\elsewhere",
                "PYTHONHOME": r"C:\py",
                "PYTHONSTARTUP": "start.py",
                "PYTHONUSERBASE": r"C:\base",
                "VIRTUAL_ENV": r"C:\venv",
                "pip_index_url": "https://example.invalid/simple",
                "PIP_CONFIG_FILE": r"C:\pip.ini",
                "OPENAI_API_KEY": "secret",
            },
            "1764201600",
            Path(r"W:\work\pyinstaller-cache"),
        )

    def test_child_environment_fixes_hash_seed_date_and_encoding(self):
        env = self.environment()
        self.assertEqual(env["PYTHONHASHSEED"], "0")
        self.assertEqual(env["SOURCE_DATE_EPOCH"], "1764201600")
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")
        self.assertEqual(env["PYTHONNOUSERSITE"], "1")
        self.assertEqual(env["PIP_CONFIG_FILE"], os.devnull)
        self.assertEqual(env["PIP_DISABLE_PIP_VERSION_CHECK"], "1")
        self.assertEqual(env["PYINSTALLER_CONFIG_DIR"], r"W:\work\pyinstaller-cache")

    def test_child_environment_keeps_only_listed_system_variables(self):
        env = self.environment()
        self.assertEqual(env["Path"], "x")
        self.assertEqual(env["SystemRoot"], r"C:\Windows")
        self.assertEqual(env["TEMP"], r"T:\temp")
        self.assertEqual(env["USERNAME"], "someone")
        names = [name.upper() for name in env]
        self.assertEqual(len(names), len(set(names)))
        for name in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "VIRTUAL_ENV",
                     "PIP_INDEX_URL", "OPENAI_API_KEY"):
            with self.subTest(name=name):
                self.assertNotIn(name, names)

    def test_allowed_names_cover_windows_basics(self):
        allowed = {name.upper() for name in build.ENVIRONMENT_NAMES}
        self.assertTrue({"SYSTEMROOT", "PATH", "TEMP", "TMP", "LOCALAPPDATA", "COMSPEC"} <= allowed)


class UserNameTests(unittest.TestCase):
    def test_user_name_and_home_folder_name(self):
        self.assertEqual(build.user_names({"USERNAME": "Someone"}, "someone.PC"), ["Someone", "someone.PC"])

    def test_same_home_folder_name_is_not_repeated(self):
        self.assertEqual(build.user_names({"USERNAME": "Someone"}, "someone"), ["Someone"])

    def test_missing_or_empty_user_name_is_an_error(self):
        for environ in ({}, {"USERNAME": ""}):
            with self.subTest(environ=environ), self.assertRaises(build.BuildError):
                build.user_names(environ, "someone")


class WorkGuardTests(unittest.TestCase):
    def setUp(self):
        self.repository = Path(r"R:\code\repo")

    def test_repository_and_its_parents_are_refused(self):
        for work in (self.repository, Path(r"R:\code"), Path("R:/")):
            with self.subTest(work=work):
                self.assertIsNotNone(build.work_problem(work, self.repository, lambda path: True))

    def test_work_inside_repository_must_be_ignored(self):
        asked = []

        def ignored(path):
            asked.append(path)
            return True

        self.assertIsNone(build.work_problem(self.repository / "build", self.repository, ignored))
        self.assertEqual(asked, ["build/"])
        self.assertIsNotNone(build.work_problem(self.repository / "tools", self.repository, lambda path: False))

    def test_work_outside_repository_is_accepted(self):
        self.assertIsNone(build.work_problem(Path(r"C:\build\x"), self.repository, lambda path: False))

    def test_output_inside_a_cleaned_subdirectory_is_refused(self):
        work = Path(r"C:\build\x")
        self.assertIn("pyinstaller-cache", build.WORK_SUBDIRECTORIES)
        for name in build.WORK_SUBDIRECTORIES:
            with self.subTest(name=name):
                self.assertIsNotNone(build.output_problem(work / name, work))
                self.assertIsNotNone(build.output_problem(work / name / "out", work))
        self.assertIsNone(build.output_problem(work / "out", work))
        self.assertIsNone(build.output_problem(Path(r"C:\elsewhere"), work))

    def test_prepare_work_marks_a_new_directory(self):
        with tempfile.TemporaryDirectory() as root:
            work = Path(root) / "work"
            build.prepare_work(work)
            self.assertTrue((work / build.WORK_MARKER).is_file())
            (work / "source").mkdir()
            build.prepare_work(work)

    def test_prepare_work_accepts_an_empty_directory(self):
        with tempfile.TemporaryDirectory() as root:
            build.prepare_work(Path(root))
            self.assertTrue((Path(root) / build.WORK_MARKER).is_file())

    def test_prepare_work_refuses_unmarked_content(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "precious.txt").write_text("x")
            with self.assertRaises(build.BuildError):
                build.prepare_work(Path(root))
            self.assertFalse((Path(root) / build.WORK_MARKER).exists())


def write_distribution(site_packages, name, version, files, *, nested=True):
    directory = site_packages / f"{name}-{version}.dist-info"
    holder = directory / "licenses" if nested else directory
    for file_name, text in files.items():
        (holder / file_name).parent.mkdir(parents=True, exist_ok=True)
        (holder / file_name).write_text(text, encoding="utf-8")
    directory.mkdir(parents=True, exist_ok=True)
    lines = [f"Name: {name}", *(f"License-File: {file_name}" for file_name in files), "", "License-File: body.txt"]
    (directory / "METADATA").write_text("\n".join(lines), encoding="utf-8")
    return directory


class LicenseCollectionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.source = self.root / "source"
        self.python_home = self.root / "python"
        self.site_packages = self.root / "venv" / "Lib" / "site-packages"
        self.dist = self.root / "dist" / "AzerLator"
        for name, text in {
            "LICENSE": "MIT License",
            "packaging/THIRD-PARTY-NOTICES.txt": "notices",
            "packaging/licenses/python-incorporated-software.txt": "incorporated",
        }.items():
            (self.source / name).parent.mkdir(parents=True, exist_ok=True)
            (self.source / name).write_text(text, encoding="utf-8")
        self.python_home.mkdir()
        (self.python_home / "LICENSE.txt").write_text("PSF", encoding="utf-8")
        for name in build.LICENSED_PACKAGES:
            write_distribution(self.site_packages, name, "1.0", {"LICENSE": f"{name} license"})
        self.dist.mkdir(parents=True)

    def collect(self):
        build.collect_licenses(self.source, self.python_home, self.site_packages, self.dist)

    def collected(self):
        licenses = self.dist / "licenses"
        return {
            path.relative_to(licenses).as_posix(): path.read_text(encoding="utf-8")
            for path in licenses.rglob("*")
            if path.is_file()
        }

    def test_licensed_packages_are_the_bundled_libraries_and_pyinstaller(self):
        self.assertEqual(
            set(build.LICENSED_PACKAGES),
            {"httpx", "httpcore", "h11", "certifi", "idna", "anyio", "typing_extensions", "pyinstaller"},
        )

    def test_collects_every_license_text(self):
        self.collect()
        collected = self.collected()
        self.assertEqual(collected["LICENSE.txt"], "MIT License")
        self.assertEqual(collected["THIRD-PARTY-NOTICES.txt"], "notices")
        self.assertEqual(collected["python/LICENSE.txt"], "PSF")
        self.assertEqual(collected["python/incorporated-software.txt"], "incorporated")
        for name in build.LICENSED_PACKAGES:
            with self.subTest(package=name):
                self.assertEqual(collected[f"packages/{name}/LICENSE"], f"{name} license")
        self.assertEqual(len(collected), 4 + len(build.LICENSED_PACKAGES))

    def test_package_names_are_matched_after_normalizing(self):
        shutil.rmtree(self.site_packages / "typing_extensions-1.0.dist-info")
        write_distribution(self.site_packages, "Typing.Extensions", "4.16.0", {"LICENSE": "normalized"})
        self.collect()
        self.assertEqual(self.collected()["packages/typing_extensions/LICENSE"], "normalized")

    def test_license_files_next_to_metadata_and_in_subfolders_are_found(self):
        shutil.rmtree(self.site_packages / "h11-1.0.dist-info")
        write_distribution(self.site_packages, "h11", "0.16.0", {"LICENSE.txt": "flat"}, nested=False)
        shutil.rmtree(self.site_packages / "httpx-1.0.dist-info")
        write_distribution(self.site_packages, "httpx", "0.29.0", {"LICENSE.md": "top", "vendor/x/LICENSE": "deep"})
        self.collect()
        collected = self.collected()
        self.assertEqual(collected["packages/h11/LICENSE.txt"], "flat")
        self.assertEqual(collected["packages/httpx/LICENSE.md"], "top")
        self.assertEqual(collected["packages/httpx/vendor/x/LICENSE"], "deep")

    def test_missing_python_license_is_a_build_error(self):
        (self.python_home / "LICENSE.txt").unlink()
        with self.assertRaises(build.BuildError) as raised:
            self.collect()
        self.assertIn("LICENSE.txt", str(raised.exception))

    def test_missing_distribution_is_a_build_error(self):
        shutil.rmtree(self.site_packages / "certifi-1.0.dist-info")
        with self.assertRaises(build.BuildError) as raised:
            self.collect()
        self.assertIn("certifi", str(raised.exception))

    def test_two_distributions_of_one_package_are_a_build_error(self):
        write_distribution(self.site_packages, "certifi", "2.0", {"LICENSE": "second"})
        with self.assertRaises(build.BuildError):
            self.collect()

    def test_distribution_without_license_files_is_a_build_error(self):
        shutil.rmtree(self.site_packages / "idna-1.0.dist-info")
        write_distribution(self.site_packages, "idna", "3.20", {})
        with self.assertRaises(build.BuildError) as raised:
            self.collect()
        self.assertIn("idna", str(raised.exception))

    def test_declared_license_file_that_does_not_exist_is_a_build_error(self):
        (self.site_packages / "anyio-1.0.dist-info" / "licenses" / "LICENSE").unlink()
        with self.assertRaises(build.BuildError):
            self.collect()

    def test_license_file_name_that_leaves_the_folder_is_a_build_error(self):
        for name in ("../outside.txt", "/absolute.txt", "C:/absolute.txt"):
            with self.subTest(name=name):
                metadata = self.site_packages / "anyio-1.0.dist-info" / "METADATA"
                metadata.write_text(f"Name: anyio\nLicense-File: {name}\n", encoding="utf-8")
                with self.assertRaises(build.BuildError):
                    self.collect()


class FakeToolbox:
    def __init__(self, *, status=b"", check_fails=False):
        self.status = status
        self.check_fails = check_fails
        self.steps = []
        self.commands = {}
        self.environments = []
        self.files = []
        self.probe_code = 2
        self.probes = []

    def exit_code(self, command, *, cwd, env):
        self.steps.append("核对退出码")
        self.probes.append(command)
        self.environments.append(env)
        return self.probe_code

    def run(self, step, command, *, cwd, env, shown=None):
        self.steps.append(step)
        self.commands[step] = command
        self.environments.append(env)
        if step == "构建 wheel":
            outdir = Path(command[command.index("--outdir") + 1])
            outdir.mkdir(parents=True)
            (outdir / "azerlator-0.3.0-py3-none-any.whl").write_bytes(b"wheel")
        elif step == "安装依赖":
            site_packages = Path(command[0]).parents[1] / "Lib" / "site-packages"
            for name in build.LICENSED_PACKAGES:
                write_distribution(site_packages, name, "1.0", {"LICENSE": f"{name} license"})
        elif step == "运行 PyInstaller":
            dist = Path(command[command.index("--distpath") + 1]) / "AzerLator"
            dist.mkdir(parents=True)
            (dist / "AzerLator.exe").write_bytes(b"exe")
        elif step == "产物检查" and self.check_fails:
            raise build.BuildError("产物检查失败：命令的退出码是 1")
        elif step == "查询 ISCC 版本":
            return b"7.1.1\r\n"
        elif step == "编译安装程序":
            values = dict(part[2:].split("=", 1) for part in command if part.startswith("/D"))
            Path(values["OutputDir"], values["OutputBaseFilename"] + ".exe").write_bytes(b"setup")
        return b""

    def git(self, repository, arguments):
        if arguments[0] == "status":
            return self.status
        if arguments[0] == "rev-parse":
            return b"abc123\n"
        if arguments[0] == "log":
            return b"1795776117\n"
        if arguments[0] == "ls-files":
            return b"\0".join(name.encode() for name in self.files)
        raise AssertionError(arguments)

    def git_ignored(self, repository, path):
        return True

    def is_file(self, path):
        return "Inno Setup 7" in str(path)


class BuildOrchestrationTests(unittest.TestCase):
    ALL_STEPS = (
        "新建虚拟环境", "安装依赖", "构建 wheel", "安装 wheel", "运行 PyInstaller", "产物检查",
        "核对退出码", "查询 ISCC 版本", "编译安装程序",
    )

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.repository = self.root / "repo"
        files = {
            "packaging/python-version.txt": "3.13.17\n",
            "packaging/inno-setup.json": '{"version": "7.1.1"}',
            "src/azerlator/__init__.py": '__version__ = "0.3.0"\n',
            "LICENSE": "MIT License",
            "packaging/THIRD-PARTY-NOTICES.txt": "notices",
            "packaging/licenses/python-incorporated-software.txt": "incorporated",
            **{f"addon/AzerLator/{name}": name for name in build.ADDON_FILES},
        }
        for name, text in files.items():
            (self.repository / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repository / name).write_text(text, encoding="utf-8")
        self.work = self.root / "work"
        self.output = self.work / "out"
        self.toolbox = FakeToolbox()
        self.toolbox.files = list(files)
        self.python_home = self.root / "python"
        self.python_home.mkdir()
        (self.python_home / "LICENSE.txt").write_text("PSF", encoding="utf-8")

    def build(self, *extra, version_info=(3, 13, 17, "final", 0), environ=None):
        arguments = build.parse_arguments(["--output", str(self.output), "--work", str(self.work), *extra])
        build.build(
            arguments,
            repository=self.repository,
            environ={"USERNAME": "someone", "LOCALAPPDATA": r"L:\Local"} if environ is None else environ,
            home_name="someone.PC",
            version_info=version_info,
            python_executable=r"X:\py\python.exe",
            python_home=self.python_home,
            toolbox=self.toolbox,
        )

    def test_release_build_runs_every_step_in_order(self):
        self.build()
        self.assertEqual(tuple(self.toolbox.steps), self.ALL_STEPS)
        self.assertTrue((self.output / "AzerLator-0.3.0-setup.exe").is_file())
        self.assertTrue((self.output / "SHA256SUMS.txt").is_file())
        self.assertTrue((self.output / "installed-files.sha256").is_file())
        self.assertTrue((self.work / build.WORK_MARKER).is_file())
        self.assertTrue((self.work / "dist" / "AzerLator" / "addon" / "AzerLator" / "AzerLator.toc").is_file())
        licenses = self.work / "dist" / "AzerLator" / "licenses"
        self.assertEqual((licenses / "LICENSE.txt").read_text(encoding="utf-8"), "MIT License")
        self.assertEqual((licenses / "python" / "LICENSE.txt").read_text(encoding="utf-8"), "PSF")
        self.assertTrue((licenses / "packages" / "pyinstaller" / "LICENSE").is_file())
        installed = (self.output / "installed-files.sha256").read_text(encoding="utf-8")
        self.assertIn("licenses/packages/httpx/LICENSE", installed)
        check = self.toolbox.commands["产物检查"]
        self.assertEqual(check[check.index("--user-name") :][:4], ["--user-name", "someone", "--user-name", "someone.PC"])
        for env in self.toolbox.environments:
            self.assertEqual(env["PYINSTALLER_CONFIG_DIR"], str(self.work / "pyinstaller-cache"))

    def test_dirty_tree_stops_a_release_build_before_any_step(self):
        self.toolbox.status = b" M tools/build_installer.py\n"
        with self.assertRaises(build.BuildError):
            self.build()
        self.assertEqual(self.toolbox.steps, [])
        self.assertFalse(self.work.exists())

    def test_wrong_python_stops_a_release_build_before_any_step(self):
        with self.assertRaises(build.BuildError):
            self.build(version_info=(3, 13, 13, "final", 0))
        self.assertEqual(self.toolbox.steps, [])
        self.assertFalse(self.work.exists())

    def test_missing_user_name_stops_before_any_step(self):
        with self.assertRaises(build.BuildError):
            self.build(environ={})
        self.assertEqual(self.toolbox.steps, [])

    def test_dev_build_warns_and_notes_uncommitted_export(self):
        self.toolbox.status = b" M tools/build_installer.py\n"
        with self.assertLogs("build_installer", "WARNING") as logs:
            self.build("--dev", "--skip-installer", version_info=(3, 13, 13, "final", 0))
        text = "\n".join(logs.output)
        self.assertIn("3.13.13", text)
        self.assertIn("导出的内容包含未提交的改动，与提交 abc123 不完全一致", text)
        self.assertTrue((self.output / "installed-files-dev.sha256").is_file())

    def test_failed_artifact_check_stops_a_dev_build(self):
        self.toolbox.check_fails = True
        with self.assertRaises(build.BuildError):
            self.build("--dev")
        self.assertEqual(self.toolbox.steps[-1], "产物检查")
        self.assertFalse(self.output.exists())

    def test_exit_code_probe_runs_the_built_executable_with_an_unknown_argument(self):
        self.build()
        self.assertEqual(
            self.toolbox.probes,
            [[str(self.work / "dist" / "AzerLator" / "AzerLator.exe"), build.EXIT_CODE_PROBE]],
        )
        with self.assertRaises(ValueError):
            cli.parse([build.EXIT_CODE_PROBE])

    def test_missing_python_license_stops_the_build_before_the_artifact_check(self):
        (self.python_home / "LICENSE.txt").unlink()
        with self.assertRaises(build.BuildError):
            self.build()
        self.assertEqual(self.toolbox.steps[-1], "运行 PyInstaller")

    def test_wrong_exit_code_stops_the_build_before_iscc(self):
        files = self.toolbox.files
        for code in (0, 1, 3):
            with self.subTest(code=code):
                self.toolbox = FakeToolbox()
                self.toolbox.files = files
                self.toolbox.probe_code = code
                with self.assertRaises(build.BuildError) as raised:
                    self.build("--dev")
                self.assertIn(str(code), str(raised.exception))
                self.assertEqual(self.toolbox.steps[-1], "核对退出码")
                self.assertFalse(self.output.exists())

    def test_skip_installer_does_not_call_iscc_or_write_sha256sums(self):
        self.build("--skip-installer")
        self.assertEqual(tuple(self.toolbox.steps), self.ALL_STEPS[:7])
        self.assertFalse((self.output / "SHA256SUMS.txt").exists())
        self.assertTrue((self.output / "installed-files.sha256").is_file())

    def test_unmarked_work_directory_is_refused(self):
        self.work.mkdir()
        (self.work / "precious.txt").write_text("x")
        with self.assertRaises(build.BuildError):
            self.build()
        self.assertEqual(self.toolbox.steps, [])
        self.assertTrue((self.work / "precious.txt").is_file())

    def test_output_inside_cleaned_directory_is_refused(self):
        self.output = self.work / "dist" / "out"
        with self.assertRaises(build.BuildError):
            self.build()
        self.assertEqual(self.toolbox.steps, [])


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.python = Path(r"W:\work\venv\Scripts\python.exe")

    def test_venv_python_path(self):
        self.assertEqual(build.venv_python(Path(r"W:\work\venv")), self.python)

    def test_venv_command(self):
        self.assertEqual(
            build.venv_command(Path(r"X:\py\python.exe"), Path(r"W:\work\venv")),
            [r"X:\py\python.exe", "-m", "venv", r"W:\work\venv"],
        )

    def test_requirements_install_requires_hashes(self):
        self.assertEqual(
            build.requirements_install_command(self.python, Path(r"W:\work\source\packaging\requirements-build.txt")),
            [str(self.python), "-m", "pip", "install", "--require-hashes", "--only-binary=:all:", "-r",
             r"W:\work\source\packaging\requirements-build.txt"],
        )

    def test_wheel_build_uses_locked_backend(self):
        self.assertEqual(
            build.wheel_build_command(self.python, Path(r"W:\work\wheel")),
            [str(self.python), "-m", "build", "--wheel", "--no-isolation", "--outdir", r"W:\work\wheel"],
        )

    def test_wheel_install_has_no_dependencies_or_index(self):
        self.assertEqual(
            build.wheel_install_command(self.python, Path(r"W:\work\wheel\azerlator-0.3.0-py3-none-any.whl")),
            [str(self.python), "-m", "pip", "install", "--no-deps", "--no-index",
             r"W:\work\wheel\azerlator-0.3.0-py3-none-any.whl"],
        )

    def test_pyinstaller_command_uses_work_paths(self):
        self.assertEqual(
            build.pyinstaller_command(
                self.python, Path(r"W:\work\source\packaging\azerlator.spec"),
                Path(r"W:\work\pyinstaller"), Path(r"W:\work\dist"),
            ),
            [str(self.python), "-m", "PyInstaller", "--noconfirm", "--clean",
             "--workpath", r"W:\work\pyinstaller", "--distpath", r"W:\work\dist",
             r"W:\work\source\packaging\azerlator.spec"],
        )

    def test_artifact_check_command(self):
        self.assertEqual(
            build.artifact_check_command(
                self.python, Path(r"W:\work\source\tools\artifact_check.py"), Path(r"W:\work\dist\AzerLator"),
                ["someone", "someone.PC"], "0.3.0",
            ),
            [str(self.python), r"W:\work\source\tools\artifact_check.py", r"W:\work\dist\AzerLator",
             "--user-name", "someone", "--user-name", "someone.PC", "--version", "0.3.0"],
        )

    def test_iscc_command(self):
        self.assertEqual(
            build.iscc_command(
                Path(r"X:\Inno Setup 7\ISCC.exe"), "0.3.0", Path(r"W:\work\dist\AzerLator"), Path(r"W:\out"),
                "AzerLator-0.3.0-dev-setup", Path(r"W:\work\source\packaging\installer.iss"),
            ),
            [r"X:\Inno Setup 7\ISCC.exe", "/DAppVersion=0.3.0", r"/DSourceDir=W:\work\dist\AzerLator",
             r"/DOutputDir=W:\out", "/DOutputBaseFilename=AzerLator-0.3.0-dev-setup",
             r"W:\work\source\packaging\installer.iss"],
        )


class ExitCodeTests(unittest.TestCase):
    def test_exit_code_returns_the_child_exit_code_without_raising(self):
        with tempfile.TemporaryDirectory() as root:
            code = build.exit_code(
                [sys.executable, "-c", "raise SystemExit(3)"], cwd=Path(root), env=dict(os.environ)
            )
        self.assertEqual(code, 3)

    def test_missing_executable_is_a_build_error(self):
        with tempfile.TemporaryDirectory() as root, self.assertRaises(build.BuildError):
            build.exit_code([str(Path(root) / "missing.exe"), "--x"], cwd=Path(root), env=dict(os.environ))

    def test_toolbox_uses_the_real_exit_code_function(self):
        self.assertIs(build.Toolbox().exit_code, build.exit_code)


class IsccTests(unittest.TestCase):
    def environ(self):
        return {
            "LOCALAPPDATA": r"L:\Local",
            "ProgramFiles": r"P:\Program Files",
            "ProgramFiles(x86)": r"P:\Program Files (x86)",
        }

    def test_environment_variable_wins(self):
        environ = self.environ() | {"ISCC": r"E:\custom\ISCC.exe"}
        self.assertEqual(build.find_iscc(environ, lambda path: True), Path(r"E:\custom\ISCC.exe"))

    def test_candidates_are_tried_in_order(self):
        environ = self.environ()
        self.assertEqual(
            build.iscc_candidates(environ),
            [
                Path(r"L:\Local\Programs\Inno Setup 7\ISCC.exe"),
                Path(r"P:\Program Files\Inno Setup 7\ISCC.exe"),
                Path(r"P:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
            ],
        )
        found = build.find_iscc(environ, lambda path: "x86" in str(path))
        self.assertEqual(found, Path(r"P:\Program Files (x86)\Inno Setup 7\ISCC.exe"))

    def test_missing_iscc_is_an_error(self):
        with self.assertRaises(build.BuildError):
            build.find_iscc(self.environ(), lambda path: False)

    def test_expected_inno_version_reads_json(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "inno-setup.json"
            path.write_text('{"version": "7.1.1", "sha256": "00"}', encoding="utf-8")
            self.assertEqual(build.expected_inno_version(path), "7.1.1")

    def test_missing_inno_json_is_an_error(self):
        with tempfile.TemporaryDirectory() as root, self.assertRaises(build.BuildError) as raised:
            build.expected_inno_version(Path(root) / "inno-setup.json")
        self.assertIn("inno-setup.json", str(raised.exception))

    def test_iscc_version_must_match(self):
        self.assertIsNone(build.iscc_version_problem("7.1.1\r\n", "7.1.1"))
        self.assertIn("7.1.0", build.iscc_version_problem("7.1.0\n", "7.1.1"))


class ArgumentTests(unittest.TestCase):
    def test_defaults(self):
        arguments = build.parse_arguments(["--output", r"W:\out"])
        self.assertEqual(arguments.output, Path(r"W:\out"))
        self.assertEqual(arguments.work, build.REPOSITORY / "build")
        self.assertFalse(arguments.dev)
        self.assertFalse(arguments.skip_installer)

    def test_flags(self):
        arguments = build.parse_arguments(
            ["--output", r"W:\out", "--work", r"W:\work", "--dev", "--skip-installer"]
        )
        self.assertEqual(arguments.work, Path(r"W:\work"))
        self.assertTrue(arguments.dev)
        self.assertTrue(arguments.skip_installer)


if __name__ == "__main__":
    unittest.main()
