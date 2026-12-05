import argparse
import ast
import hashlib
import io
import json
import logging
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

REPOSITORY = Path(__file__).resolve().parents[1]
WORK_SUBDIRECTORIES = ("source", "venv", "wheel", "pyinstaller", "pyinstaller-cache", "dist")
WORK_MARKER = ".azerlator-build-work"
ENVIRONMENT_NAMES = (
    "SystemRoot", "SystemDrive", "windir", "COMSPEC", "PATHEXT", "PATH", "TEMP", "TMP",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "LOCALAPPDATA", "APPDATA", "ProgramData",
    "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432",
    "CommonProgramFiles", "CommonProgramFiles(x86)", "CommonProgramW6432",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "USERNAME", "USERDOMAIN", "COMPUTERNAME", "OS",
)
ADDON_FILES = ("AzerLator.lua", "AzerLator.toc", "AzerLator.tga", "Language.lua")
LICENSED_PACKAGES = (
    "anyio", "certifi", "h11", "httpcore", "httpx", "idna", "typing_extensions", "pyinstaller",
)
LICENSE_DIRECTORY = "licenses"
DIST_INFO_SUFFIX = ".dist-info"
APP_NAME = "AzerLator"
INNO_SETUP_FOLDER = "Inno Setup 7"
EXIT_CODE_PROBE = "--exit-code-probe"
EXPECTED_PROBE_EXIT_CODE = 2
PROBE_TIMEOUT_SECONDS = 60
STEP_COUNT = 10

logger = logging.getLogger("build_installer")


class BuildError(Exception):
    pass


def required_python_version(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def running_python_version(version_info: Sequence[object]) -> str:
    return ".".join(str(part) for part in version_info[:3])


def python_version_problem(required: str, version_info: Sequence[object]) -> str | None:
    running = running_python_version(version_info)
    if running == required:
        return None
    return f"运行脚本的 Python 是 {running}，packaging/python-version.txt 要求 {required}"


def dirty_paths(porcelain: str) -> list[str]:
    return [line[3:] for line in porcelain.splitlines() if line.strip()]


def tracked_files(output: bytes) -> list[str]:
    return [name for name in output.decode("utf-8").split("\0") if name]


def source_version(init_text: str) -> str:
    for node in ast.parse(init_text).body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            return node.value.value
    raise BuildError("src/azerlator/__init__.py 里没有 __version__")


def installer_base_name(version: str, *, dev: bool) -> str:
    return f"{APP_NAME}-{version}{'-dev' if dev else ''}-setup"


def sha256sums_name(*, dev: bool) -> str:
    return f"SHA256SUMS{'-dev' if dev else ''}.txt"


def installed_files_name(*, dev: bool) -> str:
    return f"installed-files{'-dev' if dev else ''}.sha256"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_installed_files(dist: Path, target: Path) -> None:
    files = sorted((path.relative_to(dist).as_posix(), path) for path in dist.rglob("*") if path.is_file())
    target.write_text("".join(f"{file_sha256(path)}  {name}\n" for name, path in files), encoding="utf-8")


def write_sha256sums(installer: Path, target: Path) -> None:
    target.write_text(f"{file_sha256(installer)}  {installer.name}\n", encoding="utf-8")


def work_problem(work: Path, repository: Path, is_ignored: Callable[[str], bool]) -> str | None:
    if repository.is_relative_to(work):
        return f"--work {work} 是仓库根目录或它的上级"
    if work.is_relative_to(repository) and not is_ignored(work.relative_to(repository).as_posix() + "/"):
        return f"--work {work} 在仓库里且没有被 git 忽略"
    return None


def output_problem(output: Path, work: Path) -> str | None:
    for name in WORK_SUBDIRECTORIES:
        if output.is_relative_to(work / name):
            return f"--output {output} 在每次构建都会清空的 {work / name} 里"
    return None


def prepare_work(work: Path) -> None:
    marker = work / WORK_MARKER
    if work.exists() and not marker.is_file() and any(work.iterdir()):
        raise BuildError(f"--work {work} 已有内容，但不是本脚本建的构建目录（没有 {WORK_MARKER}），拒绝使用")
    work.mkdir(parents=True, exist_ok=True)
    marker.touch()


def clean_work(work: Path) -> None:
    if not (work / WORK_MARKER).is_file():
        raise BuildError(f"{work} 没有 {WORK_MARKER}，不清理")
    for name in WORK_SUBDIRECTORIES:
        path = work / name
        if path.exists():
            shutil.rmtree(path)


def export_source(repository: Path, files: Sequence[str], target: Path) -> None:
    for name in files:
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repository / name, destination)


