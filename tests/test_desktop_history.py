import csv
import time
import unittest
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tk_case import TkCase

from azerlingo import desktop_window
from azerlingo.block_presence import Presence
from azerlingo.desktop_history import HistoryAccess
from azerlingo.desktop_state import (
    BlockSection,
    BlockView,
    history_lines,
)
from azerlingo.desktop_text import text as words
from azerlingo.desktop_window import DesktopWindow
from azerlingo.history import CHAT, REPLY, HistoryRecord, HistoryStore
from azerlingo.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "assets" / "icon" / "azerlingo.ico"
EXECUTABLE = Path(r"C:\Program Files\AzerLingo\AzerLingo.exe")
ROOMY_HEIGHT = 4000


def local(year, month, day, hour=12, minute=0, second=0):
    return datetime(year, month, day, hour, minute, second).astimezone()


def chat(time, original="WTS boost", translation="出售代练", *, channel="trade", sender="Seller-Realm",
         channel_name=""):
    return HistoryRecord(time, CHAT, channel, channel_name, sender, original, translation)


class StillController:
    def __init__(self):
        self.section = BlockSection(BlockView.NOT_FOUND, None)
        self.auto_install = False

    def is_fixed_drive(self, _letter):
        return True

    def refresh(self):
        return self.section

    install = recheck = refresh

    def choose(self, _chosen):
        return self.section


class SavedSettings:
    def __init__(self):
        self.settings = Settings()
        self.changes = []
        self.fail = False

    def change(self, **changes):
        self.changes.append(changes)
        if self.fail:
            return False
        self.settings = replace(self.settings, **changes)
        return True


class Dialogs:
    def __init__(self):
        self.confirm_answers = []
        self.confirms = []
        self.confirm_options = []
        self.save_answer = ""
        self.saves = []

    def confirm(self, title, message, **options):
        self.confirms.append((title, message))
        self.confirm_options.append(options)
        return self.confirm_answers.pop(0)

    def ask_save(self, **options):
        self.saves.append(options)
        return self.save_answer


