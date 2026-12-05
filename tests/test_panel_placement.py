import tkinter as tk
from ctypes import windll, wintypes
from time import monotonic
from tkinter import ttk
from unittest.mock import Mock, patch

from panel_case import WS_EX_NOACTIVATE, PanelCase

from azerlingo.block_presence import Presence
from azerlingo.openai_client import StreamInterrupted
from azerlingo.panel_state import View
from azerlingo.settings import Settings, SettingsStore
from azerlingo.theme import ALERT
from azerlingo.window_activation import show_without_activation
from azerlingo.window_placement import WindowBounds, screens


class PanelPlacementTests(PanelCase):
    def saved_window(self):
        return SettingsStore(self.profile).load().window

    def test_closing_and_restarting_restores_position_and_size(self):
        target = self.primary_target()
        self.show_at(target)
        self.panel.shutdown()
        self.assertEqual(self.saved_window(), target)
        self.reopen()
        self.wait_until(lambda: self.window_bounds() == target)
        header = self.panel.header.window
        self.wait_until(lambda: (header.winfo_x(), header.winfo_y(), header.winfo_width())
                        == (target.x, target.y, target.width))
        self.assertEqual(SettingsStore(self.profile).load().model_id, "gpt-6-luna")

    def test_drag_end_saves_new_position(self):
        start = self.primary_target()
        self.show_at(start)
        self.drag(self.header_control("fleur"), 60, 25)
        moved = WindowBounds(start.x + 60, start.y + 25, start.width, start.height)
        self.assertEqual(self.window_bounds(), moved)
        self.assertEqual(self.saved_window(), moved)

    def test_resize_end_saves_new_size(self):
        start = self.primary_target()
        self.show_at(start)
        self.drag(self.header_control("size_nw_se"), 70, 40)
        resized = WindowBounds(start.x, start.y, start.width + 70, start.height + 40)
        self.assertEqual(self.window_bounds(), resized)
        self.assertEqual(self.saved_window(), resized)

    def test_saved_window_outside_every_monitor_opens_inside_primary_work_area(self):
        SettingsStore(self.profile).save(Settings(model_id="gpt-6-luna",
                                                  window=WindowBounds(-100000, -100000, 560, 420)))
        self.reopen()
        area = screens()[0].work
        bounds = self.window_bounds()
        self.assertEqual((bounds.width, bounds.height), (560, 420))
        self.assertTrue(area.x <= bounds.x and bounds.x + bounds.width <= area.x + area.width, bounds)
        self.assertTrue(area.y <= bounds.y and bounds.y + bounds.height <= area.y + area.height, bounds)

    def test_saving_window_keeps_current_error_message(self):
        self.panel.state.record_error(StreamInterrupted("连接中断"))
        self.show_at(self.primary_target())
        self.drag(self.header_control("fleur"), 10, 10)
        self.assertEqual(self.panel.state.error, "连接中断")

    def test_close_does_not_overwrite_damaged_settings(self):
        store = SettingsStore(self.profile)
        store.path.write_text('{"model_id": "gpt-6-luna", "style_prompt": "长提示词",}', encoding="utf-8")
        damaged = store.path.read_text(encoding="utf-8")
        self.reopen()
        self.drag(self.header_control("fleur"), 30, 20)
        self.panel.shutdown()
        self.assertEqual(store.path.read_text(encoding="utf-8"), damaged)

    def test_close_does_not_overwrite_settings_unreadable_at_start(self):
        store = SettingsStore(self.profile)
        store.save(Settings(model_id="gpt-6-luna", style_prompt="长提示词"))
        saved = store.path.read_text(encoding="utf-8")
        with patch.object(SettingsStore, "load_checked", side_effect=OSError("locked")):
            self.reopen()
        self.drag(self.header_control("fleur"), 30, 20)
        self.panel.shutdown()
        self.assertEqual(store.path.read_text(encoding="utf-8"), saved)

    def test_window_is_saved_again_after_user_saves_settings(self):
        store = SettingsStore(self.profile)
        store.path.write_text("{", encoding="utf-8")
        self.reopen()
        self.panel.settings_page.original.set(False)
        self.panel.settings_page.toggle_original()
        self.drag(self.header_control("fleur"), 30, 20)
        self.assertEqual(self.saved_window(), self.window_bounds())

    def test_starts_hidden_until_block_appears(self):
        target = self.primary_target()
        self.save_window(target)
        self.open_with_blocks("missing")
        self.stays(self.panel_hidden, 0.7)
        self.assertTrue(self.block_prefers)
        self.set_block("ok")
        self.wait_until(self.panel_shown)
        self.assertEqual(self.window_bounds(), target)

    def test_hides_after_one_second_and_keeps_state(self):
        self.save_window(self.primary_target())
        self.open_with_blocks("ok")
        self.wait_until(self.panel_shown)
        self.wait_until(lambda: self.panel.jobs.ready())
        self.start_live()
        channels = self.panel.state.settings.live_channels
        self.hold("Anyone selling bags near the bank?")
        self.add_messages(("Moon", "Anyone selling bags near the bank?"))
        self.wait_until(lambda: "Anyone selling bags near the bank?" in self.sent)
        self.panel.header.channel_button.invoke()
        self.root.update()
        self.set_block("missing")
        started = monotonic()
        self.wait_until(self.panel_hidden)
        self.assertGreaterEqual(monotonic() - started, 0.9)
        self.gates["Anyone selling bags near the bank?"].set()
        self.stays(self.panel_hidden, 0.3)
        self.set_block("ok")
        self.wait_until(self.panel_shown)
        self.assertTrue(self.panel.state.live_enabled)
        self.assertEqual(self.panel.state.settings.live_channels, channels)
        self.wait_until(lambda: any("收到。" in line for line in self.lines()))

    def test_background_keeps_panel(self):
        self.open_with_blocks("ok")
        self.wait_until(self.panel_shown)
        self.set_block("background")
        self.stays(self.panel_shown, 1.5)

    def test_game_window_does_not_hide_panel_while_an_own_window_is_in_front(self):
        target = self.primary_target()
        self.save_window(target)
        self.open_with_blocks("ok")
        self.wait_until(self.panel_shown)
        overlapping = (WindowBounds(0, 0, target.x + 700, target.y + 500),)
        self.set_block("ok", windows=overlapping, game_in_front=False)
        self.stays(self.panel_shown, 0.8)
        self.set_block("ok", windows=overlapping)
        self.wait_until(self.panel_hidden)

    def test_dragging_over_block_does_not_hide(self):
        self.save_window(self.primary_target())
        self.open_with_blocks("ok")
        self.wait_until(self.panel_shown)
        handle = self.header_control("fleur")
        x, y = handle.winfo_rootx() + 5, handle.winfo_rooty() + 5
        handle.event_generate("<ButtonPress-1>", x=5, y=5, rootx=x, rooty=y)
        self.set_block("missing")
        self.stays(self.panel_shown, 1.5)
        handle.event_generate("<ButtonRelease-1>", x=5, y=5, rootx=x, rooty=y)
        self.wait_until(self.panel_hidden)

    def test_dragging_over_game_window_does_not_hide(self):
        target = self.primary_target()
        self.save_window(target)
        self.open_with_blocks("ok")
        self.wait_until(self.panel_shown)
        handle = self.header_control("fleur")
        x, y = handle.winfo_rootx() + 5, handle.winfo_rooty() + 5
        handle.event_generate("<ButtonPress-1>", x=5, y=5, rootx=x, rooty=y)
        self.set_block("ok", windows=(WindowBounds(0, 0, target.x + 700, target.y + 500),))
        self.stays(self.panel_shown, 0.8)
        handle.event_generate("<ButtonRelease-1>", x=5, y=5, rootx=x, rooty=y)
        self.wait_until(self.panel_hidden)

    def test_moves_off_block_zone(self):
        area = screens()[0].work
        target = WindowBounds(area.x + 40, area.y + 300, 560, 420)
        zone = WindowBounds(area.x + 300, area.y + 650, 214, 142)
        above = WindowBounds(target.x, zone.y - target.height, target.width, target.height)
        self.save_window(target)
        self.open_with_blocks("ok", zones=(zone,))
        self.wait_until(lambda: self.panel_shown() and self.window_bounds() == above)
        self.assertEqual(self.saved_window(), above)
        self.drag(self.header_control("fleur"), 0, 200)
        self.wait_until(lambda: self.window_bounds() == above and self.saved_window() == above)

    def test_legacy_plugin_hint(self):
        self.open_with_blocks("legacy")
        self.wait_until(self.panel_shown)
        self.wait_until(lambda: self.panel.jobs.ready())
        self.wait_until(lambda: self.panel._status.get() == "游戏里的色块是旧版本，请在 AzerLingo 的窗口里更新色块")
        self.panel.settings_page.live_button.invoke()
        self.add_messages(("Moon", "Anyone selling bags near the bank?"))
        self.stays(lambda: not self.sent, 0.8)

    def test_newer_plugin_hint(self):
        self.open_with_blocks("newer")
        self.wait_until(self.panel_shown)
        self.wait_until(lambda: self.panel.jobs.ready())
        self.wait_until(lambda: self.panel._status.get() == "游戏里的色块比这个程序新，请运行新版的 AzerLingo 安装程序")
        self.assertEqual(str(self.panel._status_label.cget("foreground")).upper(), ALERT)
        self.panel.settings_page.live_button.invoke()
        self.add_messages(("Moon", "Anyone selling bags near the bank?"))
        self.stays(lambda: not self.sent, 0.8)

    def test_show_does_not_activate(self):
        user = windll.user32
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetActiveWindow.restype = wintypes.HWND
        forced = self.enterContext(patch.object(tk.Misc, "focus_force", autospec=True))
        focused = self.enterContext(patch.object(tk.Misc, "focus_set", autospec=True))
        shown = Mock(wraps=show_without_activation)
        for module in ("panel_placement", "panel_header"):
            self.enterContext(patch(f"azerlingo.{module}.show_without_activation", shown))
        foreground = user.GetForegroundWindow()
        self.open_with_blocks("missing")
        self.stays(self.panel_hidden, 0.6)
        active = user.GetActiveWindow()
        self.set_block("ok")
        self.wait_until(self.panel_shown)
        self.assertIn(str(self.root), [call.args[1] for call in shown.call_args_list])
        self.assertIn(str(self.panel.header.window), [call.args[1] for call in shown.call_args_list])
        forced.assert_not_called()
        focused.assert_not_called()
        self.assertEqual(user.GetForegroundWindow(), foreground)
        self.assertEqual(user.GetActiveWindow(), active)
        self.assertTrue(self.extended_style(str(self.root)) & WS_EX_NOACTIVATE)

    def test_startup_hands_foreground_back(self):
        self.enterContext(patch("azerlingo.panel.foreground_window", return_value=4242))
        restore = self.enterContext(patch("azerlingo.panel.restore_foreground"))
        self.open_with_blocks("missing")
        restore.assert_called_once_with(4242)

    def test_hidden_windows_cannot_be_activated(self):
        self.open_with_blocks("missing")
        toplevels = [widget for widget in self.descendants(self.root) if isinstance(widget, tk.Toplevel)]
        self.assertGreaterEqual(len(toplevels), 4)
        for window in [self.root, *toplevels]:
            with self.subTest(window=str(window)):
                self.assertTrue(self.extended_style(str(window)) & WS_EX_NOACTIVATE)

    def test_poll_interval(self):
        self.open_with_blocks("missing")
        delays = []
        schedule = self.root.after

        def record(delay, callback=None, *args):
            if getattr(callback, "__name__", "") == "_tick":
                delays.append(delay)
            return schedule(delay, callback, *args)

        self.enterContext(patch.object(self.root, "after", side_effect=record))
        self.stays(lambda: True, 1.2)
        self.assertTrue(delays)
        self.assertEqual(set(delays), {500})
        self.set_block("ok")
        delays.clear()
        self.stays(lambda: True, 0.8)
        self.assertEqual(delays[-1], 140)

    def test_game_window_over_panel_hides_it(self):
        target = self.primary_target()
        self.save_window(target)
        self.open_with_blocks("ok")
        self.wait_until(self.panel_shown)
        self.wait_until(lambda: self.panel.jobs.ready())
        self.start_live()
        self.hold("Anyone selling bags near the bank?")
        self.set_block("ok", windows=(WindowBounds(0, 0, target.x + 700, target.y + 500),))
        self.wait_until(self.panel_hidden)
        self.add_messages(("Moon", "Anyone selling bags near the bank?"))
        self.wait_until(lambda: "Anyone selling bags near the bank?" in self.sent)
        self.assertEqual(self.panel.placement.presence.state, Presence.SHOWN)
        self.gates["Anyone selling bags near the bank?"].set()
        self.stays(self.panel_hidden, 1.2)
        self.set_block("ok")
        self.wait_until(self.panel_shown)
        self.assertEqual(self.window_bounds(), target)
        self.wait_until(lambda: any("收到。" in line for line in self.lines()))

    def test_game_window_elsewhere_keeps_panel(self):
        target = self.primary_target()
        self.save_window(target)
        self.open_with_blocks("ok", windows=(WindowBounds(target.x + target.width + 50, target.y, 300, 300),))
        self.wait_until(self.panel_shown)
        self.stays(self.panel_shown, 0.6)

    def test_too_many_game_windows_hides_panel(self):
        self.save_window(self.primary_target())
        self.open_with_blocks("ok")
        self.wait_until(self.panel_shown)
        self.set_block("ok", windows=None)
        self.wait_until(self.panel_hidden)

    def test_yield_setting_off_ignores_game_windows(self):
        target = self.primary_target()
        self.save_window(target, yield_to_game_windows=False)
        self.open_with_blocks("ok", windows=None)
        self.wait_until(self.panel_shown)
        self.stays(self.panel_shown, 0.6)
        switch = next(widget for widget in self.descendants(self.panel._pages[View.SETTINGS])
                      if isinstance(widget, ttk.Checkbutton) and widget.cget("text") == "游戏窗口盖住小窗时隐藏小窗")
        switch.invoke()
        self.assertTrue(self.stored_settings().yield_to_game_windows)
        self.wait_until(self.panel_hidden)
        self.assertTrue(any(text.startswith("商人、仓库、地图等游戏窗口和小窗重叠时")
                            for text in self.texts(self.descendants(self.panel._pages[View.SETTINGS]))))

    def test_presence_follows_the_block(self):
        self.open_with_blocks("missing")
        self.assertEqual(self.panel.presence(), Presence.WAITING)
        self.set_block("ok")
        self.wait_until(lambda: self.panel.presence() == Presence.SHOWN)
