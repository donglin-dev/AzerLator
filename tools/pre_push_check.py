import argparse
import io
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
ZERO_SHA = re.compile(r"^0+$")
ALLOWED_REMOTE_REFS = re.compile(r"^refs/heads/main$|^refs/tags/v\d+\.\d+\.\d+$")
PUBLIC_EMAIL = re.compile(r"^[^@\s]+@users\.noreply\.github\.com$|^noreply@github\.com$")
TERMS_FILE_VARIABLE = "AZERLINGO_PRIVATE_TERMS"
TERMS_FILE_NAME = ".azerlingo-private-terms.txt"
MINIMUM_TERM_LENGTH = 4
MINIMUM_NON_ASCII_TERM_LENGTH = 2
GENERIC_ACCOUNT_NAMES = frozenset({
    "user", "admin", "administrator", "test", "tester", "runner", "runneradmin", "root", "owner", "public",
    "default", "guest", "azerlingo",
})
MESSAGE_PATTERNS = {
    "形如 API Key 的文字": re.compile(r"sk-[A-Za-z0-9_-]*[A-Za-z0-9]{20,}"),
    "形如 GitHub 令牌的文字": re.compile(r"gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,}"),
    "私钥": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "Windows 用户目录路径": re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?!someone\b|Public\b|%USERNAME%)[^\\/\s]+"),
}
FIELD_SEPARATOR = "\x1f"
RECORD_SEPARATOR = "\x1e"
LOG_FORMAT = "%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B%x1e"
WORKING_TREE_TESTS = ("tests.test_repository_privacy", "tests.test_public_documents")
MAXIMUM_SHOWN = 40
SETUP_DOCUMENT = "docs/development.md"
NON_PUBLIC_PATHS = (
    "docs/v1-requirements.md",
    "docs/v2-requirements.md",
    "docs/v3-requirements.md",
    "docs/superpowers",
    "docs/verification",
    "docs/security",
    "docs/observed-issues.md",
    "docs/first-push-checklist.md",
    "docs/adr-zh-hans",
    "docs/development.zh-hans.md",
    "docs/translation-glossary.md",
)


class HookError(Exception):
    pass


@dataclass(frozen=True)
class Update:
    local_ref: str
    local_sha: str
    remote_ref: str
    remote_sha: str


@dataclass(frozen=True)
class Term:
    label: str
    value: str


@dataclass(frozen=True)
class Commit:
    sha: str
    author_name: str
    author_email: str
    committer_name: str
    committer_email: str
    message: str


def parse_updates(text: str) -> list[Update]:
    updates = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 4:
            raise HookError(f"读不懂 git 传给钩子的这一行：{line!r}")
        updates.append(Update(*parts))
    return updates


def is_deletion(update: Update) -> bool:
    return bool(ZERO_SHA.match(update.local_sha))


def ref_problem(update: Update) -> str | None:
    if is_deletion(update) or ALLOWED_REMOTE_REFS.match(update.remote_ref):
        return None
    return f"不允许推送到 {update.remote_ref}：只推送 main 和形如 v1.2.3 的版本标签，工作分支留在本机"


def terms_file(environ: Mapping[str, str], home: Path) -> Path:
    chosen = environ.get(TERMS_FILE_VARIABLE)
    return Path(chosen) if chosen else home / TERMS_FILE_NAME


def minimum_length(value: str) -> int:
    return MINIMUM_TERM_LENGTH if value.isascii() else MINIMUM_NON_ASCII_TERM_LENGTH


def account_terms(environ: Mapping[str, str], home_name: str) -> list[Term]:
    candidates = (("本机的 Windows 用户名", environ.get("USERNAME", "")), ("本机用户目录的名字", home_name))
    found = []
    for label, value in candidates:
        usable = len(value) >= MINIMUM_TERM_LENGTH and value.lower() not in GENERIC_ACCOUNT_NAMES
        if usable and value.lower() not in {term.value.lower() for term in found}:
            found.append(Term(label, value))
    return found


