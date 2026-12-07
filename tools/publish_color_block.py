import argparse
import http.client
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
ADDON_FOLDER = "addon/AzerLator"
ADDON_FILES = ("AzerLator.lua", "AzerLator.toc", "AzerLator.tga", "Language.lua")
CHANGELOG = "docs/color-block-changelog.md"
USER_AGENT = "AzerLator-release"
TIMEOUT_SECONDS = 60
MAXIMUM_SHOWN = 2000
HIDDEN_TOKEN = "***"
CURSEFORGE_FOREVER = 88568
CHECK_THE_SITE = "重跑之前先到网站上看有没有这个文件"


class PublishError(Exception):
    pass


@dataclass(frozen=True)
class Answer:
    status: int
    body: bytes


type Send = Callable[[urllib.request.Request], Answer]


@dataclass(frozen=True)
class Release:
    version: str
    game_version: str
    notes: str


@dataclass(frozen=True)
class Site:
    title: str
    project_field: str
    token_variable: str
    versions_url: str
    upload_url: str
    versions_need_token: bool
    token_header: Callable[[str], dict[str, str]]
    game_version_key: Callable[[object, str], int | str | None]
    metadata: Callable[[Release, int | str], dict[str, object]]
    accepted: Callable[[Answer], bool]


class KeepRedirects(urllib.request.HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        return None

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def toc_field(toc: str, name: str) -> str | None:
    match = re.search(rf"^## {re.escape(name)}:[ \t]*(\S.*?)\s*$", toc, re.MULTILINE)
    return match.group(1) if match else None


def game_version(interface: str) -> str:
    if not re.fullmatch(r"[0-9]{5,6}", interface):
        raise PublishError(f".toc 的 Interface 应当是一个五位或六位的数字，实际是 {interface!r}")
    number = int(interface)
    return f"{number // 10000}.{number // 100 % 100}.{number % 100}"


def release_notes(changelog: str, version: str) -> str:
    for section in re.split(r"^## ", changelog, flags=re.MULTILINE)[1:]:
        heading, _, text = section.partition("\n")
        if heading.strip() == version and text.strip():
            return text.strip()
    raise PublishError(f"{CHANGELOG} 里没有 {version} 的更新说明")


def color_block_zip(repository: Path) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        for name in ADDON_FILES:
            content = (repository / ADDON_FOLDER / name).read_bytes()
            archive.writestr(zipfile.ZipInfo(f"AzerLator/{name}"), content, zipfile.ZIP_DEFLATED)
    return packed.getvalue()


def read_toc(repository: Path) -> str:
    return (repository / ADDON_FOLDER / "AzerLator.toc").read_text(encoding="utf-8")


def toc_version(toc: str) -> str:
    version = toc_field(toc, "Version")
    if version is None:
        raise PublishError(".toc 里没有 Version")
    return version


def zip_name(version: str) -> str:
    return f"AzerLator-{version}.zip"


def send(request: urllib.request.Request) -> Answer:
    opener = urllib.request.build_opener(KeepRedirects)
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            return Answer(response.status, response.read())
    except urllib.error.HTTPError as error:
        with error:
            return Answer(error.code, error.read())


def parsed_json(body: bytes) -> object:
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        return None


def curseforge_version_id(versions: object, wanted: str) -> int | None:
    for entry in versions if isinstance(versions, list) else ():
        if (
            isinstance(entry, dict)
            and entry.get("gameVersionTypeID") == CURSEFORGE_FOREVER
            and entry.get("name") == wanted
            and type(entry.get("id")) is int
        ):
            return entry["id"]
    return None


def wago_patch(data: object, wanted: str) -> str | None:
    patches = data.get("patches") if isinstance(data, dict) else None
    forever = patches.get("forever") if isinstance(patches, dict) else None
    return wanted if isinstance(forever, list) and wanted in forever else None


def curseforge_accepted(answer: Answer) -> bool:
    result = parsed_json(answer.body)
    return answer.status == 200 and isinstance(result, dict) and type(result.get("id")) is int


SITES = {
    "curseforge": Site(
        title="CurseForge",
        project_field="X-Curse-Project-ID",
        token_variable="CURSEFORGE_API_TOKEN",
        versions_url="https://wow.curseforge.com/api/game/wow/versions",
        upload_url="https://wow.curseforge.com/api/projects/{project}/upload-file",
        versions_need_token=True,
        token_header=lambda token: {"X-Api-Token": token},
        game_version_key=curseforge_version_id,
        metadata=lambda release, key: {
            "displayName": release.version,
            "gameVersions": [key],
            "releaseType": "release",
            "changelog": release.notes,
            "changelogType": "markdown",
        },
        accepted=curseforge_accepted,
    ),
    "wago": Site(
        title="Wago",
        project_field="X-Wago-ID",
        token_variable="WAGO_API_TOKEN",
        versions_url="https://addons.wago.io/api/data/game",
        upload_url="https://addons.wago.io/api/projects/{project}/version",
        versions_need_token=False,
        token_header=lambda token: {"Authorization": f"Bearer {token}"},
        game_version_key=wago_patch,
        metadata=lambda release, key: {
            "label": release.version,
            "stability": "stable",
            "supported_forever_patches": [key],
            "changelog": release.notes,
        },
        accepted=lambda answer: answer.status == 201,
    ),
}


def usable_token(variable: str, environment: Mapping[str, str]) -> str:
    token = environment.get(variable, "").strip()
    if not token:
        raise PublishError(f"没有令牌，请在仓库的 Secrets 里设置 {variable}")
    if not re.fullmatch(r"[!-~]+", token):
        raise PublishError(f"{variable} 里有空白或不能放进请求头的字符，请重新复制令牌")
    return token


def token_in_any_escaping(token: str) -> re.Pattern[str]:
    return re.compile(
        "".join(
            rf"(?:\\{{0,4}}{re.escape(character)}|%{ord(character):02x}|\\{{1,4}}u{ord(character):04x})"
            for character in token
        ),
        re.IGNORECASE,
    )


def shown(text: str, token: str) -> str:
    hidden = token_in_any_escaping(token).sub(HIDDEN_TOKEN, text)
    return " ".join(hidden.replace("##[", "## [").split())[:MAXIMUM_SHOWN]


def answer_text(answer: Answer, token: str) -> str:
    return f"状态码 {answer.status}，内容：{shown(answer.body.decode('utf-8', 'replace'), token)}"


def upload_form(metadata: Mapping[str, object], file_name: str, content: bytes) -> tuple[str, bytes]:
    boundary = uuid.uuid4().hex
    start = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n{json.dumps(metadata)}\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file_name}"\r\n'
        "Content-Type: application/zip\r\n\r\n"
    )
    return f"multipart/form-data; boundary={boundary}", start.encode() + content + f"\r\n--{boundary}--\r\n".encode()


