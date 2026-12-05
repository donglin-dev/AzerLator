import ctypes as ct
import functools
import gc
import os
import stat
import subprocess
import threading
import time
import tkinter as tk
import types
import unittest
from ctypes import wintypes as wt
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import font, ttk
from unittest.mock import patch

import httpx
from tk_case import TkCase

from azerlator import autostart, desktop_window, runtime, theme
from azerlator.addon_install import InstallRecordStore
from azerlator.block_presence import Presence
from azerlator.chat_source import ChatSnapshot, ChatSource, ChatTab
from azerlator.credentials import CredentialStore
from azerlator.desktop_state import (
    BlockController,
    BlockSection,
    BlockView,
    LanguageChoices,
)
from azerlator.desktop_text import RESTART_NOTE
from azerlator.desktop_text import text as words
from azerlator.desktop_window import DesktopWindow, truncate_end
from azerlator.languages import TargetLanguage, UILanguage
from azerlator.panel import Panel
from azerlator.settings import Settings, SettingsStore
from azerlator.theme import ALERT, NOTE, RUN_GREEN

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "assets" / "icon" / "azerlator.ico"
EXECUTABLE = Path(r"C:\Program Files\AzerLator\AzerLator.exe")
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_MAXIMIZEBOX = 0x00010000
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
GW_OWNER = 4
GW_HWNDNEXT = 2
WS_EX_TOPMOST = 0x00000008
SC_MAXIMIZE = 0xF030
WM_SYSCOMMAND = 0x0112
SC_CLOSE = 0xF060
SW_MINIMIZE = 6
SW_RESTORE = 9

user = ct.WinDLL("user32")
user.GetParent.argtypes = [wt.HWND]
user.GetParent.restype = wt.HWND
user.GetWindowLongPtrW.argtypes = [wt.HWND, ct.c_int]
user.GetWindowLongPtrW.restype = ct.c_ssize_t
user.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user.SendMessageW.restype = ct.c_ssize_t
user.ShowWindow.argtypes = [wt.HWND, ct.c_int]
user.ShowWindow.restype = wt.BOOL
user.GetWindow.argtypes = [wt.HWND, wt.UINT]
user.GetWindow.restype = wt.HWND


SPI_GETWORKAREA = 0x0030


def primary_work_area():
    rect = wt.RECT()
    user.SystemParametersInfoW(SPI_GETWORKAREA, 0, ct.byref(rect), 0)
    return rect.left, rect.top, rect.right, rect.bottom


def run_now(work):
    work()


class DeferredRunner:
    def __init__(self):
        self.pending = []

    def __call__(self, work):
        self.pending.append(work)

    def run_all(self):
        while self.pending:
            self.pending.pop(0)()


class MemoryRunKey:
    def __init__(self, value=None, *, fail=False):
        self.value = value
        self.fail = fail
        self.writes = []
        self.deletes = 0

    def read(self):
        return self.value

    def write(self, value):
        if self.fail:
            raise PermissionError("denied")
        self.writes.append(value)
        self.value = value

    def delete(self):
        if self.fail:
            raise PermissionError("denied")
        self.deletes += 1
        self.value = None


class FakeController:
    def __init__(self, section):
        self.section = section
        self.next = {}
        self.calls = []
        self.auto_install = False
        self.drive_checks = []

    def is_fixed_drive(self, letter):
        self.drive_checks.append(letter)
        return True

    def answer(self, name, *arguments):
        self.calls.append((name, *arguments))
        self.section = self.next.get(name, self.section)
        return self.section

    def refresh(self):
        return self.answer("refresh")

    def install(self):
        return self.answer("install")

    def recheck(self):
        return self.answer("recheck")

    def choose(self, chosen):
        return self.answer("choose", chosen)

    def count(self, name):
        return sum(1 for call in self.calls if call[0] == name)


def stacked_above(upper, lower):
    current = user.GetWindow(upper, GW_HWNDNEXT)
    while current:
        if current == lower:
            return True
        current = user.GetWindow(current, GW_HWNDNEXT)
    return False


def reaches_window(work, depth=0):
    if isinstance(work, DesktopWindow):
        return True
    if depth > 4:
        return False
    if isinstance(work, (types.FunctionType, types.MethodType, types.CellType, functools.partial, tuple)):
        return any(reaches_window(item, depth + 1) for item in gc.get_referents(work))
    return False


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def handle(window):
    return user.GetParent(window.winfo_id())


