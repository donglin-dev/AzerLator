import threading
import time
import unittest
from pathlib import Path

from azerlator import tray
from azerlator.tray import MenuItem, TrayIcon, menu_items, tooltip

ICON = Path(__file__).resolve().parent.parent / "assets" / "icon" / "azerlator.ico"


def noop() -> None:
    return None


def make_items(version: str = "0.3.0"):
    return menu_items(version, open_window=noop, open_logs=noop, quit=noop)


class MenuItemsTest(unittest.TestCase):
    def test_labels_and_order(self):
        labels = [item.label for item in make_items()]
        self.assertEqual(
            labels,
            ["打开主窗口", "打开日志文件夹", "AzerLator 0.3.0", "退出 AzerLator"],
        )

    def test_only_first_item_is_default(self):
        self.assertEqual(
            [item.default for item in make_items()], [True, False, False, False]
        )

    def test_separators_before_version_and_quit(self):
        self.assertEqual(
            [item.separator_before for item in make_items()],
            [False, False, True, True],
        )

    def test_version_item_cannot_be_clicked(self):
        items = make_items()
        self.assertIsNone(items[2].action)
        for index in (0, 1, 3):
            self.assertIsNotNone(items[index].action)

    def test_actions_are_the_given_callbacks(self):
        def open_window() -> None:
            return None

        def open_logs() -> None:
            return None

        def quit_all() -> None:
            return None

        items = menu_items(
            "0.3.0", open_window=open_window, open_logs=open_logs, quit=quit_all
        )
        self.assertIs(items[0].action, open_window)
        self.assertIs(items[1].action, open_logs)
        self.assertIs(items[3].action, quit_all)

    def test_version_is_taken_from_argument(self):
        self.assertEqual(make_items("1.2.3")[2].label, "AzerLator 1.2.3")

    def test_player_text_avoids_banned_words(self):
        texts = [item.label for item in make_items()] + [tooltip("0.3.0")]
        for text in texts:
            self.assertNotIn("桌面程序", text)
            self.assertNotIn("插件", text)


class TooltipTest(unittest.TestCase):
    def test_tooltip_has_name_and_version(self):
        self.assertEqual(tooltip("0.3.0"), "AzerLator 0.3.0")


class NotificationActionTest(unittest.TestCase):
    def test_left_button_release_activates(self):
        self.assertEqual(tray.notification_action(tray.WM_LBUTTONUP), "activate")

    def test_double_click_message_itself_does_nothing(self):
        self.assertIsNone(tray.notification_action(tray.WM_LBUTTONDBLCLK))

    def test_right_button_release_opens_menu(self):
        self.assertEqual(tray.notification_action(tray.WM_RBUTTONUP), "menu")

    def test_other_mouse_messages_do_nothing(self):
        self.assertIsNone(tray.notification_action(0x0200))
        self.assertIsNone(tray.notification_action(tray.WM_LBUTTONDOWN))
        self.assertIsNone(tray.notification_action(tray.WM_RBUTTONDOWN))

    def test_only_low_word_is_read(self):
        self.assertEqual(
            tray.notification_action((0x1234 << 16) | tray.WM_LBUTTONUP), "activate"
        )


class ClickTrackerTest(unittest.TestCase):
    def feed(self, *messages):
        tracker = tray.ClickTracker()
        return [tracker.action(message) for message in messages]

    def test_single_click_activates_once(self):
        self.assertEqual(
            self.feed(tray.WM_LBUTTONDOWN, tray.WM_LBUTTONUP),
            [None, "activate"],
        )

    def test_double_click_activates_once(self):
        results = self.feed(
            tray.WM_LBUTTONDOWN,
            tray.WM_LBUTTONUP,
            tray.WM_LBUTTONDBLCLK,
            tray.WM_LBUTTONUP,
        )
        self.assertEqual(results.count("activate"), 1)

    def test_click_after_a_double_click_activates_again(self):
        results = self.feed(
            tray.WM_LBUTTONDOWN,
            tray.WM_LBUTTONUP,
            tray.WM_LBUTTONDBLCLK,
            tray.WM_LBUTTONUP,
            tray.WM_LBUTTONDOWN,
            tray.WM_LBUTTONUP,
        )
        self.assertEqual(results.count("activate"), 2)

    def test_lost_release_after_double_click_does_not_swallow_next_click(self):
        results = self.feed(
            tray.WM_LBUTTONDBLCLK, tray.WM_LBUTTONDOWN, tray.WM_LBUTTONUP
        )
        self.assertEqual(results, [None, None, "activate"])

    def test_right_click_still_opens_menu(self):
        self.assertEqual(self.feed(tray.WM_RBUTTONUP), ["menu"])