def answer_or_error(send: Send, request: urllib.request.Request, problem: str, token: str) -> Answer:
    try:
        return send(request)
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise PublishError(f"{problem}：{shown(repr(error), token)}") from None


def publish(site: str, repository: Path, environment: Mapping[str, str], send: Send) -> str:
    target = SITES[site]
    toc = read_toc(repository)
    project = toc_field(toc, target.project_field)
    if project is None:
        return f".toc 里没有 {target.project_field}，跳过 {target.title}"
    token = usable_token(target.token_variable, environment)
    version = toc_version(toc)
    changelog = (repository / CHANGELOG).read_text(encoding="utf-8")
    release = Release(version, game_version(toc_field(toc, "Interface") or ""), release_notes(changelog, version))
    content = color_block_zip(repository)
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    token_headers = {**headers, **target.token_header(token)}

    query = urllib.request.Request(target.versions_url, headers=token_headers if target.versions_need_token else headers)
    query_problem = f"查询 {target.title} 的游戏版本失败，没有上传"
    versions = answer_or_error(send, query, query_problem, token)
    if versions.status != 200:
        raise PublishError(f"{query_problem}。{answer_text(versions, token)}")
    key = target.game_version_key(parsed_json(versions.body), release.game_version)
    if key is None:
        raise PublishError(f"{target.title} 的版本列表里没有 {release.game_version}，没有上传")

    content_type, form = upload_form(target.metadata(release, key), zip_name(version), content)
    upload = urllib.request.Request(
        target.upload_url.format(project=urllib.parse.quote(project, safe="")),
        data=form,
        headers={**token_headers, "Content-Type": content_type},
        method="POST",
    )
    upload_problem = f"上传到 {target.title} 失败，{CHECK_THE_SITE}"
    result = answer_or_error(send, upload, upload_problem, token)
    if not target.accepted(result):
        raise PublishError(f"{upload_problem}。{answer_text(result, token)}")
    return f"{zip_name(version)} 已上传到 {target.title}"


def pack(repository: Path, folder: Path) -> str:
    path = folder / zip_name(toc_version(read_toc(repository)))
    folder.mkdir(parents=True, exist_ok=True)
    path.write_bytes(color_block_zip(repository))
    return f"已写出 {path}"


def main(argv: Sequence[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="把游戏里的色块打包，或者上传到 CurseForge 和 Wago")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--pack", type=Path, metavar="目录")
    actions.add_argument("--upload", choices=tuple(SITES))
    arguments = parser.parse_args(argv)
    try:
        if arguments.upload is None:
            message = pack(REPOSITORY, arguments.pack)
        else:
            message = publish(arguments.upload, REPOSITORY, os.environ, send)
    except PublishError as error:
        sys.stdout.write(f"{error}\n")
        return 1
    sys.stdout.write(f"{message}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
