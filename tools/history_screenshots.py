import ctypes as ct
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes as wt
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import messagebox

from PIL import ImageGrab

from azerlingo import __version__
from azerlingo.block_presence import Presence
from azerlingo.desktop_history import HistoryAccess
from azerlingo.desktop_state import BlockSection, BlockView
from azerlingo.desktop_window import DesktopWindow
from azerlingo.history import CHAT, REPLY, HistoryRecord, HistoryStore
from azerlingo.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_FLAG = "--output="
ICON = ROOT / "assets" / "icon" / "azerlingo.ico"
GAME = Path(r"C:\Program Files (x86)\World of Warcraft")
EXECUTABLE = Path(r"C:\Users\Player\AppData\Local\Programs\AzerLingo\AzerLingo.exe")
TODAY = date(2026, 11, 29)
SETTLE_SECONDS = 0.5
DIALOG_WAIT_SECONDS = 1.2
WM_CLOSE = 0x0010
BACKDROP_COLOR = "#2A2A2A"

user = ct.WinDLL("user32")
user.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user.FindWindowW.restype = wt.HWND
user.GetWindowRect.argtypes = [wt.HWND, ct.POINTER(wt.RECT)]
user.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]

SAMPLES = (
    (1, 21, 14, 3, CHAT, "party", "", "Tank-Realm", "pull the left pack first", "先拉左边这波"),
    (1, 21, 15, 40, CHAT, "guild", "", "Moon-Realm", "anyone up for a dungeon tonight", "今晚有人打本吗"),
    (1, 21, 16, 2, REPLY, "", "", "", "我可以，等我五分钟", "I can, give me five minutes"),
    (0, 20, 2, 11, CHAT, "trade", "", "Seller-Realm", "WTS boost", "出售代练"),
    (0, 20, 3, 40, CHAT, "channel", "LookingForGroup", "Healer-Realm", "LF1M tank for heroic", "英雄本缺一个坦克"),
    (0, 20, 4, 5, REPLY, "", "", "", "好的，我跟着你", "ok, following you"),
    (0, 20, 5, 30, CHAT, "say", "", "Mage-Realm", "你好", "你好"),
)


class StillController:
    def __init__(self) -> None:
        self.section = BlockSection(BlockView.SAME, GAME)
        self.auto_install = False

    def is_fixed_drive(self, _letter: str) -> bool:
        return True

    def refresh(self) -> BlockSection:
        return self.section

    install = recheck = refresh

    def choose(self, _chosen: Path) -> BlockSection:
        return self.section