class MenuEntriesTest(unittest.TestCase):
    def setUp(self):
        self.entries = tray.menu_entries(make_items())

    def test_command_ids_start_at_one(self):
        self.assertEqual([entry.command_id for entry in self.entries], [1, 2, 3, 4])

    def test_labels_follow_items(self):
        self.assertEqual(
            [entry.label for entry in self.entries],
            ["打开主窗口", "打开日志文件夹", "AzerLator 0.3.0", "退出 AzerLator"],
        )

    def test_flags_gray_out_only_the_version(self):
        flags = [entry.flags for entry in self.entries]
        self.assertEqual(flags[0], tray.MF_STRING)
        self.assertEqual(flags[1], tray.MF_STRING)
        self.assertEqual(flags[2], tray.MF_STRING | tray.MF_GRAYED)
        self.assertEqual(flags[3], tray.MF_STRING)

    def test_separators_follow_items(self):
        self.assertEqual(
            [entry.separator_before for entry in self.entries],
            [False, False, True, True],
        )

    def test_default_command_is_first(self):
        self.assertEqual(tray.default_command_id(self.entries), 1)

    def test_no_default_command_when_none_marked(self):
        entries = tray.menu_entries((MenuItem("甲", noop),))
        self.assertIsNone(tray.default_command_id(entries))


class DispatchTest(unittest.TestCase):
    def setUp(self):
        self.posted = []
        self.calls = []
        items = menu_items(
            "0.3.0",
            open_window=lambda: self.calls.append("window"),
            open_logs=lambda: self.calls.append("logs"),
            quit=lambda: self.calls.append("quit"),
        )
        self.icon = TrayIcon(
            ICON,
            tooltip("0.3.0"),
            items,
            on_activate=lambda: self.calls.append("activate"),
            post=self.posted.append,
        )

    def run_posted(self):
        for callback in self.posted:
            callback()
        self.posted.clear()

    def test_activate_is_posted_not_run(self):
        self.icon.activate()
        self.assertEqual(self.calls, [])
        self.assertEqual(len(self.posted), 1)
        self.run_posted()
        self.assertEqual(self.calls, ["activate"])

    def test_commands_are_posted_not_run(self):
        self.icon.run_command(2)
        self.icon.run_command(4)
        self.assertEqual(self.calls, [])
        self.run_posted()
        self.assertEqual(self.calls, ["logs", "quit"])

    def test_default_command_opens_window(self):
        self.icon.run_command(1)
        self.run_posted()
        self.assertEqual(self.calls, ["window"])

    def test_disabled_and_unknown_commands_post_nothing(self):
        self.icon.run_command(0)
        self.icon.run_command(3)
        self.icon.run_command(99)
        self.assertEqual(self.posted, [])

    def test_stop_without_start_is_harmless(self):
        self.icon.stop()
        self.icon.stop()


class TrayIconSmokeTest(unittest.TestCase):
    def test_start_and_stop_real_icon(self):
        icon = TrayIcon(
            ICON,
            tooltip("0.3.0"),
            make_items(),
            on_activate=noop,
            post=lambda callback: None,
        )
        self.addCleanup(icon.stop)
        before = {thread.ident for thread in threading.enumerate()}
        icon.start()
        started = [
            thread for thread in threading.enumerate() if thread.ident not in before
        ]
        self.assertEqual(len(started), 1)
        self.assertTrue(started[0].is_alive())
        self.assertTrue(icon.visible)
        begin = time.monotonic()
        icon.stop()
        self.assertLess(time.monotonic() - begin, 1.0)
        self.assertFalse(started[0].is_alive())
        self.assertFalse(icon.visible)
        icon.stop()


class TrayIconStartupTest(unittest.TestCase):
    def make(self, icon_path):
        icon = TrayIcon(
            icon_path,
            tooltip("0.3.0"),
            make_items(),
            on_activate=noop,
            post=lambda callback: None,
        )
        self.addCleanup(icon.stop)
        return icon

    def test_missing_icon_file_raises_and_leaves_no_thread(self):
        icon = self.make(ICON.with_name("missing.ico"))
        with (
            self.assertLogs("azerlator.tray", level="ERROR"),
            self.assertRaises(RuntimeError),
        ):
            icon.start()
        names = [thread.name for thread in threading.enumerate()]
        self.assertNotIn("azerlator-tray", names)
        self.assertFalse(icon.visible)
        icon.stop()

    def test_failed_add_keeps_window_and_adds_after_taskbar_created(self):
        icon = self.make(ICON)
        calls = []
        add_results = [False, True]

        def fake_notify(command):
            calls.append(command)
            if command == tray.NIM_ADD:
                return add_results.pop(0)
            return True

        icon._shell_notify = fake_notify
        with self.assertLogs("azerlator.tray", level="WARNING"):
            icon.start()
        self.assertFalse(icon.visible)
        self.assertTrue(
            icon._apis[0].PostMessageW(icon._hwnd, icon._taskbar_created, 0, 0)
        )
        deadline = time.monotonic() + 2.0
        while not icon.visible and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(icon.visible)
        icon.stop()
        self.assertFalse(icon.visible)
        self.assertEqual(calls, [tray.NIM_ADD, tray.NIM_ADD, tray.NIM_DELETE])