def load_terms(path: Path, environ: Mapping[str, str], home_name: str) -> list[Term]:
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError as error:
        raise HookError(
            f"找不到私有词表 {path}。它列出不许出现在推送内容里的字符串（真实姓名、个人邮箱等），每行一个，"
            f"放在仓库之外。建好之后再推送，做法见 {SETUP_DOCUMENT}；确实没有要挡的字符串时建一个空文件"
        ) from error
    except OSError as error:
        raise HookError(f"读不出私有词表 {path}：{error.strerror}") from error
    terms = []
    for number, line in enumerate(lines, 1):
        value = line.strip()
        if not value:
            continue
        if len(value) < minimum_length(value):
            raise HookError(f"私有词表第 {number} 行不到 {minimum_length(value)} 个字符，会误伤正常的文字，请删掉或写全")
        terms.append(Term(f"私有词表第 {number} 行", value))
    known = {term.value.lower() for term in terms}
    return [*terms, *(term for term in account_terms(environ, home_name) if term.value.lower() not in known)]


def parse_commits(raw: str) -> list[Commit]:
    commits = []
    for record in raw.split(RECORD_SEPARATOR):
        record = record.lstrip("\n")
        if not record.strip():
            continue
        fields = record.split(FIELD_SEPARATOR)
        if len(fields) != 6:
            raise HookError("读不懂 git log 的输出")
        commits.append(Commit(*fields))
    return commits


def short(sha: str) -> str:
    return sha[:7]


def commit_problems(commit: Commit, terms: Sequence[Term]) -> list[str]:
    problems = []
    for role, email in (("作者", commit.author_email), ("提交者", commit.committer_email)):
        if not PUBLIC_EMAIL.match(email):
            problems.append(f"提交 {short(commit.sha)} 的{role}邮箱不是 GitHub 的 noreply 地址")
    places = (
        ("作者姓名", commit.author_name), ("作者邮箱", commit.author_email),
        ("提交者姓名", commit.committer_name), ("提交者邮箱", commit.committer_email),
        ("提交说明", commit.message),
    )
    for place, text in places:
        lowered = text.lower()
        for term in terms:
            if term.value.lower() in lowered:
                problems.append(f"提交 {short(commit.sha)} 的{place}里有{term.label}的内容")
    for reason, expression in MESSAGE_PATTERNS.items():
        if expression.search(commit.message):
            problems.append(f"提交 {short(commit.sha)} 的提交说明里有{reason}")
    return list(dict.fromkeys(problems))


def run_git(
    repository: Path, arguments: Sequence[str], environ: Mapping[str, str], *, stdin: str | None = None
) -> str:
    try:
        completed = subprocess.run(
            ["git", *arguments],
            cwd=repository,
            env=dict(environ),
            input=None if stdin is None else stdin.encode("utf-8"),
            check=True,
            capture_output=True,
        )
    except OSError as error:
        raise HookError(f"无法运行 git：{error.strerror}") from error
    except subprocess.CalledProcessError as error:
        raise HookError(f"git {arguments[0]} 失败，退出码 {error.returncode}") from error
    return completed.stdout.decode("utf-8", "replace")


def pushed_commits(
    repository: Path, updates: Sequence[Update], remote: str, environ: Mapping[str, str]
) -> list[str]:
    tips = [update for update in updates if not is_deletion(update)]
    if not tips:
        return []
    arguments = ["rev-list", *(update.local_sha for update in tips), "--not", f"--remotes={remote}"]
    arguments.extend(update.remote_sha for update in tips if not ZERO_SHA.match(update.remote_sha))
    return run_git(repository, arguments, environ).split()


def read_commits(repository: Path, shas: Sequence[str], environ: Mapping[str, str]) -> list[Commit]:
    if not shas:
        return []
    raw = run_git(
        repository, ["log", "--no-walk=unsorted", "--stdin", f"--format={LOG_FORMAT}"], environ, stdin="\n".join(shas)
    )
    return parse_commits(raw)


def literal_expression(value: str) -> str:
    return "".join(
        character if character.isalnum() else "\\" + character if character in "\\^]" else f"[{character}]"
        for character in value
    )