class DesktopWindowTest(TkCase):
    def setUp(self):
        self.root = self.make_root()
        self.local = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": str(self.local / "Local")}))
        self.game = self.local / "World of Warcraft"
        (self.game / "_forever_").mkdir(parents=True)
        self.controller = FakeController(BlockSection(BlockView.SAME, self.game))
        self.controller.next["refresh"] = BlockSection(BlockView.SAME, self.game)
        self.key = MemoryRunKey()
        self.presence = Presence.WAITING
        self.presence_calls = 0
        self.opened = []
        self.quits = 0
        self.asked = []
        self.chosen = ""

    def current_presence(self):
        self.presence_calls += 1
        return self.presence

    def count_quit(self):
        self.quits += 1

    def ask(self, **options):
        self.asked.append(options)
        return self.chosen

    def open_folder(self, path):
        self.opened.append(path)
        return True

    def make_window(self, **overrides):
        options = {
            "version": "0.3.0",
            "controller": self.controller,
            "presence": self.current_presence,
            "run_key": self.key,
            "executable": EXECUTABLE,
            "open_folder": self.open_folder,
            "quit": self.count_quit,
            "icon": ICON,
            "ask_directory": self.ask,
            "run_in_background": run_now,
        }
        options.update(overrides)
        window = DesktopWindow(self.root, **options)
        self.root.update()
        return window

    def pump(self, seconds=0.05):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def wait_until(self, condition, timeout=3.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.root.update()
            if condition():
                return
            time.sleep(0.01)
        self.fail("条件在限定时间内没有满足")

    def scale(self):
        return float(self.root.tk.call("tk", "scaling")) * 72 / 96

    def expected_width(self):
        return round(480 * self.scale())

    def top(self, window):
        return window._top

    def button(self, window, text):
        matches = [widget for widget in descendants(self.top(window))
                   if isinstance(widget, ttk.Button) and widget.cget("text") == text and widget.winfo_manager()]
        self.assertEqual(len(matches), 1, text)
        return matches[0]

    def button_texts(self, window):
        return [widget.cget("text") for widget in descendants(self.top(window))
                if isinstance(widget, ttk.Button) and widget.winfo_manager()]

    def label_texts(self, window):
        return [widget.cget("text") for widget in descendants(self.top(window))
                if isinstance(widget, tk.Label) and widget.winfo_manager()]

    def test_show_maps_a_captionless_window_with_a_taskbar_button(self):
        window = self.make_window()
        self.assertFalse(window.visible())
        window.show()
        self.root.update()
        top = self.top(window)
        self.assertTrue(window.visible())
        self.assertEqual(top.state(), "normal")
        self.assertEqual(top.title(), words.TITLE)
        self.assertEqual(top.winfo_width(), self.expected_width())
        style = user.GetWindowLongPtrW(handle(top), GWL_STYLE)
        extended = user.GetWindowLongPtrW(handle(top), GWL_EXSTYLE)
        self.assertEqual(style & (WS_CAPTION | WS_THICKFRAME | WS_MAXIMIZEBOX), 0)
        self.assertEqual(style & (WS_MINIMIZEBOX | WS_SYSMENU), WS_MINIMIZEBOX | WS_SYSMENU)
        self.assertEqual(extended & WS_EX_TOOLWINDOW, 0)

    def test_width_stays_after_minimize_restore_and_hide_show(self):
        window = self.make_window()
        window.show()
        self.root.update()
        top = self.top(window)
        expected = self.expected_width()
        for round_number in range(2):
            with self.subTest(round=round_number):
                top.iconify()
                self.pump()
                top.deiconify()
                self.pump()
                self.assertEqual(top.winfo_width(), expected)
                user.ShowWindow(handle(top), SW_MINIMIZE)
                self.pump()
                user.ShowWindow(handle(top), SW_RESTORE)
                self.pump()
                self.assertEqual(top.winfo_width(), expected)
                window.hide()
                self.pump()
                window.show()
                self.pump()
                self.assertEqual(top.winfo_width(), expected)
                self.assertEqual(user.GetWindowLongPtrW(handle(top), GWL_STYLE) & WS_CAPTION, 0)

    def test_height_follows_the_content(self):
        window = self.make_window()
        window.show()
        self.root.update()
        top = self.top(window)
        short = top.winfo_height()
        self.controller.next["install"] = BlockSection(BlockView.NOT_WRITABLE, self.game)
        self.button(window, words.REINSTALL).invoke()
        self.pump()
        self.assertGreater(top.winfo_height(), short)
        self.assertEqual(top.winfo_height(), window._frame.winfo_reqheight())
        self.assertEqual(top.winfo_width(), self.expected_width())

    def test_first_show_centers_the_window_on_the_primary_screen(self):
        window = self.make_window(run_in_background=DeferredRunner())
        window.show()
        self.root.update()
        top = self.top(window)
        center_x = top.winfo_rootx() + top.winfo_width() / 2
        center_y = top.winfo_rooty() + top.winfo_height() / 2
        self.assertLessEqual(abs(center_x - self.root.winfo_screenwidth() / 2), 1)
        self.assertLessEqual(abs(center_y - self.root.winfo_screenheight() / 2), 1)

    def test_alt_f4_and_close_button_hide_the_window_and_keep_the_root(self):
        window = self.make_window()
        window.show()
        self.root.update()
        user.SendMessageW(handle(self.top(window)), WM_SYSCOMMAND, SC_CLOSE, 0)
        self.pump()
        self.assertFalse(window.visible())
        self.assertEqual(self.top(window).state(), "withdrawn")
        self.assertTrue(self.root.winfo_exists())
        window.show()
        self.root.update()
        self.button(window, desktop_window.CLOSE_MARK).invoke()
        self.root.update()
        self.assertFalse(window.visible())
        self.assertTrue(self.root.winfo_exists())

    def test_minimize_button_iconifies_and_show_restores_without_refresh(self):
        window = self.make_window()
        window.show()
        self.root.update()
        self.button(window, desktop_window.MINIMIZE_MARK).invoke()
        self.pump()
        self.assertEqual(self.top(window).state(), "iconic")
        self.assertTrue(window.visible())
        window.show()
        self.pump()
        self.assertEqual(self.top(window).state(), "normal")
        self.assertEqual(self.controller.count("refresh"), 1)

    def test_show_refreshes_only_when_coming_from_hidden(self):
        window = self.make_window()
        window.show()
        window.show()
        self.root.update()
        self.assertEqual(self.controller.count("refresh"), 1)
        window.hide()
        window.show()
        self.root.update()
        self.assertEqual(self.controller.count("refresh"), 2)

    def test_searching_text_shows_while_refresh_runs_and_buttons_are_disabled(self):
        runner = DeferredRunner()
        window = self.make_window(run_in_background=runner)
        window.show()
        self.root.update()
        self.assertEqual(window._game_text, words.SEARCHING_TEXT)
        self.assertNotIn(words.CHANGE_DIRECTORY, self.button_texts(window))
        self.assertNotIn(words.REINSTALL, self.button_texts(window))
        runner.run_all()
        self.wait_until(lambda: window._game_text == str(self.game))
        self.assertIn(words.SAME_RESULT, self.label_texts(window))
        self.assertFalse(self.button(window, words.REINSTALL).instate(["disabled"]))

    def test_game_row_keeps_its_height_without_a_directory_button(self):
        runner = DeferredRunner()
        window = self.make_window(run_in_background=runner)
        window.show()
        self.root.update()
        searching = window._game_field.winfo_height()
        runner.run_all()
        self.wait_until(lambda: window._game_text == str(self.game))
        self.assertEqual(window._game_field.winfo_height(), searching)

    def test_section_buttons_are_disabled_while_an_install_runs(self):
        runner = DeferredRunner()
        window = self.make_window(run_in_background=runner)
        window.show()
        runner.run_all()
        self.wait_until(lambda: words.REINSTALL in self.button_texts(window))
        self.controller.next["install"] = BlockSection(BlockView.INSTALLED_NOW, self.game)
        self.button(window, words.REINSTALL).invoke()
        self.root.update()
        self.assertTrue(self.button(window, words.REINSTALL).instate(["disabled"]))
        self.assertTrue(self.button(window, words.CHANGE_DIRECTORY).instate(["disabled"]))
        self.assertEqual(self.controller.count("install"), 0)
        runner.run_all()
        self.wait_until(lambda: words.INSTALLED_NOW_RESULT in self.label_texts(window))
        self.assertEqual(self.controller.count("install"), 1)
        self.assertFalse(self.button(window, words.REINSTALL).instate(["disabled"]))

    def test_refresh_runs_on_a_real_background_thread(self):
        threads = []

        def refresh():
            threads.append(threading.current_thread())
            return BlockSection(BlockView.MISSING, self.game)

        self.controller.refresh = refresh
        window = self.make_window(run_in_background=desktop_window.start_thread)
        window.show()
        self.wait_until(lambda: words.INSTALL_BLOCK in self.button_texts(window))
        self.assertIsNot(threads[0], threading.main_thread())
        self.assertEqual(self.button(window, words.INSTALL_BLOCK).cget("style"), "Action.TButton")

    def test_destroying_the_root_before_the_thread_returns_raises_nothing(self):
        gate = threading.Event()
        finished = threading.Event()
        errors = []

        def refresh():
            gate.wait(5)
            finished.set()
            return BlockSection(BlockView.SAME, self.game)

        self.controller.refresh = refresh
        self.enterContext(patch.object(threading, "excepthook", errors.append))
        window = self.make_window(run_in_background=desktop_window.start_thread)
        self.root.report_callback_exception = lambda *details: errors.append(details)
        window.show()
        self.root.update()
        self.root.destroy()
        gate.set()
        self.assertTrue(finished.wait(5))
        time.sleep(0.2)
        self.assertEqual(errors, [])

    def test_destroying_the_window_cancels_its_timers(self):
        runner = DeferredRunner()
        window = self.make_window(run_in_background=runner)
        window.show()
        self.root.update()
        self.assertIsNotNone(window._status_job)
        self.assertIsNotNone(window._collect_job)
        self.root.destroy()
        self.assertIsNone(window._status_job)
        self.assertIsNone(window._collect_job)

    def test_styles_installed_directly_are_shared_by_ensure_styles(self):
        installed = theme.install_styles(self.root, kai="KaiTi")
        self.assertTrue(installed)
        self.assertIs(theme.ensure_styles(self.root, kai="KaiTi"), installed)
        self.assertIs(self.make_window()._style_images, installed)

    def test_background_work_does_not_hold_the_window(self):
        seen = []
        finished = threading.Event()

        def inspecting_runner(work):
            seen.append(reaches_window(work))
            desktop_window.start_thread(lambda: (work(), finished.set()))

        self.chosen = str(self.local / "elsewhere")
        window = self.make_window(run_in_background=inspecting_runner)
        window.show()
        self.assertTrue(finished.wait(5))
        self.wait_until(lambda: words.REINSTALL in self.button_texts(window))
        finished.clear()
        self.button(window, words.CHANGE_DIRECTORY).invoke()
        self.assertTrue(finished.wait(5))
        self.wait_until(lambda: self.controller.count("choose") == 1)
        self.assertEqual(seen, [False, False])

    def test_rejected_choice_after_failed_first_refresh_shows_not_found_with_hint(self):
        source = self.local / "源"
        source.mkdir()
        empty = self.local / "空"
        empty.mkdir()

        def broken_find():
            raise OSError("disk")

        controller = BlockController(find=broken_find, records=InstallRecordStore(self.local / "数据"),
                                     source=source, game_running=lambda: False, language=lambda: UILanguage.ZH_HANS,
                                     is_fixed_drive=lambda letter: True)
        self.chosen = str(empty)
        window = self.make_window(controller=controller)
        with self.assertLogs("azerlator.desktop_window", "WARNING"):
            window.show()
            self.pump()
        self.assertEqual(window._game_text, words.NOT_FOUND_TEXT)
        self.button(window, words.CHOOSE_DIRECTORY).invoke()
        self.pump()
        self.assertEqual(window._game_text, words.NOT_FOUND_TEXT)
        self.assertIn(words.NOT_GAME_HINT, self.label_texts(window))
        self.assertEqual(self.button(window, words.CHOOSE_DIRECTORY).cget("style"), "Action.TButton")

    def test_version_sits_alone_below_the_quit_note_on_the_right(self):
        window = self.make_window()
        window.show()
        self.root.update()
        version, note = window._version, window._quit_note
        gap = version.winfo_rooty() - (note.winfo_rooty() + note.winfo_height())
        self.assertGreaterEqual(gap, round(desktop_window.VERSION_GAP * self.scale()))
        self.assertGreaterEqual(desktop_window.VERSION_GAP, 10)
        content = window._content
        self.assertEqual(version.winfo_rootx() + version.winfo_width(), content.winfo_rootx() + content.winfo_width())
        self.assertEqual(int(note.cget("wraplength")), window._content_width)

    def test_first_result_while_minimized_centers_on_restore(self):
        runner = DeferredRunner()
        self.controller.next["refresh"] = BlockSection(BlockView.NOT_WRITABLE, self.game)
        window = self.make_window(run_in_background=runner)
        window.show()
        self.root.update()
        top = self.top(window)
        searching_height = top.winfo_height()
        top.iconify()
        self.pump()
        runner.run_all()
        self.pump()
        top.deiconify()
        self.pump(0.2)
        self.assertGreater(top.winfo_height(), searching_height)
        center_y = top.winfo_rooty() + top.winfo_height() / 2
        self.assertLessEqual(abs(center_y - self.root.winfo_screenheight() / 2), 1)

    def test_styles_are_installed_once_per_root(self):
        first = theme.ensure_styles(self.root, kai="KaiTi")
        second = theme.ensure_styles(self.root, kai="KaiTi")
        self.assertTrue(first)
        self.assertIs(second, first)
        self.assertIs(self.make_window()._style_images, first)

    def test_unexpected_error_restores_the_buttons_and_the_previous_content(self):
        window = self.make_window()
        window.show()
        self.root.update()

        def broken():
            raise ValueError(str(self.game))

        self.controller.install = broken
        with self.assertLogs("azerlator.desktop_window", "WARNING") as logs:
            self.button(window, words.REINSTALL).invoke()
            self.pump()
        self.assertTrue(any("ValueError" in record.getMessage() for record in logs.records))
        self.assertFalse(any(str(self.game) in record.getMessage() for record in logs.records))
        self.assertFalse(self.button(window, words.REINSTALL).instate(["disabled"]))
        self.assertIn(words.SAME_RESULT, self.label_texts(window))
        window.hide()
        window.show()
        self.pump()
        self.assertEqual(self.controller.count("refresh"), 2)

    def test_failed_first_refresh_shows_the_not_found_state(self):
        for error in (OSError("disk"), ValueError("bad")):
            with self.subTest(error=type(error).__name__):
                def broken(error=error):
                    raise error

                self.controller.refresh = broken
                window = self.make_window()
                with self.assertLogs("azerlator.desktop_window", "WARNING"):
                    window.show()
                    self.pump()
                self.assertEqual(window._game_text, words.NOT_FOUND_TEXT)
                self.assertEqual(self.button(window, words.CHOOSE_DIRECTORY).cget("style"), "Action.TButton")
                self.assertFalse(self.button(window, words.CHOOSE_DIRECTORY).instate(["disabled"]))
                self.assertIn(words.NOT_FOUND_RESULT, self.label_texts(window))
                window._top.destroy()

    def test_game_directory_label_comes_from_the_state_module(self):
        window = self.make_window()
        self.assertIn(words.GAME_DIRECTORY_LABEL, [widget.cget("text") for widget in descendants(self.top(window))
                                             if isinstance(widget, tk.Label)])
        self.assertNotIn("words.GAME_DIRECTORY_LABEL = ", Path(desktop_window.__file__).read_text(encoding="utf-8"))

    def test_result_and_single_button_share_a_line(self):
        window = self.make_window()
        window.show()
        self.root.update()
        result = window._result
        button = self.button(window, words.REINSTALL)
        result_middle = result.winfo_rooty() + result.winfo_height() / 2
        self.assertLessEqual(button.winfo_rooty(), result_middle)
        self.assertGreaterEqual(button.winfo_rooty() + button.winfo_height(), result_middle)
        self.assertGreater(button.winfo_rootx(), result.winfo_rootx() + result.winfo_reqwidth())

    def test_manual_copy_buttons_sit_below_the_steps(self):
        self.controller.next["refresh"] = BlockSection(BlockView.NOT_WRITABLE, self.game)
        window = self.make_window()
        window.show()
        self.root.update()
        steps = window._steps
        for text in (words.OPEN_BLOCK_FOLDER, words.OPEN_ADDONS_FOLDER, words.RECHECK):
            with self.subTest(text=text):
                self.assertGreaterEqual(self.button(window, text).winfo_rooty(),
                                        steps.winfo_rooty() + steps.winfo_height())

    def test_buttons_move_below_a_result_too_long_for_one_line(self):
        window = self.make_window()
        window.show()
        self.root.update()
        window._render_block(BlockSection(BlockView.INSTALLED_NOW_RUNNING, self.game))
        self.root.update()
        result = window._result
        self.assertGreater(result.winfo_reqheight(), self.button(window, words.REINSTALL).winfo_height() * 0.9)
        self.assertGreaterEqual(self.button(window, words.REINSTALL).winfo_rooty(),
                                result.winfo_rooty() + result.winfo_height())

    def test_first_show_centers_again_after_the_first_result(self):
        runner = DeferredRunner()
        self.controller.next["refresh"] = BlockSection(BlockView.NOT_WRITABLE, self.game)
        window = self.make_window(run_in_background=runner)
        window.show()
        self.root.update()
        top = self.top(window)
        searching_height = top.winfo_height()
        runner.run_all()
        self.wait_until(lambda: top.winfo_height() > searching_height)
        self.pump()
        center_y = top.winfo_rooty() + top.winfo_height() / 2
        self.assertLessEqual(abs(center_y - self.root.winfo_screenheight() / 2), 1)
        moved = (top.winfo_rootx() + 30, top.winfo_rooty() + 20)
        top.geometry(f"+{moved[0]}+{moved[1]}")
        self.pump()
        window.hide()
        window.show()
        runner.run_all()
        self.pump()
        self.assertEqual((top.winfo_rootx(), top.winfo_rooty()), moved)

    def test_shown_window_is_not_layered_and_has_no_owner(self):
        window = self.make_window()
        window.show()
        self.root.update()
        hwnd = handle(self.top(window))
        self.assertEqual(user.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_LAYERED, 0)
        self.assertIsNone(user.GetWindow(hwnd, GW_OWNER))

    def cover(self, window, place):
        cover = tk.Toplevel(self.root, bg="black")
        left, upper, width, height = place
        cover.geometry(f"{width}x{height}+{left}+{upper}")
        self.pump()
        cover.lift()
        self.pump()
        return handle(cover)

    def place_of(self, window):
        top = self.top(window)
        return top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()

    def assert_raised_over(self, window, cover):
        hwnd = handle(self.top(window))
        self.assertTrue(stacked_above(hwnd, cover))
        self.assertEqual(user.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST, 0)

    def show_with_recorded_raises(self, window):
        raised = []
        real = desktop_window.raise_above_others
        with patch.object(desktop_window, "raise_above_others",
                          lambda hwnd: (raised.append(hwnd), real(hwnd))):
            window.show()
            self.pump()
        self.assertEqual(raised, [handle(self.top(window))])

    def test_show_raises_an_already_shown_window_above_other_windows(self):
        window = self.make_window()
        window.show()
        self.pump()
        cover = self.cover(window, self.place_of(window))
        self.assertFalse(stacked_above(handle(self.top(window)), cover))
        self.show_with_recorded_raises(window)
        self.assert_raised_over(window, cover)

    def test_show_raises_a_minimized_window_above_other_windows(self):
        window = self.make_window()
        window.show()
        self.pump()
        place = self.place_of(window)
        self.top(window).iconify()
        self.pump()
        cover = self.cover(window, place)
        self.show_with_recorded_raises(window)
        self.assertEqual(self.top(window).state(), "normal")
        self.assert_raised_over(window, cover)

    def test_show_raises_a_hidden_window_above_other_windows(self):
        window = self.make_window()
        window.show()
        self.pump()
        place = self.place_of(window)
        window.hide()
        self.pump()
        cover = self.cover(window, place)
        self.show_with_recorded_raises(window)
        self.assert_raised_over(window, cover)

    def test_raise_above_others_leaves_no_topmost_style(self):
        window = self.make_window()
        window.show()
        self.pump()
        cover = self.cover(window, self.place_of(window))
        hwnd = handle(self.top(window))
        desktop_window.raise_above_others(hwnd)
        self.pump()
        self.assertTrue(stacked_above(hwnd, cover))
        self.assertEqual(user.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST, 0)

    def test_raise_above_others_drops_topmost_even_when_activation_fails(self):
        window = self.make_window()
        window.show()
        self.pump()
        hwnd = handle(self.top(window))

        def failing(handle):
            raise OSError("activation")

        with patch.object(desktop_window, "_set_foreground", failing), self.assertRaises(OSError):
            desktop_window.raise_above_others(hwnd)
        self.assertEqual(user.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST, 0)

    def record_window_positions(self):
        positions = []
        real = desktop_window._set_window_pos

        def recording(hwnd, after, x, y, width, height, flags):
            positions.append((after, flags))
            return real(hwnd, after, x, y, width, height, flags)

        self.enterContext(patch.object(desktop_window, "_set_window_pos", recording))
        return positions

    def assert_topmost_then_released(self, positions):
        keep_place = desktop_window.SWP_NOMOVE | desktop_window.SWP_NOSIZE | desktop_window.SWP_NOACTIVATE
        self.assertEqual([after for after, _ in positions],
                         [desktop_window.HWND_TOPMOST, desktop_window.HWND_NOTOPMOST])
        for _, flags in positions:
            self.assertEqual(flags & keep_place, keep_place)

    def test_raise_above_others_sets_and_releases_topmost(self):
        window = self.make_window()
        window.show()
        self.pump()
        hwnd = handle(self.top(window))
        positions = self.record_window_positions()
        desktop_window.raise_above_others(hwnd)
        self.assert_topmost_then_released(positions)
        self.assertEqual(user.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST, 0)

    def test_raise_above_others_releases_topmost_when_activation_fails(self):
        window = self.make_window()
        window.show()
        self.pump()
        hwnd = handle(self.top(window))
        positions = self.record_window_positions()

        def failing(handle):
            raise OSError("activation")

        with patch.object(desktop_window, "_set_foreground", failing), self.assertRaises(OSError):
            desktop_window.raise_above_others(hwnd)
        self.assert_topmost_then_released(positions)
        self.assertEqual(user.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST, 0)

    def watch_raises(self):
        raised = []
        self.enterContext(patch.object(desktop_window, "raise_above_others", raised.append))
        shows = self.enterContext(patch.object(desktop_window.DesktopWindow, "show", autospec=True))
        return raised, shows

    def test_status_timer_never_shows_or_raises_the_window(self):
        window = self.make_window()
        window.show()
        self.pump()
        raised, shows = self.watch_raises()
        self.presence = Presence.SHOWN
        self.wait_until(lambda: window._status_title.cget("text") == words.SHOWN_TITLE, timeout=2.5)
        window._status_tick()
        self.pump()
        self.assertEqual(raised, [])
        shows.assert_not_called()

    def test_background_results_and_layout_never_show_or_raise_the_window(self):
        runner = DeferredRunner()
        self.controller.next["refresh"] = BlockSection(BlockView.NOT_WRITABLE, self.game)
        window = self.make_window(run_in_background=runner)
        window.show()
        self.pump()
        raised, shows = self.watch_raises()
        runner.run_all()
        self.wait_until(lambda: words.RECHECK in self.button_texts(window))
        window._render_block(BlockSection(BlockView.SAME, self.game))
        window._fit()
        self.pump()
        self.assertEqual(raised, [])
        shows.assert_not_called()

    def test_presence_changes_while_hidden_never_show_or_raise_the_window(self):
        window = self.make_window()
        window.show()
        self.pump()
        window.hide()
        raised, shows = self.watch_raises()
        for presence in (Presence.SHOWN, Presence.LEGACY, Presence.WAITING):
            self.presence = presence
            self.pump(1.2)
        self.assertEqual(raised, [])
        shows.assert_not_called()
        self.assertFalse(window.visible())

    def test_maximize_command_keeps_the_size(self):
        window = self.make_window()
        window.show()
        self.root.update()
        top = self.top(window)
        size = (top.winfo_width(), top.winfo_height())
        place = (top.winfo_rootx(), top.winfo_rooty())
        user.SendMessageW(handle(top), WM_SYSCOMMAND, SC_MAXIMIZE, 0)
        self.pump(0.2)
        self.assertEqual(top.state(), "normal")
        self.assertEqual((top.winfo_width(), top.winfo_height()), size)
        self.assertEqual((top.winfo_rootx(), top.winfo_rooty()), place)

    def test_status_marks_are_hollow_filled_or_square(self):
        def painted(image):
            return {(x, y) for x in range(11) for y in range(11) if image.transparency_get(x, y) is False}

        hollow = painted(theme.status_mark(self.root, filled=False, square=False, color=NOTE))
        filled = painted(theme.status_mark(self.root, filled=True, square=False, color=RUN_GREEN))
        square = painted(theme.status_mark(self.root, filled=True, square=True, color=ALERT))
        self.assertNotIn((5, 5), hollow)
        self.assertIn((5, 5), filled)
        self.assertLess(len(hollow), len(filled))
        self.assertNotIn((0, 0), filled)
        self.assertIn((1, 1), square)
        self.assertNotIn((1, 1), filled)

    def test_buttons_follow_the_block_texts(self):
        window = self.make_window()
        window.show()
        self.root.update()
        self.controller.next["install"] = BlockSection(BlockView.NOT_WRITABLE, self.game)
        self.button(window, words.REINSTALL).invoke()
        self.root.update()
        self.assertIn("\n".join(words.MANUAL_STEPS), self.label_texts(window))
        self.assertEqual(self.button(window, words.RECHECK).cget("style"), "Action.TButton")
        self.assertEqual(self.button(window, words.OPEN_BLOCK_FOLDER).cget("style"), "TButton")
        self.controller.next["recheck"] = BlockSection(BlockView.DIFFERENT, self.game)
        self.button(window, words.RECHECK).invoke()
        self.root.update()
        self.assertEqual(self.controller.count("recheck"), 1)
        self.assertEqual(self.button(window, words.UPDATE_BLOCK).cget("style"), "Action.TButton")
        self.assertNotIn(words.RECHECK, self.button_texts(window))

    def test_not_found_shows_the_primary_choose_button_without_actions(self):
        self.controller.next["refresh"] = BlockSection(BlockView.NOT_FOUND, None)
        window = self.make_window()
        window.show()
        self.root.update()
        self.assertEqual(self.button(window, words.CHOOSE_DIRECTORY).cget("style"), "Action.TButton")
        self.assertIn(words.NOT_FOUND_RESULT, self.label_texts(window))
        self.assertEqual(window._game_label.cget("fg"), NOTE)

    def test_cancelled_directory_dialog_changes_nothing(self):
        window = self.make_window()
        window.show()
        self.root.update()
        self.button(window, words.CHANGE_DIRECTORY).invoke()
        self.root.update()
        self.assertEqual(self.asked[0]["title"], words.CHOOSE_DIALOG_TITLE)
        self.assertEqual(self.controller.count("choose"), 0)
        self.assertEqual(window._game_text, str(self.game))

    def test_chosen_directory_goes_to_the_controller_and_shows_its_hint(self):
        window = self.make_window()
        window.show()
        self.root.update()
        self.chosen = str(self.local / "elsewhere")
        self.controller.next["choose"] = BlockSection(BlockView.SAME, self.game, words.NOT_GAME_HINT)
        self.button(window, words.CHANGE_DIRECTORY).invoke()
        self.root.update()
        self.assertEqual(self.controller.calls[-1], ("choose", self.local / "elsewhere"))
        hint = next(widget for widget in descendants(self.top(window))
                    if isinstance(widget, tk.Label) and widget.cget("text") == words.NOT_GAME_HINT)
        self.assertEqual(hint.cget("fg"), ALERT)
        self.assertIn(words.SAME_RESULT, self.label_texts(window))

    def test_autostart_switch_writes_the_run_key(self):
        window = self.make_window()
        window.show()
        self.root.update()
        switch = window._autostart
        switch.invoke()
        self.assertEqual(self.key.writes, [autostart.command_line(EXECUTABLE)])
        self.assertTrue(window._autostart_on.get())
        switch.invoke()
        self.assertEqual(self.key.deletes, 1)
        self.assertFalse(window._autostart_on.get())
        self.assertEqual(window._autostart_note.cget("text"), words.AUTOSTART_NOTE)

    def test_clicking_the_switch_text_toggles_the_switch(self):
        window = self.make_window()
        window.show()
        self.root.update()
        window._autostart_label.event_generate("<ButtonRelease-1>")
        self.assertTrue(window._autostart_on.get())
        self.assertEqual(self.key.writes, [autostart.command_line(EXECUTABLE)])

    def test_failed_autostart_change_restores_the_switch_and_warns(self):
        self.key.fail = True
        window = self.make_window()
        window.show()
        self.root.update()
        with self.assertLogs("azerlator.desktop_window", "WARNING"):
            window._autostart.invoke()
        self.assertFalse(window._autostart_on.get())
        self.assertEqual(window._autostart_note.cget("text"), words.AUTOSTART_FAILED_NOTE)
        self.assertEqual(window._autostart_note.cget("fg"), ALERT)

    def test_autostart_switch_is_reread_every_time_the_window_appears(self):
        window = self.make_window()
        window.show()
        self.root.update()
        self.assertFalse(window._autostart_on.get())
        window.hide()
        self.key.value = autostart.command_line(EXECUTABLE)
        window.show()
        self.root.update()
        self.assertTrue(window._autostart_on.get())

    def test_source_run_disables_the_switch(self):
        window = self.make_window(run_key=None)
        window.show()
        self.root.update()
        self.assertTrue(window._autostart.instate(["disabled"]))
        self.assertEqual(window._autostart_label.cget("fg"), NOTE)
        window._autostart.invoke()
        window._autostart_label.event_generate("<ButtonRelease-1>")
        self.assertFalse(window._autostart_on.get())
        self.assertEqual(window._autostart_note.cget("text"), words.AUTOSTART_SOURCE_NOTE)
        self.assertEqual(window._autostart_note.cget("fg"), NOTE)

    def test_open_logs_creates_and_opens_the_fixed_folder(self):
        window = self.make_window()
        window.show()
        self.root.update()
        self.button(window, words.OPEN_LOGS).invoke()
        expected = runtime.data_directory() / "logs"
        self.assertEqual(self.opened, [expected])
        self.assertTrue(expected.is_dir())
        self.assertEqual(expected.parent.parent, self.local / "Local")

    def test_open_logs_does_not_open_or_raise_when_the_folder_cannot_be_created(self):
        window = self.make_window()
        window.show()
        self.root.update()
        with (
            patch.object(Path, "mkdir", side_effect=PermissionError("denied")),
            self.assertLogs("azerlator.runtime", "WARNING"),
        ):
            self.button(window, words.OPEN_LOGS).invoke()
        self.assertEqual(self.opened, [])

    def show_linked_section(self):
        self.controller.next["refresh"] = BlockSection(BlockView.LINKED, self.game)
        window = self.make_window()
        window.show()
        self.root.update()
        return window

    def test_manual_copy_buttons_open_the_block_folder_and_the_nearest_addons_folder(self):
        (self.game / "_forever_" / "Wow.exe").write_bytes(b"exe")
        window = self.show_linked_section()
        self.button(window, words.OPEN_BLOCK_FOLDER).invoke()
        self.button(window, words.OPEN_ADDONS_FOLDER).invoke()
        addons = self.game / "_forever_" / "Interface" / "AddOns"
        addons.mkdir(parents=True)
        self.button(window, words.OPEN_ADDONS_FOLDER).invoke()
        self.assertEqual(self.opened, [runtime.install_directory() / "addon", self.game / "_forever_", addons])
        self.assertIn(str(self.game)[0], self.controller.drive_checks)

    def test_addons_folder_is_not_opened_when_the_game_directory_no_longer_passes(self):
        (self.game / "_forever_" / "Interface" / "AddOns").mkdir(parents=True)
        window = self.show_linked_section()
        self.button(window, words.OPEN_ADDONS_FOLDER).invoke()
        self.assertEqual(self.opened, [])

    def test_addons_folder_behind_a_network_link_is_not_opened_or_looked_into(self):
        (self.game / "_forever_" / "Wow.exe").write_bytes(b"exe")
        interface = self.game / "_forever_" / "Interface"
        window = self.show_linked_section()
        real_lstat = os.lstat
        real_readlink = os.readlink
        real_is_dir = Path.is_dir
        touched = []
        reparse = types.SimpleNamespace(
            st_mode=stat.S_IFDIR | 0o755,
            st_size=0,
            st_file_attributes=stat.FILE_ATTRIBUTE_DIRECTORY | stat.FILE_ATTRIBUTE_REPARSE_POINT,
        )

        def lstat(path, *args, **kwargs):
            touched.append(Path(path))
            if Path(path) == interface:
                return reparse
            return real_lstat(path, *args, **kwargs)

        def readlink(path, *args, **kwargs):
            if Path(path) == interface:
                return "\\\\?\\UNC\\server\\share"
            return real_readlink(path, *args, **kwargs)

        def is_dir(path, *args, **kwargs):
            touched.append(Path(path))
            return real_is_dir(path, *args, **kwargs)

        with (
            patch.object(os, "lstat", side_effect=lstat),
            patch.object(os, "readlink", side_effect=readlink),
            patch.object(Path, "is_dir", is_dir),
        ):
            self.button(window, words.OPEN_ADDONS_FOLDER).invoke()
        self.assertEqual(self.opened, [])
        self.assertIn(interface, touched)
        self.assertEqual([path for path in touched if interface in path.parents], [])

    def test_addons_junction_opens_the_folder_it_points_to(self):
        (self.game / "_forever_" / "Wow.exe").write_bytes(b"exe")
        (self.game / "_forever_" / "Interface").mkdir()
        elsewhere = self.local / "Elsewhere"
        elsewhere.mkdir()
        completed = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(self.game / "_forever_" / "Interface" / "AddOns"), str(elsewhere)],
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            self.skipTest("cannot create a junction")
        window = self.show_linked_section()
        self.button(window, words.OPEN_ADDONS_FOLDER).invoke()
        self.assertEqual(self.opened, [elsewhere])

    def test_quit_calls_quit_once_without_asking(self):
        window = self.make_window()
        window.show()
        self.root.update()
        with patch("tkinter.messagebox.askyesno") as asked:
            self.button(window, words.QUIT).invoke()
        self.assertEqual(self.quits, 1)
        asked.assert_not_called()

    def test_version_text_is_the_bare_version(self):
        window = self.make_window()
        self.assertEqual(window._version.cget("text"), "0.3.0")
        self.assertEqual(window._version.cget("fg"), NOTE)

    def test_run_status_follows_presence_every_second_only_while_shown(self):
        window = self.make_window()
        window.show()
        self.root.update()
        self.assertEqual(window._status_title.cget("text"), words.WAITING_TITLE)
        self.presence = Presence.SHOWN
        self.wait_until(lambda: window._status_title.cget("text") == words.SHOWN_TITLE, timeout=2.5)
        self.assertEqual(window._status_mark_color, RUN_GREEN)
        self.presence = Presence.LEGACY
        self.wait_until(lambda: window._status_title.cget("text") == words.LEGACY_TITLE, timeout=2.5)
        self.assertEqual(window._status_title.cget("fg"), ALERT)
        self.assertEqual(window._status_note.cget("text"), words.LEGACY_UPDATED_NOTE)
        window.hide()
        self.pump(0.1)
        calls = self.presence_calls
        self.pump(1.3)
        self.assertEqual(self.presence_calls, calls)

    def test_legacy_note_asks_to_install_when_the_block_is_missing(self):
        self.controller.next["refresh"] = BlockSection(BlockView.MISSING, self.game)
        self.presence = Presence.LEGACY
        window = self.make_window()
        window.show()
        self.root.update()
        self.wait_until(lambda: window._section.view is BlockView.MISSING)
        self.assertEqual(window._status_title.cget("text"), words.LEGACY_TITLE)
        self.assertEqual(
            window._status_note.cget("text"), "请点下面的「安装色块」，然后在游戏聊天框输入 /reload。"
        )

    def test_long_paths_end_with_an_ellipsis_and_show_in_a_tooltip(self):
        long_game = Path("C:\\" + "\\".join(["很长的文件夹名字"] * 12))
        self.controller.next["refresh"] = BlockSection(BlockView.SAME, long_game)
        window = self.make_window()
        window.show()
        self.root.update()
        shown = window._game_label.cget("text")
        self.assertTrue(shown.endswith("…"))
        self.assertTrue(str(long_game).startswith(shown[:-1]))
        window._show_tooltip()
        self.assertEqual(window._tooltip_text(), str(long_game))

    def test_truncate_end_keeps_text_that_fits(self):
        face = font.Font(self.root, family="Microsoft YaHei UI", size=10)
        self.assertEqual(truncate_end("短", face, 200), "短")
        cut = truncate_end("一二三四五六七八九十" * 5, face, 100)
        self.assertTrue(cut.endswith("…"))
        self.assertLessEqual(face.measure(cut), 100)

    def test_dragging_the_title_moves_the_window(self):
        window = self.make_window()
        window.show()
        self.root.update()
        top = self.top(window)
        left, upper = top.winfo_rootx(), top.winfo_rooty()
        title = window._title_label
        title.event_generate("<ButtonPress-1>", rootx=left + 100, rooty=upper + 10, x=5, y=5)
        title.event_generate("<B1-Motion>", rootx=left + 140, rooty=upper + 40, x=45, y=35)
        self.pump()
        self.assertEqual((top.winfo_rootx(), top.winfo_rooty()), (left + 40, upper + 30))

    def sizes_seen_while(self, top, action):
        sizes = set()

        def record(event):
            if event.widget is top:
                sizes.add((event.width, event.height))

        binding = top.bind("<Configure>", record, add="+")
        try:
            action()
            self.pump()
        finally:
            top.unbind("<Configure>", binding)
        return sizes

    def test_dragging_the_title_never_changes_the_window_size(self):
        window = self.make_window()
        window.show()
        self.pump(0.3)
        top = self.top(window)
        size = (top.winfo_width(), top.winfo_height())
        left, upper = top.winfo_rootx(), top.winfo_rooty()
        title = window._title_label

        def drag():
            title.event_generate("<ButtonPress-1>", rootx=left + 100, rooty=upper + 10, x=5, y=5)
            for step in range(1, 6):
                title.event_generate("<B1-Motion>", rootx=left + 100 + 8 * step, rooty=upper + 10 + 6 * step,
                                     x=5, y=5)
                self.pump(0.02)

        sizes = self.sizes_seen_while(top, drag)
        self.assertEqual((top.winfo_rootx(), top.winfo_rooty()), (left + 40, upper + 30))
        self.assertEqual(sizes, {size})

    def test_a_dragged_window_stays_where_it_was_dropped(self):
        window = self.make_window()
        window.show()
        self.pump(0.3)
        top = self.top(window)
        size = (top.winfo_width(), top.winfo_height())
        left, upper = top.winfo_rootx(), top.winfo_rooty()
        title = window._title_label
        title.event_generate("<ButtonPress-1>", rootx=left + 100, rooty=upper + 10, x=5, y=5)
        title.event_generate("<B1-Motion>", rootx=left + 140, rooty=upper + 40, x=45, y=35)
        title.event_generate("<ButtonRelease-1>", rootx=left + 140, rooty=upper + 40, x=45, y=35)
        self.pump()
        dropped = (left + 40, upper + 30)
        window._render_block(BlockSection(BlockView.NOT_FOUND, None))
        self.pump()
        self.assertEqual((top.winfo_rootx(), top.winfo_rooty()), dropped)
        window._render_block(BlockSection(BlockView.SAME, self.game))
        self.pump()
        self.assertEqual((top.winfo_rootx(), top.winfo_rooty()), dropped)
        self.assertEqual((top.winfo_width(), top.winfo_height()), size)
        top.iconify()
        self.wait_until(lambda: top.state() == "iconic")
        top.deiconify()
        self.wait_until(lambda: top.state() == "normal" and (top.winfo_rootx(), top.winfo_rooty()) == dropped)
        self.assertEqual((top.winfo_width(), top.winfo_height()), size)
        window.hide()
        self.wait_until(lambda: top.state() == "withdrawn")
        window.show()
        self.wait_until(lambda: top.state() == "normal" and (top.winfo_rootx(), top.winfo_rooty()) == dropped)

    def test_bringing_the_title_back_never_changes_the_window_size(self):
        window = self.make_window()
        window.show()
        self.pump(0.3)
        top = self.top(window)
        size = (top.winfo_width(), top.winfo_height())
        work = primary_work_area()
        left, upper = top.winfo_rootx(), top.winfo_rooty()
        title = window._title_label
        far_above = work[1] - 500

        def drag_and_release():
            title.event_generate("<ButtonPress-1>", rootx=left + 100, rooty=upper + 10, x=5, y=5)
            title.event_generate("<B1-Motion>", rootx=left + 100, rooty=far_above + 10, x=5, y=5)
            self.pump()
            title.event_generate("<ButtonRelease-1>", rootx=left + 100, rooty=far_above + 10, x=5, y=5)

        sizes = self.sizes_seen_while(top, drag_and_release)
        self.assertEqual(top.winfo_rooty(), work[1])
        self.assertEqual(sizes, {size})

    def test_releasing_a_drag_above_the_work_area_brings_the_title_back(self):
        window = self.make_window()
        window.show()
        self.root.update()
        top = self.top(window)
        work = primary_work_area()
        left, upper = top.winfo_rootx(), top.winfo_rooty()
        title = window._title_label
        far_above = work[1] - 500
        title.event_generate("<ButtonPress-1>", rootx=left + 100, rooty=upper + 10, x=5, y=5)
        title.event_generate("<B1-Motion>", rootx=left + 100, rooty=far_above + 10, x=5, y=5)
        self.pump()
        self.assertLess(top.winfo_rooty(), work[1])
        title.event_generate("<ButtonRelease-1>", rootx=left + 100, rooty=far_above + 10, x=5, y=5)
        self.pump()
        self.assertGreaterEqual(top.winfo_rooty(), work[1])
        self.assertEqual(top.winfo_rootx(), left)

    def test_clamp_keeps_the_whole_title_bar_inside_the_work_area(self):
        work = (0, 40, 1920, 1080)
        clamp = desktop_window.clamp_to_work_area
        self.assertEqual(clamp((100, 200), width=480, title_height=50, work=work), (100, 200))
        self.assertEqual(clamp((100, -300), width=480, title_height=50, work=work), (100, 40))
        self.assertEqual(clamp((100, 2000), width=480, title_height=50, work=work), (100, 1030))
        self.assertEqual(clamp((-200, 200), width=480, title_height=50, work=work), (0, 200))
        self.assertEqual(clamp((1800, 200), width=480, title_height=50, work=work), (1440, 200))
        self.assertEqual(clamp((100, 200), width=3000, title_height=50, work=work), (0, 200))