def copy_addon_files(source: Path, dist: Path) -> None:
    destination = dist / "addon" / "AzerLator"
    destination.mkdir(parents=True, exist_ok=True)
    for name in ADDON_FILES:
        shutil.copy2(source / "addon" / "AzerLator" / name, destination / name)


def normalized_distribution_name(name: str) -> str:
    return name.lower().replace("-", "_").replace(".", "_")


def distribution_directory(site_packages: Path, name: str) -> Path:
    matches = [
        path
        for path in sorted(site_packages.glob(f"*{DIST_INFO_SUFFIX}"))
        if normalized_distribution_name(path.name.removesuffix(DIST_INFO_SUFFIX).rsplit("-", 1)[0]) == name
    ]
    if len(matches) != 1:
        raise BuildError(f"构建环境里 {name} 的 dist-info 目录应当恰好有一个，实际有 {len(matches)} 个")
    return matches[0]


def license_file_names(metadata: str) -> list[str]:
    names = []
    for line in metadata.splitlines():
        if not line.strip():
            break
        if line.startswith("License-File:"):
            names.append(line.split(":", 1)[1].strip())
    return names


def stays_inside(name: str) -> bool:
    windows = PureWindowsPath(name)
    return not (
        PurePosixPath(name).is_absolute() or windows.drive or windows.root or ".." in PurePosixPath(name).parts
    )


def package_license_files(directory: Path, name: str) -> list[tuple[str, Path]]:
    declared = license_file_names((directory / "METADATA").read_text(encoding="utf-8"))
    if not declared:
        raise BuildError(f"{name} 的 METADATA 里没有 License-File，找不到它的许可证文本")
    files = []
    for file_name in declared:
        if not stays_inside(file_name):
            raise BuildError(f"{name} 声明的许可证文件 {file_name} 不在它的 dist-info 目录里")
        candidates = [directory / "licenses" / file_name, directory / file_name]
        found = next((candidate for candidate in candidates if candidate.is_file()), None)
        if found is None:
            raise BuildError(f"{name} 声明的许可证文件 {file_name} 不存在")
        files.append((file_name, found))
    return files


def collect_licenses(source: Path, python_home: Path, site_packages: Path, dist: Path) -> None:
    python_license = python_home / "LICENSE.txt"
    if not python_license.is_file():
        raise BuildError(f"{python_home} 下没有 LICENSE.txt，无法附带 Python 的许可证文本")
    target = dist / LICENSE_DIRECTORY
    copies = [
        (source / "LICENSE", target / "LICENSE.txt"),
        (source / "packaging" / "THIRD-PARTY-NOTICES.txt", target / "THIRD-PARTY-NOTICES.txt"),
        (python_license, target / "python" / "LICENSE.txt"),
        (
            source / "packaging" / "licenses" / "python-incorporated-software.txt",
            target / "python" / "incorporated-software.txt",
        ),
    ]
    for name in LICENSED_PACKAGES:
        for file_name, path in package_license_files(distribution_directory(site_packages, name), name):
            copies.append((path, target / "packages" / name / file_name))
    for origin, destination in copies:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, destination)


def site_packages_directory(venv: Path) -> Path:
    return venv / "Lib" / "site-packages"


def child_environment(
    base: Mapping[str, str], source_date_epoch: str, pyinstaller_config_dir: Path
) -> dict[str, str]:
    allowed = {name.upper() for name in ENVIRONMENT_NAMES}
    return {
        **{name: value for name, value in base.items() if name.upper() in allowed},
        "PYTHONHASHSEED": "0",
        "SOURCE_DATE_EPOCH": source_date_epoch,
        "PYTHONIOENCODING": "utf-8",
        "PYTHONNOUSERSITE": "1",
        "PIP_CONFIG_FILE": os.devnull,
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PYINSTALLER_CONFIG_DIR": str(pyinstaller_config_dir),
    }


