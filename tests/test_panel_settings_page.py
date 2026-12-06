import json
import tkinter as tk
from time import monotonic, sleep
from tkinter import font, ttk
from unittest.mock import patch

from panel_case import WS_EX_NOACTIVATE, PanelCase

from azerlator import __version__, interface_text
from azerlator.languages import UILanguage
from azerlator.panel_state import View
from azerlator.panel_text import text as words
from azerlator.settings import SettingsStore


class PanelSettingsPageTests(PanelCase):
    def privacy_note(self):
        return next(text for text in self.texts(self.descendants(self.panel._pages[View.SETTINGS]))
                    if "前文会发送给" in text)

    def test_settings_page_has_nothing_to_type_into(self):
        settings = self.panel._pages[View.SETTINGS]
        widgets = list(self.descendants(settings))
        self.assertFalse([widget for widget in widgets if isinstance(widget, (tk.Entry, tk.Text, ttk.Combobox))])
        notes = "".join(self.texts(widgets))
        for phrase in ("在小窗输入文字时", "翻译风格已保存", "保存风格", "恢复默认", "接口地址", "API Key", "翻译模型"):
            self.assertNotIn(phrase, notes)
        self.assertFalse(hasattr(self.panel.settings_page, "style_text"))

    def test_notice_names_current_provider(self):
        self.assertEqual(self.privacy_note(), "聊天正文和同频道前文会发送给 OpenAI。")
        self.panel.service.save("https://api.deepseek.com/v1", "compatible-demo-key")
        self.wait_until(lambda: self.panel.jobs.model_job is None)
        self.assertEqual(self.privacy_note(), "聊天正文和同频道前文会发送给 api.deepseek.com。")

    def test_more_settings_group_only_names_the_sections_and_opens_the_main_window(self):
        button = self.button("打开主窗口")
        row = button.master
        self.assertEqual(self.texts(self.descendants(row)), ["翻译服务 · token 用量 · 翻译风格"])
        order = row.master.pack_slaves()
        heading = order[order.index(row) - 1]
        self.assertEqual(self.texts(self.descendants(heading)), ["更多设置"])
        button.invoke()
        self.assertEqual((self.show_calls, self.service_requests, self.usage_requests), (1, 0, 0))
        self.assertEqual(self.panel.state.view, View.LIVE)

    def test_more_settings_row_fits_the_narrowest_window_in_every_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        width, height = self.root.minsize()
        for language in UILanguage:
            with self.subTest(language=language):
                interface_text.use(language)
                self.reopen()
                self.root.geometry(f"{width}x{height}")
                self.panel._show_view(View.SETTINGS)
                self.root.update()
                button = next(widget for widget in self.descendants(self.root)
                              if isinstance(widget, ttk.Button) and widget.cget("text") == words.OPEN_MAIN_WINDOW)
                row = button.master
                label = next(widget for widget in row.winfo_children() if isinstance(widget, tk.Label))
                self.assertEqual(label.cget("text"), words.MORE_LABEL)
                self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
                self.assertLessEqual(button.winfo_rootx() + button.winfo_width(), row.winfo_rootx() + row.winfo_width())
                self.assertLessEqual(label.winfo_rootx() + label.winfo_width(), button.winfo_rootx())
                self.assertGreaterEqual(label.winfo_height(), label.winfo_reqheight())

    def test_settings_can_start_and_pause_live_translation(self):
        button = self.panel.settings_page.live_button
        self.assertIn(button, self.descendants(self.panel._pages[View.SETTINGS]))
        self.assertFalse(self.panel.state.live_enabled)
        self.panel.header.settings_button.invoke()
        self.assertTrue(any(
            isinstance(widget, tk.Label) and "OpenAI" in widget.cget("text") and "前文" in widget.cget("text")
            for widget in button.master.winfo_children()
        ))
        button.invoke()
        self.assertTrue(self.panel.state.live_enabled)
        self.wait_until(lambda: self.panel._capture_available)
        self.add_messages(("Alpha", "First message."))
        self.wait_until(lambda: any(row.text == "收到。" for row in self.panel.state.visible_translations()))
        button.invoke()
        self.assertFalse(self.panel.state.live_enabled)
        self.add_messages(("Alpha", "First message."), ("Beta", "Do not submit."))
        self.wait_until(lambda: self.panel._capture_available and not self.panel.jobs.live_jobs)
        self.panel._tick()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(len(self.panel.state.visible_translations()), 1)

    def open_backdrop_menu(self):
        self.panel._show_view(View.SETTINGS)
        self.root.deiconify()
        self.root.update()
        self.panel.settings_page.backdrop_button.invoke()
        self.root.update()
        return self.panel.settings_page.backdrop_menu

    def choose_backdrop(self, label):
        self.open_backdrop_menu()
        item, = (item for item in self.panel.settings_page.backdrop_items if item.cget("text") == label)
        item.invoke()
        self.root.update()

    def saved_settings(self):
        return json.loads((self.profile / "settings.json").read_text(encoding="utf-8"))

    def test_backdrop_picker_offers_nine_levels_below_the_whisper_option(self):
        self.assertEqual([item.cget("text") for item in self.panel.settings_page.backdrop_items], [
            "关闭", "0.10", "0.20", "0.25（默认）", "0.30", "0.40", "0.60", "0.80", "1.00"])
        self.assertEqual(self.panel.settings_page.backdrop_button.cget("text"), "0.25（默认） ▾")
        row = self.panel.settings_page.backdrop_button.master
        self.assertIn("文字暗底", self.texts(row.winfo_children()))
        page = row.master
        order = page.pack_slaves()
        whispers = next(widget for widget in order if isinstance(widget, ttk.Checkbutton)
                        and widget.cget("text") == "翻译角色和战网密语（仅本次启动）")
        channel_note = order[order.index(whispers) + 1]
        self.assertEqual(channel_note.cget("text"), "翻译哪些频道，在标题栏的「频道」里随时勾选。")
        self.assertEqual(order.index(row), order.index(channel_note) + 1)
        self.assertEqual(order[order.index(row) + 1].cget("text"),
                         "在实时翻译的文字后面垫一层半透明黑底，游戏画面较亮时文字更容易看清。")

    def choose_text_size(self, label):
        self.panel._show_view(View.SETTINGS)
        self.root.deiconify()
        self.root.update()
        page = self.panel.settings_page
        page.text_size_button.invoke()
        self.root.update()
        self.assertTrue(page.text_size_menu.winfo_ismapped())
        item, = (item for item in page.text_size_items if item.cget("text") == label)
        item.invoke()
        self.root.update()
        self.assertFalse(page.text_size_menu.winfo_ismapped())

    def font_pixels(self, index):
        transcript = self.panel.live_page.transcript
        fonts = [transcript.tag_cget(tag, "font") for tag in transcript.tag_names(index)]
        chosen = next((str(value) for value in reversed(fonts) if str(value)), transcript.cget("font"))
        return int(self.root.tk.splitlist(chosen)[1])

    def message_pixels(self):
        return int(self.root.tk.splitlist(self.panel.live_page.transcript.tag_cget("message", "font"))[1])

    def pixels(self, points):
        return -round(points * float(self.root.tk.call("tk", "scaling")))

    def test_text_size_picker_lists_two_sizes_after_backdrop(self):
        page = self.panel.settings_page
        self.assertEqual([item.cget("text") for item in page.text_size_items], ["标准", "大"])
        self.assertEqual(page.text_size_button.cget("text"), "标准 ▾")
        row = page.text_size_button.master
        self.assertIn("字号", self.texts(row.winfo_children()))
        order = row.master.pack_slaves()
        self.assertEqual(order.index(row), order.index(page.backdrop_button.master) + 2)
        self.assertEqual(order[order.index(row) + 1].cget("text"),
                         "「大」放大频道、名字和译文，原文和术语解释保持原来的大小。")

    def test_choosing_large_enlarges_first_lines_only_and_is_saved(self):
        self.show_live_rows(list(self.sample_rows()))
        self.assertEqual([self.font_pixels(f"{line}.0") for line in (1, 2, 3)], [self.pixels(10.5)] * 3)
        self.choose_text_size("大")
        self.assertEqual(self.saved_settings()["live_text_size"], "large")
        self.assertEqual(self.panel.settings_page.text_size_button.cget("text"), "大 ▾")
        self.assertEqual([self.font_pixels(index) for index in ("1.0", "1.end-1c", "2.0", "3.0", "4.0", "4.end-1c", "5.0")],
                         [self.pixels(points) for points in (13, 13, 10.5, 10.5, 13, 13, 10.5)])
        self.choose_text_size("标准")
        self.assertEqual(self.font_pixels("1.0"), self.pixels(10.5))

    def test_text_size_that_cannot_be_saved_is_not_applied(self):
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.choose_text_size("大")
        self.assertEqual(self.panel.settings_page.text_size_button.cget("text"), "标准 ▾")
        self.assertEqual(self.message_pixels(), self.pixels(10.5))

    def test_saved_text_size_is_used_after_restart(self):
        self.choose_text_size("大")
        self.reopen()
        self.assertEqual(self.panel.settings_page.text_size_button.cget("text"), "大 ▾")
        self.assertEqual(self.message_pixels(), self.pixels(13))

    def test_opening_the_backdrop_picker_does_not_take_the_keyboard(self):
        forced = self.enterContext(patch.object(tk.Misc, "focus_force", autospec=True))
        self.panel._show_view(View.SETTINGS)
        self.root.deiconify()
        self.root.update()
        button = self.panel.settings_page.backdrop_button
        button.event_generate("<ButtonPress-1>", x=5, y=5)
        button.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.root.update()
        menu = self.panel.settings_page.backdrop_menu
        self.assertTrue(menu.winfo_ismapped())
        self.assertTrue(self.extended_style(str(menu)) & WS_EX_NOACTIVATE)
        self.panel.settings_page.backdrop_items[5].invoke()
        self.root.update()
        forced.assert_not_called()

    def test_choosing_a_backdrop_level_closes_the_picker(self):
        self.choose_backdrop("0.40")
        self.assertFalse(self.panel.settings_page.backdrop_menu.winfo_ismapped())
        self.assertEqual(self.panel.settings_page.backdrop_button.cget("text"), "0.40 ▾")

    def test_backdrop_picker_closes_when_mouse_is_pressed_outside_it(self):
        menu = self.open_backdrop_menu()
        self.press_mouse_at((self.root.winfo_rootx() + self.root.winfo_width() + 200, self.root.winfo_rooty() + 100))
        self.assertFalse(menu.winfo_ismapped())
        self.assertEqual(self.saved_settings().get("backdrop_alpha", 0.25), 0.25)

    def test_backdrop_picker_stays_open_when_mouse_is_pressed_inside_it(self):
        menu = self.open_backdrop_menu()
        self.press_mouse_at((menu.winfo_rootx() + 5, menu.winfo_rooty() + 5))
        self.assertTrue(menu.winfo_ismapped())

    def test_backdrop_picker_button_toggles_the_menu(self):
        menu = self.open_backdrop_menu()
        self.panel.settings_page.backdrop_button.invoke()
        self.root.update()
        self.assertFalse(menu.winfo_ismapped())

    def test_choosing_a_backdrop_level_applies_it_and_saves_it(self):
        self.show_live_rows(list(self.sample_rows()))
        self.choose_backdrop("0.60")
        self.assertEqual(self.saved_settings()["backdrop_alpha"], 0.6)
        self.assertAlmostEqual(float(self.panel.live_page.backdrop.attributes("-alpha")), 0.6, places=2)
        self.panel._show_view(View.LIVE)
        self.wait_until(self.backdrop_covers_transcript)
        self.assertTrue(self.backdrop_covers_transcript())

    def test_backdrop_off_keeps_the_live_page_fully_clear(self):
        self.show_live_rows(list(self.sample_rows()))
        self.choose_backdrop("关闭")
        self.assertEqual(self.saved_settings()["backdrop_alpha"], 0.0)
        self.panel._show_view(View.LIVE)
        self.panel.live_page.render()
        self.root.update()
        self.assertEqual(self.panel.live_page.backdrop.state(), "withdrawn")
        self.choose_backdrop("0.25（默认）")
        self.panel._show_view(View.LIVE)
        self.wait_until(self.backdrop_covers_transcript)
        self.assertTrue(self.backdrop_covers_transcript())

    def test_saved_backdrop_level_is_used_after_restart(self):
        self.choose_backdrop("1.00")
        self.reopen()
        self.assertEqual(self.panel.settings_page.backdrop_button.cget("text"), "1.00 ▾")
        self.assertAlmostEqual(float(self.panel.live_page.backdrop.attributes("-alpha")), 1.0, places=2)

    def test_failed_save_keeps_the_previous_backdrop_level(self):
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.choose_backdrop("0.40")
        self.assertEqual(self.panel.settings_page.backdrop_button.cget("text"), "0.25（默认） ▾")
        self.assertEqual([item.instate(["selected"]) for item in self.panel.settings_page.backdrop_items],
                         [level == 3 for level in range(9)])
        self.assertAlmostEqual(float(self.panel.live_page.backdrop.attributes("-alpha")), 0.25, places=2)

    def test_settings_groups_follow_the_design_order(self):
        settings = self.panel._pages[View.SETTINGS]
        headings = self.headings(settings)
        self.assertEqual([label.cget("text") for label in headings], ["实时翻译", "游戏内色块", "更多设置", "版本"])
        actual = font.Font(root=self.root, font=headings[0].cget("font")).actual()
        self.assertEqual((actual["size"], str(headings[0].cget("foreground")).upper()), (11, "#5A1A0A"))
        texts = self.texts(self.descendants(settings))
        self.assertIn("色块是游戏画面角落的一小条彩色方格，小窗靠它读取聊天。请不要用其他窗口挡住它。", texts)
        self.assertIn("开启：在角色选择界面点「插件」，勾选 AzerLator，进入游戏后色块自动出现。", texts)
        self.assertIn("关闭：取消勾选后重新进入游戏或重载界面，色块消失。", texts)
        self.assertFalse([text for text in texts if text.startswith("大小：") or "检测到色块" in text])
        self.assertIn("聊天正文和同频道前文会发送给 OpenAI。", texts)
        self.assertFalse([text for text in texts if "日志" in text])

    def button(self, text):
        return next(widget for widget in self.descendants(self.root)
                    if isinstance(widget, ttk.Button) and widget.cget("text") == text)

    def checkbox(self, text):
        return next(widget for widget in self.descendants(self.panel._pages[View.SETTINGS])
                    if isinstance(widget, ttk.Checkbutton) and widget.cget("text") == text)

    def saved(self):
        return json.loads((self.profile / "settings.json").read_text(encoding="utf-8"))

    def transcript_text(self):
        return self.panel.live_page.transcript.get("1.0", "end-1c")

    def test_explanation_checkbox_hides_shown_explanations(self):
        self.explanations = {"LoS it": "LoS 指卡视线。"}
        self.start_live()
        self.add_messages(("Alpha", "LoS it"))
        self.wait_until(lambda: "LoS 指卡视线。" in self.transcript_text())
        explanation = self.checkbox("显示术语解释")
        self.assertIn(explanation, self.descendants(self.panel._pages[View.SETTINGS]))
        explanation.invoke()
        self.assertNotIn("LoS 指卡视线。", self.transcript_text())
        self.assertIn("[附近] Alpha：收到。", self.transcript_text())
        self.assertIs(self.saved()["show_term_explanation"], False)
        explanation.invoke()
        self.assertIn("LoS 指卡视线。", self.transcript_text())
        self.assertIs(self.saved()["show_term_explanation"], True)

    def test_explanation_checkbox_sits_below_show_original(self):
        packed = [widget for widget in self.checkbox("显示原文").master.winfo_children()
                  if isinstance(widget, ttk.Checkbutton)]
        self.assertEqual([widget.cget("text") for widget in packed][:3],
                         ["显示原文", "显示术语解释", "翻译角色和战网密语（仅本次启动）"])

    def test_disabled_explanations_ask_the_api_for_null(self):
        self.checkbox("显示术语解释").invoke()
        self.start_live()
        self.add_messages(("Alpha", "LoS it"))
        self.wait_until(lambda: self.requests)
        self.assertIn("Always set term_explanation to null.", self.requests[-1]["instructions"])

    def test_clear_button_empties_transcript_and_shows_notice(self):
        self.hold("Line 2")
        self.start_live()
        self.add_messages(("Alpha", "Line 1"), ("Beta", "Line 2"))
        self.wait_until(lambda: self.lines() == ["[附近] Alpha：收到。", "Line 1", "[附近] Beta：翻译中…", "Line 2"])
        self.panel.header.settings_button.invoke()
        clear = self.button("清空实时翻译记录")
        self.assertIn("清空所有聊天页签已显示的译文，无法恢复", self.texts(self.descendants(clear.master)))
        clear.invoke()
        self.assertEqual(self.transcript_text(), "")
        self.assertEqual(self.panel._status.get(), "实时翻译记录已清空")
        self.gates["Line 2"].set()
        self.stays(lambda: self.transcript_text() == "", 0.5)
        self.wait_until(lambda: not self.panel.jobs.live_jobs)
        self.assertEqual(self.transcript_text(), "")
        deadline = monotonic() + 3.5
        while self.panel._status.get() and monotonic() < deadline:
            self.root.update()
            sleep(0.05)
        self.assertEqual(self.panel._status.get(), "")

    def test_late_translation_after_clear_is_not_shown(self):
        self.hold("Line 1")
        self.start_live()
        self.add_messages(("Alpha", "Line 1"))
        self.wait_until(lambda: self.sent == ["Line 1"])
        self.button("清空实时翻译记录").invoke()
        self.gates["Line 1"].set()
        self.wait_until(lambda: not self.panel.jobs.live_jobs)
        self.stays(lambda: self.transcript_text() == "", 0.3)
        self.add_messages(("Alpha", "Line 1"), ("Beta", "Line 2"))
        self.wait_until(lambda: self.lines() == ["[附近] Beta：收到。", "Line 2"])
        self.assertEqual(self.sent, ["Line 1", "Line 2"])
        self.assertEqual(json.loads(self.requests[-1]["input"][0]["content"])["previous_messages"], [])
        self.assertEqual(self.panel.jobs.free_slots(), 3)

    def test_clear_keeps_live_switch_and_channels(self):
        self.start_live()
        self.panel._whispers.set(True)
        self.panel._toggle_whispers()
        self.panel.channel_menu.type_buttons["trade"].invoke()
        self.add_messages(("Alpha", "Line 1"))
        self.wait_until(lambda: self.lines() == ["[附近] Alpha：收到。", "Line 1"])
        self.panel.state.error = "示例错误"
        policy = self.panel.state.live_policy()
        channels = self.saved()["live_channels"]
        self.panel.header.settings_button.invoke()
        self.button("清空实时翻译记录").invoke()
        self.root.update()
        self.assertTrue(self.panel.state.live_enabled)
        self.assertTrue(self.panel.settings_page.live_on.get())
        self.assertEqual(self.panel.state.live_policy(), policy)
        self.assertEqual(self.saved()["live_channels"], channels)
        self.assertNotIn("trade", channels)
        self.assertEqual(self.panel.state.error, "示例错误")
        self.assertEqual(self.panel._status.get(), "示例错误")

    def test_clear_with_no_records_shows_the_same_notice(self):
        self.panel.header.settings_button.invoke()
        clear = self.button("清空实时翻译记录")
        self.assertIn("!disabled", clear.state() or ("!disabled",))
        clear.invoke()
        self.assertEqual(self.panel._status.get(), "实时翻译记录已清空")
        self.assertEqual(self.transcript_text(), "")

    def test_display_controls_do_not_take_the_keyboard(self):
        self.root.deiconify()
        self.root.update()
        self.panel.header.settings_button.invoke()
        self.root.update()
        forced = self.enterContext(patch.object(tk.Misc, "focus_force", autospec=True))
        focused = self.enterContext(patch.object(tk.Misc, "focus_set", autospec=True))
        explanation = self.checkbox("显示术语解释")
        clear = self.button("清空实时翻译记录")
        for control in (explanation, clear, explanation, clear):
            control.invoke()
            self.root.update()
        forced.assert_not_called()
        focused.assert_not_called()
        self.assertNotIn(self.root.focus_get(), (explanation, clear))
        self.assertTrue(self.extended_style(str(self.root)) & WS_EX_NOACTIVATE)

    def addon_line(self):
        return self.panel.settings_page.addon_version_text.get()

    def test_settings_show_both_versions(self):
        self.open_with_blocks("missing")
        self.assertEqual(self.panel.settings_page.program_version_label.cget("text"), f"AzerLator {__version__}")
        self.stays(lambda: self.addon_line() == "游戏里的色块 未检测到", 0.6)
        self.set_block("ok", addon_version=(0, 3, 0))
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 0.3.0")
        self.set_block("missing")
        self.wait_until(self.panel_hidden)
        self.assertEqual(self.addon_line(), "游戏里的色块 0.3.0")
        self.set_block("ok", addon_version=(1, 12, 5))
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 1.12.5")

    def test_settings_describe_incompatible_addon(self):
        self.open_with_blocks("legacy")
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 旧版本")
        self.set_block("newer")
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 比这个程序新")
        self.set_block("ok")
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 0.3.0")
        self.set_block("legacy")
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 旧版本")
        self.set_block("missing")
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 0.3.0")

    def test_addon_line_resets_when_an_incompatible_addon_goes_away(self):
        self.open_with_blocks("newer")
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 比这个程序新")
        self.set_block("missing")
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 未检测到")

    def test_settings_show_unknown_addon_version(self):
        self.open_with_blocks("ok", addon_version=(0, 0, 0))
        self.wait_until(lambda: self.addon_line() == "游戏里的色块 版本未知")
