import unittest
from concurrent.futures import Future
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import Mock

from azerlator.abbreviations import lookup
from azerlator.auth import APIKeyRejected
from azerlator.chat_source import ChatMessage, ChatTab, MessageOrigin
from azerlator.languages import TargetLanguage
from azerlator.live_translation import (
    LiveTranslation,
    LiveTranslationResult,
    PendingTranslation,
    RateLimitHold,
)
from azerlator.openai_client import (
    ModelOption,
    ModelUnavailable,
    QuotaExceeded,
    StreamInterrupted,
)
from azerlator.panel_jobs import TranslationJobs
from azerlator.panel_state import TRANSCRIPT_LIMIT, PanelState, View
from azerlator.settings import Settings
from azerlator.translation import TranslationResult
from azerlator.translation_provider import TranslationProvider

TAB = ChatTab(11, 1, 1)
OTHER_TAB = ChatTab(11, 2, 2)
MESSAGE = ChatMessage("say", "Example", "LoS around the corner.", datetime.now(UTC))
RESULT = LiveTranslationResult(TAB, MESSAGE, TranslationResult("绕到拐角卡视线。", "LoS 指卡视线。"), 1)


def waiting(order, text):
    return PendingTranslation(order, replace(MESSAGE, text=text), (), TranslationProvider.OPENAI)


def translated(order, text, translation):
    return LiveTranslationResult(TAB, replace(MESSAGE, text=text), TranslationResult(translation), order)