class Shooter:
    def __init__(self, output: Path, data: Path) -> None:
        self.output = output
        self.data = data
        self.store = HistoryStore(data)
        self.settings = Settings()
        self.show_dialogs = True
        self.shot_name = ""
        self.root = tk.Tk()
        self.root.withdraw()
        self.physical_ratio = ImageGrab.grab().width / self.root.winfo_screenwidth()
        backdrop = self.backdrop = tk.Toplevel(self.root, bg=BACKDROP_COLOR)
        backdrop.overrideredirect(True)
        backdrop.geometry(f"{self.root.winfo_screenwidth()}x{self.root.winfo_screenheight()}+0+0")
        backdrop.attributes("-topmost", True)
        backdrop.update()
        self.window = DesktopWindow(
            self.root, version=__version__, controller=StillController(), presence=lambda: Presence.WAITING,
            run_key=None, executable=EXECUTABLE, open_folder=lambda _path: False, quit=lambda: None, icon=ICON,
            ask_directory=lambda **_options: "", run_in_background=lambda work: work(),
            history=HistoryAccess(self.store, lambda: self.settings, self.change),
            history_dialogs=(self.confirm, lambda **_options: str(self.data / "export.csv")),
            today=lambda: TODAY,
        )
        self.section = self.window.history_section
        self.window.show()
        self.window._top.attributes("-topmost", True)
        self.window._top.lift()

    def change(self, **changes: object) -> bool:
        self.settings = replace(self.settings, **changes)
        return True

    def fill(self) -> None:
        for back, hour, minute, second, kind, channel, name, sender, original, translation in SAMPLES:
            moment = datetime.combine(TODAY - timedelta(days=back), datetime.min.time()).replace(
                hour=hour, minute=minute, second=second).astimezone()
            self.store.append(HistoryRecord(moment, kind, channel, name, sender, original, translation))

    def settle(self, seconds: float = SETTLE_SECONDS) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.02)

    def grab(self, box: tuple[int, int, int, int], name: str) -> None:
        physical = tuple(round(value * self.physical_ratio) for value in box)
        ImageGrab.grab(bbox=physical, include_layered_windows=True).save(self.output / f"{name}.png")

    def shoot(self, name: str, window: tk.Misc | None = None) -> None:
        self.settle()
        top = window if window is not None else self.window._top
        left, upper = top.winfo_rootx(), top.winfo_rooty()
        self.grab((left, upper, left + top.winfo_width(), upper + top.winfo_height()), name)

    def shoot_frame(self, name: str, window: tk.Toplevel) -> None:
        self.settle()
        rect = wt.RECT()
        user.GetWindowRect(ct.c_void_p(int(window.wm_frame(), 16)), ct.byref(rect))
        self.grab((rect.left, rect.top, rect.right, rect.bottom), name)

    def confirm(self, title: str, message: str, **options: object) -> bool:
        if not self.show_dialogs:
            return True
        threading.Thread(target=self.shoot_dialog, args=(title, self.shot_name), daemon=True).start()
        return messagebox.askokcancel(title, message, **options)

    def shoot_dialog(self, title: str, name: str) -> None:
        time.sleep(DIALOG_WAIT_SECONDS)
        handle = user.FindWindowW("#32770", title)
        if not handle:
            return
        rect = wt.RECT()
        user.GetWindowRect(handle, ct.byref(rect))
        self.grab((rect.left, rect.top, rect.right, rect.bottom), name)
        user.PostMessageW(handle, WM_CLOSE, 0, 0)

    def ask(self, name: str, button: tk.Misc) -> None:
        self.show_dialogs = True
        self.shot_name = name
        button.invoke()
        self.settle()

    def accept(self, button: tk.Misc) -> None:
        self.show_dialogs = False
        button.invoke()
        self.settle()

    def close(self) -> None:
        self.root.destroy()


def output_folder(arguments: list[str]) -> Path:
    chosen = [argument.removeprefix(OUTPUT_FLAG) for argument in arguments if argument.startswith(OUTPUT_FLAG)]
    if len(chosen) != 1 or not chosen[0]:
        raise SystemExit(f"用 {OUTPUT_FLAG}<目录> 指定截图存到哪里，请指到仓库之外的目录")
    return Path(chosen[0]).resolve()


def main() -> None:
    output = output_folder(sys.argv[1:])
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        shooter = Shooter(output, Path(directory))
        section = shooter.section
        try:
            shooter.shoot("01-section-off-no-history")
            section.save_switch.invoke()
            shooter.fill()
            section.refresh()
            shooter.shoot("02-section-on-with-history")
            section.view_button.invoke()
            viewer = section.viewer
            viewer.window.attributes("-topmost", True)
            viewer.window.lift()
            shooter.shoot_frame("03-history-window-latest-day", viewer.window)
            viewer.previous_button.invoke()
            shooter.shoot_frame("04-history-window-earlier-day", viewer.window)
            viewer.window.attributes("-topmost", False)
            viewer.window.lower()
            shooter.ask("05-export-warning", section.export_button)
            shooter.accept(section.export_button)
            shooter.shoot("06-section-exported")
            exported = (Path(directory) / "export.csv").read_text(encoding="utf-8-sig")
            (output / "07-exported-file.csv.txt").write_text(exported, encoding="utf-8", newline="")
            shooter.ask("08-clear-question", section.clear_button)
            shooter.accept(section.clear_button)
            shooter.shoot("09-section-cleared")
            viewer.window.attributes("-topmost", True)
            viewer.window.lift()
            shooter.shoot_frame("10-history-window-after-clear", viewer.window)
        finally:
            shooter.close()


if __name__ == "__main__":
    main()
