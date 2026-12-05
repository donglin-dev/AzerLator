import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path

from azerlingo import addon_install, game_directory
from azerlingo.addon_install import (
    AddonState,
    CopyResult,
    InstallRecord,
    InstallRecordStore,
)
from azerlingo.block_presence import Presence
from azerlingo.desktop_text import text
from azerlingo.history import REPLY, HistoryRecord, channel_text
from azerlingo.languages import TargetLanguage, UILanguage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LanguageChoices:
    ui: Callable[[], UILanguage]
    target: Callable[[], TargetLanguage]
    choose_ui: Callable[[UILanguage], bool]
    choose_target: Callable[[TargetLanguage], bool]


def writing_block_language(
    choose_ui: Callable[[UILanguage], bool],
    write_language: Callable[[UILanguage], None],
    run_in_background: Callable[[Callable[[], None]], None],
) -> Callable[[UILanguage], bool]:
    def choose(language: UILanguage) -> bool:
        if not choose_ui(language):
            return False
        run_in_background(lambda: write_language(language))
        return True

    return choose

HISTORY_TIME_FORMAT = "%H:%M:%S"


def history_lines(record: HistoryRecord) -> tuple[str, str | None]:
    time = record.time.astimezone().strftime(HISTORY_TIME_FORMAT)
    channel = channel_text(record, text.HISTORY_REPLY_LABEL)
    if record.kind == REPLY:
        return text.HISTORY_REPLY_LINE.format(time, channel, record.original), record.translation
    first = text.HISTORY_CHAT_LINE.format(time, channel, record.sender, record.translation)
    same = record.translation.strip() == record.original.strip()
    return first, None if same else record.original


def history_day_line(day: str, count: int, unreadable: int) -> str:
    if unreadable:
        return text.HISTORY_DAY_LINE_UNREADABLE.format(day, count, unreadable)
    return text.HISTORY_DAY_LINE.format(day, count)


@dataclass(frozen=True)
class RunStatus:
    alert: bool
    filled: bool
    title: str
    note: str
    square: bool = False
    green: bool = False


class BlockView(Enum):
    SEARCHING = "searching"
    INSTALLED_NOW = "installed_now"
    INSTALLED_NOW_RUNNING = "installed_now_running"
    SAME = "same"
    DIFFERENT = "different"
    MISSING = "missing"
    NOT_FOUND = "not_found"
    NOT_WRITABLE = "not_writable"
    LINKED = "linked"


def legacy_note(view: BlockView | None) -> str:
    if view is BlockView.DIFFERENT:
        return text.LEGACY_UPDATE_NOTE
    if view in (BlockView.SAME, BlockView.INSTALLED_NOW, BlockView.INSTALLED_NOW_RUNNING):
        return text.LEGACY_UPDATED_NOTE
    if view is BlockView.MISSING:
        return text.LEGACY_INSTALL_NOTE
    if view is BlockView.NOT_FOUND:
        return text.LEGACY_CHOOSE_NOTE
    if view in (BlockView.NOT_WRITABLE, BlockView.LINKED):
        return text.LEGACY_MANUAL_NOTE
    return text.LEGACY_UNKNOWN_NOTE


def run_status(presence: Presence, view: BlockView | None) -> RunStatus:
    if presence is Presence.SHOWN:
        return RunStatus(False, True, text.SHOWN_TITLE, text.SHOWN_NOTE, green=True)
    if presence is Presence.LEGACY:
        return RunStatus(True, True, text.LEGACY_TITLE, legacy_note(view), square=True)
    if presence is Presence.NEWER:
        return RunStatus(True, True, text.NEWER_TITLE, text.NEWER_NOTE, square=True)
    return RunStatus(False, False, text.WAITING_TITLE, text.WAITING_NOTE)


@dataclass(frozen=True)
class BlockSection:
    view: BlockView
    game: Path | None
    hint: str = ""


