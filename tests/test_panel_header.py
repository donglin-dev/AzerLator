import tkinter as tk
from ctypes import windll, wintypes
from tkinter import ttk
from unittest.mock import patch

from panel_case import WS_EX_NOACTIVATE, PanelCase

from azerlingo import interface_text
from azerlingo.languages import UILanguage
from azerlingo.panel_header import HEIGHT_STEP
from azerlingo.panel_state import View
from azerlingo.theme import HEADING, WOOD


class PanelHeaderTests(PanelCase):
    def test_gear_opens_settings_from_either_chat_tab(self):
        self.assertTrue(self.panel.header.settings_button.cget("image"))
        for index, view in enumerate((View.LIVE, View.REPLY)):
            with self.subTest(view=view):
                self.panel.header.tabs.select(index)
                self.wait_until(lambda target=view: self.panel.state.view == target)
                self.panel.header.settings_button.invoke()
                self.assertEqual(self.panel.state.view, View.SETTINGS)

    def tab_drawn_selected(self):
        style = f"{self.panel.header.tabs.cget('style')}.Tab"
        return ttk.Style(self.root).lookup(style, "foreground", ["selected"]) == HEADING

    def test_settings_shows_no_chat_tab_selected_and_leaving_restores_it(self):
        self.show_wide()
        self.panel.state.live_enabled = True
        for index, view in enumerate((View.LIVE, View.REPLY)):
            with self.subTest(view=view):
                self.panel.header.tabs.select(index)
                self.wait_until(lambda target=view: self.panel.state.view == target)
                self.assertTrue(self.tab_drawn_selected())
                self.panel.header.settings_button.invoke()
                self.assertFalse(self.tab_drawn_selected())
                self.assertTrue(self.panel.header.settings_button.instate(["selected"]))
                self.assertEqual(self.panel.header.live_switch.cget("text"), "翻译中")
                self.panel._show_view(view)
                self.assertTrue(self.tab_drawn_selected())
                self.assertEqual(self.panel.header.tabs.index("current"), index)
                self.assertFalse(self.panel.header.settings_button.instate(["selected"]))

    def test_windows_close_request_for_header_keeps_both_windows(self):
        self.root.deiconify()
        self.root.update()
        panel = int(self.root.frame(), 0)
        header = int(self.panel.header.window.frame(), 0)
        user = windll.user32
        user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user.PostMessageW.restype = wintypes.BOOL
        user.IsWindow.argtypes = [wintypes.HWND]
        user.IsWindow.restype = wintypes.BOOL
        self.assertTrue(user.PostMessageW(header, 0x0010, 0, 0))
        self.settle()
        self.assertTrue(user.IsWindow(header))
        self.assertTrue(user.IsWindow(panel))

    def test_chat_views_use_selectable_tabs_on_a_translucent_header(self):
        self.root.deiconify()
        self.root.update()
        navigation = self.panel.header.tabs
        self.assertIsInstance(navigation, ttk.Notebook)
        self.assertEqual([navigation.tab(tab, "text") for tab in navigation.tabs()], ["实时翻译", "写英文回复"])
        self.assertLess(navigation.winfo_toplevel().attributes("-alpha"), 1)
        header = int(navigation.winfo_toplevel().frame(), 0)
        window_at = windll.user32.WindowFromPoint
        window_at.argtypes = [wintypes.POINT]
        window_at.restype = wintypes.HWND
        is_child = windll.user32.IsChild
        is_child.argtypes = [wintypes.HWND, wintypes.HWND]
        is_child.restype = wintypes.BOOL
        inside_tab = wintypes.POINT(navigation.winfo_rootx() + 20, navigation.winfo_rooty() + 12)
        self.wait_until(lambda: is_child(header, window_at(inside_tab)))
        navigation.select(1)
        self.wait_until(lambda: self.panel.state.view == View.REPLY)
        navigation.select(0)
        self.wait_until(lambda: self.panel.state.view == View.LIVE)

    def test_panel_and_header_windows_are_not_activated_by_clicks(self):
        self.root.deiconify()
        self.root.update()
        header = self.panel.header.window
        header.withdraw()
        self.root.update()
        self.panel._sync_header(type("Event", (), {"widget": self.root})())
        self.root.update()
        for window in (self.root, header):
            with self.subTest(window=window.title()):
                self.assertTrue(self.extended_style(str(window)) & WS_EX_NOACTIVATE)

    def test_browsing_tabs_and_settings_does_not_take_the_keyboard(self):
        self.root.deiconify()
        self.root.update()
        header = self.panel.header.window
        self.enterContext(patch.object(header, "focus_displayof", return_value=header))
        forced = self.enterContext(patch.object(tk.Misc, "focus_force", autospec=True))
        for browse in (lambda: self.panel.header.tabs.select(1), self.panel.header.settings_button.invoke,
                       lambda: self.panel.header.tabs.select(0), self.panel.header.live_switch.invoke,
                       self.panel.header.live_switch.invoke, lambda: self.panel.header.tabs.select(1)):
            browse()
            self.root.update()
        self.assertEqual(self.panel.state.view, View.REPLY)
        forced.assert_not_called()

    def test_header_live_switch_shows_state_and_toggles(self):
        self.show_wide()
        switch = self.panel.header.live_switch
        self.assertEqual(switch.cget("text"), "已暂停")
        switch.invoke()
        self.assertTrue(self.panel.state.live_enabled)
        self.assertEqual(switch.cget("text"), "翻译中")
        self.assertEqual(self.panel.state.view, View.LIVE)
        switch.invoke()
        self.assertFalse(self.panel.state.live_enabled)
        self.assertEqual(switch.cget("text"), "已暂停")

    def test_header_live_switch_asks_for_the_main_window_when_no_model_is_chosen(self):
        self.show_wide()
        self.panel.jobs.models = {}
        self.panel.header.live_switch.invoke()
        self.root.update()
        self.assertFalse(self.panel.state.live_enabled)
        self.assertEqual(self.panel.state.view, View.LIVE)
        self.assertEqual(self.service_requests, 1)

    def test_header_live_switch_does_nothing_while_models_are_loading(self):
        self.show_wide()
        self.panel.service.reload()
        self.panel.header.live_switch.invoke()
        self.assertFalse(self.panel.state.live_enabled)
        self.assertEqual(self.service_requests, 0)
        self.wait_until(lambda: self.panel.jobs.model_job is None)

    def test_header_fits_at_minimum_width(self):
        self.show_wide(320)
        header = self.panel.header.window
        self.assertEqual(self.panel.header.live_switch.cget("text"), "")
        self.assertEqual(self.panel.header.channel_button.cget("text"), "频道")
        for widget in header.winfo_children():
            if widget.winfo_manager():
                with self.subTest(widget=str(widget)):
                    self.assertLessEqual(widget.winfo_x() + widget.winfo_width(), header.winfo_width())
        self.assertGreaterEqual(self.header_control("fleur").winfo_width(), 20)
        self.show_wide(560)
        self.assertEqual(self.panel.header.live_switch.cget("text"), "已暂停")
        self.assertEqual(self.panel.header.channel_button.cget("text"), "频道 ▾")

    def test_header_uses_wood_colors(self):
        self.assertEqual(self.panel.header.window.cget("background").upper(), WOOD)


class HeaderHeightCase(PanelCase):
    language = UILanguage.ZH_HANS

    def setUp(self):
        interface_text.use(self.language)
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        super().setUp()

    def test_header_height_scales_to_whole_pixels_at_common_display_scales(self):
        self.root.deiconify()
        self.root.update()
        header = self.panel.header.window
        self.assertEqual(header.winfo_height() % HEIGHT_STEP, 0)
        self.assertGreaterEqual(header.winfo_height(), header.winfo_reqheight())
        self.assertLess(header.winfo_height() - header.winfo_reqheight(), HEIGHT_STEP)
        self.assertEqual(self.panel.header._space.winfo_reqheight(), header.winfo_height())


class TraditionalHeaderHeightTests(HeaderHeightCase):
    language = UILanguage.ZH_HANT


class JapaneseHeaderHeightTests(HeaderHeightCase):
    language = UILanguage.JA


class EnglishHeaderHeightTests(HeaderHeightCase):
    language = UILanguage.EN
