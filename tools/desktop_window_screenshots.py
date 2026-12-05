import ctypes as ct
import sys
import time
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import ImageGrab

from azerlator import __version__, autostart, interface_text
from azerlator.block_presence import Presence
from azerlator.desktop_history import HistoryAccess
from azerlator.desktop_state import BlockSection, BlockView, LanguageChoices
from azerlator.desktop_text import text
from azerlator.desktop_window import DesktopWindow
from azerlator.history import HistoryStore
from azerlator.languages import TargetLanguage, UILanguage
from azerlator.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_FLAG = "--output="
LANGUAGE_FLAG = "--language="
ICON = ROOT / "assets" / "icon" / "azerlator.ico"
GAME = Path(r"C:\Program Files (x86)\World of Warcraft")
EXECUTABLE = Path(r"C:\Users\Player\AppData\Local\Programs\AzerLator\AzerLator.exe")
VERSION = __version__
SETTLE_SECONDS = 0.4
DPI_AWARE_FLAG = "--dpi-aware"
PER_MONITOR_AWARE_V2 = -4


class ShotController:
    def __init__(self) -> None:
        self.section = BlockSection(BlockView.SAME, GAME)
        self.auto_install = False

    def refresh(self) -> BlockSection:
        return self.section

    def install(self) -> BlockSection:
        return self.section

    def recheck(self) -> BlockSection:
        return self.section

    def choose(self, _chosen: Path) -> BlockSection:
        return self.section


class ShotRunKey:
    def __init__(self) -> None:
        self.value: str | None = None
        self.fail = False

    def read(self) -> str | None:
        return self.value

    def write(self, value: str) -> None:
        if self.fail:
            raise PermissionError("denied")
        self.value = value

    def delete(self) -> None:
        if self.fail:
            raise PermissionError("denied")
        self.value = None


class ShotLanguages:
    def __init__(self) -> None:
        self.ui = interface_text.current()
        self.target = TargetLanguage.ZH_HANS

    def choose_ui(self, language: UILanguage) -> bool:
        self.ui = language
        return True

    def choose_target(self, language: TargetLanguage) -> bool:
        self.target = language
        return True

    def choices(self) -> LanguageChoices:
        return LanguageChoices(
            ui=lambda: self.ui, target=lambda: self.target,
            choose_ui=self.choose_ui, choose_target=self.choose_target,
        )


class Shooter:
    def __init__(
        self, output: Path, languages: ShotLanguages | None = None, history: HistoryAccess | None = None,
    ) -> None:
        self.output = output
        self.languages = languages
        self.root = tk.Tk()
        self.root.withdraw()
        self.physical_ratio = ImageGrab.grab().width / self.root.winfo_screenwidth()
        self.controller = ShotController()
        self.key = ShotRunKey()
        self.presence = Presence.WAITING
        self.window = DesktopWindow(
            self.root,
            version=VERSION,
            controller=self.controller,
            presence=lambda: self.presence,
            run_key=self.key,
            executable=EXECUTABLE,
            open_folder=lambda _path: False,
            quit=lambda: None,
            icon=ICON,
            languages=languages.choices() if languages is not None else None,
            history=history,
            ask_directory=lambda **_options: "",
            run_in_background=lambda work: work(),
        )
        self.window.show()
        self.window._top.attributes("-topmost", True)

    def settle(self) -> None:
        end = time.monotonic() + SETTLE_SECONDS
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.02)

    def shoot(self, name: str) -> None:
        self.settle()
        top = self.window._top
        left, upper = top.winfo_rootx(), top.winfo_rooty()
        logical = (left, upper, left + top.winfo_width(), upper + top.winfo_height())
        box = tuple(round(value * self.physical_ratio) for value in logical)
        ImageGrab.grab(bbox=box, include_layered_windows=True).save(self.output / f"{name}.png")

    def block(self, section: BlockSection) -> None:
        self.controller.section = section
        self.window._render_block(section)

    def status(self, presence: Presence, section: BlockSection) -> None:
        self.presence = presence
        self.block(section)
        self.window._refresh_status()

    def switch(self, prepare: Callable[[], None]) -> None:
        self.key.fail = False
        self.key.value = None
        self.window._run_key = self.key
        prepare()

    def close(self) -> None:
        self.root.destroy()


def blocks(shooter: Shooter) -> None:
    states = (
        ("02-block-1-searching", BlockSection(BlockView.SEARCHING, None)),
        ("03-block-2-installed", BlockSection(BlockView.INSTALLED_NOW, GAME)),
        ("04-block-3-installed-game-running", BlockSection(BlockView.INSTALLED_NOW_RUNNING, GAME)),
        ("05-block-4-same", BlockSection(BlockView.SAME, GAME)),
        ("06-block-5-different", BlockSection(BlockView.DIFFERENT, GAME)),
        ("07-block-6-missing", BlockSection(BlockView.MISSING, GAME)),
        ("08-block-7-not-found", BlockSection(BlockView.NOT_FOUND, None)),
        ("09-block-8-not-game-over-7", BlockSection(BlockView.NOT_FOUND, None, text.NOT_GAME_HINT)),
        ("10-block-8-not-game-over-4", BlockSection(BlockView.SAME, GAME, text.NOT_GAME_HINT)),
        ("11-block-9-network-over-7", BlockSection(BlockView.NOT_FOUND, None, text.NETWORK_HINT)),
        ("12-block-9-network-over-4", BlockSection(BlockView.SAME, GAME, text.NETWORK_HINT)),
        ("13-block-10-not-writable", BlockSection(BlockView.NOT_WRITABLE, GAME)),
        ("14-block-11-linked", BlockSection(BlockView.LINKED, GAME)),
    )
    for name, section in states:
        shooter.block(section)
        shooter.shoot(name)