class ButtonAction(Enum):
    INSTALL = "install"
    RECHECK = "recheck"
    OPEN_BUNDLED = "open_bundled"
    OPEN_ADDONS = "open_addons"


@dataclass(frozen=True)
class ButtonSpec:
    text: str
    action: ButtonAction
    primary: bool = False


@dataclass(frozen=True)
class BlockTexts:
    game_text: str
    game_is_path: bool
    directory_button: str
    directory_primary: bool
    hint: str
    hint_alert: bool
    result: str
    result_alert: bool
    buttons: tuple[ButtonSpec, ...]
    steps: tuple[str, ...]


def manual_buttons() -> tuple[ButtonSpec, ...]:
    return (
        ButtonSpec(text.OPEN_BLOCK_FOLDER, ButtonAction.OPEN_BUNDLED),
        ButtonSpec(text.OPEN_ADDONS_FOLDER, ButtonAction.OPEN_ADDONS),
        ButtonSpec(text.RECHECK, ButtonAction.RECHECK, primary=True),
    )


def result_of(view: BlockView) -> tuple[str, bool, tuple[ButtonSpec, ...], tuple[str, ...]]:
    reinstall = (ButtonSpec(text.REINSTALL, ButtonAction.INSTALL),)
    if view is BlockView.INSTALLED_NOW:
        return text.INSTALLED_NOW_RESULT, False, reinstall, ()
    if view is BlockView.INSTALLED_NOW_RUNNING:
        return text.INSTALLED_NOW_RUNNING_RESULT, False, reinstall, ()
    if view is BlockView.SAME:
        return text.SAME_RESULT, False, reinstall, ()
    if view is BlockView.DIFFERENT:
        return text.DIFFERENT_RESULT, True, (ButtonSpec(text.UPDATE_BLOCK, ButtonAction.INSTALL, primary=True),), ()
    if view is BlockView.MISSING:
        return text.MISSING_RESULT, True, (ButtonSpec(text.INSTALL_BLOCK, ButtonAction.INSTALL, primary=True),), ()
    if view is BlockView.NOT_WRITABLE:
        return text.NOT_WRITABLE_RESULT, True, manual_buttons(), text.MANUAL_STEPS
    if view is BlockView.LINKED:
        return text.LINKED_RESULT, True, manual_buttons(), text.MANUAL_STEPS
    raise KeyError(view)


def block_texts(section: BlockSection) -> BlockTexts:
    if section.view is BlockView.SEARCHING:
        return BlockTexts(text.SEARCHING_TEXT, False, "", False, section.hint, True, "", False, (), ())
    if section.view is BlockView.NOT_FOUND or section.game is None:
        result = "" if section.hint else text.NOT_FOUND_RESULT
        return BlockTexts(
            text.NOT_FOUND_TEXT, False, text.CHOOSE_DIRECTORY, True, section.hint, True, result, True, (), ()
        )
    result, alert, buttons, steps = result_of(section.view)
    return BlockTexts(
        str(section.game), True, text.CHANGE_DIRECTORY, False, section.hint, True, result, alert, buttons, steps
    )


VIEW_OF_STATE: dict[AddonState, BlockView] = {
    AddonState.SAME: BlockView.SAME,
    AddonState.DIFFERENT: BlockView.DIFFERENT,
    AddonState.MISSING: BlockView.MISSING,
    AddonState.LINKED: BlockView.LINKED,
}


