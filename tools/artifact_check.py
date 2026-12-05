import argparse
import dis
import io
import re
import sys
import types
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

ALLOWED_PACKAGES = frozenset({"httpx", "httpcore", "h11", "certifi", "idna", "anyio", "typing_extensions"})
ADDON_FILES = ("AzerLingo.lua", "AzerLingo.toc", "AzerLingo.tga", "Language.lua")
FONT_FILES = ("NotoSansSC-VF.ttf", "OFL.txt")
EXECUTABLE = "AzerLingo.exe"
CONTENTS_DIRECTORY = "_internal"
OWN_PACKAGE = "azerlingo"
LICENSE_DIRECTORY = "licenses"
LICENSE_FILES = ("LICENSE.txt", "THIRD-PARTY-NOTICES.txt", "python/LICENSE.txt", "python/incorporated-software.txt")
BUILD_TOOL_PACKAGE = "pyinstaller"
RUNTIME_DLLS = frozenset({
    "VCRUNTIME140.dll", "VCRUNTIME140_1.dll", "libcrypto-3.dll", "libssl-3.dll", "libffi-8.dll",
    "libtommath.dll", "tcl90.dll", "tcl9tk90.dll", "zlib1.dll",
})
DLL_SUFFIX = ".dll"
TCL_TK_DATA_DIRECTORIES = frozenset({"_tcl_data", "_tk_data", "tcl8"})
PYINSTALLER_PREFIXES = ("pyimod", "pyi_", "_pyi_")
USER_DATA_FILES = frozenset({"settings.json", "api-key.dpapi", "api-key.lock", "addon-installs.json"})
LOG_SUFFIX = ".log"
USER_DATA_REASON = "这是玩家的数据或日志文件，不该出现在产物里"
USERS_PATH_TEXT = r"[A-Za-z]:[\\/]Users[\\/][^\\/]+"
ESCAPED_USERS_PATH_TEXT = r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/]+"
API_KEY_TEXT = r"sk-[A-Za-z0-9_-]{20,}"
UTF16_EXPRESSIONS = {
    USERS_PATH_TEXT: rb"[A-Za-z]\x00:\x00[\\/]\x00U\x00s\x00e\x00r\x00s\x00[\\/]\x00(?![\\/]\x00).[\x00-\xff]",
    ESCAPED_USERS_PATH_TEXT:
        rb"[A-Za-z]\x00:\x00(?:[\\/]\x00)+U\x00s\x00e\x00r\x00s\x00(?:[\\/]\x00)+(?![\\/]\x00).[\x00-\xff]",
    API_KEY_TEXT: rb"s\x00k\x00-\x00(?:[A-Za-z0-9_-]\x00){20,}",
}


@dataclass(frozen=True)
class Finding:
    path: str
    reason: str


@dataclass(frozen=True)
class Pattern:
    reason: str
    expressions: tuple[re.Pattern[bytes], ...]


def text_and_utf16(*text_patterns: str) -> tuple[re.Pattern[bytes], ...]:
    return tuple(
        expression
        for text in text_patterns
        for expression in (re.compile(text.encode()), re.compile(UTF16_EXPRESSIONS[text], re.DOTALL))
    )


def user_name_expressions(user_names: Sequence[str]) -> tuple[re.Pattern[bytes], ...]:
    return tuple(
        re.compile(re.escape(name.encode(encoding)), re.IGNORECASE)
        for name in dict.fromkeys(name for name in user_names if name)
        for encoding in ("utf-8", "utf-16-le")
    )


def content_patterns(user_names: Sequence[str]) -> list[Pattern]:
    patterns = [
        Pattern("含构建电脑的用户名", user_name_expressions(user_names)),
        Pattern("含 Windows 用户目录路径", text_and_utf16(USERS_PATH_TEXT, ESCAPED_USERS_PATH_TEXT)),
        Pattern("含形如 API Key 的文字", text_and_utf16(API_KEY_TEXT)),
    ]
    return [pattern for pattern in patterns if pattern.expressions]


def matching_reasons(data: bytes, patterns: list[Pattern]) -> list[str]:
    return [
        pattern.reason
        for pattern in patterns
        if any(expression.search(data) for expression in pattern.expressions)
    ]


def relative(dist: Path, path: Path) -> str:
    return path.relative_to(dist).as_posix()


def code_strings(code: types.CodeType) -> Iterator[str | bytes]:
    yield code.co_filename
    yield code.co_name
    yield from code.co_names
    for constant in code.co_consts:
        yield from constant_strings(constant)


def constant_strings(constant: object) -> Iterator[str | bytes]:
    if isinstance(constant, str | bytes):
        yield constant
    elif isinstance(constant, types.CodeType):
        yield from code_strings(constant)
    elif isinstance(constant, tuple | frozenset):
        for item in constant:
            yield from constant_strings(item)


def strings_as_bytes(strings: Iterator[str | bytes]) -> bytes:
    return b"\n".join(
        item if isinstance(item, bytes) else item.encode("utf-8", "surrogatepass") for item in strings
    )