def history_problems(
    repository: Path, shas: Sequence[str], terms: Sequence[Term], environ: Mapping[str, str]
) -> list[str]:
    if not shas:
        return []
    problems = []
    for term in terms:
        found = run_git(
            repository,
            [
                "log", "--no-walk=unsorted", "--stdin", "--root", "-m", "--text", "-i",
                f"-G{literal_expression(term.value)}", "--format=%H",
            ],
            environ,
            stdin="\n".join(shas),
        ).split()
        problems.extend(
            f"提交 {short(sha)} 改动的文件内容里有{term.label}的内容" for sha in dict.fromkeys(found)
        )
    return problems


def non_public_path(name: str) -> str | None:
    lowered = name.lower()
    return next((path for path in NON_PUBLIC_PATHS if lowered == path or lowered.startswith(path + "/")), None)


def non_public_path_problems(repository: Path, shas: Sequence[str], environ: Mapping[str, str]) -> list[str]:
    if not shas:
        return []
    raw = run_git(
        repository,
        [
            "-c", "core.quotepath=off", "log", "--no-walk=unsorted", "--stdin", "--root", "-m", "--no-renames",
            "--diff-filter=d", "--name-only", "-z", f"--format={RECORD_SEPARATOR}%H", "--",
            *(f":(icase,top){path}" for path in NON_PUBLIC_PATHS),
        ],
        environ,
        stdin="\n".join(shas),
    )
    touched: dict[str, dict[str, int]] = {}
    for record in raw.split(RECORD_SEPARATOR):
        sha, _, names = record.lstrip("\0\n").partition("\0")
        for name in names.split("\0"):
            path = non_public_path(name.strip("\n"))
            if path:
                counts = touched.setdefault(sha.strip(), {})
                counts[path] = counts.get(path, 0) + 1
    return [
        f"提交 {short(sha)} 新增或修改了不公开的路径 {path}（{count} 个文件），这些文档只放在内部仓库"
        for sha, counts in touched.items()
        for path, count in counts.items()
    ]


def working_tree_problems(repository: Path) -> list[str]:
    try:
        completed = subprocess.run(
            [sys.executable, "-m", "unittest", *WORKING_TREE_TESTS],
            cwd=repository,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    except OSError as error:
        return [f"无法运行工作树检查：{error.strerror}"]
    if completed.returncode == 0:
        return []
    sys.stdout.write(completed.stdout.decode("utf-8", "replace"))
    return [f"工作树里的文件没有通过 {' '.join(WORKING_TREE_TESTS)}，详情见上面的输出"]


def check(
    repository: Path,
    remote: str,
    stdin_text: str,
    *,
    environ: Mapping[str, str],
    home: Path,
    working_tree: Callable[[Path], list[str]] = working_tree_problems,
) -> list[str]:
    try:
        updates = parse_updates(stdin_text)
        terms = load_terms(terms_file(environ, home), environ, home.name)
        problems = [problem for update in updates if (problem := ref_problem(update))]
        shas = pushed_commits(repository, updates, remote, environ)
        for commit in read_commits(repository, shas, environ):
            problems.extend(commit_problems(commit, terms))
        problems.extend(history_problems(repository, shas, terms, environ))
        problems.extend(non_public_path_problems(repository, shas, environ))
        if shas:
            problems.extend(working_tree(repository))
    except HookError as error:
        return [str(error)]
    return problems


def report_lines(problems: Sequence[str]) -> list[str]:
    shown = list(problems[:MAXIMUM_SHOWN])
    if len(problems) > MAXIMUM_SHOWN:
        shown.append(f"还有 {len(problems) - MAXIMUM_SHOWN} 个同类问题没有列出")
    return [*shown, f"推送已中止：推送前检查发现 {len(problems)} 个问题"]


def main(argv: Sequence[str] | None = None, *, stdin: io.TextIOBase | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="推送前检查：不把个人信息和工作分支推上去")
    parser.add_argument("remote")
    parser.add_argument("url", nargs="?", default="")
    arguments = parser.parse_args(argv)
    source = sys.stdin if stdin is None else stdin
    if isinstance(source, io.TextIOWrapper):
        source.reconfigure(encoding="utf-8", errors="replace")
    problems = check(REPOSITORY, arguments.remote, source.read(), environ=os.environ, home=Path.home())
    if not problems:
        sys.stdout.write("推送前检查通过\n")
        return 0
    sys.stdout.write("".join(f"{line}\n" for line in report_lines(problems)))
    return 1


if __name__ == "__main__":
    sys.exit(main())
