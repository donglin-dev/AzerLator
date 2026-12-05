from threading import Event
from time import monotonic, sleep

import httpx
from panel_case import PanelCase

from azerlator.chat_source import (
    ChatSnapshot,
    ChatTab,
)
from azerlator.panel_state import View


class PanelJobsTests(PanelCase):
    def test_three_requests_run_together_and_later_results_fill_in_place(self):
        texts = ("Line 1", "Line 2", "Line 3", "Line 4")
        self.hold(*texts)
        self.translations = {"Line 2": "二", "Line 3": "三", "Line 4": "四"}

        def timed_out(request):
            raise httpx.ReadTimeout("timeout", request=request)

        self.outcomes["Line 1"] = timed_out
        self.start_live()
        self.add_messages(*zip("ABCD", texts, strict=True))
        self.wait_until(lambda: sorted(self.sent) == ["Line 1", "Line 2", "Line 3"])
        self.stays(lambda: len(self.sent) == 3, 0.4)
        self.gates["Line 3"].set()
        self.wait_until(lambda: self.lines() == [
            "[附近] A：翻译中…", "Line 1", "[附近] B：翻译中…", "Line 2",
            "[附近] C：三", "Line 3", "[附近] D：翻译中…", "Line 4",
        ])
        self.wait_until(lambda: self.sent[-1] == "Line 4")
        self.gates["Line 1"].set()
        self.wait_until(lambda: self.panel.state.error == "等待 OpenAI 翻译响应超时。")
        self.wait_until(lambda: self.lines()[:2] == ["[附近] B：翻译中…", "Line 2"])
        self.gates["Line 2"].set()
        self.gates["Line 4"].set()
        self.wait_until(lambda: self.lines() == [
            "[附近] B：二", "Line 2", "[附近] C：三", "Line 3", "[附近] D：四", "Line 4",
        ])
        self.assertEqual(len(self.sent), 4)

    def test_hidden_originals_show_finished_translations_in_message_order(self):
        texts = ("Line 1", "Line 2", "Line 3")
        self.hold(*texts)
        self.translations = {"Line 1": "一", "Line 2": "二", "Line 3": "三"}
        self.panel.settings_page.original.set(False)
        self.panel.settings_page.toggle_original()
        self.start_live()
        self.add_messages(*zip("ABC", texts, strict=True))
        self.wait_until(lambda: len(self.sent) == 3)
        self.gates["Line 3"].set()
        self.wait_until(lambda: self.lines() == ["[附近] C：三"])
        self.gates["Line 1"].set()
        self.wait_until(lambda: self.lines() == ["[附近] A：一", "[附近] C：三"])
        self.gates["Line 2"].set()
        self.wait_until(lambda: self.lines() == ["[附近] A：一", "[附近] B：二", "[附近] C：三"])

    def test_reply_preview_takes_the_next_free_request_slot(self):
        texts = ("Line 1", "Line 2", "Line 3", "Line 4")
        self.hold(*texts)
        self.start_live()
        self.add_messages(*zip("ABCD", texts, strict=True))
        self.wait_until(lambda: len(self.sent) == 3)
        self.panel.header.tabs.select(1)
        self.wait_until(lambda: self.panel.state.view == View.REPLY)
        self.panel.reply_page.draft.insert("1.0", "我来打断。")
        self.wait_until(lambda: self.panel.state.reply_draft == "我来打断。")
        self.panel.reply_page.preview.invoke()
        self.stays(lambda: len(self.sent) == 3, 0.3)
        self.gates["Line 1"].set()
        self.wait_until(lambda: len(self.sent) == 4)
        self.assertEqual(self.sent[3], "我来打断。")
        self.wait_until(lambda: self.panel.state.copy_text == "收到。")
        self.wait_until(lambda: len(self.sent) == 5)
        self.assertEqual(self.sent[4], "Line 4")

    def test_rate_limit_holds_new_requests_and_retries_the_message_in_order(self):
        texts = ("Line 1", "Line 2", "Line 3", "Line 4")
        self.hold("Line 2", "Line 3")
        limited_at = []

        def rate_limited(_request):
            limited_at.append(monotonic())
            return httpx.Response(429, json={"error": {"code": "rate_limit_exceeded"}},
                                  headers={"retry-after-ms": "800"})

        self.outcomes["Line 1"] = rate_limited
        self.translations = {"Line 1": "一"}
        self.start_live()
        self.add_messages(*zip("ABCD", texts, strict=True))
        self.wait_until(lambda: limited_at)
        while monotonic() < limited_at[0] + 0.5:
            self.root.update()
            self.assertEqual(sorted(self.sent), ["Line 1", "Line 2", "Line 3"])
            sleep(0.01)
        self.assertIn("频繁", self.panel.state.error)
        self.wait_until(lambda: len(self.sent) == 5)
        self.assertEqual(self.sent[3:], ["Line 1", "Line 4"])
        self.wait_until(lambda: self.lines()[0] == "[附近] A：一")
        self.assertEqual(self.panel.state.error, "")

    def test_dictionary_hit_appears_without_a_request(self):
        self.start_live()
        self.add_messages(("A", "ty"))
        self.wait_until(lambda: self.lines() and self.lines()[0].startswith("[附近] A：谢谢"))
        self.assertEqual(self.sent, [])

    def test_dictionary_hit_appears_while_requests_are_held_by_a_rate_limit(self):
        self.hold("Line 2")
        self.outcomes["Line 1"] = lambda _request: httpx.Response(
            429, json={"error": {"code": "rate_limit_exceeded"}}, headers={"retry-after-ms": "2000"})
        self.start_live()
        self.add_messages(("A", "Line 1"), ("B", "Line 2"))
        self.wait_until(lambda: "频繁" in self.panel.state.error)
        self.add_messages(("A", "Line 1"), ("B", "Line 2"), ("C", "gg"))
        self.wait_until(lambda: any(line.startswith("[附近] C：打得好") for line in self.lines()))
        self.assertIn("频繁", self.panel.state.error)

    def test_quota_error_pauses_without_sending_waiting_messages(self):
        texts = ("Line 1", "Line 2", "Line 3", "Line 4")
        self.hold("Line 2", "Line 3")
        self.outcomes["Line 1"] = lambda _request: httpx.Response(
            429, json={"error": {"code": "insufficient_quota"}},
        )
        self.start_live()
        self.add_messages(*zip("ABCD", texts, strict=True))
        self.wait_until(lambda: self.panel.state.pause_reason)
        self.gates["Line 2"].set()
        self.gates["Line 3"].set()
        self.wait_until(lambda: not self.panel.jobs.live_jobs)
        self.stays(lambda: "Line 4" not in self.sent, 0.3)

    def test_results_requested_before_a_pause_are_dropped_after_resuming(self):
        self.hold("Line 1")
        self.start_live()
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.sent == ["Line 1"])
        self.panel.settings_page.live_button.invoke()
        self.panel.settings_page.live_button.invoke()
        self.gates["Line 1"].set()
        self.wait_until(lambda: not self.panel.jobs.live_jobs)
        self.panel._tick()
        self.assertEqual(self.lines(), [])

    def test_results_requested_before_refreshing_models_are_dropped(self):
        self.hold("Line 1")
        self.start_live()
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.sent == ["Line 1"])
        self.panel.service.reload()
        self.wait_until(lambda: self.panel.jobs.model_job is None)
        self.panel.settings_page.live_button.invoke()
        self.gates["Line 1"].set()
        self.wait_until(lambda: not self.panel.jobs.live_jobs)
        self.panel._tick()
        self.assertEqual(self.lines(), [])

    def test_paused_first_translation_does_not_appear_on_a_new_game_tab(self):
        gate = self.response_gate = Event()
        self.addCleanup(gate.set)
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        self.add_messages(("Alpha", "First message."))
        self.wait_until(lambda: len(self.requests) == 1)
        self.panel.settings_page.live_button.invoke()
        self.snapshot = ChatSnapshot(ChatTab(11, 2, 2), 1, 1, ())
        gate.set()
        self.wait_until(lambda: not self.panel.jobs.live_jobs)
        self.assertEqual(self.panel.live_page.transcript.get("1.0", "end-1c"), "")