@dataclass
class PyzArchive:
    label: str
    reader: object

    def names(self) -> list[str]:
        return list(self.reader.toc)

    def code(self, name: str) -> types.CodeType | None:
        value = self.reader.extract(name)
        return value if isinstance(value, types.CodeType) else None


@dataclass
class EmbeddedEntries:
    label: str
    entries: list[tuple[str, bytes]]


def open_archives(dist: Path) -> tuple[list[PyzArchive], list[EmbeddedEntries]]:
    from PyInstaller.archive.readers import PKG_ITEM_PYZ, CArchiveReader
    from PyInstaller.loader.pyimod01_archive import ArchiveReadError, ZlibArchiveReader

    archives = [
        PyzArchive(relative(dist, path), ZlibArchiveReader(str(path), 0))
        for path in sorted(dist.rglob("*.pyz"))
    ]
    embedded = []
    for path in sorted(dist.rglob("*.exe")):
        try:
            package = CArchiveReader(str(path))
        except ArchiveReadError:
            continue
        label = relative(dist, path)
        entries = []
        for name, entry in package.toc.items():
            if entry[-1] == PKG_ITEM_PYZ:
                archives.append(PyzArchive(f"{label}:{name}", package.open_embedded_archive(name)))
            else:
                entries.append((name, package.extract(name)))
        embedded.append(EmbeddedEntries(label, entries))
    return archives, embedded


def normalized_name(name: str) -> str:
    return name.lower().replace("-", "_")


def is_excluded_module(name: str) -> bool:
    return (
        name in sys.stdlib_module_names
        or name == OWN_PACKAGE
        or name.startswith(PYINSTALLER_PREFIXES)
    )


def package_sources(dist: Path, archives: list[PyzArchive]) -> dict[str, list[str]]:
    sources: dict[str, list[str]] = {}

    def add(name: str, location: str) -> None:
        if not is_excluded_module(name):
            sources.setdefault(name, []).append(location)

    for archive in archives:
        for module in archive.names():
            add(module.split(".")[0], f"{archive.label}:{module}")
    internal = dist / CONTENTS_DIRECTORY
    if internal.is_dir():
        for child in sorted(internal.iterdir()):
            location = relative(dist, child)
            if child.is_dir() and child.name.endswith(".dist-info"):
                add(normalized_name(child.name.split("-")[0]), location)
            elif child.is_dir() and child.name not in TCL_TK_DATA_DIRECTORIES:
                add(child.name, location)
            elif child.is_file() and child.suffix.lower() == ".pyd":
                add(child.name.split(".")[0], location)
    return sources


def third_party_packages(dist: Path) -> set[str]:
    archives, _ = open_archives(dist)
    return set(package_sources(dist, archives))


def package_findings(dist: Path, archives: list[PyzArchive]) -> list[Finding]:
    return [
        Finding(min(locations), f"第三方库 {name} 不在允许的名单里")
        for name, locations in sorted(package_sources(dist, archives).items())
        if name not in ALLOWED_PACKAGES
    ]


def zip_members(path: Path) -> list[tuple[str, bytes]] | None:
    try:
        with zipfile.ZipFile(path) as archive:
            return [(info.filename, archive.read(info)) for info in archive.infolist() if not info.is_dir()]
    except zipfile.BadZipFile:
        return None


def is_user_data_name(name: str) -> bool:
    lowered = name.rsplit("/", 1)[-1].lower()
    return lowered in USER_DATA_FILES or lowered.endswith(LOG_SUFFIX)


def user_data_findings(dist: Path) -> list[Finding]:
    return [
        Finding(relative(dist, path), USER_DATA_REASON)
        for path in sorted(dist.rglob("*"))
        if path.is_file() and is_user_data_name(path.name)
    ]


def content_findings(
    dist: Path, archives: list[PyzArchive], embedded: list[EmbeddedEntries], patterns: list[Pattern]
) -> list[Finding]:
    findings = []

    def scan(label: str, data: bytes) -> None:
        findings.extend(Finding(label, reason) for reason in matching_reasons(data, patterns))

    for path in sorted(dist.rglob("*")):
        if not path.is_file():
            continue
        label = relative(dist, path)
        scan(label, path.read_bytes())
        if path.suffix.lower() == ".zip" or zipfile.is_zipfile(path):
            members = zip_members(path)
            if members is None:
                findings.append(Finding(label, "无法作为 zip 文件读取，内容没有检查"))
                continue
            for member, data in members:
                if is_user_data_name(member):
                    findings.append(Finding(f"{label}:{member}", USER_DATA_REASON))
                scan(f"{label}:{member}", data)
    for package in embedded:
        for name, data in package.entries:
            scan(f"{package.label}:{name}", data)
    for archive in archives:
        for module in archive.names():
            code = archive.code(module)
            if code is not None:
                scan(f"{archive.label}:{module}", strings_as_bytes(code_strings(code)))
    return findings


