from datetime import date
from tkinter import font, ttk
from unittest.mock import patch

from panel_case import PanelCase

from azerlator import interface_text
from azerlator.auth import APIKeyRequired
from azerlator.desktop_text import text as desktop_words
from azerlator.languages import UILanguage
from azerlator.panel_state import View
from azerlator.panel_text import text as panel_words
from azerlator.panel_usage import LimitOutcome
from azerlator.settings import SettingsStore
from azerlator.usage import DayUsage, Usage, UsageStore

LIMIT_STATUS = "今天的用量已达到每日上限，实时翻译已暂停，明天自动恢复。可在主窗口的「token 用量」一栏调高上限。"


class PanelUsageTests(PanelCase):
    def reach_limit(self):
        self.assertIs(self.panel.usage.save_limit("1000"), LimitOutcome.SAVED)
        self.panel.jobs.usage.record(Usage(900, 100))
        self.wait_until(lambda: self.panel.state.limit_reached)

    def test_recent_lists_today_before_any_request(self):
        self.assertEqual(self.panel.usage.recent(), ((date.today(), DayUsage()),))

    def test_recent_follows_new_requests_and_they_are_saved(self):
        usage = self.panel.jobs.usage
        usage.record(Usage(61200, 7950))
        usage.record(None)
        self.assertEqual(self.panel.usage.recent(), ((date.today(), DayUsage(2, 61200, 7950, 1)),))
        self.wait_until(lambda: UsageStore(self.profile).load() == {date.today(): DayUsage(2, 61200, 7950, 1)})

    def test_limit_is_absent_by_default_and_saved_from_typed_text(self):
        control = self.panel.usage
        self.assertEqual(control.limit(), 0)
        self.assertIs(control.save_limit(" 200,000 "), LimitOutcome.SAVED)
        self.assertEqual(control.limit(), 200000)
        self.assertEqual(self.stored_settings().daily_token_limit, 200000)
        self.assertIs(control.save_limit(""), LimitOutcome.REMOVED)
        self.assertEqual(self.stored_settings().daily_token_limit, 0)
        self.assertIs(control.save_limit("0"), LimitOutcome.REMOVED)

    def test_saved_limit_is_read_after_reopening(self):
        self.panel.usage.save_limit("5000")
        self.reopen()
        self.assertEqual(self.panel.usage.limit(), 5000)

    def test_limit_that_is_not_a_whole_number_is_refused(self):
        self.panel.usage.save_limit("5000")
        for typed in ("abc", "-5", "1.5", "５０００"):
            with self.subTest(typed=typed):
                self.assertIs(self.panel.usage.save_limit(typed), LimitOutcome.INVALID)
                self.assertEqual(self.stored_settings().daily_token_limit, 5000)
                self.assertEqual(self.panel.state.error, "")

    def test_limit_that_cannot_be_stored_keeps_the_previous_one(self):
        self.panel.usage.save_limit("5000")
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.assertIs(self.panel.usage.save_limit("9000"), LimitOutcome.UNSAVED)
        self.assertEqual(self.panel.usage.limit(), 5000)
        self.panel._update_controls()
        self.assertEqual(self.panel._status.get(), "无法保存本地设置。")

    def test_reaching_the_limit_pauses_live_translation_and_points_to_the_main_window(self):
        self.start_live()
        self.reach_limit()
        self.wait_until(lambda: self.panel._status.get() == LIMIT_STATUS)
        self.assertTrue(self.panel.state.live_enabled)
        self.assertEqual(self.panel.header.live_switch.cget("text"), "已暂停")
        self.add_messages(("A", "Line 1"))
        self.stays(lambda: self.sent == [], 0.4)
        self.assertTrue(self.panel._status_label.winfo_manager())
        button = self.panel._resume_button
        self.assertTrue(button.winfo_manager())
        self.assertEqual(button.cget("text"), "在主窗口调整")
        button.invoke()
        self.assertEqual((self.usage_requests, self.service_requests), (1, 0))
        self.assertTrue(self.panel.state.limit_reached)

    def test_limit_button_shows_its_whole_label_in_every_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        self.show_wide()
        self.start_live()
        self.reach_limit()
        button = self.panel._resume_button
        label_font = font.nametofont(ttk.Style(self.root).lookup("TButton", "font"))
        for language in UILanguage:
            with self.subTest(language=language):
                interface_text.use(language)
                self.panel._update_controls()
                self.root.update()
                self.assertTrue(button.winfo_manager())
                self.assertGreaterEqual(button.winfo_width(), label_font.measure(button.cget("text")) + 8)
                remaining = button.master.winfo_width() - button.winfo_width()
                self.assertLessEqual(int(self.panel._status_label.cget("wraplength")), remaining)

    def test_limit_status_names_the_usage_section_in_every_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        for language in UILanguage:
            interface_text.use(language)
            self.assertIn(desktop_words.USAGE_HEADING, panel_words.LIMIT_REACHED_STATUS)

    def test_removing_the_limit_resumes_live_translation(self):
        self.start_live()
        self.reach_limit()
        self.wait_until(lambda: self.panel._resume_button.winfo_manager())
        self.assertIs(self.panel.usage.save_limit(""), LimitOutcome.REMOVED)
        self.assertFalse(self.panel.state.limit_reached)
        self.wait_until(lambda: self.panel.header.live_switch.cget("text") == "翻译中")
        self.assertNotEqual(self.panel._status.get(), LIMIT_STATUS)
        self.assertFalse(self.panel._resume_button.winfo_manager())
        self.settle(0.3)
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.sent == ["Line 1"])

    def test_limit_status_is_not_shown_while_the_switch_is_off(self):
        self.reach_limit()
        self.settle(0.2)
        self.assertNotEqual(self.panel._status.get(), LIMIT_STATUS)
        self.assertFalse(self.panel._resume_button.winfo_manager())

    def test_key_problem_takes_the_button_before_the_limit(self):
        self.start_live()
        self.reach_limit()
        self.panel.state.record_error(APIKeyRequired("请配置有效的 API Key。"))
        self.panel._update_controls()
        button = self.panel._resume_button
        self.assertEqual(button.cget("text"), "在主窗口设置")
        button.invoke()
        self.assertEqual((self.usage_requests, self.service_requests), (0, 1))

    def test_settings_page_has_no_usage_table_or_limit_field(self):
        self.panel._show_view(View.SETTINGS)
        self.root.update()
        notes = "".join(self.texts(self.descendants(self.panel._pages[View.SETTINGS])))
        for phrase in ("每日上限", "未统计", "只统计本机发出的翻译请求"):
            self.assertNotIn(phrase, notes)
