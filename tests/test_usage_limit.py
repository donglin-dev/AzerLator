import json
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import httpx
from test_usage import Calendar

from azerlator.chat_source import ChatMessage, ChatTab
from azerlator.credentials import CredentialStore
from azerlator.panel_jobs import TranslationJobs
from azerlator.panel_saved_settings import SavedSettings
from azerlator.panel_state import PanelState
from azerlator.settings import Settings, SettingsStore
from azerlator.usage import DayUsage, Usage, UsageLedger, UsageStore

TAB = ChatTab(11, 1, 1)
OFFICIAL_USAGE = {"input_tokens": 60, "output_tokens": 40}


def completed(usage):
    return {"type": "response.completed", "response": {
        "status": "completed", "usage": usage, "output": [{
            "type": "message", "role": "assistant", "status": "completed",
            "content": [{"type": "output_text", "text": '{"text":"收到。","term_explanation":null}'}],
        }],
    }}


class LimitStateTests(unittest.TestCase):
    def test_reached_limit_stops_openai_and_keeps_the_switch_on(self):
        state = PanelState(Settings(model_id="gpt-6-luna", translation_service="openai"))
        state.live_enabled = True
        self.assertTrue(state.live_policy().allows_channel("say"))
        state.limit_reached = True
        self.assertFalse(state.live_policy().allows_channel("say"))
        self.assertTrue(state.live_enabled)
        self.assertEqual(state.pause_reason, "")
        state.limit_reached = False
        self.assertTrue(state.live_policy().allows_channel("say"))


