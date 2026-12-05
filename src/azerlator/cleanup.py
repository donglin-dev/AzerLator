import logging
import stat
from collections.abc import Callable
from pathlib import Path

from azerlator import game_directory
from azerlator.addon_install import (
    InstallRecordStore,
    entry_status,
    is_reparse_point,
    remove,
)
from azerlator.autostart import RunKey
from azerlator.diagnostics import BACKUP_COUNT, LOG_FILE
from azerlator.history import HISTORY_DIRECTORY, day_of_file
from azerlator.usage import USAGE_FILE

logger = logging.getLogger(__name__)

KNOWN_DATA_FILES = ("settings.json", "api-key.dpapi", "api-key.lock", "addon-installs.json", USAGE_FILE)
LOG_DIRECTORY = "logs"


def log_file_names() -> list[str]:
    return [LOG_FILE, *(f"{LOG_FILE}.{index}" for index in range(1, BACKUP_COUNT + 1))]


def remove_run_key(run_key: RunKey) -> bool:
    try:
        run_key.delete()
    except OSError:
        logger.info("Uninstall cleanup: the startup entry could not be removed")
        return False
    logger.info("Uninstall cleanup: startup entry removed")
    return True


def remove_addon_files(
    records: InstallRecordStore, is_fixed_drive: Callable[[str], bool]
) -> bool:
    try:
        directories = recorded_directories(records)
    except OSError:
        logger.info("Uninstall cleanup: the install record could not be read")
        return False
    removed = 0
    skipped = 0
    succeeded = True
    for directory in directories:
        try:
            game = game_directory.normalize(directory, is_fixed_drive=is_fixed_drive)
            if not isinstance(game, Path):
                skipped += 1
            elif remove(game, is_fixed_drive=is_fixed_drive):
                removed += 1
            else:
                succeeded = False
        except (OSError, ValueError):
            succeeded = False
    logger.info("Uninstall cleanup: color block files handled in %d places, skipped in %d", removed, skipped)
    return succeeded


def recorded_directories(records: InstallRecordStore) -> list[Path]:
    return list(records.load().places())


def is_plain_directory(path: Path) -> bool:
    status = entry_status(path)
    return status is not None and stat.S_ISDIR(status.st_mode) and not is_reparse_point(status)


def remove_plain_file(path: Path) -> bool:
    try:
        status = entry_status(path)
        if status is None:
            return True
        if not stat.S_ISREG(status.st_mode) or is_reparse_point(status):
            return False
        path.unlink()
    except OSError:
        return False
    return True


def remove_plain_files(paths: list[Path]) -> bool:
    results = [remove_plain_file(path) for path in paths]
    return all(results)


def remove_if_empty(directory: Path) -> bool:
    try:
        if any(directory.iterdir()):
            return True
        directory.rmdir()
    except OSError:
        return False
    return True


def remove_logs(data: Path) -> bool:
    logs = data / LOG_DIRECTORY
    try:
        status = entry_status(logs)
        if status is None:
            return True
        if not is_plain_directory(logs):
            return False
    except OSError:
        return False
    removed = remove_plain_files([logs / name for name in log_file_names()])
    return remove_if_empty(logs) and removed


def remove_history(data: Path) -> bool:
    history = data / HISTORY_DIRECTORY
    try:
        status = entry_status(history)
        if status is None:
            return True
        if not is_plain_directory(history):
            return False
        files = [entry for entry in history.iterdir() if day_of_file(entry.name) is not None]
    except OSError:
        return False
    removed = remove_plain_files(files)
    return remove_if_empty(history) and removed


def remove_data(data: Path) -> bool:
    try:
        status = entry_status(data)
        if status is None:
            return True
        if not is_plain_directory(data):
            logger.info("Uninstall cleanup: the data path is not a plain folder, nothing cleaned")
            return False
    except OSError:
        logger.info("Uninstall cleanup: the data folder could not be read, nothing cleaned")
        return False
    known = remove_plain_files([data / name for name in KNOWN_DATA_FILES])
    logs = remove_logs(data)
    history = remove_history(data)
    emptied = remove_if_empty(data)
    result = known and logs and history and emptied
    logger.info("Uninstall cleanup: data files cleaned" if result else "Uninstall cleanup: some data files could not be cleaned")
    return result


def run(
    *,
    delete_data: bool,
    run_key: RunKey,
    records: InstallRecordStore,
    data: Path,
    is_fixed_drive: Callable[[str], bool] = game_directory.windows_is_fixed_drive,
) -> bool:
    results = [
        remove_run_key(run_key),
        remove_addon_files(records, is_fixed_drive),
    ]
    if delete_data:
        results.append(remove_data(data))
    return all(results)
