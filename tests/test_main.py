import sys
import threading
import tkinter as tk
import unittest
import uuid
from functools import partial
from pathlib import Path
from unittest.mock import MagicMock, patch

from azerlator import __main__ as entry
from azerlator import __version__, interface_text
from azerlator.block_presence import BlockReader
from azerlator.game_paste import WindowsGameWindow
from azerlator.languages import TargetLanguage, UILanguage
from azerlator.single_instance import acquire as real_acquire
from azerlator.tray import tooltip


class EntryTestCase(unittest.TestCase):
    def setUp(self):
        self.lock = MagicMock()
        self.acquire = self.stub("acquire", return_value=self.lock)
        self.request_quit = self.stub("request_quit", return_value=True)
        self.cleanup = self.stub("cleanup")
        self.cleanup.run.return_value = True
        self.configure_logging = self.stub("configure_logging")
        self.stub("finish_logging")
        self.stub("watch_tk")
        self.tk = self.stub("tk.Tk")
        self.root = self.tk.return_value
        self.http = self.stub("httpx.Client")
        self.capture = self.stub("WindowsCapture")
        self.panel = self.stub("Panel")
        self.controller = self.stub("BlockController")
        self.desktop = self.stub("DesktopWindow")
        self.tray = self.stub("TrayIcon")
        self.runtime = self.stub("runtime")
        self.runtime.is_frozen.return_value = False
        self.run_key = self.stub("WindowsRunKey")
        self.records = self.stub("InstallRecordStore")
        self.store = self.stub("SettingsStore")
        self.settle = self.stub("settle_languages", return_value=(UILanguage.ZH_HANS, TargetLanguage.ZH_HANS))
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)

    def stub(self, name, **options):
        return self.enterContext(patch(f"azerlator.__main__.{name}", **options))

    def during_mainloop(self, action):
        self.root.mainloop.side_effect = action

    def tray_items(self):
        return {item.label: item for item in self.tray.call_args.args[2]}

    def quit_entries(self):
        return {
            "tray": self.tray_items()["退出 AzerLator"].action,
            "desktop": self.desktop.call_args.kwargs["quit"],
            "panel": self.panel.call_args.kwargs["on_quit_request"],
        }


class ArgumentTests(EntryTestCase):
    def test_bad_argument_returns_2_without_windows(self):
        self.assertEqual(entry.main(["--bogus"]), 2)
        self.tk.assert_not_called()
        self.acquire.assert_not_called()

    def test_reads_sys_argv_when_argv_is_none(self):
        self.enterContext(patch.object(sys, "argv", ["azerlator", "--quit"]))
        self.assertEqual(entry.main(), 0)
        self.request_quit.assert_called_once_with()


class QuitTests(EntryTestCase):
    def test_quit_only_requests_quit(self):
        self.assertEqual(entry.main(["--quit"]), 0)
        self.request_quit.assert_called_once_with()
        self.acquire.assert_not_called()
        self.tk.assert_not_called()
        self.configure_logging.assert_not_called()

    def test_quit_timeout_returns_1(self):
        self.request_quit.return_value = False
        self.assertEqual(entry.main(["--quit"]), 1)

    def test_unexpected_error_while_requesting_quit_returns_1(self):
        self.request_quit.side_effect = RuntimeError("unexpected")
        with self.assertLogs("azerlator.main", "ERROR"):
            self.assertEqual(entry.main(["--quit"]), 1)
        self.configure_logging.assert_not_called()