class BlockController:
    def __init__(
        self,
        *,
        find: Callable[[], Path | None],
        records: InstallRecordStore,
        source: Path,
        game_running: Callable[[], bool],
        language: Callable[[], UILanguage],
        is_fixed_drive: Callable[[str], bool] = game_directory.windows_is_fixed_drive,
    ):
        self.find = find
        self.records = records
        self.source = source
        self.game_running = game_running
        self.language = language
        self.is_fixed_drive = is_fixed_drive
        self.auto_install = False
        self.section = BlockSection(BlockView.SEARCHING, None)
        self.game: Path | None = None

    def validated(self, candidate: Path | None) -> Path | None:
        if candidate is None:
            return None
        result = game_directory.normalize(candidate, is_fixed_drive=self.is_fixed_drive)
        return result if isinstance(result, Path) else None

    def show(self, view: BlockView, hint: str = "") -> BlockSection:
        self.section = BlockSection(view, self.game, hint)
        return self.section

    def show_compared(self) -> BlockSection:
        state = addon_install.compare(self.game, self.source, is_fixed_drive=self.is_fixed_drive)
        return self.show(VIEW_OF_STATE[state])

    def refresh(self) -> BlockSection:
        game = self.validated(self.records.load().current)
        if game is None:
            game = self.validated(self.find())
        self.game = game
        if game is None:
            logger.info("Color block section: game folder not found")
            return self.show(BlockView.NOT_FOUND)
        section = self.show_compared()
        logger.info("Color block section: refreshed, result %s", section.view.value)
        return self.install_if_requested(section)

    def install_if_requested(self, section: BlockSection) -> BlockSection:
        if not self.auto_install:
            return section
        self.auto_install = False
        return self.install()

    def install(self) -> BlockSection:
        self.game = self.validated(self.game)
        if self.game is None:
            return self.show(BlockView.NOT_FOUND)
        result = addon_install.copy(self.game, self.source, is_fixed_drive=self.is_fixed_drive)
        if result is CopyResult.LINKED:
            section = self.show(BlockView.LINKED)
        elif result is CopyResult.NOT_WRITABLE:
            section = self.show(BlockView.NOT_WRITABLE)
        else:
            self.remember_installed(self.game)
            addon_install.write_language(self.game, self.language(), is_fixed_drive=self.is_fixed_drive)
            running = self.game_running()
            section = self.show(BlockView.INSTALLED_NOW_RUNNING if running else BlockView.INSTALLED_NOW)
        logger.info("Color block section: install, result %s", section.view.value)
        return section

    def write_language(self, language: UILanguage) -> None:
        try:
            addon_install.write_language_everywhere(self.records, language, is_fixed_drive=self.is_fixed_drive)
        except OSError:
            logger.info("Color block language: the recorded folders could not be updated")

    def remember_installed(self, game: Path) -> None:
        record = self.records.load()
        installed = record.installed if game in record.installed else (*record.installed, game)
        self.save_record(replace(record, current=game, installed=installed))

    def save_record(self, record: InstallRecord) -> None:
        try:
            self.records.save(record)
        except OSError:
            logger.info("Color block section: the install record could not be written")

    def choose(self, chosen: Path) -> BlockSection:
        result = game_directory.normalize(chosen, is_fixed_drive=self.is_fixed_drive)
        if isinstance(result, game_directory.Rejection):
            hint = text.NETWORK_HINT if result is game_directory.Rejection.NETWORK else text.NOT_GAME_HINT
            logger.info("Color block section: the chosen folder was rejected, reason %s", result.value)
            searching = self.section.view is BlockView.SEARCHING
            return self.show(BlockView.NOT_FOUND if searching else self.section.view, hint)
        self.game = result
        self.save_record(replace(self.records.load(), current=result))
        section = self.show_compared()
        logger.info("Color block section: new game folder chosen, result %s", section.view.value)
        return self.install_if_requested(section)

    def recheck(self) -> BlockSection:
        previous = self.section.view
        self.game = self.validated(self.game)
        if self.game is None:
            return self.show(BlockView.NOT_FOUND)
        state = addon_install.compare(self.game, self.source, is_fixed_drive=self.is_fixed_drive)
        if state is AddonState.SAME:
            running = self.game_running()
            section = self.show(BlockView.INSTALLED_NOW_RUNNING if running else BlockView.SAME)
        elif previous in (BlockView.NOT_WRITABLE, BlockView.LINKED):
            section = self.show(previous)
        else:
            section = self.show(VIEW_OF_STATE[state])
        logger.info("Color block section: checked again, result %s", section.view.value)
        return section