def user_names(environ: Mapping[str, str], home_name: str) -> list[str]:
    user_name = environ.get("USERNAME", "")
    if not user_name:
        raise BuildError("环境变量 USERNAME 不存在或为空，无法检查产物里有没有用户名")
    if home_name and home_name.lower() != user_name.lower():
        return [user_name, home_name]
    return [user_name]


def venv_python(venv: Path) -> Path:
    return venv / "Scripts" / "python.exe"


def venv_command(python: Path, venv: Path) -> list[str]:
    return [str(python), "-m", "venv", str(venv)]


def requirements_install_command(python: Path, requirements: Path) -> list[str]:
    return [str(python), "-m", "pip", "install", "--require-hashes", "--only-binary=:all:", "-r", str(requirements)]


def wheel_build_command(python: Path, wheel_directory: Path) -> list[str]:
    return [str(python), "-m", "build", "--wheel", "--no-isolation", "--outdir", str(wheel_directory)]


def wheel_install_command(python: Path, wheel: Path) -> list[str]:
    return [str(python), "-m", "pip", "install", "--no-deps", "--no-index", str(wheel)]


def pyinstaller_command(python: Path, spec: Path, workpath: Path, distpath: Path) -> list[str]:
    return [
        str(python), "-m", "PyInstaller", "--noconfirm", "--clean",
        "--workpath", str(workpath), "--distpath", str(distpath), str(spec),
    ]


def artifact_check_command(
    python: Path, script: Path, dist: Path, names: Sequence[str], version: str
) -> list[str]:
    name_arguments = [argument for name in names for argument in ("--user-name", name)]
    return [str(python), str(script), str(dist), *name_arguments, "--version", version]


def iscc_command(
    iscc: Path, version: str, source_dir: Path, output_dir: Path, base_name: str, script: Path
) -> list[str]:
    return [
        str(iscc),
        f"/DAppVersion={version}",
        f"/DSourceDir={source_dir}",
        f"/DOutputDir={output_dir}",
        f"/DOutputBaseFilename={base_name}",
        str(script),
    ]


def iscc_candidates(environ: Mapping[str, str]) -> list[Path]:
    candidates = []
    if "LOCALAPPDATA" in environ:
        candidates.append(Path(environ["LOCALAPPDATA"]) / "Programs" / INNO_SETUP_FOLDER / "ISCC.exe")
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        if variable in environ:
            candidates.append(Path(environ[variable]) / INNO_SETUP_FOLDER / "ISCC.exe")
    return candidates


def find_iscc(environ: Mapping[str, str], is_file: Callable[[Path], bool]) -> Path:
    if environ.get("ISCC"):
        return Path(environ["ISCC"])
    for candidate in iscc_candidates(environ):
        if is_file(candidate):
            return candidate
    raise BuildError("找不到 ISCC.exe：请设置环境变量 ISCC，或把 Inno Setup 7 装在默认位置")


def expected_inno_version(path: Path) -> str:
    try:
        return json.loads(path.read_text(encoding="utf-8"))["version"]
    except FileNotFoundError as error:
        raise BuildError(f"缺少 {path.name}：它记录要求的 Inno Setup 版本，没有它无法核对 ISCC") from error


def iscc_version_problem(output: str, expected: str) -> str | None:
    found = output.strip()
    if found == expected:
        return None
    return f"ISCC 的版本是 {found}，packaging/inno-setup.json 要求 {expected}"


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="构建 AzerLator 安装程序")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--work", type=Path, default=REPOSITORY / "build")
    parser.add_argument("--skip-installer", action="store_true")
    parser.add_argument("--dev", action="store_true")
    return parser.parse_args(argv)


@contextmanager
def local_step(step: str) -> Iterator[None]:
    try:
        yield
    except OSError as error:
        raise BuildError(f"{step}失败：{error.strerror}（文件 {error.filename}）") from error