class PanelStateTests(unittest.TestCase):
    def setUp(self):
        self.state = PanelState(Settings(model_id="gpt-6-luna", translation_service="openai"))

    def test_preserves_the_name_of_a_numbered_chat_channel(self):
        message = replace(MESSAGE, channel="channel", channel_scope="LookingForGroup")
        self.state.observe_tab(TAB)
        self.state.add_live_result(replace(RESULT, message=message))
        row, = self.state.visible_translations()
        self.assertEqual(row.channel_name, "LookingForGroup")

    def test_rows_carry_the_message_origin(self):
        first, second = MessageOrigin(11, 1, 5), MessageOrigin(11, 2, 6)
        self.state.observe_tab(TAB)
        self.state.add_live_result(replace(RESULT, message=replace(MESSAGE, origin=first)))
        self.state.set_pending_messages((PendingTranslation(2, replace(MESSAGE, origin=second), (),
                                                             TranslationProvider.OPENAI),))
        self.assertEqual([row.origin for row in self.state.visible_translations()], [first, second])

    def test_waiting_originals_do_not_displace_completed_translations(self):
        self.state.observe_tab(TAB)
        self.state.add_live_result(RESULT)
        pending = tuple(waiting(index, f"Public sample {index}") for index in range(2, 112))
        self.state.set_pending_messages(pending)
        rows = self.state.visible_translations()
        self.assertEqual(rows[0].text, RESULT.translation.text)
        self.assertEqual([row.original for row in rows[1:]], [item.message.text for item in pending])

    def test_rows_follow_message_order_when_later_translations_finish_first(self):
        self.state.observe_tab(TAB)
        self.state.set_pending_messages(tuple(waiting(order, f"Line {order}") for order in range(1, 5)))
        self.state.add_live_result(translated(3, "Line 3", "三"))
        self.state.set_pending_messages(tuple(waiting(order, f"Line {order}") for order in (1, 2, 4)))
        self.assertEqual([(row.order, row.text, row.original) for row in self.state.visible_translations()], [
            (1, None, "Line 1"), (2, None, "Line 2"), (3, "三", "Line 3"), (4, None, "Line 4"),
        ])
        self.state.settings = replace(self.state.settings, show_original=False)
        self.state.add_live_result(translated(1, "Line 1", "一"))
        self.assertEqual([row.text for row in self.state.visible_translations()], ["一", "三"])

    def test_a_result_still_listed_as_waiting_is_shown_once(self):
        self.state.observe_tab(TAB)
        self.state.set_pending_messages((waiting(1, "Line 1"),))
        self.state.add_live_result(translated(1, "Line 1", "一"))
        self.assertEqual([row.text for row in self.state.visible_translations()], ["一"])

    def test_transcript_limit_keeps_the_latest_messages_by_arrival(self):
        self.state.observe_tab(TAB)
        for order in range(2, TRANSCRIPT_LIMIT + 2):
            self.state.add_live_result(translated(order, f"Line {order}", str(order)))
        self.state.add_live_result(translated(1, "Line 1", "1"))
        orders = [row.order for row in self.state.visible_translations()]
        self.assertEqual(orders, list(range(2, TRANSCRIPT_LIMIT + 2)))
        self.state.add_live_result(translated(TRANSCRIPT_LIMIT + 2, "Newest", "new"))
        self.assertEqual(self.state.visible_translations()[0].order, 3)

    def test_shows_original_by_default_and_can_hide_it(self):
        self.state.observe_tab(TAB)
        self.state.add_live_result(RESULT)
        self.assertEqual(self.state.visible_translations()[0].original, MESSAGE.text)
        self.state.settings = replace(self.state.settings, show_original=False)
        row, = self.state.visible_translations()
        self.assertIsNone(row.original)
        self.assertEqual((row.channel, row.sender, row.text, row.explanation), (
            "say", "Example", "绕到拐角卡视线。", "LoS 指卡视线。",
        ))
        self.state.settings = replace(self.state.settings, show_original=True)
        self.assertEqual(self.state.visible_translations()[0].original, MESSAGE.text)

    def test_unchanged_result_shows_one_line(self):
        self.state.observe_tab(TAB)
        whisper = replace(MESSAGE, channel="whisper", text="谢谢老板，我马上过来")
        self.state.add_live_result(LiveTranslationResult(
            TAB, whisper, TranslationResult(" 谢谢老板，我马上过来\n"), 1,
        ))
        for original in (True, False):
            with self.subTest(show_original=original):
                self.state.settings = replace(self.state.settings, show_original=original)
                row, = self.state.visible_translations()
                self.assertIsNone(row.original)
                self.assertEqual(row.text, " 谢谢老板，我马上过来\n")

    def test_translated_result_still_shows_original(self):
        self.state.observe_tab(TAB)
        self.state.add_live_result(translated(1, "ありがとう", "谢谢"))
        for original, expected in ((True, "ありがとう"), (False, None)):
            with self.subTest(show_original=original):
                self.state.settings = replace(self.state.settings, show_original=original)
                row, = self.state.visible_translations()
                self.assertEqual((row.text, row.original), ("谢谢", expected))

    def test_switching_views_preserves_reply_draft(self):
        self.state.change_view(View.REPLY)
        self.state.reply_draft = "我来打断。"
        self.state.change_view(View.LIVE)
        self.state.change_view(View.SETTINGS)
        self.state.change_view(View.REPLY)
        self.assertEqual(self.state.reply_draft, "我来打断。")

    def test_saved_style_applies_to_next_request(self):
        self.state.reply_draft = "我来打断。"
        self.state.settings = replace(self.state.settings, style_prompt="用最短的句子")
        self.assertEqual(self.state.reply_request().style_prompt, "用最短的句子")
        self.assertEqual(self.state.live_policy().style_prompt, "用最短的句子")
        self.state.settings = replace(self.state.settings, style_prompt=Settings().style_prompt)
        self.assertEqual(self.state.reply_request().style_prompt, Settings().style_prompt)
        self.assertEqual(self.state.live_policy().style_prompt, Settings().style_prompt)

    def test_requests_follow_the_saved_target_language(self):
        self.state.reply_draft = "我来打断。"
        self.assertIs(self.state.reply_request().target, TargetLanguage.ZH_HANS)
        self.assertIs(self.state.live_policy().target, TargetLanguage.ZH_HANS)
        self.state.settings = replace(self.state.settings, target_language="ja")
        self.assertIs(self.state.reply_request().target, TargetLanguage.JA)
        self.assertIs(self.state.live_policy().target, TargetLanguage.JA)
        self.state.settings = replace(self.state.settings, target_language="xx")
        self.assertIs(self.state.reply_request().target, TargetLanguage.ZH_HANS)

    def test_copy_uses_only_completed_reply_text(self):
        self.state.reply_draft = "我来打断。"
        self.assertIsNone(self.state.copy_text)
        request = self.state.reply_request()
        self.state.complete_reply(request, TranslationResult("I'll kick.", "kick 指打断。"))
        self.assertEqual(self.state.copy_text, "I'll kick.")
        self.state.record_error(StreamInterrupted("连接中断"))
        self.assertEqual(self.state.copy_text, "I'll kick.")

    def test_local_result_keeps_the_current_error(self):
        self.state.observe_tab(TAB)
        self.state.record_error(StreamInterrupted("连接中断"))
        error = self.state.error
        self.state.add_live_result(translated(1, "ty", "谢谢"), local=True)
        self.assertEqual(self.state.error, error)
        self.assertNotEqual(error, "")
        self.state.add_live_result(translated(2, "Pull", "拉怪"))
        self.assertEqual(self.state.error, "")

    def test_pausing_preserves_existing_results(self):
        self.state.observe_tab(TAB)
        self.state.add_live_result(RESULT)
        self.state.reply_draft = "我来打断。"
        self.state.complete_reply(self.state.reply_request(), TranslationResult("I'll kick."))
        for error in (QuotaExceeded("额度不足"), APIKeyRejected("密钥无效"), ModelUnavailable("模型不可用")):
            with self.subTest(error=error):
                self.state.resume()
                self.state.live_enabled = True
                self.state.record_error(error)
                self.assertFalse(self.state.live_policy().enabled)
                self.assertEqual(self.state.pause_reason, str(error))
                self.assertEqual(self.state.copy_text, "I'll kick.")
                self.assertEqual(len(self.state.visible_translations()), 1)

    def test_retains_results_on_focus_loss_and_rejects_results_from_previous_tab(self):
        self.state.observe_tab(TAB)
        self.assertTrue(self.state.add_live_result(RESULT))
        self.state.observe_tab(None)
        self.assertEqual(len(self.state.visible_translations()), 1)
        self.state.observe_tab(OTHER_TAB)
        self.assertFalse(self.state.add_live_result(RESULT))
        self.assertEqual(self.state.visible_translations(), ())

    def test_live_and_whisper_require_separate_opt_in(self):
        self.assertFalse(self.state.live_policy().allows_channel("say"))
        self.state.live_enabled = True
        self.assertTrue(self.state.live_policy().allows_channel("say"))
        self.assertFalse(self.state.live_policy().allows_channel("whisper"))
        self.state.whispers_enabled = True
        self.assertTrue(self.state.live_policy().allows_channel("whisper"))

    def test_live_policy_follows_saved_channel_selection(self):
        self.state.live_enabled = True
        self.state.settings = replace(
            self.state.settings, live_channels=("party",), live_channel_names=(("trade", "交易 - 英语 3"),),
        )
        policy = self.state.live_policy()
        self.assertTrue(policy.allows_channel("party"))
        self.assertTrue(policy.allows_channel("trade", "交易 - 英语 3"))
        self.assertFalse(policy.allows_channel("trade", "交易 - 城市 2"))
        self.assertFalse(policy.allows_channel("say"))
        self.assertFalse(policy.allows_channel("whisper"))
        self.state.whispers_enabled = True
        self.assertTrue(self.state.live_policy().allows_channel("whisper"))
        self.assertTrue(self.state.live_policy().allows_channel("bnet_whisper"))

    def test_clearing_every_saved_channel_allows_only_whispers_when_opted_in(self):
        self.state.live_enabled = True
        self.state.whispers_enabled = True
        self.state.settings = replace(self.state.settings, live_channels=(), live_channel_names=())
        policy = self.state.live_policy()
        self.assertFalse(any(policy.allows_channel(channel) for channel in ("say", "party", "trade", "guild")))
        self.assertTrue(policy.allows_channel("whisper"))

    def test_reply_preview_identifies_previous_draft(self):
        self.state.reply_draft = "我来打断。"
        request = self.state.reply_request()
        self.state.reply_draft = "等我回蓝。"
        self.state.complete_reply(request, TranslationResult("I'll kick."))
        self.assertTrue(self.state.reply_is_previous)
        self.assertEqual(self.state.copy_text, "I'll kick.")

    def test_reply_waits_for_live_result_to_check_for_pause(self):
        self.state.reply_draft = "我来打断。"
        jobs = TranslationJobs.__new__(TranslationJobs)
        jobs.state = self.state
        jobs.service = Mock()
        jobs.ready = Mock(return_value=True)
        jobs.executor = Mock()
        jobs.model_job = None
        jobs.reply_job = None
        jobs.pending_reply = None
        jobs._hold = RateLimitHold()
        live_job = Future()
        live_job.set_exception(QuotaExceeded("额度不足"))
        jobs.live_jobs = {live_job: (Mock(), Mock())}

        jobs.queue_reply()
        jobs.executor.submit.assert_not_called()

    def test_pending_reply_uses_style_at_submission(self):
        self.state.reply_draft = "我来打断。"
        jobs = TranslationJobs.__new__(TranslationJobs)
        jobs.state = self.state
        jobs.service = Mock()
        jobs.ready = Mock(return_value=True)
        jobs.executor = Mock()
        jobs.pending_reply = self.state.reply_request()
        jobs.live_jobs = {}
        jobs.reply_job = None
        jobs._hold = RateLimitHold()
        self.state.settings = replace(self.state.settings, style_prompt="尽量简短")

        jobs.start_pending_reply()
        request = jobs.executor.submit.call_args.args[1]
        self.assertEqual(request.style_prompt, "尽量简短")
        self.assertEqual(request.text, "我来打断。")

    def test_old_model_error_does_not_remove_current_model(self):
        jobs = TranslationJobs.__new__(TranslationJobs)
        jobs.state = self.state
        jobs.live = None
        jobs.models = {
            "Old": ModelOption("gpt-5-nano", "Old"),
            "Current": ModelOption("gpt-6-luna", "Current"),
        }
        job = Future()
        job.set_exception(ModelUnavailable("旧模型已不可用"))

        jobs.get_result(job, model_id="gpt-5-nano")
        self.assertIn("Current", jobs.models)
        self.assertNotIn("Old", jobs.models)
        self.assertFalse(self.state.pause_reason)

    def test_refresh_reports_that_saved_model_is_missing(self):
        jobs = TranslationJobs.__new__(TranslationJobs)
        jobs.state = self.state
        jobs.live = LiveTranslation()
        jobs.apply_policy = Mock()

        jobs.accept_models(Mock(base_url="", provider="OpenAI"), [ModelOption("gpt-5-nano", "GPT-5 nano")])
        self.assertIsInstance(self.state.pause_error, ModelUnavailable)
        self.assertIn("已保存", self.state.pause_reason)

    def test_success_clears_transient_error_without_resuming_pause(self):
        self.state.observe_tab(TAB)
        self.state.record_error(StreamInterrupted("连接中断"))
        self.state.add_live_result(RESULT)
        self.assertEqual(self.state.error, "")
        self.state.record_error(QuotaExceeded("额度不足"))
        self.state.add_live_result(RESULT)
        self.assertEqual(self.state.pause_reason, "额度不足")

    def test_paused_results_are_available_when_returning_to_the_same_game_tab(self):
        self.state.observe_tab(TAB)
        self.state.add_live_result(RESULT)
        self.state.record_error(QuotaExceeded("额度不足"))
        self.state.observe_tab(OTHER_TAB)
        self.assertEqual(self.state.visible_translations(), ())
        self.state.observe_tab(ChatTab(TAB.session, 3, TAB.tab_id))
        self.assertEqual(len(self.state.visible_translations()), 1)
        self.state.observe_tab(ChatTab(12, 1, TAB.tab_id))
        self.assertEqual(self.state.visible_translations(), ())