class UninstallCleanupTests(EntryTestCase):
    def test_cleanup_with_delete_data_skips_lock_and_logging(self):
        self.assertEqual(entry.main(["--uninstall-cleanup", "--delete-data"]), 0)
        self.cleanup.run.assert_called_once_with(
            delete_data=True,
            run_key=self.run_key.return_value,
            records=self.records.return_value,
            data=self.runtime.data_directory.return_value,
        )
        self.acquire.assert_not_called()
        self.tk.assert_not_called()
        self.configure_logging.assert_not_called()
        self.request_quit.assert_not_called()

    def test_cleanup_keeps_data_without_delete_data(self):
        entry.main(["--uninstall-cleanup"])
        self.assertIs(self.cleanup.run.call_args.kwargs["delete_data"], False)

    def test_cleanup_failure_returns_1(self):
        self.cleanup.run.return_value = False
        self.assertEqual(entry.main(["--uninstall-cleanup"]), 1)

    def test_unexpected_error_during_cleanup_returns_1(self):
        self.cleanup.run.side_effect = RuntimeError("unexpected")
        with self.assertLogs("azerlator.main", "ERROR"):
            self.assertEqual(entry.main(["--uninstall-cleanup", "--delete-data"]), 1)
        self.configure_logging.assert_not_called()

    def test_cleanup_runs_while_another_instance_holds_the_lock(self):
        suffix = uuid.uuid4().hex
        names = {"mutex_name": f"Local\\AzerLatorTest.Instance.{suffix}",
                 "event_name": f"Local\\AzerLatorTest.Show.{suffix}",
                 "quit_event_name": f"Local\\AzerLatorTest.Quit.{suffix}"}
        holder = real_acquire(**names)
        self.assertIsNotNone(holder)
        self.addCleanup(holder.close)
        self.acquire.side_effect = partial(real_acquire, **names)
        self.assertEqual(entry.main(["--uninstall-cleanup"]), 0)
        self.cleanup.run.assert_called_once()
        self.acquire.assert_not_called()


class SecondInstanceTests(EntryTestCase):
    def test_second_instance_exits_before_creating_windows(self):
        self.acquire.return_value = None
        self.assertEqual(entry.main([]), 0)
        self.tk.assert_not_called()
        self.capture.assert_not_called()
        self.configure_logging.assert_not_called()
        self.desktop.assert_not_called()
        self.tray.assert_not_called()

    def test_second_instance_ignores_install_addon(self):
        self.acquire.return_value = None
        self.assertEqual(entry.main(["--install-addon"]), 0)
        self.tk.assert_not_called()
        self.controller.assert_not_called()