def stored_version(code: types.CodeType) -> str | None:
    constant = None
    for instruction in dis.get_instructions(code):
        if instruction.opname == "LOAD_CONST":
            constant = instruction.argval
        elif instruction.opname == "STORE_NAME" and instruction.argval == "__version__":
            return constant if isinstance(constant, str) else None
        else:
            constant = None
    return None


def version_findings(archives: list[PyzArchive], version: str) -> list[Finding]:
    if not archives:
        return [Finding(".", "产物里找不到 PYZ 归档")]
    for archive in archives:
        if OWN_PACKAGE in archive.names():
            code = archive.code(OWN_PACKAGE)
            found = stored_version(code) if code is not None else None
            location = f"{archive.label}:{OWN_PACKAGE}"
            if found is None:
                return [Finding(location, "azerlingo 包里读不到 __version__")]
            if found != version:
                return [Finding(location, f"产物中的版本 {found} 与 {version} 不一致")]
            return []
    return [Finding(".", "PYZ 归档里没有 azerlingo 包")]


def required_files() -> list[str]:
    return [
        EXECUTABLE,
        *(f"addon/AzerLingo/{name}" for name in ADDON_FILES),
        *(f"{CONTENTS_DIRECTORY}/{OWN_PACKAGE}/fonts/{name}" for name in FONT_FILES),
        f"{CONTENTS_DIRECTORY}/azerlingo.ico",
        *(f"{LICENSE_DIRECTORY}/{name}" for name in LICENSE_FILES),
    ]


def missing_file_findings(dist: Path) -> list[Finding]:
    return [Finding(name, "缺少这个文件") for name in required_files() if not (dist / name).is_file()]


def expected_dlls(version_info: Sequence[object]) -> frozenset[str]:
    return RUNTIME_DLLS | {f"python{version_info[0]}{version_info[1]}{DLL_SUFFIX}"}


def dll_findings(dist: Path, version_info: Sequence[object]) -> list[Finding]:
    expected = {f"{CONTENTS_DIRECTORY}/{name}".lower(): name for name in expected_dlls(version_info)}
    found = {
        relative(dist, path).lower(): relative(dist, path)
        for path in sorted(dist.rglob("*"))
        if path.is_file() and path.suffix.lower() == DLL_SUFFIX
    }
    return [
        *(
            Finding(found[key], "这个 DLL 不在允许的清单里")
            for key in sorted(found.keys() - expected.keys())
        ),
        *(
            Finding(f"{CONTENTS_DIRECTORY}/{expected[key]}", "缺少清单里的这个 DLL")
            for key in sorted(expected.keys() - found.keys())
        ),
    ]


def license_findings(dist: Path, archives: list[PyzArchive]) -> list[Finding]:
    bundled = set(package_sources(dist, archives)) & ALLOWED_PACKAGES
    findings = []
    for name in sorted(bundled | {BUILD_TOOL_PACKAGE}):
        directory = dist / LICENSE_DIRECTORY / "packages" / name
        if not (directory.is_dir() and any(path.is_file() for path in directory.rglob("*"))):
            findings.append(Finding(relative(dist, directory), f"产物里没有 {name} 的许可证文本"))
    return findings


def direct_url_findings(dist: Path) -> list[Finding]:
    return [
        Finding(relative(dist, path), "azerlingo 的 dist-info 里有 direct_url.json")
        for path in sorted(dist.rglob("direct_url.json"))
        if normalized_name(path.parent.name).startswith(f"{OWN_PACKAGE}_")
        and path.parent.name.endswith(".dist-info")
    ]


def check(
    dist: Path, *, user_name: str, version: str, extra_user_names: Sequence[str] = ()
) -> list[Finding]:
    archives, embedded = open_archives(dist)
    return [
        *missing_file_findings(dist),
        *package_findings(dist, archives),
        *dll_findings(dist, sys.version_info),
        *license_findings(dist, archives),
        *direct_url_findings(dist),
        *user_data_findings(dist),
        *version_findings(archives, version),
        *content_findings(dist, archives, embedded, content_patterns([user_name, *extra_user_names])),
    ]


def main(argv: list[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="检查 PyInstaller 产物目录")
    parser.add_argument("dist", type=Path)
    parser.add_argument("--user-name", action="append", default=[])
    parser.add_argument("--version", required=True)
    arguments = parser.parse_args(argv)
    user_names = [name for name in arguments.user_name if name]
    if not user_names:
        parser.error("至少要给一个非空的 --user-name")
    findings = check(
        arguments.dist, user_name=user_names[0], version=arguments.version, extra_user_names=user_names[1:]
    )
    for finding in findings:
        sys.stdout.write(f"{finding.path}: {finding.reason}\n")
    if findings:
        sys.stdout.write(f"产物检查发现 {len(findings)} 个问题\n")
        return 1
    sys.stdout.write("产物检查通过\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
