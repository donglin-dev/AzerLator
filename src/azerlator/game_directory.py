import ctypes
import logging
import os
import re
import stat
from collections.abc import Callable, Iterable, Iterator
from enum import Enum
from pathlib import Path

logger = logging.getLogger(__name__)

DRIVE_FIXED = 3
LEVELS_UP = 3
RUNNING_GAME_LEVELS = 2
MAX_LINK_HOPS = 16
COMMON_LOCATIONS: tuple[str, ...] = (
    r"Program Files (x86)\World of Warcraft",
    r"Program Files\World of Warcraft",
    "World of Warcraft",
)
DRIVE_PATH_PREFIX = re.compile(r"[A-Za-z]:\\")
PRODUCT_DB_PATH = re.compile(r'[A-Za-z]:[/\\][^\x00-\x1f"<>|?*]{1,200}')
EXTENDED_PREFIX = "\\\\?\\"
EXTENDED_UNC_PREFIX = "\\\\?\\UNC\\"
NT_PREFIX = "\\??\\"


class Rejection(Enum):
    NETWORK = "network"
    NOT_GAME = "not_game"


class Missing(Enum):
    PATH = "path"


class Source(Enum):
    RUNNING_GAME = "from the running game"
    PRODUCT_DB = "from the Battle.net data file"
    COMMON_LOCATION = "from a common location"


def windows_is_fixed_drive(letter: str) -> bool:
    return ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:\\") == DRIVE_FIXED


def windows_fixed_drives() -> list[str]:
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    letters = (chr(ord("A") + index) for index in range(26) if mask & (1 << index))
    return [letter for letter in letters if windows_is_fixed_drive(letter)]


def default_running_game() -> Path | None:
    return None


def default_product_db() -> Path | None:
    program_data = os.environ.get("PROGRAMDATA")
    if not program_data:
        return None
    return Path(program_data) / "Battle.net" / "Agent" / "product.db"


def drive_root(letter: str) -> str:
    return f"{letter}:\\"


def has_drive_form(text: str) -> bool:
    return DRIVE_PATH_PREFIX.match(text) is not None


def normalize(
    chosen: Path,
    *,
    is_fixed_drive: Callable[[str], bool] = windows_is_fixed_drive,
) -> Path | Rejection:
    text = str(chosen)
    if not has_drive_form(text) or not is_fixed_drive(text[0]):
        return Rejection.NETWORK
    for directory in [chosen, *chosen.parents][: LEVELS_UP + 1]:
        forever = local_forever(directory, is_fixed_drive)
        if forever is not None and is_plain_file(forever / "Wow.exe"):
            return directory
    return Rejection.NOT_GAME


def local_forever(directory: Path, is_fixed_drive: Callable[[str], bool]) -> Path | None:
    return resolve_link(directory / "_forever_", is_fixed_drive=is_fixed_drive)


def is_plain_file(path: Path) -> bool:
    try:
        status = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(status.st_mode) and not status.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT


def product_db_paths(product_db: Path | None) -> Iterator[Path]:
    if product_db is None:
        return
    try:
        content = product_db.read_bytes()
    except OSError:
        return
    text = content.decode("utf-8", errors="replace")
    for match in PRODUCT_DB_PATH.finditer(text):
        yield Path(match.group().replace("/", "\\"))


def sourced_candidates(
    *,
    running_game: Callable[[], Path | None],
    product_db: Path | None,
    drives: Callable[[], Iterable[str]],
) -> Iterator[tuple[Source, Path]]:
    executable = running_game()
    if executable is not None and len(executable.parents) >= RUNNING_GAME_LEVELS:
        yield Source.RUNNING_GAME, executable.parents[RUNNING_GAME_LEVELS - 1]
    for path in product_db_paths(product_db):
        yield Source.PRODUCT_DB, path
    for letter in drives():
        for location in COMMON_LOCATIONS:
            yield Source.COMMON_LOCATION, Path(drive_root(letter)) / location


def candidates(
    *,
    running_game: Callable[[], Path | None],
    product_db: Path | None,
    drives: Callable[[], Iterable[str]],
) -> Iterator[Path]:
    for _, path in sourced_candidates(running_game=running_game, product_db=product_db, drives=drives):
        yield path


def find(
    *,
    running_game: Callable[[], Path | None] = default_running_game,
    product_db: Path | None = None,
    drives: Callable[[], Iterable[str]] = windows_fixed_drives,
    is_fixed_drive: Callable[[str], bool] = windows_is_fixed_drive,
) -> Path | None:
    database = product_db if product_db is not None else default_product_db()
    for source, path in sourced_candidates(running_game=running_game, product_db=database, drives=drives):
        result = normalize(path, is_fixed_drive=is_fixed_drive)
        if isinstance(result, Path):
            logger.info("Game folder: %s, accepted", source.value)
            return result
    logger.info("Game folder: not found")
    return None


def strip_link_prefix(target: str) -> str | None:
    if target.startswith(EXTENDED_UNC_PREFIX):
        return None
    for prefix in (EXTENDED_PREFIX, NT_PREFIX):
        if target.startswith(prefix):
            return target[len(prefix):]
    return target


def link_target(link: Path, is_fixed_drive: Callable[[str], bool]) -> Path | None:
    try:
        target = strip_link_prefix(os.readlink(link))
    except OSError:
        return None
    if target is None or not has_drive_form(target) or not is_fixed_drive(target[0]):
        return None
    return Path(target)


def next_hop(path: Path, is_fixed_drive: Callable[[str], bool]) -> Path | Missing | None:
    parts = path.parts
    walked = Path(parts[0])
    for index, part in enumerate(parts[1:], start=1):
        walked = walked / part
        try:
            attributes = os.lstat(walked).st_file_attributes
        except (FileNotFoundError, NotADirectoryError):
            return Missing.PATH
        except OSError:
            return None
        if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            target = link_target(walked, is_fixed_drive)
            return target.joinpath(*parts[index + 1:]) if target is not None else None
    return path


def resolve_link_or_missing(
    path: Path, *, is_fixed_drive: Callable[[str], bool]
) -> Path | Missing | None:
    if not has_drive_form(str(path)):
        return None
    current = path
    for _ in range(MAX_LINK_HOPS + 1):
        following = next_hop(current, is_fixed_drive)
        if following is None or isinstance(following, Missing):
            return following
        if following is current:
            return current
        current = following
    return None


def resolve_link(path: Path, *, is_fixed_drive: Callable[[str], bool]) -> Path | None:
    result = resolve_link_or_missing(path, is_fixed_drive=is_fixed_drive)
    return result if isinstance(result, Path) else None