class StartupTests(EntryTestCase):
    def test_first_instance_passes_block_reader_and_lock_to_panel(self):
        self.assertEqual(entry.main([]), 0)
        options = self.panel.call_args.kwargs
        self.assertIsInstance(options["block_reader"], BlockReader)
        self.assertIs(options["instance"], self.lock)
        self.assertIs(options["game_window_factory"], WindowsGameWindow)
        self.http.assert_called_once_with(timeout=15.0, trust_env=False)

    def test_lock_is_left_for_the_system_to_release_after_the_main_loop(self):
        closed_during_mainloop = []
        self.during_mainloop(lambda: closed_during_mainloop.append(self.lock.close.called))
        self.assertEqual(entry.main([]), 0)
        self.assertEqual(closed_during_mainloop, [False])
        self.lock.close.assert_not_called()

    def test_lock_is_not_closed_when_the_main_loop_fails(self):
        self.root.mainloop.side_effect = RuntimeError("main loop failed")
        with self.assertLogs("azerlator.main", "ERROR"), self.assertRaises(RuntimeError):
            entry.main([])
        self.lock.close.assert_not_called()

    def test_shows_main_window_without_background(self):
        entry.main([])
        self.desktop.return_value.show.assert_called_once_with()
        self.tray.return_value.start.assert_called_once_with()
        self.root.mainloop.assert_called_once_with()

    def test_background_only_shows_tray(self):
        entry.main(["--background"])
        self.desktop.return_value.show.assert_not_called()
        self.tray.return_value.start.assert_called_once_with()

    def test_install_addon_enables_auto_install_before_showing(self):
        seen = []
        self.desktop.return_value.show.side_effect = lambda: seen.append(
            self.controller.return_value.auto_install
        )
        entry.main(["--install-addon"])
        self.assertEqual(seen, [True])

    def test_panel_is_created_before_desktop_window(self):
        order = []
        self.panel.side_effect = lambda *args, **kwargs: order.append("panel") or MagicMock()
        self.desktop.side_effect = lambda *args, **kwargs: order.append("desktop") or MagicMock()
        entry.main(["--background"])
        self.assertEqual(order, ["panel", "desktop"])

    def test_languages_are_settled_before_any_window_is_built(self):
        self.settle.return_value = (UILanguage.JA, TargetLanguage.KO)
        seen = []
        self.tk.side_effect = lambda: seen.append(interface_text.current()) or self.root
        entry.main([])
        self.settle.assert_called_once_with(self.store.return_value)
        self.assertEqual(seen, [UILanguage.JA])
        self.assertIs(self.panel.call_args.args[3], self.store.return_value)
        self.assertEqual(
            next(item.label for item in self.tray.call_args.args[2]), "メインウィンドウを開く",
        )

    def test_desktop_window_gets_language_choices_from_the_panel(self):
        entry.main([])
        choices = self.desktop.call_args.kwargs["languages"]
        panel = self.panel.return_value
        self.assertEqual(
            (choices.ui, choices.target, choices.choose_target),
            (panel.ui_language, panel.target_language, panel.choose_target_language),
        )

    def test_choosing_the_interface_language_also_writes_it_for_the_color_block(self):
        background = []
        with patch("azerlator.__main__.start_thread", background.append):
            entry.main([])
        choices = self.desktop.call_args.kwargs["languages"]
        panel = self.panel.return_value
        controller = self.controller.return_value
        controller.write_language.reset_mock()
        panel.choose_ui_language.return_value = True
        self.assertTrue(choices.choose_ui(UILanguage.JA))
        panel.choose_ui_language.assert_called_with(UILanguage.JA)
        background[-1]()
        controller.write_language.assert_called_once_with(UILanguage.JA)

    def test_startup_writes_the_interface_language_for_the_color_block(self):
        background = []
        with patch("azerlator.__main__.start_thread", background.append):
            entry.main([])
        self.assertEqual(self.controller.call_args.kwargs["language"], self.panel.return_value.ui_language)
        background[0]()
        self.controller.return_value.write_language.assert_called_once_with(UILanguage.ZH_HANS)

    def test_desktop_window_wiring(self):
        entry.main([])
        options = self.desktop.call_args.kwargs
        self.assertIs(self.desktop.call_args.args[0], self.root)
        self.assertEqual(options["version"], __version__)
        self.assertIs(options["controller"], self.controller.return_value)
        self.assertIs(options["presence"], self.panel.return_value.presence)
        self.assertIsNone(options["run_key"])
        self.assertEqual(options["executable"], Path(sys.executable))
        self.assertIs(options["open_folder"], self.runtime.open_folder)
        self.assertIs(options["icon"], self.runtime.icon_path.return_value)

    def test_frozen_build_uses_windows_run_key(self):
        self.runtime.is_frozen.return_value = True
        entry.main([])
        self.assertIs(self.desktop.call_args.kwargs["run_key"], self.run_key.return_value)

    def test_tray_wiring(self):
        entry.main(["--background"])
        icon, text, items = self.tray.call_args.args
        self.assertIs(icon, self.runtime.icon_path.return_value)
        self.assertEqual(text, tooltip(__version__))
        self.assertIn(f"AzerLator {__version__}", [item.label for item in items])
        options = self.tray.call_args.kwargs
        show = self.desktop.return_value.show
        options["on_activate"]()
        self.tray_items()["打开主窗口"].action()
        self.assertEqual(show.call_count, 2)

    def test_panel_show_request_opens_main_window(self):
        entry.main(["--background"])
        self.panel.call_args.kwargs["on_show_request"]()
        self.desktop.return_value.show.assert_called_once_with()

    def test_panel_service_request_opens_the_service_section_of_the_main_window(self):
        entry.main([])
        self.panel.call_args.kwargs["on_service_request"]()
        self.desktop.return_value.show_service.assert_called_once_with()

    def test_desktop_window_edits_the_service_the_panel_uses(self):
        entry.main([])
        self.assertIs(self.desktop.call_args.kwargs["service"], self.panel.return_value.service)

    def test_panel_usage_request_opens_the_usage_section_of_the_main_window(self):
        entry.main([])
        self.panel.call_args.kwargs["on_usage_request"]()
        self.desktop.return_value.show_usage.assert_called_once_with()

    def test_desktop_window_edits_the_limit_and_style_the_panel_uses(self):
        entry.main([])
        options = self.desktop.call_args.kwargs
        self.assertIs(options["usage"], self.panel.return_value.usage)
        self.assertIs(options["style"], self.panel.return_value.style)

    def test_open_logs_uses_the_shared_log_folder_opener(self):
        entry.main(["--background"])
        self.tray_items()["打开日志文件夹"].action()
        self.runtime.open_log_folder.assert_called_once_with(self.runtime.open_folder)
        self.runtime.open_folder.assert_not_called()

    def test_block_controller_wiring(self):
        game_directory = self.stub("game_directory")
        running = self.stub("running_game_executable", return_value=None)
        entry.main(["--background"])
        options = self.controller.call_args.kwargs
        self.assertIs(options["records"], self.records.return_value)
        self.assertIs(options["source"], self.runtime.bundled_addon_directory.return_value)
        self.assertIs(options["find"](), game_directory.find.return_value)
        game_directory.find.assert_called_once_with(running_game=running)
        self.assertFalse(options["game_running"]())
        running.return_value = Path("D:/Games/World of Warcraft/_forever_/Wow.exe")
        self.assertTrue(options["game_running"]())

    def test_tray_start_failure_keeps_running_and_shows_window(self):
        self.tray.return_value.start.side_effect = RuntimeError("Could not start the tray icon")
        with self.assertLogs("azerlator.main", "WARNING"):
            self.assertEqual(entry.main(["--background"]), 0)
        self.root.mainloop.assert_called_once_with()
        self.desktop.return_value.show.assert_called_once_with()