def run(step: str, command: list[str], *, cwd: Path, env: Mapping[str, str], shown: str | None = None) -> bytes:
    logger.info("运行：%s", shown or subprocess.list2cmdline(command))
    try:
        completed = subprocess.run(command, cwd=cwd, env=env, check=False, stdout=subprocess.PIPE)
    except OSError as error:
        raise BuildError(f"{step}失败：无法运行 {command[0]}（{error.strerror}）") from error
    sys.stdout.write(completed.stdout.decode("utf-8", "replace"))
    if completed.returncode != 0:
        raise BuildError(f"{step}失败：命令的退出码是 {completed.returncode}")
    return completed.stdout


def exit_code(command: list[str], *, cwd: Path, env: Mapping[str, str]) -> int:
    logger.info("运行：%s", subprocess.list2cmdline(command))
    try:
        completed = subprocess.run(
            command, cwd=cwd, env=env, check=False, capture_output=True, timeout=PROBE_TIMEOUT_SECONDS
        )
    except OSError as error:
        raise BuildError(f"核对退出码失败：无法运行 {command[0]}（{error.strerror}）") from error
    except subprocess.TimeoutExpired as error:
        raise BuildError(f"核对退出码失败：{command[0]} 在 {PROBE_TIMEOUT_SECONDS} 秒内没有结束") from error
    return completed.returncode


def exit_code_problem(code: int) -> str | None:
    if code == EXPECTED_PROBE_EXIT_CODE:
        return None
    return f"带 {EXIT_CODE_PROBE} 运行 {APP_NAME}.exe 的退出码是 {code}，应当是 {EXPECTED_PROBE_EXIT_CODE}"


