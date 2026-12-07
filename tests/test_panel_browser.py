import os
from itertools import pairwise
from unittest.mock import patch

import httpx
from panel_case import PanelCase

from azerlator import interface_text
from azerlator.chat_source import ChatRecord, ChatSnapshot, ChatSource
from azerlator.credentials import CredentialStore
from azerlator.languages import UILanguage
from azerlator.panel import Panel
from azerlator.panel_placement import MIN_HEIGHT, MIN_WIDTH
from azerlator.panel_state import View
from azerlator.settings import Settings, SettingsStore
from azerlator.translation_provider import TranslationProvider

MICROSOFT, GOOGLE, OPENAI = TranslationProvider
REFUSED = "微软翻译拒绝了请求，已暂停。过一会儿再试，或换一个翻译服务。"
CHANGED = "谷歌翻译的接口可能变了，已暂停。请换一个翻译服务，或查看有没有新版。"
WHISPER_CODE = 6


class PanelBrowserTests(PanelCase):
    def setUp(self):
        self.enterContext(patch("azerlator.panel_jobs.BROWSER_INTERVAL", 0.0))
        super().setUp()

    def choose(self, provider):
        self.assertTrue(self.panel.service.choose_service(provider))
        self.wait_until(self.panel.jobs.ready)
        self.settle(0.2)

    def status(self):
        return self.panel._status.get()

    def buttons(self):
        panel = self.panel
        return [str(button.cget("text")) for button in (panel._resume_button, panel._main_window_button)
                if button.winfo_manager()]

    def switch_text(self):
        return str(self.panel.header.live_switch.cget("text"))

    def refuse(self, provider=MICROSOFT, status=429):
        self.show_wide()
        self.choose(provider)
        self.start_live()
        self.browser_statuses["Line 1"] = status
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.panel.state.pause_error is not None)
        self.settle(0.2)

    def open_for_a_new_player(self):
        del os.environ["OPENAI_API_KEY"]
        SettingsStore(self.profile).save(Settings())
        self.close_root(self.root)
        self.root = self.make_root()
        self.panel = Panel(self.root, self.client, CredentialStore(self.profile), SettingsStore(self.profile),
                           ChatSource(lambda: self.snapshot), on_service_request=self.count_service_request)
        self.addCleanup(self.panel.jobs.executor.shutdown)
        self.settle(0.3)

    def test_without_a_choice_the_overlay_points_to_the_main_window(self):
        self.open_for_a_new_player()
        self.assertEqual(self.status(), "请在 AzerLator 主窗口选择翻译服务。")
        self.assertEqual(self.buttons(), ["在主窗口设置"])
        self.panel._resume_button.invoke()
        self.assertEqual(self.service_requests, 1)
        self.panel.header.live_switch.invoke()
        self.assertEqual(self.service_requests, 2)
        self.assertEqual(self.panel.settings_page.privacy_note.cget("text"), "请在 AzerLator 主窗口选择翻译服务。")
        self.assertEqual(self.sent, [])

    def test_chat_is_translated_through_microsoft(self):
        self.choose(MICROSOFT)
        self.start_live()
        self.translations["Line 1"] = "第一句"
        self.detected["vamos"] = "zh-Hant"
        self.add_messages(("A", "Line 1"), ("B", "vamos"))
        self.wait_until(lambda: self.lines() == ["[附近] A：第一句", "Line 1", "[附近] B：vamos"])
        self.assertEqual(self.sent, ["Line 1", "vamos"])
        self.assertEqual(self.requests, [])

    def test_the_header_keeps_running_through_every_switch(self):
        self.show_wide()
        self.start_live()
        for number, provider in enumerate((MICROSOFT, GOOGLE, OPENAI, GOOGLE, MICROSOFT, OPENAI), 1):
            with self.subTest(number=number, provider=provider.value):
                self.choose(provider)
                self.assertEqual((self.switch_text(), self.status(), self.buttons()), ("翻译中", "", []))
                self.add_messages(*(("A", f"Line {line}") for line in range(1, number + 1)))
                self.wait_until(lambda: f"Line {self.snapshot.watermark}" in self.lines())

    def test_switching_away_from_a_refusal_continues(self):
        self.refuse()
        self.choose(GOOGLE)
        self.assertEqual((self.switch_text(), self.status(), self.buttons()), ("翻译中", "", []))

    def test_switching_to_openai_without_a_key_says_why_translation_stopped(self):
        self.open_for_a_new_player()
        self.show_wide()
        self.choose(MICROSOFT)
        self.start_live()
        self.assertTrue(self.panel.service.choose_service(OPENAI))
        self.wait_until(lambda: self.panel.state.pause_error is not None)
        self.settle(0.2)
        self.assertEqual(self.switch_text(), "已暂停")
        self.assertTrue(self.status().startswith("翻译已暂停 · "))
        self.assertIn("API Key", self.status())
        self.assertEqual(self.buttons(), ["在主窗口设置"])

    def test_a_refusal_shows_two_buttons_and_retry_continues(self):
        self.refuse()
        self.assertEqual(self.status(), REFUSED)
        self.assertEqual(self.buttons(), ["重试", "打开主窗口"])
        self.assertEqual(self.switch_text(), "已暂停")
        self.panel._resume_button.invoke()
        self.settle(0.3)
        self.assertEqual((self.buttons(), self.status(), self.switch_text()), ([], "", "翻译中"))
        self.add_messages(("A", "Line 1"), ("B", "Line 2"))
        self.wait_until(lambda: self.lines() == ["[附近] A：Line 1", "[附近] B：收到。", "Line 2"])
        self.assertEqual(self.sent, ["Line 1", "Line 2"])

    def test_a_changed_endpoint_is_named(self):
        self.refuse(GOOGLE, 404)
        self.assertEqual(self.status(), CHANGED)
        self.assertEqual(self.buttons(), ["重试", "打开主窗口"])

    def test_the_header_switch_also_retries(self):
        self.refuse()
        self.panel.header.live_switch.invoke()
        self.settle(0.3)
        self.assertEqual((self.buttons(), self.status(), self.switch_text()), ([], "", "翻译中"))

    def test_open_main_window_goes_to_the_service_section(self):
        self.refuse()
        self.panel._main_window_button.invoke()
        self.assertEqual((self.service_requests, self.show_calls), (1, 0))
        self.assertEqual(self.status(), REFUSED)

    def test_buttons_and_status_do_not_overlap_in_the_narrowest_overlay(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        for language in UILanguage:
            with self.subTest(language=language.value):
                interface_text.use(language)
                self.snapshot = ChatSnapshot(self.tab, 0, 0, ())
                self.reopen()
                self.wait_until(lambda: self.panel.jobs.model_job is None)
                self.refuse()
                self.root.geometry(f"{MIN_WIDTH}x{MIN_HEIGHT}")
                self.settle(0.4)
                panel = self.panel
                footer = panel._footer
                label = panel._status_label
                row = sorted((panel._resume_button, panel._main_window_button, panel._grip),
                             key=lambda part: part.winfo_x())
                for left, right in pairwise(row):
                    self.assertLessEqual(left.winfo_x() + left.winfo_width(), right.winfo_x())
                self.assertGreaterEqual(row[0].winfo_x(), 0)
                self.assertLessEqual(row[-1].winfo_x() + row[-1].winfo_width(), footer.winfo_width())
                self.assertLessEqual(label.winfo_y() + label.winfo_height(), row[0].winfo_y())
                self.assertLessEqual((label.winfo_reqwidth(), label.winfo_reqheight()),
                                     (label.winfo_width(), label.winfo_height()))
                self.assertLess(footer.winfo_height(), self.root.winfo_height() // 2)

    def test_status_sits_beside_the_buttons_in_a_wide_overlay(self):
        self.refuse()
        panel = self.panel
        label = panel._status_label
        self.assertLessEqual(label.winfo_x() + label.winfo_width(), panel._resume_button.winfo_x())
        self.assertLess(label.winfo_y(), panel._resume_button.winfo_y() + panel._resume_button.winfo_height())
        self.root.geometry(f"{MIN_WIDTH}x{MIN_HEIGHT}")
        self.settle(0.4)
        self.assertLessEqual(label.winfo_y() + label.winfo_height(), panel._resume_button.winfo_y())
        self.root.geometry("560x420")
        self.settle(0.4)
        self.assertLessEqual(label.winfo_x() + label.winfo_width(), panel._resume_button.winfo_x())

    def test_openai_pauses_keep_one_button(self):
        self.start_live()
        self.outcomes["Line 1"] = lambda _request: httpx.Response(
            429, json={"error": {"code": "insufficient_quota", "message": "quota"}})
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.panel.state.pause_error is not None)
        self.settle(0.2)
        self.assertEqual(self.buttons(), ["重试"])
        self.assertTrue(self.status().startswith("翻译已暂停 · "))

    def test_privacy_note_names_the_company(self):
        note = self.panel.settings_page.privacy_note
        self.assertEqual(note.cget("text"), "聊天正文和同频道前文会发送给 OpenAI。")
        self.choose(MICROSOFT)
        self.assertEqual(note.cget("text"), "聊天正文会发送给微软，对方可能保存这些文字。")
        self.choose(GOOGLE)
        self.assertEqual(note.cget("text"), "聊天正文会发送给谷歌，对方可能保存这些文字。")
        self.choose(OPENAI)
        self.assertEqual(note.cget("text"), "聊天正文和同频道前文会发送给 OpenAI。")

    def test_term_explanations_are_greyed_out(self):
        page = self.panel.settings_page
        self.choose(MICROSOFT)
        self.assertTrue(page.explanation_switch.instate(["disabled", "selected"]))
        self.assertIn("微软和谷歌翻译不支持术语解释", self.texts(self.shown_in(View.SETTINGS)))
        self.start_live()
        self.add_messages(("A", "brb"))
        self.wait_until(lambda: self.lines() == ["[附近] A：马上回来", "brb", "brb = be right back"])
        self.assertEqual(self.sent, [])
        self.choose(OPENAI)
        self.assertTrue(page.explanation_switch.instate(["!disabled", "selected"]))
        self.assertNotIn("微软和谷歌翻译不支持术语解释", self.texts(self.shown_in(View.SETTINGS)))
        self.assertTrue(self.stored_settings().show_term_explanation)

    def shown_in(self, view):
        return [widget for widget in self.descendants(self.panel._pages[view]) if widget.winfo_manager()]

    def test_the_daily_limit_does_not_stop_microsoft(self):
        self.panel.state.limit_reached = True
        with patch.object(self.panel.jobs.usage, "limit_reached", return_value=True):
            self.show_wide()
            self.choose(MICROSOFT)
            self.start_live()
            self.add_messages(("A", "Line 1"))
            self.wait_until(lambda: self.lines() == ["[附近] A：收到。", "Line 1"])
            self.assertEqual((self.status(), self.buttons(), self.switch_text()), ("", [], "翻译中"))

    def test_whispers_still_need_the_switch(self):
        def whisper(*texts):
            records = tuple(ChatRecord(index, WHISPER_CODE, "Jaina", body) for index, body in enumerate(texts, 1))
            self.snapshot = ChatSnapshot(self.tab, 0, len(records), records)

        self.choose(MICROSOFT)
        self.start_live()
        whisper("Secret 1")
        self.stays(lambda: self.sent == [], 0.4)
        self.panel._whispers.set(True)
        self.panel._toggle_whispers()
        self.settle(0.3)
        whisper("Secret 1", "Secret 2")
        self.wait_until(lambda: self.sent == ["Secret 2"])