class FakeLanguages:
    def __init__(self, ui=UILanguage.ZH_HANS, target=TargetLanguage.ZH_HANS):
        self.saved_ui = ui
        self.saved_target = target
        self.accept = True
        self.calls = []

    def choices(self):
        return LanguageChoices(
            ui=lambda: self.saved_ui, target=lambda: self.saved_target,
            choose_ui=self.choose_ui, choose_target=self.choose_target,
        )

    def choose_ui(self, language):
        self.calls.append(("ui", language))
        if self.accept:
            self.saved_ui = language
        return self.accept

    def choose_target(self, language):
        self.calls.append(("target", language))
        if self.accept:
            self.saved_target = language
        return self.accept


class LanguageSectionTest(TkCase):
    setUp = DesktopWindowTest.setUp
    current_presence = DesktopWindowTest.current_presence
    count_quit = DesktopWindowTest.count_quit
    ask = DesktopWindowTest.ask
    open_folder = DesktopWindowTest.open_folder
    make_window = DesktopWindowTest.make_window

    def shown(self, window, languages=None):
        window.show()
        self.root.update()
        return window

    def pick(self, box, name):
        box.set(name)
        box.event_generate("<<ComboboxSelected>>")
        self.root.update()

    def test_section_is_absent_without_language_choices(self):
        window = self.make_window()
        self.assertIsNone(window._language_part)

    def test_boxes_list_native_names_and_show_the_saved_choice(self):
        languages = FakeLanguages(UILanguage.ZH_HANS, TargetLanguage.KO)
        window = self.shown(self.make_window(languages=languages.choices()))
        self.assertEqual(window._ui_language_box.cget("values"), ("简体中文", "繁體中文", "日本語", "English"))
        self.assertEqual(
            window._target_language_box.cget("values"),
            ("简体中文", "繁體中文", "日本語", "한국어", "Español", "Português (Brasil)"),
        )
        self.assertEqual(window._ui_language_box.get(), "简体中文")
        self.assertEqual(window._target_language_box.get(), "한국어")
        self.assertEqual(str(window._ui_language_box.cget("state")), "readonly")
        self.assertFalse(window._language_note.winfo_manager())

    def test_choosing_a_target_language_saves_it_without_a_restart_note(self):
        languages = FakeLanguages()
        window = self.shown(self.make_window(languages=languages.choices()))
        self.pick(window._target_language_box, "Português (Brasil)")
        self.assertEqual(languages.calls, [("target", TargetLanguage.PT_BR)])
        self.assertFalse(window._language_note.winfo_manager())

    def test_choosing_another_interface_language_asks_for_a_restart_in_that_language(self):
        languages = FakeLanguages()
        window = self.shown(self.make_window(languages=languages.choices()))
        before = window._top.winfo_height()
        self.pick(window._ui_language_box, "English")
        self.assertEqual(languages.calls, [("ui", UILanguage.EN)])
        self.assertTrue(window._language_note.winfo_manager())
        self.assertEqual(window._language_note.cget("text"), RESTART_NOTE.en)
        self.root.update()
        self.assertGreater(window._top.winfo_height(), before)
        self.pick(window._ui_language_box, "日本語")
        self.assertEqual(window._language_note.cget("text"), RESTART_NOTE.ja)
        self.pick(window._ui_language_box, "简体中文")
        self.assertFalse(window._language_note.winfo_manager())

    def test_saved_interface_language_waiting_for_restart_is_announced_on_start(self):
        languages = FakeLanguages(UILanguage.ZH_HANT)
        window = self.shown(self.make_window(languages=languages.choices()))
        self.assertEqual(window._ui_language_box.get(), "繁體中文")
        self.assertEqual(window._language_note.cget("text"), RESTART_NOTE.zh_hant)

    def test_failed_save_restores_the_box_and_warns(self):
        languages = FakeLanguages()
        languages.accept = False
        window = self.shown(self.make_window(languages=languages.choices()))
        self.pick(window._target_language_box, "日本語")
        self.assertEqual(window._target_language_box.get(), "简体中文")
        self.assertEqual(window._language_note.cget("text"), "没能保存语言设置。")
        self.assertEqual(window._language_note.cget("fg"), ALERT)
        self.pick(window._ui_language_box, "English")
        self.assertEqual(window._ui_language_box.get(), "简体中文")
        self.assertEqual(window._language_note.cget("text"), "没能保存语言设置。")