def git_output(repository: Path, arguments: list[str]) -> bytes:
    try:
        completed = subprocess.run(["git", *arguments], cwd=repository, check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise BuildError(f"git {' '.join(arguments)} 失败：{error}") from error
    return completed.stdout


def git_ignored(repository: Path, path: str) -> bool:
    try:
        completed = subprocess.run(
            ["git", "check-ignore", "-q", path], cwd=repository, check=False, capture_output=True
        )
    except OSError as error:
        raise BuildError(f"git check-ignore 失败：{error.strerror}") from error
    if completed.returncode not in (0, 1):
        raise BuildError(f"git check-ignore 失败：退出码 {completed.returncode}")
    return completed.returncode == 0


@dataclass
class Toolbox:
    run: Callable[..., bytes] = run
    exit_code: Callable[..., int] = exit_code
    git: Callable[[Path, list[str]], bytes] = git_output
    git_ignored: Callable[[Path, str], bool] = git_ignored
    is_file: Callable[[Path], bool] = Path.is_file


def warn_or_fail(problem: str, *, dev: bool) -> None:
    if not dev:
        raise BuildError(problem)
    logger.warning("警告（--dev）：%s", problem)


def announce(number: int, title: str) -> None:
    logger.info("[%d/%d] %s", number, STEP_COUNT, title)


def build(
    arguments: argparse.Namespace,
    *,
    repository: Path = REPOSITORY,
    environ: Mapping[str, str] = os.environ,
    home_name: str | None = None,
    version_info: Sequence[object] = sys.version_info,
    python_executable: str = sys.executable,
    python_home: Path | None = None,
    toolbox: Toolbox | None = None,
) -> None:
    tools = toolbox or Toolbox()
    dev = arguments.dev
    work = arguments.work.resolve()
    output = arguments.output.resolve()
    source = work / "source"
    venv = work / "venv"
    wheel_directory = work / "wheel"
    dist_root = work / "dist"
    dist = dist_root / APP_NAME

    names = user_names(environ, Path.home().name if home_name is None else home_name)
    problem = work_problem(work, repository, lambda path: tools.git_ignored(repository, path))
    problem = problem or output_problem(output, work)
    if problem:
        raise BuildError(problem)

    announce(1, "核对 Python 版本")
    problem = python_version_problem(
        required_python_version(repository / "packaging" / "python-version.txt"), version_info
    )
    if problem:
        warn_or_fail(problem, dev=dev)

    announce(2, "核对工作目录")
    commit = tools.git(repository, ["rev-parse", "HEAD"]).decode().strip()
    dirty = dirty_paths(tools.git(repository, ["status", "--porcelain"]).decode("utf-8"))
    if dirty:
        warn_or_fail(f"工作目录有未提交的改动：{', '.join(dirty)}", dev=dev)
        logger.warning("导出的内容包含未提交的改动，与提交 %s 不完全一致", commit)
    epoch = tools.git(repository, ["log", "-1", "--format=%ct"]).decode().strip()
    logger.info("提交 %s，SOURCE_DATE_EPOCH=%s", commit, epoch)
    env = child_environment(environ, epoch, work / "pyinstaller-cache")

    announce(3, "导出源码")
    with local_step("准备构建目录"):
        prepare_work(work)
        clean_work(work)
    with local_step("导出源码"):
        export_source(repository, tracked_files(tools.git(repository, ["ls-files", "-z"])), source)
    version = source_version((source / "src" / "azerlator" / "__init__.py").read_text(encoding="utf-8"))
    logger.info("版本 %s", version)

    announce(4, "新建构建环境并安装锁定的依赖")
    tools.run("新建虚拟环境", venv_command(Path(python_executable), venv), cwd=work, env=env)
    python = venv_python(venv)
    tools.run(
        "安装依赖",
        requirements_install_command(python, source / "packaging" / "requirements-build.txt"),
        cwd=source,
        env=env,
    )

    announce(5, "构建并安装 wheel")
    tools.run("构建 wheel", wheel_build_command(python, wheel_directory), cwd=source, env=env)
    wheels = sorted(wheel_directory.glob("azerlator-*.whl"))
    if len(wheels) != 1:
        raise BuildError(f"构建 wheel 后应当恰好有一个 wheel，实际有 {len(wheels)} 个")
    tools.run("安装 wheel", wheel_install_command(python, wheels[0]), cwd=work, env=env)

    announce(6, "运行 PyInstaller")
    tools.run(
        "运行 PyInstaller",
        pyinstaller_command(python, source / "packaging" / "azerlator.spec", work / "pyinstaller", dist_root),
        cwd=source,
        env=env,
    )
    with local_step("复制色块文件"):
        copy_addon_files(source, dist)
    with local_step("收集许可证文本"):
        collect_licenses(
            source, Path(sys.base_prefix) if python_home is None else python_home, site_packages_directory(venv), dist
        )

    announce(7, "检查产物")
    tools.run(
        "产物检查",
        artifact_check_command(python, source / "tools" / "artifact_check.py", dist, names, version),
        cwd=work,
        env=env,
        shown=f"{python} tools/artifact_check.py {dist} --user-name <{len(names)} 个用户名> --version {version}",
    )

    announce(8, "核对退出码")
    problem = exit_code_problem(
        tools.exit_code([str(dist / f"{APP_NAME}.exe"), EXIT_CODE_PROBE], cwd=work, env=env)
    )
    if problem:
        raise BuildError(problem)

    with local_step("新建输出目录"):
        output.mkdir(parents=True, exist_ok=True)
    announce(9, "编译安装程序")
    if arguments.skip_installer:
        logger.info("带了 --skip-installer，跳过 ISCC")
    else:
        iscc = find_iscc(environ, tools.is_file)
        expected = expected_inno_version(source / "packaging" / "inno-setup.json")
        found = tools.run("查询 ISCC 版本", [str(iscc), "--version"], cwd=work, env=env)
        problem = iscc_version_problem(found.decode("utf-8", "replace"), expected)
        if problem:
            raise BuildError(problem)
        base_name = installer_base_name(version, dev=dev)
        tools.run(
            "编译安装程序",
            iscc_command(iscc, version, dist, output, base_name, source / "packaging" / "installer.iss"),
            cwd=source,
            env=env,
        )
        with local_step("写 SHA256SUMS"):
            write_sha256sums(output / f"{base_name}.exe", output / sha256sums_name(dev=dev))

    announce(10, "写文件哈希清单")
    with local_step("写文件哈希清单"):
        write_installed_files(dist, output / installed_files_name(dev=dev))
    logger.info("完成：产物目录 %s，输出目录 %s", dist, output)


def main(argv: Sequence[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="backslashreplace")
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    arguments = parse_arguments(argv)
    try:
        build(arguments)
    except BuildError as error:
        logger.error("构建中止：%s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