class UsageLimitTests(unittest.TestCase):
    def setUp(self):
        self.profile = Path(self.enterContext(TemporaryDirectory()))
        self.sent = []
        self.usage = OFFICIAL_USAGE
        self.status = 200
        self.calendar = Calendar(date(2026, 11, 29))
        self.ledger = UsageLedger(UsageStore(self.profile), today=self.calendar)
        store = SettingsStore(self.profile)
        store.save(Settings(model_id="gpt-6-luna", translation_service="openai"))
        self.saved = SavedSettings(store, lambda: self.jobs.apply_policy())
        self.state = self.saved.state
        http = self.enterContext(httpx.Client(transport=httpx.MockTransport(self.respond)))
        self.jobs = TranslationJobs(
            http, CredentialStore(self.profile), self.state, self.saved.persist,
            on_reply_completed=lambda: None, usage=self.ledger,
        )
        self.addCleanup(self.jobs.shutdown)
        self.jobs.request_models("", "sk-usage-test")
        self.run_until(lambda: self.jobs.ready())
        self.state.live_enabled = True
        self.jobs.apply_policy()
        self.receive()

    def respond(self, request):
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-6-luna"}]})
        payload = json.loads(request.content)
        self.sent.append(json.loads(payload["input"][0]["content"])["current_message"])
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "refused"}})
        return httpx.Response(200, text=f"data: {json.dumps(completed(self.usage))}\n\n")

    def tick(self):
        self.jobs.collect_results()
        self.jobs.start_pending_reply()
        self.jobs.start_live_translations(True)

    def run_until(self, condition):
        deadline = monotonic() + 3
        while not condition() and monotonic() < deadline:
            self.tick()
            sleep(0.01)
        self.assertTrue(condition(), self.state.error)

    def idle(self):
        return not self.jobs.live_jobs and not self.jobs.live.pending_items() and not self.jobs.replying()

    def receive(self, *texts):
        self.jobs.live.receive(TAB, [ChatMessage("say", "Example", text, datetime.now(UTC)) for text in texts])
        self.state.observe_tab(TAB)

    def translate(self, *texts):
        self.receive(*texts)
        self.run_until(self.idle)

    def today(self):
        return self.ledger.recent(1)[0][1]

    def test_live_requests_are_counted_and_saved(self):
        self.translate("Line 1", "Line 2")
        self.assertEqual(self.today(), DayUsage(2, 120, 80, 0))
        self.assertEqual(UsageStore(self.profile).load(), {date(2026, 11, 29): DayUsage(2, 120, 80, 0)})

    def test_usage_not_yet_saved_is_written_on_shutdown(self):
        self.ledger.record(Usage(5, 7))
        self.jobs.shutdown()
        self.assertEqual(UsageStore(self.profile).load(), {date(2026, 11, 29): DayUsage(1, 5, 7, 0)})

    def test_listing_models_is_not_counted(self):
        self.assertEqual(self.today(), DayUsage())
        self.assertFalse(UsageStore(self.profile).path.exists())

    def test_request_without_usage_is_uncounted(self):
        self.usage = None
        self.translate("Line 1")
        self.assertEqual(self.today(), DayUsage(1, 0, 0, 1))

    def test_refused_request_is_not_counted(self):
        self.status = 500
        self.translate("Line 1")
        self.assertEqual(sorted(self.sent), ["Line 1"])
        self.assertEqual(self.today(), DayUsage())

    def test_abbreviations_shown_locally_are_not_counted(self):
        self.translate("ty")
        self.assertEqual(sorted(self.sent), [])
        self.assertEqual(self.today(), DayUsage())

    def test_reaching_the_limit_pauses_live_translation(self):
        self.saved.persist(daily_token_limit=150)
        self.translate("Line 1")
        self.assertFalse(self.state.limit_reached)
        self.translate("Line 2")
        self.assertTrue(self.state.limit_reached)
        self.assertTrue(self.state.live_enabled)
        self.assertEqual(self.state.pause_reason, "")
        self.translate("Line 3", "Line 4")
        self.assertEqual(sorted(self.sent), ["Line 1", "Line 2"])
        self.assertEqual(self.jobs.live.pending_items(), ())

    def test_messages_queued_when_the_limit_is_reached_are_dropped(self):
        self.saved.persist(daily_token_limit=100)
        self.translate("Line 1", "Line 2", "Line 3", "Line 4", "Line 5", "Line 6")
        self.assertTrue(self.state.limit_reached)
        self.assertLessEqual(len(self.sent), 3)
        self.assertEqual(self.today().requests, len(self.sent))

    def test_live_translation_resumes_on_the_next_day(self):
        self.saved.persist(daily_token_limit=100)
        self.translate("Line 1")
        self.assertTrue(self.state.limit_reached)
        self.calendar.today = date(2026, 11, 30)
        self.tick()
        self.assertFalse(self.state.limit_reached)
        self.assertTrue(self.state.live_policy().enabled)
        self.receive()
        self.translate("Line 2")
        self.assertEqual(sorted(self.sent), ["Line 1", "Line 2"])
        self.assertEqual(self.ledger.recent(7), (
            (date(2026, 11, 30), DayUsage(1, 60, 40, 0)), (date(2026, 11, 29), DayUsage(1, 60, 40, 0)),
        ))

    def test_raising_or_removing_the_limit_resumes(self):
        self.saved.persist(daily_token_limit=100)
        self.translate("Line 1")
        self.assertTrue(self.state.limit_reached)
        self.saved.persist(daily_token_limit=500)
        self.tick()
        self.assertFalse(self.state.limit_reached)
        self.saved.persist(daily_token_limit=100)
        self.tick()
        self.assertTrue(self.state.limit_reached)
        self.saved.persist(daily_token_limit=0)
        self.tick()
        self.assertFalse(self.state.limit_reached)
        self.receive()
        self.translate("Line 2")
        self.assertEqual(sorted(self.sent), ["Line 1", "Line 2"])

    def test_uncounted_requests_do_not_reach_the_limit(self):
        self.usage = None
        self.saved.persist(daily_token_limit=1)
        self.translate("Line 1", "Line 2")
        self.assertFalse(self.state.limit_reached)
        self.assertEqual(sorted(self.sent), ["Line 1", "Line 2"])

    def test_reply_is_sent_and_counted_after_the_limit_is_reached(self):
        self.saved.persist(daily_token_limit=100)
        self.translate("Line 1")
        self.assertTrue(self.state.limit_reached)
        self.state.reply_draft = "稍等"
        self.assertTrue(self.jobs.queue_reply())
        self.run_until(self.idle)
        self.assertEqual(sorted(self.sent), ["Line 1", "稍等"])
        self.assertEqual(self.state.copy_text, "收到。")
        self.assertEqual(self.today(), DayUsage(2, 120, 80, 0))


if __name__ == "__main__":
    unittest.main()