class DesktopHistoryCase(TkCase):
    def setUp(self):
        self.root = self.make_root()
        self.enterContext(patch.object(desktop_window, "MAX_HEIGHT", ROOMY_HEIGHT))
        self.data = Path(self.enterContext(TemporaryDirectory()))
        self.store = HistoryStore(self.data)
        self.saved = SavedSettings()
        self.dialogs = Dialogs()
        self.today = date(2026, 11, 29)
        self.window = DesktopWindow(
            self.root, version="0.0.0", controller=StillController(), presence=lambda: Presence.WAITING,
            run_key=None, executable=EXECUTABLE, open_folder=lambda _path: False, quit=lambda: None, icon=ICON,
            ask_directory=lambda **_options: "", run_in_background=lambda work: work(),
            history=HistoryAccess(self.store, lambda: self.saved.settings, self.saved.change),
            history_dialogs=(self.dialogs.confirm, self.dialogs.ask_save),
            today=lambda: self.today,
        )
        self.section = self.window.history_section

    def show(self):
        self.window.show()
        self.pump()

    def pump(self, seconds=0.15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def wait_until(self, condition):
        deadline = time.monotonic() + 3
        while not condition() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertTrue(condition())

    def enabled(self, widget):
        return not widget.instate(["disabled"])

    def fill(self):
        self.store.append(chat(local(2026, 11, 27, 9, 0, 0), "lfm", "找人", channel="channel",
                               sender="Moon-Realm", channel_name="LookingForGroup"))
        self.store.append(chat(local(2026, 11, 29, 20, 2, 11)))
        self.store.append(HistoryRecord(local(2026, 11, 29, 20, 4, 5), REPLY, "", "", "", "好的，我跟着你",
                                        "ok, following you"))


class HistorySectionTests(DesktopHistoryCase):
    def test_section_sits_between_the_block_section_and_autostart(self):
        self.show()
        frame = self.section.frame
        self.assertTrue(frame.winfo_ismapped())
        self.assertGreater(frame.winfo_rooty(), self.window._block_section.winfo_rooty())
        self.assertLess(frame.winfo_rooty(), self.window._autostart_part.winfo_rooty())
        self.assertEqual(self.section.heading.cget("text"), words.HISTORY_HEADING)
        self.assertEqual(self.window._top.winfo_height(), self.window._frame.winfo_reqheight())

    def test_saving_is_off_and_dependent_controls_are_disabled_at_first(self):
        self.show()
        self.assertFalse(self.section.save_on.get())
        self.assertFalse(self.section.whispers_on.get())
        self.assertEqual(self.section.retention.get(), "30 天")
        self.assertEqual(tuple(self.section.retention.cget("values")), ("7 天", "30 天", "90 天"))
        self.assertFalse(self.enabled(self.section.whispers_switch))
        self.assertFalse(self.enabled(self.section.retention))
        for button in (self.section.view_button, self.section.export_button, self.section.clear_button):
            self.assertFalse(self.enabled(button))

    def test_turning_saving_on_stores_it_and_enables_the_other_controls(self):
        self.show()
        self.section.save_switch.invoke()
        self.assertEqual(self.saved.changes, [{"save_history": True}])
        self.assertTrue(self.enabled(self.section.whispers_switch))
        self.assertTrue(self.enabled(self.section.retention))
        self.section.whispers_switch.invoke()
        self.assertEqual(self.saved.changes[-1], {"history_whispers": True})
        self.section.retention.set("7 天")
        self.section.retention.event_generate("<<ComboboxSelected>>")
        self.pump()
        self.assertEqual(self.saved.changes[-1], {"history_days": 7})

    def test_setting_that_cannot_be_stored_is_reverted_with_a_note(self):
        self.show()
        self.saved.fail = True
        self.section.save_switch.invoke()
        self.assertFalse(self.section.save_on.get())
        self.assertEqual(self.section.result.cget("text"), words.SETTING_UNSAVED)
        self.assertFalse(self.enabled(self.section.whispers_switch))
        self.assertEqual(self.window._top.winfo_height(), self.window._frame.winfo_reqheight())

    def test_section_shows_stored_settings_each_time_the_window_appears(self):
        self.saved.settings = Settings(save_history=True, history_whispers=True, history_days=90)
        self.show()
        self.assertTrue(self.section.save_on.get())
        self.assertTrue(self.section.whispers_on.get())
        self.assertEqual(self.section.retention.get(), "90 天")
        self.window.hide()
        self.saved.settings = Settings()
        self.show()
        self.assertFalse(self.section.save_on.get())

    def test_buttons_follow_whether_any_history_exists(self):
        self.show()
        self.fill()
        self.section.refresh()
        for button in (self.section.view_button, self.section.export_button, self.section.clear_button):
            self.assertTrue(self.enabled(button))

    def test_export_warns_first_and_stops_when_declined(self):
        self.fill()
        self.show()
        self.dialogs.confirm_answers = [False]
        self.section.export_button.invoke()
        self.assertEqual(len(self.dialogs.confirms), 1)
        self.assertEqual(self.dialogs.confirms[0][1], words.HISTORY_EXPORT_WARNING)
        self.assertIn("其他玩家的聊天", words.HISTORY_EXPORT_WARNING)
        self.assertEqual(self.dialogs.saves, [])

    def test_export_stops_when_no_file_is_chosen(self):
        self.fill()
        self.show()
        self.dialogs.confirm_answers = [True]
        self.section.export_button.invoke()
        self.assertEqual(self.dialogs.saves[0]["initialfile"], "AzerLingo 翻译历史 2026-11-29.csv")
        self.assertEqual(self.dialogs.saves[0]["defaultextension"], ".csv")
        self.assertEqual(list(self.data.glob("*.csv")), [])
        self.assertEqual(self.section.result.cget("text"), "")

    def test_export_writes_the_chosen_file_and_reports_the_count(self):
        self.fill()
        self.show()
        target = self.data / "out.csv"
        self.dialogs.confirm_answers = [True]
        self.dialogs.save_answer = str(target)
        self.section.export_button.invoke()
        self.wait_until(lambda: self.section.result.cget("text") == "已导出 3 条。")
        with target.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(rows[0], ["时间", "频道", "玩家名", "原文", "译文"])
        self.assertEqual(rows[3], ["2026-11-29 20:04:05", "我的回复", "", "好的，我跟着你", "ok, following you"])
        self.assertTrue(self.enabled(self.section.export_button))

    def test_export_failure_is_reported(self):
        self.fill()
        self.show()
        self.dialogs.confirm_answers = [True]
        self.dialogs.save_answer = str(self.data / "missing" / "out.csv")
        self.section.export_button.invoke()
        self.wait_until(lambda: self.section.result.cget("text") == words.HISTORY_EXPORT_FAILED)

    def test_clear_asks_first_and_keeps_history_when_declined(self):
        self.fill()
        self.show()
        self.dialogs.confirm_answers = [False]
        self.section.clear_button.invoke()
        self.assertEqual(self.dialogs.confirms[0][1], words.HISTORY_CLEAR_QUESTION)
        self.assertEqual(len(self.store.days()), 2)

    def test_clear_confirmation_defaults_to_cancel(self):
        self.fill()
        self.show()
        self.dialogs.confirm_answers = [False]
        self.section.clear_button.invoke()
        self.assertEqual(self.dialogs.confirm_options[0]["default"], "cancel")

    def test_export_warning_keeps_its_default_button(self):
        self.fill()
        self.show()
        self.dialogs.confirm_answers = [False]
        self.section.export_button.invoke()
        self.assertNotIn("default", self.dialogs.confirm_options[0])

    def test_clear_removes_history_and_disables_the_buttons(self):
        self.fill()
        self.show()
        self.dialogs.confirm_answers = [True]
        self.section.clear_button.invoke()
        self.assertEqual(self.store.days(), [])
        self.assertEqual(self.section.result.cget("text"), words.HISTORY_CLEARED)
        for button in (self.section.view_button, self.section.export_button, self.section.clear_button):
            self.assertFalse(self.enabled(button))

    def test_clear_failure_is_reported(self):
        self.fill()
        self.show()
        self.dialogs.confirm_answers = [True]
        with self.store.path(date(2026, 11, 27)).open("rb"):
            self.section.clear_button.invoke()
        self.assertEqual(self.section.result.cget("text"), words.HISTORY_CLEAR_FAILED)
        self.assertTrue(self.enabled(self.section.clear_button))


class HistoryWindowTests(DesktopHistoryCase):
    def open(self):
        self.show()
        self.section.view_button.invoke()
        viewer = self.section.viewer
        self.wait_until(lambda: not viewer.loading)
        return viewer

    def text(self, viewer):
        return viewer.listing.get("1.0", "end-1c").splitlines()

    def test_viewer_opens_on_the_latest_day(self):
        self.fill()
        viewer = self.open()
        self.assertEqual(viewer.window.title(), words.HISTORY_WINDOW_TITLE)
        self.assertTrue(viewer.window.winfo_viewable())
        self.assertEqual(viewer.day_label.cget("text"), "2026-11-29（共 2 条）")
        self.assertEqual(self.text(viewer), [
            "20:02:11  [交易] Seller-Realm：出售代练", "WTS boost",
            "20:04:05  [我的回复] 好的，我跟着你", "ok, following you",
        ])
        self.assertEqual(viewer.listing.cget("state"), "disabled")
        self.assertTrue(self.enabled(viewer.previous_button))
        self.assertFalse(self.enabled(viewer.next_button))

    def test_viewer_moves_between_days_that_have_history(self):
        self.fill()
        viewer = self.open()
        viewer.previous_button.invoke()
        self.wait_until(lambda: not viewer.loading)
        self.assertEqual(viewer.day_label.cget("text"), "2026-11-27（共 1 条）")
        self.assertEqual(self.text(viewer), ["09:00:00  [LookingForGroup] Moon-Realm：找人", "lfm"])
        self.assertFalse(self.enabled(viewer.previous_button))
        self.assertTrue(self.enabled(viewer.next_button))
        viewer.next_button.invoke()
        self.wait_until(lambda: not viewer.loading)
        self.assertEqual(viewer.day_label.cget("text"), "2026-11-29（共 2 条）")

    def test_viewer_reports_lines_it_cannot_read(self):
        self.fill()
        with self.store.path(date(2026, 11, 29)).open("ab") as handle:
            handle.write(b"broken\n")
        viewer = self.open()
        self.assertEqual(viewer.day_label.cget("text"), "2026-11-29（共 2 条，有 1 条读不出）")

    def test_view_button_reuses_the_open_viewer_and_reads_again(self):
        self.fill()
        viewer = self.open()
        self.store.append(chat(local(2026, 11, 29, 21, 0, 0), "gg", "打得好", channel="party", sender="Tank"))
        self.section.view_button.invoke()
        self.assertIs(self.section.viewer, viewer)
        self.wait_until(lambda: viewer.day_label.cget("text") == "2026-11-29（共 3 条）")
        self.assertEqual(self.text(viewer)[-2:], ["21:00:00  [小队] Tank：打得好", "gg"])

    def test_closing_the_viewer_lets_it_open_again(self):
        self.fill()
        viewer = self.open()
        viewer.window.destroy()
        self.pump()
        again = self.open()
        self.assertIsNot(again, viewer)
        self.assertTrue(again.window.winfo_exists())

    def test_clearing_empties_the_open_viewer(self):
        self.fill()
        viewer = self.open()
        self.dialogs.confirm_answers = [True]
        self.section.clear_button.invoke()
        self.wait_until(lambda: not viewer.loading)
        self.assertEqual(viewer.day_label.cget("text"), words.HISTORY_EMPTY)
        self.assertEqual(self.text(viewer), [])
        self.assertFalse(self.enabled(viewer.previous_button))
        self.assertFalse(self.enabled(viewer.next_button))

    def test_hiding_the_main_window_keeps_the_viewer(self):
        self.fill()
        viewer = self.open()
        self.window.hide()
        self.pump()
        self.assertTrue(viewer.window.winfo_exists())


class HistoryLineTests(unittest.TestCase):
    def test_chat_shows_translation_then_original(self):
        self.assertEqual(history_lines(chat(local(2026, 11, 29, 20, 2, 11))),
                         ("20:02:11  [交易] Seller-Realm：出售代练", "WTS boost"))

    def test_same_text_is_shown_once(self):
        self.assertEqual(history_lines(chat(local(2026, 11, 29, 20, 2, 11), "你好", " 你好 ")),
                         ("20:02:11  [交易] Seller-Realm： 你好 ", None))

    def test_reply_shows_draft_then_english(self):
        record = HistoryRecord(local(2026, 11, 29, 20, 4, 5), REPLY, "", "", "", "好的", "ok")
        self.assertEqual(history_lines(record), ("20:04:05  [我的回复] 好的", "ok"))


if __name__ == "__main__":
    unittest.main()
