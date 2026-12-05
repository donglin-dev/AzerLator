import json
from time import monotonic, sleep
from tkinter import ttk
from unittest.mock import patch

from panel_case import (
    WS_EX_NOACTIVATE,
    PanelCase,
)

from azerlator.chat_source import (
    ChatRecord,
    ChatSnapshot,
)
from azerlator.panel import MIN_HEIGHT as MIN_PANEL_HEIGHT
from azerlator.panel_state import View
from azerlator.panel_text import channel_label
from azerlator.settings import SELECTABLE_CHANNELS, SettingsStore
from azerlator.window_placement import WindowBounds, screens


class PanelChannelMenuTests(PanelCase):
    def add_channel_messages(self, *messages):
        start = self.snapshot.watermark
        records = self.snapshot.records + tuple(
            ChatRecord(start + index, code, "Seller", body, scope)
            for index, (code, scope, body) in enumerate(messages, 1)
        )
        self.snapshot = ChatSnapshot(self.tab, 0, records[-1].sequence, records)

    def mixed_channels(self, suffix=""):
        return (
            (8, "交易 - 英语 3", f"WTS boost{suffix}"),
            (3, None, f"LF tank{suffix}"),
            (8, "交易 - 城市 2", f"WTB ore{suffix}"),
            (12, "LookingForGroup", f"LFG M+{suffix}"),
        )

    def test_channel_menu_lists_every_channel_type_checked_by_default_with_separate_whispers(self):
        types = self.panel.channel_menu.type_buttons
        self.assertEqual(set(types), set(SELECTABLE_CHANNELS))
        self.assertEqual({button.cget("text") for button in types.values()},
                         {channel_label(channel) for channel in SELECTABLE_CHANNELS})
        self.assertTrue(all(self.panel.channel_menu.types[channel].get() for channel in SELECTABLE_CHANNELS))
        self.assertFalse(self.panel._whispers.get())
        menu = set(self.descendants(self.panel.channel_menu.window))
        self.assertTrue(set(types.values()) <= menu)
        cells = {channel: button.master.grid_info() for channel, button in types.items()}
        ordered = sorted(SELECTABLE_CHANNELS, key=lambda channel: (int(cells[channel]["row"]),
                                                                  int(cells[channel]["column"])))
        self.assertEqual(ordered, list(SELECTABLE_CHANNELS))
        self.assertEqual({int(cell["column"]) for cell in cells.values()}, {0, 1})
        settings = list(self.descendants(self.panel._pages[View.SETTINGS]))
        self.assertFalse(set(types.values()) & set(settings))
        self.assertIn("翻译哪些频道，在标题栏的「频道」里随时勾选。", self.texts(settings))
        self.assertIn("勾选后立即生效", self.texts(menu))
        self.assertIn("翻译频道", self.texts(menu))

    def show_menu(self):
        self.show_wide()
        self.panel.header.channel_button.invoke()
        self.root.update()
        return self.panel.channel_menu.window

    def test_channel_menu_opens_below_its_button_and_closes_on_second_click(self):
        for index in (0, 1):
            with self.subTest(tab=index):
                self.panel.header.tabs.select(index)
                menu = self.show_menu()
                button = self.panel.header.channel_button
                self.assertTrue(menu.winfo_ismapped())
                self.assertGreaterEqual(menu.winfo_rooty(), button.winfo_rooty() + button.winfo_height())
                button.invoke()
                self.root.update()
                self.assertFalse(menu.winfo_ismapped())
        self.panel.header.settings_button.invoke()
        self.assertTrue(self.show_menu().winfo_ismapped())

    def test_channel_menu_closes_on_click_elsewhere_in_the_panel(self):
        menu = self.show_menu()
        self.panel.channel_menu.type_buttons["say"].event_generate("<ButtonPress-1>", x=3, y=3)
        self.root.update()
        self.assertTrue(menu.winfo_ismapped())
        self.panel.live_page.transcript.event_generate("<ButtonPress-1>", x=5, y=5)
        self.root.update()
        self.assertFalse(menu.winfo_ismapped())

    def test_channel_menu_closes_after_pointer_leaves_for_one_and_a_half_seconds(self):
        menu = self.show_menu()
        inside = (menu.winfo_rootx() + 10, menu.winfo_rooty() + 10)
        outside = (menu.winfo_rootx() + menu.winfo_width() + 200, menu.winfo_rooty() + 300)
        pointer = [inside]
        clock = [100.0]
        self.enterContext(patch.object(self.root, "winfo_pointerxy", side_effect=lambda: pointer[0]))
        self.enterContext(patch("azerlator.panel_channel_menu.monotonic", side_effect=lambda: clock[0]))
        for position, now, shown in ((inside, 100.0, True), (outside, 100.1, True), (outside, 101.5, True),
                                     (inside, 101.6, True), (outside, 101.7, True), (outside, 103.1, True),
                                     (outside, 103.3, False)):
            pointer[0], clock[0] = position, now
            self.panel.channel_menu.watch()
            self.root.update()
            self.assertEqual(bool(menu.winfo_ismapped()), shown, now)

    def test_channel_menu_closes_at_once_when_mouse_is_pressed_outside_the_panel(self):
        menu = self.show_menu()
        started = monotonic()
        self.press_mouse_at((self.root.winfo_rootx() + self.root.winfo_width() + 200, self.root.winfo_rooty() + 100))
        self.assertFalse(menu.winfo_ismapped())
        self.assertLess(monotonic() - started, 1.0)

    def test_channel_menu_stays_open_when_mouse_is_pressed_inside_it(self):
        menu = self.show_menu()
        self.press_mouse_at((menu.winfo_rootx() + 10, menu.winfo_rooty() + 10))
        self.assertTrue(menu.winfo_ismapped())

    def test_press_that_opened_the_channel_menu_does_not_close_it(self):
        self.show_wide()
        button = self.panel.header.channel_button
        self.enterContext(patch.object(self.root, "winfo_pointerxy",
                                       side_effect=lambda: (button.winfo_rootx() + 300, button.winfo_rooty() + 300)))
        self.mouse_down[0] = True
        button.invoke()
        deadline = monotonic() + 0.3
        while monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.assertTrue(self.panel.channel_menu.window.winfo_ismapped())

    def test_whisper_choice_is_shared_by_menu_and_settings(self):
        variable = str(self.panel._whispers)
        def whisper_boxes(parent):
            return [widget for widget in self.descendants(parent)
                    if isinstance(widget, ttk.Checkbutton) and str(widget.cget("variable")) == variable]
        menu_box, = whisper_boxes(self.panel.channel_menu.window)
        settings_box, = whisper_boxes(self.panel._pages[View.SETTINGS])
        self.assertEqual(menu_box.cget("text"), "角色和战网密语（仅本次启动）")
        self.assertEqual(settings_box.cget("text"), "翻译角色和战网密语（仅本次启动）")
        menu_box.invoke()
        self.assertTrue(self.panel.state.live_policy().whispers)
        self.assertTrue(settings_box.instate(["selected"]))

    def test_channel_menu_window_is_not_activated_by_clicks(self):
        menu = self.show_menu()
        self.assertTrue(self.extended_style(str(menu)) & WS_EX_NOACTIVATE)

    def test_channel_seen_while_the_menu_is_open_appears_in_it(self):
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        menu = self.show_menu()
        width = menu.winfo_width()
        self.add_channel_messages((8, "交易 - 城市 2", "WTB ore"))
        self.wait_until(lambda: ("trade", "交易 - 城市 2") in self.panel.channel_menu.name_buttons)
        self.root.update()
        button = self.panel.channel_menu.name_buttons["trade", "交易 - 城市 2"]
        self.assertTrue(button.winfo_ismapped())
        self.assertTrue(button.instate(["disabled", "selected"]))
        self.assertGreaterEqual(menu.winfo_width(), width)

    def test_resizing_the_panel_closes_the_channel_menu(self):
        menu = self.show_menu()
        self.drag(self.header_control("size_nw_se"), 20, 10)
        self.assertFalse(menu.winfo_ismapped())

    def test_moving_the_panel_closes_the_channel_menu(self):
        menu = self.show_menu()
        self.drag(self.header_control("fleur"), 15, 10)
        self.assertFalse(menu.winfo_ismapped())

    def test_captured_channel_names_appear_under_their_type(self):
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        self.add_channel_messages(*self.mixed_channels())
        self.wait_until(lambda: len(self.panel.channel_menu.name_buttons) == 3)
        names = self.panel.channel_menu.name_buttons
        self.assertEqual(set(names), {
            ("trade", "交易 - 英语 3"), ("trade", "交易 - 城市 2"), ("channel", "LookingForGroup"),
        })
        self.assertIs(names["trade", "交易 - 英语 3"].master, self.panel.channel_menu.name_frames["trade"])
        self.assertIs(names["channel", "LookingForGroup"].master, self.panel.channel_menu.name_frames["channel"])
        self.assertTrue(names["trade", "交易 - 英语 3"].instate(["disabled", "selected"]))

    def choose_only_english_trade(self):
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        self.add_channel_messages(*self.mixed_channels())
        self.wait_until(lambda: len(self.requests) == 4 and not self.panel.jobs.live_jobs)
        for channel in SELECTABLE_CHANNELS:
            if self.panel.channel_menu.types[channel].get():
                self.panel.channel_menu.type_buttons[channel].invoke()
        english = self.panel.channel_menu.name_buttons["trade", "交易 - 英语 3"]
        self.assertTrue(english.instate(["!disabled", "!selected"]))
        english.invoke()
        self.settle()

    def test_only_the_checked_trade_name_is_requested_and_shown(self):
        self.choose_only_english_trade()
        self.requests.clear()
        self.sent.clear()
        self.add_channel_messages(*self.mixed_channels(" again"), *self.mixed_channels(" third"))
        self.wait_until(lambda: len(self.sent) == 2 and not self.panel.jobs.live_jobs)
        self.settle()
        self.assertCountEqual(self.sent, ["WTS boost again", "WTS boost third"])
        contexts = [json.loads(payload["input"][0]["content"])["previous_messages"] for payload in self.requests]
        self.assertEqual(contexts, [[], []])
        new_rows = [row.original for row in self.panel.state.visible_translations() if row.order > 4]
        self.assertEqual(new_rows, ["WTS boost again", "WTS boost third"])

    def test_channel_selection_survives_restart_and_whispers_start_off(self):
        self.choose_only_english_trade()
        self.panel._whispers.set(True)
        self.panel._toggle_whispers()
        saved = SettingsStore(self.profile).load()
        self.assertEqual((saved.live_channels, saved.live_channel_names), ((), (("trade", "交易 - 英语 3"),)))
        self.panel.shutdown()
        self.reopen()
        self.wait_until(lambda: self.panel.jobs.ready())
        self.assertFalse(any(variable.get() for variable in self.panel.channel_menu.types.values()))
        self.assertEqual(set(self.panel.channel_menu.name_buttons), {("trade", "交易 - 英语 3")})
        self.assertTrue(self.panel.channel_menu.name_buttons["trade", "交易 - 英语 3"].instate(["selected"]))
        self.assertFalse(self.panel._whispers.get())
        self.assertFalse(self.panel.state.live_policy().whispers)

    def test_clearing_every_channel_sends_nothing(self):
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        for button in self.panel.channel_menu.type_buttons.values():
            button.invoke()
        self.settle()
        self.add_channel_messages(*self.mixed_channels())
        self.settle()
        self.assertEqual(self.requests, [])
        self.assertEqual(SettingsStore(self.profile).load().live_channels, ())

    def test_damaged_settings_show_default_channels_and_are_kept_until_the_user_changes_one(self):
        store = SettingsStore(self.profile)
        store.path.write_text('{"model_id": "gpt-6-luna", "live_channels": ["party"],}', encoding="utf-8")
        damaged = store.path.read_text(encoding="utf-8")
        self.reopen()
        self.assertTrue(all(self.panel.channel_menu.types[channel].get() for channel in SELECTABLE_CHANNELS))
        self.panel.shutdown()
        self.assertEqual(store.path.read_text(encoding="utf-8"), damaged)
        self.reopen()
        self.panel.channel_menu.type_buttons["say"].invoke()
        self.assertNotIn("say", store.load().live_channels)

    def test_channel_menu_opens_away_from_block_zone(self):
        area = screens()[0].work
        target = WindowBounds(area.x + 40, area.y + 400, 560, MIN_PANEL_HEIGHT)
        self.save_window(target)
        self.open_with_blocks("ok")
        self.wait_until(self.panel_shown)
        menu = self.panel.channel_menu.window
        self.panel.header.channel_button.invoke()
        self.root.update()
        below = WindowBounds(menu.winfo_x(), menu.winfo_y(), menu.winfo_width(), menu.winfo_height())
        self.panel.header.channel_button.invoke()
        bottom = target.y + target.height
        self.assertGreater(below.y + below.height, bottom + 20)
        zone = WindowBounds(below.x, bottom + 4, below.width, below.y + below.height - bottom - 4)
        self.set_block("ok", zones=(zone,))
        self.stays(lambda: self.window_bounds() == target, 0.4)
        self.panel.header.channel_button.invoke()
        self.root.update()
        opened = WindowBounds(menu.winfo_x(), menu.winfo_y(), menu.winfo_width(), menu.winfo_height())
        self.assertFalse(opened.overlap(zone))
        self.assertLessEqual(opened.y + opened.height, self.panel.header.window.winfo_rooty())