class DisplayControlStateTests(unittest.TestCase):
    def setUp(self):
        self.state = PanelState(Settings(model_id="gpt-6-luna", translation_service="openai"))
        self.state.observe_tab(TAB)

    def show(self, *, original=True, explanation=True):
        self.state.settings = replace(
            self.state.settings, show_original=original, show_term_explanation=explanation,
        )

    def test_hiding_explanations_hides_model_and_dictionary_explanations(self):
        brb = replace(MESSAGE, text="brb")
        self.state.add_live_result(RESULT)
        self.state.add_live_result(LiveTranslationResult(TAB, brb, lookup("brb"), 2), local=True)
        shown = self.state.visible_translations()
        self.assertTrue(all(row.explanation for row in shown))
        self.show(explanation=False)
        hidden = self.state.visible_translations()
        self.assertEqual([row.explanation for row in hidden], [None, None])
        self.assertEqual([(row.text, row.original) for row in hidden], [(row.text, row.original) for row in shown])
        self.show()
        self.assertEqual(self.state.visible_translations(), shown)

    def test_explanations_ignore_show_original(self):
        self.state.add_live_result(RESULT)
        for original in (True, False):
            for explanation in (True, False):
                with self.subTest(original=original, explanation=explanation):
                    self.show(original=original, explanation=explanation)
                    row, = self.state.visible_translations()
                    self.assertEqual(row.explanation, RESULT.translation.term_explanation if explanation else None)

    def test_live_policy_follows_explanation_setting(self):
        self.assertTrue(self.state.live_policy().explain_terms)
        self.show(explanation=False)
        self.assertFalse(self.state.live_policy().explain_terms)

    def test_clear_live_empties_every_tab(self):
        self.state.add_live_result(RESULT)
        self.state.observe_tab(OTHER_TAB)
        self.state.add_live_result(replace(RESULT, tab=OTHER_TAB))
        self.state.set_pending_messages((waiting(2, "Still waiting"),))
        self.state.clear_live()
        self.assertEqual(self.state.visible_translations(), ())
        self.state.observe_tab(TAB)
        self.assertEqual(self.state.visible_translations(), ())
        self.assertFalse(self.state.has_live_results)

    def test_results_after_clear_are_shown(self):
        self.state.add_live_result(RESULT)
        self.state.set_pending_messages((waiting(2, "Still waiting"),))
        self.state.clear_live()
        self.state.add_live_result(translated(3, "After clear", "清空之后"))
        self.assertEqual([row.text for row in self.state.visible_translations()], ["清空之后"])
