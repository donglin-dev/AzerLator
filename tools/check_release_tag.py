import argparse
import ast
import io
import sys
from collections.abc import Sequence
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
TAG_PREFIX = "v"


class TagError(Exception):
    pass


def source_version(repository: Path) -> str:
    init_text = (repository / "src" / "azerlator" / "__init__.py").read_text(encoding="utf-8")
    for node in ast.parse(init_text).body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            return node.value.value
    raise TagError("src/azerlator/__init__.py 里没有 __version__")


def tag_problem(tag: str, version: str) -> str | None:
    expected = f"{TAG_PREFIX}{version}"
    if tag == expected:
        return None
    return f"标签是 {tag!r}，azerlator.__version__ 是 {version}，标签应当是 {expected}"


def main(argv: Sequence[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="核对发布标签与 azerlator.__version__ 一致")
    parser.add_argument("--tag", required=True)
    arguments = parser.parse_args(argv)
    try:
        version = source_version(REPOSITORY)
    except TagError as error:
        sys.stdout.write(f"核对中止：{error}\n")
        return 1
    problem = tag_problem(arguments.tag, version)
    if problem:
        sys.stdout.write(f"{problem}\n")
        return 1
    sys.stdout.write(f"标签 {arguments.tag} 与版本 {version} 一致\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