class PostTests(EntryTestCase):
    def posted_runner(self):
        polls = [call.args for call in self.root.after.call_args_list if call.args[0] == entry.POST_POLL_MS]
        self.assertTrue(polls)
        return polls[-1][1]

    def test_polling_starts_before_the_main_loop(self):
        def check():
            self.assertTrue(
                any(call.args[0] == entry.POST_POLL_MS for call in self.root.after.call_args_list)
            )

        self.during_mainloop(check)
        entry.main(["--background"])
        self.root.mainloop.assert_called_once_with()

    def test_post_from_another_thread_does_not_touch_tk(self):
        action = MagicMock()

        def post_from_thread():
            self.root.reset_mock()
            worker = threading.Thread(target=self.tray.call_args.kwargs["post"], args=(action,))
            worker.start()
            worker.join()
            self.assertEqual(self.root.method_calls, [])
            action.assert_not_called()

        self.during_mainloop(post_from_thread)
        entry.main(["--background"])

    def test_poll_on_the_main_thread_runs_posted_callbacks_in_order(self):
        order = []

        def post_and_poll():
            post = self.tray.call_args.kwargs["post"]
            post(lambda: order.append("first"))
            post(lambda: order.append("second"))
            self.assertEqual(order, [])
            runner = self.posted_runner()
            runner()
            self.assertEqual(order, ["first", "second"])
            self.assertEqual(self.root.after.call_args.args, (entry.POST_POLL_MS, runner))

        self.during_mainloop(post_and_poll)
        entry.main(["--background"])

    def test_failing_callback_is_logged_and_the_rest_still_run(self):
        later = MagicMock()

        def post_and_poll():
            post = self.tray.call_args.kwargs["post"]
            post(MagicMock(side_effect=RuntimeError("callback failed")))
            post(later)
            with self.assertLogs("azerlator.main", "ERROR"):
                self.posted_runner()()
            later.assert_called_once_with()

        self.during_mainloop(post_and_poll)
        entry.main(["--background"])

    def test_callbacks_are_dropped_once_quit_started(self):
        queued_before = MagicMock()
        posted_after = MagicMock()

        def post_quit_poll():
            post = self.tray.call_args.kwargs["post"]
            runner = self.posted_runner()
            post(queued_before)
            self.quit_entries()["tray"]()
            post(posted_after)
            self.root.after.reset_mock()
            runner()
            self.root.after.assert_not_called()

        self.during_mainloop(post_quit_poll)
        entry.main([])
        queued_before.assert_not_called()
        posted_after.assert_not_called()

    def test_quit_posted_from_the_tray_stops_the_remaining_callbacks(self):
        later = MagicMock()

        def post_quit_then_more():
            post = self.tray.call_args.kwargs["post"]
            post(self.quit_entries()["tray"])
            post(later)
            self.posted_runner()()

        self.during_mainloop(post_quit_then_more)
        entry.main([])
        self.tray.return_value.stop.assert_called_once_with()
        later.assert_not_called()

    def test_poll_reschedule_on_a_destroyed_root_is_ignored(self):
        def poll_with_root_gone():
            runner = self.posted_runner()
            for error in (RuntimeError("main thread is not in main loop"), tk.TclError("destroyed")):
                self.root.after.side_effect = error
                runner()
            self.root.after.side_effect = None

        self.during_mainloop(poll_with_root_gone)
        entry.main(["--background"])