class StylesSharedWithPanelTest(TkCase):
    def setUp(self):
        self.root = self.make_root()
        self.profile = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"OPENAI_API_KEY": "sk-panel-test",
                                                  "LOCALAPPDATA": str(self.profile / "Local")}))
        self.client = self.enterContext(httpx.Client(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"data": [{"id": "gpt-6-luna"}]}))))

    def make_panel(self):
        settings = SettingsStore(self.profile)
        settings.save(Settings(model_id="gpt-6-luna"))
        snapshot = ChatSnapshot(ChatTab(11, 1, 1), 0, 0, ())
        panel = Panel(self.root, self.client, CredentialStore(self.profile), settings,
                      ChatSource(lambda: snapshot))
        self.addCleanup(panel.jobs.executor.shutdown)
        return panel

    def make_window(self):
        return DesktopWindow(self.root, version="0.3.0",
                             controller=FakeController(BlockSection(BlockView.SEARCHING, None)),
                             presence=lambda: Presence.WAITING, run_key=None, executable=EXECUTABLE,
                             open_folder=lambda path: True, quit=lambda: None, icon=ICON,
                             run_in_background=run_now)

    def test_window_then_panel(self):
        window = self.make_window()
        panel = self.make_panel()
        self.assertTrue(window._style_images)
        self.assertIs(panel._images, window._style_images)

    def test_panel_then_window(self):
        panel = self.make_panel()
        window = self.make_window()
        self.assertTrue(panel._images)
        self.assertIs(window._style_images, panel._images)


if __name__ == "__main__":
    unittest.main()
