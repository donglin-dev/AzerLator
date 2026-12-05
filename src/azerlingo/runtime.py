import logging
import os
import sys
from collections.abc import Callable
from pathlib import Path

logger = logging.getLogger(__name__)

ADDON_FILES: tuple[str, ...] = ("AzerLingo.lua", "AzerLingo.toc", "AzerLingo.tga")
LOG_FOLDER = "logs"
INSTALL_LANGUAGE_FILE = "install-language.txt"
INSTALL_LANGUAGE_LIMIT = 32


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def install_directory() -> Path:
    if is_frozen():
        return Path(sys.executable).parent
    return Path(__file__).parents[2]


def bundled_addon_directory() -> Path:
    return install_directory() / "addon" / "AzerLingo"


def icon_path() -> Path:
    if is_frozen():
        return Path(sys._MEIPASS) / "azerlingo.ico"
    return Path(__file__).parents[2] / "assets" / "icon" / "azerlingo.ico"


def installer_language() -> str:
    if not is_frozen():
        return ""
    try:
        with (install_directory() / INSTALL_LANGUAGE_FILE).open("rb") as file:
            content = file.read(INSTALL_LANGUAGE_LIMIT + 1)
    except OSError:
        return ""
    if len(content) > INSTALL_LANGUAGE_LIMIT:
        return ""
    try:
        return content.decode("ascii").strip()
    except UnicodeDecodeError:
        return ""


def data_directory() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / "AzerLingo"


def open_folder(path: Path) -> bool:
    if not path.is_dir():
        return False
    os.startfile(path, "explore")
    return True


def open_log_folder(opener: Callable[[Path], object]) -> bool:
    folder = data_directory() / LOG_FOLDER
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        logger.warning("The log folder could not be created and was not opened")
        return False
    opener(folder)
    return True