class QuitEntryTests(EntryTestCase):
    def immediate_calls(self):
        return [call.args for call in self.root.after.call_args_list if call.args[0] == 0]

    def run_queued(self):
        for _, action in self.immediate_calls():
            action()

    def check_entry(self, name):
        counts = {}

        def run_quit_twice():
            quit_now = self.quit_entries()[name]
            quit_now()
            quit_now()
            self.run_queued()
            counts["stop"] = self.tray.return_value.stop.call_count
            counts["shutdown"] = self.panel.return_value.shutdown.call_count

        self.during_mainloop(run_quit_twice)
        entry.main([])
        self.assertEqual(counts, {"stop": 1, "shutdown": 1})
        self.tray.return_value.stop.assert_called_once_with()
        self.panel.return_value.shutdown.assert_called_once_with()

    def test_tray_menu_quit(self):
        self.check_entry("tray")

    def test_desktop_quit_button(self):
        self.check_entry("desktop")

    def test_panel_quit_request(self):
        self.check_entry("panel")

    def test_panel_quit_request_waits_for_the_current_callback(self):
        seen = {}

        def request_from_panel():
            self.quit_entries()["panel"]()
            seen["shutdown"] = self.panel.return_value.shutdown.call_count
            seen["stop"] = self.tray.return_value.stop.call_count
            seen["queued"] = len(self.immediate_calls())
            self.run_queued()

        self.during_mainloop(request_from_panel)
        entry.main([])
        self.assertEqual(seen, {"shutdown": 0, "stop": 0, "queued": 1})
        self.panel.return_value.shutdown.assert_called_once_with()
        self.tray.return_value.stop.assert_called_once_with()

    def test_failed_shutdown_still_destroys_root(self):
        self.panel.return_value.shutdown.side_effect = RuntimeError("shutdown failed")

        def quit_from_tray():
            self.quit_entries()["tray"]()

        self.during_mainloop(quit_from_tray)
        with self.assertLogs("azerlator.main", "ERROR"):
            self.assertEqual(entry.main([]), 0)
        self.root.destroy.assert_called_once_with()

    def test_root_already_destroyed_after_failed_shutdown_is_ignored(self):
        self.panel.return_value.shutdown.side_effect = RuntimeError("shutdown failed")
        self.root.destroy.side_effect = tk.TclError("application has been destroyed")

        def quit_from_tray():
            self.quit_entries()["tray"]()

        self.during_mainloop(quit_from_tray)
        with self.assertLogs("azerlator.main", "ERROR"):
            self.assertEqual(entry.main([]), 0)

    def test_entries_share_one_quit(self):
        def quit_from_everywhere():
            for quit_now in self.quit_entries().values():
                quit_now()
            self.run_queued()

        self.during_mainloop(quit_from_everywhere)
        entry.main([])
        self.tray.return_value.stop.assert_called_once_with()
        self.panel.return_value.shutdown.assert_called_once_with()

    def test_tray_stops_when_mainloop_ends_without_quit(self):
        entry.main([])
        self.tray.return_value.stop.assert_called_once_with()
        self.panel.return_value.shutdown.assert_not_called()