def statuses(shooter: Shooter) -> None:
    same = BlockSection(BlockView.SAME, GAME)
    states = (
        ("15-status-waiting", Presence.WAITING, same),
        ("16-status-shown", Presence.SHOWN, same),
        ("17-status-legacy-needs-update", Presence.LEGACY, BlockSection(BlockView.DIFFERENT, GAME)),
        ("18-status-legacy-files-updated", Presence.LEGACY, same),
        ("19-status-newer", Presence.NEWER, same),
        ("24-status-legacy-missing", Presence.LEGACY, BlockSection(BlockView.MISSING, GAME)),
        ("25-status-legacy-not-found", Presence.LEGACY, BlockSection(BlockView.NOT_FOUND, None)),
    )
    for name, presence, section in states:
        shooter.status(presence, section)
        shooter.shoot(name)
    shooter.status(Presence.WAITING, same)


def switches(shooter: Shooter) -> None:
    window = shooter.window

    def turned_on() -> None:
        shooter.key.value = autostart.command_line(EXECUTABLE)
        window._read_autostart()

    def from_source() -> None:
        window._run_key = None
        window._read_autostart()

    def failed() -> None:
        window._read_autostart()
        shooter.key.fail = True
        window._autostart.invoke()

    states = (
        ("20-autostart-off", window._read_autostart),
        ("21-autostart-on", turned_on),
        ("22-autostart-source", from_source),
        ("23-autostart-failed", failed),
    )
    for name, prepare in states:
        shooter.switch(prepare)
        shooter.shoot(name)


def language_shots(shooter: Shooter) -> None:
    same = BlockSection(BlockView.SAME, GAME)
    window = shooter.window
    shooter.status(Presence.WAITING, same)
    shooter.shoot("desktop-1-waiting")
    shooter.status(Presence.SHOWN, same)
    shooter.shoot("desktop-2-shown")
    shooter.status(Presence.LEGACY, BlockSection(BlockView.DIFFERENT, GAME))
    shooter.shoot("desktop-3-legacy")
    shooter.status(Presence.NEWER, same)
    shooter.shoot("desktop-4-newer")
    shooter.status(Presence.WAITING, BlockSection(BlockView.NOT_FOUND, None))
    shooter.shoot("desktop-5-not-found")
    shooter.status(Presence.WAITING, BlockSection(BlockView.NOT_WRITABLE, GAME, text.NOT_GAME_HINT))
    shooter.shoot("desktop-6-manual-steps")
    shooter.status(Presence.WAITING, BlockSection(BlockView.INSTALLED_NOW_RUNNING, GAME))
    window._read_autostart()
    shooter.key.fail = True
    window._autostart.invoke()
    others = [language for language in UILanguage if language is not interface_text.current()]
    window._ui_language_box.set(others[0].native_name)
    window._choose_ui_language()
    shooter.shoot("desktop-7-restart-note")


def output_folder(arguments: list[str]) -> Path:
    chosen = [argument.removeprefix(OUTPUT_FLAG) for argument in arguments if argument.startswith(OUTPUT_FLAG)]
    if len(chosen) != 1 or not chosen[0]:
        raise SystemExit(f"用 {OUTPUT_FLAG}<目录> 指定截图存到哪里，请指到仓库之外的目录")
    return Path(chosen[0]).resolve()


def shoot_language(code: str, folder: Path) -> None:
    interface_text.use(UILanguage(code))
    output = folder / code
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        history = HistoryAccess(HistoryStore(Path(directory)), Settings, lambda **_changes: True)
        shooter = Shooter(output, ShotLanguages(), history)
        try:
            language_shots(shooter)
        finally:
            shooter.close()


def main() -> None:
    folder = output_folder(sys.argv[1:])
    chosen = [argument.removeprefix(LANGUAGE_FLAG) for argument in sys.argv[1:] if argument.startswith(LANGUAGE_FLAG)]
    if chosen:
        shoot_language(chosen[0], folder)
        return
    output = folder
    if DPI_AWARE_FLAG in sys.argv[1:]:
        ct.WinDLL("user32").SetProcessDpiAwarenessContext(ct.c_void_p(PER_MONITOR_AWARE_V2))
        output = folder / "dpi-aware"
    output.mkdir(parents=True, exist_ok=True)
    shooter = Shooter(output)
    try:
        shooter.shoot("01-default")
        blocks(shooter)
        statuses(shooter)
        switches(shooter)
    finally:
        shooter.close()


if __name__ == "__main__":
    main()
