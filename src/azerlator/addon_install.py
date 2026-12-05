import hashlib
import json
import logging
import os
import stat
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from tempfile import NamedTemporaryFile

from azerlator import game_directory
from azerlator.languages import UILanguage
from azerlator.runtime import ADDON_FILES, data_directory

logger = logging.getLogger(__name__)

MAX_ADDON_FILE_BYTES = 1_000_000
TEMPORARY_SUFFIX = ".azerlator-tmp"
ADDON_NAME = "AzerLator"
PARENT_LEVELS: tuple[str, ...] = ("_forever_", "Interface", "AddOns")
RECORD_FILE = "addon-installs.json"
LANGUAGE_FILE = "Language.lua"


class AddonState(Enum):
    MISSING = "missing"
    DIFFERENT = "different"
    SAME = "same"
    LINKED = "linked"


class CopyResult(Enum):
    COPIED = "copied"
    NOT_WRITABLE = "not_writable"
    LINKED = "linked"


def addon_directory(game: Path) -> Path:
    return game.joinpath(*PARENT_LEVELS, ADDON_NAME)


def entry_status(path: Path) -> os.stat_result | None:
    try:
        return os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None


def is_reparse_point(status: os.stat_result) -> bool:
    return bool(status.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


@dataclass(frozen=True)
class ParentWalk:
    deepest: Path
    missing: tuple[str, ...]


def walk_parent_levels(game: Path, is_fixed_drive: Callable[[str], bool]) -> ParentWalk | None:
    if not game_directory.has_drive_form(str(game)) or not is_fixed_drive(str(game)[0]):
        return None
    current = game_directory.resolve_link_or_missing(game, is_fixed_drive=is_fixed_drive)
    if current is None:
        return None
    if isinstance(current, game_directory.Missing):
        raise FileNotFoundError("game directory does not exist")
    for index, name in enumerate(PARENT_LEVELS):
        if entry_status(current / name) is None:
            return ParentWalk(current, PARENT_LEVELS[index:])
        resolved = game_directory.resolve_link(current / name, is_fixed_drive=is_fixed_drive)
        if resolved is None:
            return None
        current = resolved
    return ParentWalk(current, ())


def locate(game: Path, is_fixed_drive: Callable[[str], bool]) -> Path | None:
    walk = walk_parent_levels(game, is_fixed_drive)
    if walk is None:
        return None
    target = walk.deepest.joinpath(*walk.missing, ADDON_NAME)
    if walk.missing:
        return target
    status = entry_status(target)
    if status is not None and is_reparse_point(status):
        return None
    return target


def addons_folder(game: Path, *, is_fixed_drive: Callable[[str], bool]) -> Path | None:
    try:
        walk = walk_parent_levels(game, is_fixed_drive)
    except OSError:
        return None
    return None if walk is None else walk.deepest


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def installed_state(path: Path, source: Path) -> AddonState:
    try:
        status = entry_status(path)
    except OSError:
        return AddonState.DIFFERENT
    if status is None:
        return AddonState.MISSING
    if not stat.S_ISREG(status.st_mode) or is_reparse_point(status) or status.st_size > MAX_ADDON_FILE_BYTES:
        return AddonState.DIFFERENT
    try:
        same = file_digest(path) == file_digest(source)
    except OSError:
        return AddonState.DIFFERENT
    return AddonState.SAME if same else AddonState.DIFFERENT


def compare(
    game: Path,
    source: Path,
    *,
    is_fixed_drive: Callable[[str], bool] = game_directory.windows_is_fixed_drive,
) -> AddonState:
    try:
        target = locate(game, is_fixed_drive)
    except FileNotFoundError:
        return AddonState.MISSING
    except OSError:
        return AddonState.DIFFERENT
    if target is None:
        return AddonState.LINKED
    states = {installed_state(target / name, source / name) for name in ADDON_FILES}
    if states == {AddonState.MISSING}:
        return AddonState.MISSING
    if states == {AddonState.SAME}:
        return AddonState.SAME
    return AddonState.DIFFERENT


def write_replacing(source: Path, destination: Path, written: list[Path]) -> None:
    write_content_replacing(source.read_bytes(), destination, written)


def write_content_replacing(content: bytes, destination: Path, written: list[Path]) -> None:
    temporary = destination.with_name(destination.name + TEMPORARY_SUFFIX)
    temporary.unlink(missing_ok=True)
    written.append(temporary)
    with temporary.open("xb") as file:
        file.write(content)
    os.replace(temporary, destination)


def remove_temporaries(written: list[Path]) -> None:
    for temporary in written:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def copy(
    game: Path,
    source: Path,
    *,
    is_fixed_drive: Callable[[str], bool] = game_directory.windows_is_fixed_drive,
) -> CopyResult:
    written: list[Path] = []
    try:
        target = locate(game, is_fixed_drive)
        if target is None:
            logger.info("Copy color block: the target is a link, nothing written")
            return CopyResult.LINKED
        target.mkdir(parents=True, exist_ok=True)
        for name in ADDON_FILES:
            write_replacing(source / name, target / name, written)
    except OSError:
        remove_temporaries(written)
        logger.info("Copy color block: the folder is not writable")
        return CopyResult.NOT_WRITABLE
    logger.info("Copy color block: copied")
    return CopyResult.COPIED


def language_file_content(language: UILanguage) -> bytes:
    return f'local _, addon = ...\naddon.language = "{language.value}"\n'.encode()


def holds_content(path: Path, content: bytes) -> bool:
    status = entry_status(path)
    if status is None or not stat.S_ISREG(status.st_mode) or is_reparse_point(status):
        return False
    return status.st_size == len(content) and path.read_bytes() == content


def existing_addon_folder(game: Path, is_fixed_drive: Callable[[str], bool]) -> Path | None:
    try:
        target = locate(game, is_fixed_drive)
    except FileNotFoundError:
        return None
    if target is None:
        return None
    status = entry_status(target)
    if status is None or not stat.S_ISDIR(status.st_mode) or is_reparse_point(status):
        return None
    return target


def write_language(
    game: Path,
    language: UILanguage,
    *,
    is_fixed_drive: Callable[[str], bool] = game_directory.windows_is_fixed_drive,
) -> bool:
    content = language_file_content(language)
    written: list[Path] = []
    try:
        target = existing_addon_folder(game, is_fixed_drive)
        if target is None:
            logger.info("Color block language: no color block folder, nothing written")
            return False
        if holds_content(target / LANGUAGE_FILE, content):
            logger.info("Color block language: already up to date")
            return True
        write_content_replacing(content, target / LANGUAGE_FILE, written)
    except OSError:
        remove_temporaries(written)
        logger.info("Color block language: the folder is not writable")
        return False
    logger.info("Color block language: written")
    return True


def remove_files(target: Path) -> bool:
    own = [*ADDON_FILES, LANGUAGE_FILE]
    names = [*own, *(name + TEMPORARY_SUFFIX for name in own)]
    removed = True
    for name in names:
        try:
            (target / name).unlink(missing_ok=True)
        except OSError:
            removed = False
    return removed


def remove_if_empty(target: Path) -> None:
    try:
        if target.is_dir() and not any(target.iterdir()):
            target.rmdir()
    except OSError:
        return


def remove(
    game: Path,
    *,
    is_fixed_drive: Callable[[str], bool] = game_directory.windows_is_fixed_drive,
) -> bool:
    try:
        target = locate(game, is_fixed_drive)
    except FileNotFoundError:
        logger.info("Remove color block: the game folder does not exist, nothing to remove")
        return True
    except OSError:
        logger.info("Remove color block: the folder cannot be read, nothing removed")
        return False
    if target is None:
        logger.info("Remove color block: the target is a link, nothing removed")
        return False
    removed = remove_files(target)
    remove_if_empty(target)
    logger.info("Remove color block: removed" if removed else "Remove color block: some files could not be removed")
    return removed


@dataclass(frozen=True)
class InstallRecord:
    current: Path | None = None
    installed: tuple[Path, ...] = ()

    def places(self) -> tuple[Path, ...]:
        places = list(self.installed)
        if self.current is not None:
            places.append(self.current)
        return tuple(dict.fromkeys(places))


def usable_path_text(text: str) -> bool:
    return "\x00" not in text


def record_from_json(data: object) -> InstallRecord:
    if not isinstance(data, dict):
        return InstallRecord()
    current = data.get("current")
    installed = data.get("installed", [])
    if current is not None and not isinstance(current, str):
        return InstallRecord()
    if not isinstance(installed, list) or not all(isinstance(item, str) for item in installed):
        return InstallRecord()
    return InstallRecord(
        current=Path(current) if current is not None and usable_path_text(current) else None,
        installed=tuple(Path(item) for item in installed if usable_path_text(item)),
    )


class InstallRecordStore:
    def __init__(self, directory: Path | None = None):
        directory = directory if directory is not None else data_directory()
        self.path = directory / RECORD_FILE

    def load(self) -> InstallRecord:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return InstallRecord()
        return record_from_json(data)

    def save(self, record: InstallRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        content = {
            "current": str(record.current) if record.current is not None else None,
            "installed": [str(path) for path in record.installed],
        }
        with NamedTemporaryFile(dir=self.path.parent, delete=False) as file:
            temporary = Path(file.name)
            try:
                file.write(json.dumps(content, ensure_ascii=False).encode("utf-8"))
                file.close()
                temporary.replace(self.path)
            finally:
                file.close()
                temporary.unlink(missing_ok=True)


def write_language_everywhere(
    records: InstallRecordStore,
    language: UILanguage,
    *,
    is_fixed_drive: Callable[[str], bool] = game_directory.windows_is_fixed_drive,
) -> None:
    for place in records.load().places():
        try:
            game = game_directory.normalize(place, is_fixed_drive=is_fixed_drive)
        except (OSError, ValueError):
            continue
        if isinstance(game, Path):
            write_language(game, language, is_fixed_drive=is_fixed_drive)
