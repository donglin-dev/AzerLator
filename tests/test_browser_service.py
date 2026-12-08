import json
import os
import unittest
from datetime import UTC, date, datetime
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

import httpx
from test_usage import Calendar
from test_usage_limit import OFFICIAL_USAGE, completed

from azerlator.api_errors import BrowserRefused
from azerlator.chat_source import ChatMessage, ChatTab
from azerlator.credentials import CredentialStore
from azerlator.panel_jobs import BROWSER_INTERVAL, MAX_WORKERS, TranslationJobs
from azerlator.panel_saved_settings import SavedSettings
from azerlator.panel_service import ServiceControl
from azerlator.settings import Settings, SettingsStore
from azerlator.translation_provider import TranslationProvider
from azerlator.usage import DayUsage, UsageLedger, UsageStore

TAB = ChatTab(11, 1, 1)
MODEL = "gpt-6-luna"
DEMO_KEY = "sk-browser-service-test"
MICROSOFT = TranslationProvider.MICROSOFT
GOOGLE = TranslationProvider.GOOGLE
OPENAI = TranslationProvider.OPENAI


class BrowserServiceCase(unittest.TestCase):
    def setUp(self):
        self.profile = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("OPENAI_API_KEY", None)
        self.store = SettingsStore(self.profile)
        self.credentials = CredentialStore(self.profile)
        self.calendar = Calendar(date(2026, 12, 7))
        self.now = 1000.0
        self.requests = []
        self.gates = {}
        self.outcomes = {}
        self.http = self.enterContext(httpx.Client(transport=httpx.MockTransport(self.respond)))

    def respond(self, request):
        if request.url.path == "/v1/models":
            text = "models"
            service, reply = "openai", httpx.Response(200, json={"data": [{"id": MODEL}]})
        elif request.url.host == "api.openai.com":
            text = json.loads(json.loads(request.content)["input"][0]["content"])["current_message"]
            service, reply = "openai", httpx.Response(200, text=f"data: {json.dumps(completed(OFFICIAL_USAGE))}\n\n")
        elif request.url.host == "edge.microsoft.com":
            text = json.loads(request.content)[0]
            service, reply = "microsoft", httpx.Response(200, json=[{
                "detectedLanguage": {"language": "en"}, "translations": [{"text": "微软译文"}],
            }])
        else:
            text = request.url.params["q"]
            service, reply = "google", httpx.Response(200, json=[[["谷歌译文", text]], None, "en"])
        self.requests.append((service, text))
        if text in self.gates:
            self.gates[text].wait(5)
        outcome = self.outcomes.pop((service, text), None) or self.outcomes.pop(text, None)
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, httpx.Response):
            return outcome
        return reply if outcome is None else httpx.Response(outcome)

    def start(self):
        self.saved = SavedSettings(self.store, lambda: self.jobs.apply_policy())
        self.state = self.saved.state
        self.ledger = UsageLedger(UsageStore(self.profile), today=self.calendar)
        self.jobs = TranslationJobs(
            self.http, self.credentials, self.state, self.saved.persist,
            on_reply_completed=lambda: None, usage=self.ledger,
            clock=lambda: self.now,
        )
        self.addCleanup(self.jobs.shutdown)
        self.addCleanup(self.jobs.executor.shutdown)
        self.service = ServiceControl(self.saved, self.jobs, self.credentials)
        self.service.reload()

    def start_with(self, provider):
        self.store.save(Settings(translation_service=provider.value, model_id=MODEL))
        self.credentials.save(DEMO_KEY)
        self.start()
        self.run_until(self.jobs.ready)
        self.switch_on()

    def switch_on(self):
        self.state.live_enabled = True
        self.jobs.apply_policy()
        self.receive()

    def hold(self, *texts):
        for text in texts:
            gate = self.gates[text] = Event()
            self.addCleanup(gate.set)

    def tick(self):
        self.jobs.collect_results()
        self.jobs.start_pending_reply()
        self.jobs.start_live_translations(True)

    def run_until(self, condition):
        deadline = monotonic() + 3
        while not condition() and monotonic() < deadline:
            self.tick()
            sleep(0.005)
        self.assertTrue(condition(), (self.state.error, self.requests))

    def settle(self):
        for _ in range(15):
            self.tick()
            sleep(0.005)

    def receive(self, *texts, channel="party"):
        self.jobs.live.receive(TAB, [ChatMessage(channel, "Example", text, datetime.now(UTC)) for text in texts])
        self.state.observe_tab(TAB)

    def sent(self):
        return [text for _service, text in self.requests if text != "models"]

    def rows(self):
        return [(row.text, row.original) for row in self.state.visible_translations()]

    def write_reply(self, draft):
        self.state.reply_draft = draft
        self.assertTrue(self.jobs.queue_reply())

    def stored(self):
        return self.store.load()


class ChoiceTests(BrowserServiceCase):
    def test_a_new_player_has_no_service_and_nothing_is_sent(self):
        self.start()
        self.settle()
        self.assertIsNone(self.state.provider)
        self.assertIsNone(self.service.view().provider)
        self.assertFalse(self.jobs.ready())
        self.assertTrue(self.service.needs_setup())
        self.assertEqual(self.requests, [])
        self.assertFalse(self.store.exists())

    def test_existing_players_keep_openai(self):
        def saved_key():
            self.credentials.save(DEMO_KEY)

        def saved_model():
            self.store.save(Settings(model_id="my-model"))

        def environment_key():
            os.environ["OPENAI_API_KEY"] = DEMO_KEY

        for prepare in (saved_key, saved_model, environment_key):
            with self.subTest(case=prepare.__name__):
                self.store.path.unlink(missing_ok=True)
                self.credentials.path.unlink(missing_ok=True)
                os.environ.pop("OPENAI_API_KEY", None)
                prepare()
                self.start()
                self.assertIs(self.state.provider, OPENAI)
                self.assertEqual(self.stored().translation_service, "openai")
                self.run_until(lambda: self.jobs.model_job is None)

    def test_an_installed_program_ignores_the_environment_key(self):
        os.environ["OPENAI_API_KEY"] = DEMO_KEY
        with patch("azerlator.panel_service.is_frozen", return_value=True):
            self.start()
        self.assertIsNone(self.state.provider)
        self.assertEqual(self.requests, [])

    def test_unreadable_settings_with_a_key_use_openai_without_saving(self):
        self.credentials.save(DEMO_KEY)
        self.store.path.write_text("{broken", encoding="utf-8")
        self.start()
        self.assertIs(self.state.provider, OPENAI)
        self.run_until(lambda: self.jobs.model_job is None)
        self.assertEqual(self.store.path.read_text(encoding="utf-8"), "{broken")

    def test_a_guess_that_cannot_be_saved_is_still_used(self):
        self.credentials.save(DEMO_KEY)
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.start()
        self.assertIs(self.state.provider, OPENAI)
        self.run_until(lambda: ("openai", "models") in self.requests)

    def test_choosing_microsoft_needs_no_key_and_sends_nothing_by_itself(self):
        self.start()
        self.assertTrue(self.service.choose_service(MICROSOFT))
        self.assertTrue(self.jobs.ready())
        self.assertFalse(self.service.needs_setup())
        self.assertFalse(self.state.live_enabled)
        self.settle()
        self.assertEqual(self.requests, [])
        self.assertEqual(self.stored().translation_service, "microsoft")
        self.assertIs(self.service.view().provider, MICROSOFT)

    def test_a_saved_choice_is_used_after_a_restart(self):
        self.start()
        self.service.choose_service(GOOGLE)
        self.start()
        self.assertIs(self.state.provider, GOOGLE)
        self.assertTrue(self.jobs.ready())
        self.switch_on()
        self.receive("Pull now")
        self.run_until(lambda: self.rows() == [("谷歌译文", "Pull now")])

    def test_key_address_model_and_style_survive_a_round_trip(self):
        self.start_with(OPENAI)
        self.saved.persist(style_prompt="短句")
        before = self.stored()
        self.assertTrue(self.service.choose_service(GOOGLE))
        self.assertTrue(self.service.choose_service(OPENAI))
        self.run_until(self.jobs.ready)
        self.assertEqual(self.stored(), before)
        self.assertEqual(self.credentials.load(), DEMO_KEY)
        self.assertEqual(self.requests.count(("openai", "models")), 1)

    def test_choosing_the_same_service_again_changes_nothing(self):
        self.start_with(MICROSOFT)
        live = self.jobs.live
        self.assertTrue(self.service.choose_service(MICROSOFT))
        self.assertTrue(self.state.live_enabled)
        self.assertIs(self.jobs.live, live)

    def test_a_choice_that_cannot_be_saved_changes_nothing(self):
        self.start_with(MICROSOFT)
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.assertFalse(self.service.choose_service(GOOGLE))
        self.assertIs(self.state.provider, MICROSOFT)
        self.assertTrue(self.state.live_enabled)
        self.receive("Pull now")
        self.run_until(lambda: self.rows() == [("微软译文", "Pull now")])


class UsableKeyTests(BrowserServiceCase):
    def usable(self):
        return self.service.view().openai_usable

    def start_saved(self, *, key=True, model=MODEL, provider=MICROSOFT):
        self.credentials.path.unlink(missing_ok=True)
        self.store.save(Settings(translation_service=provider.value if provider else "", model_id=model))
        if key:
            self.credentials.save(DEMO_KEY)
        self.start()

    def test_openai_is_usable_with_a_key_and_a_model(self):
        for key, model in ((True, ""), (False, MODEL), (True, MODEL)):
            with self.subTest(key=key, model=model):
                self.start_saved(key=key, model=model)
                self.assertIs(self.usable(), key and bool(model))
        self.settle()
        self.assertEqual(self.requests, [])
        self.start_saved(key=False)
        os.environ["OPENAI_API_KEY"] = DEMO_KEY
        self.assertTrue(self.usable())
        with patch("azerlator.panel_service.is_frozen", return_value=True):
            self.assertFalse(self.usable())

    def test_a_rejected_key_or_model_is_not_usable_until_it_is_saved_again(self):
        for outcome in (401, httpx.Response(404, json={"error": {"code": "model_not_found"}})):
            self.start_with(OPENAI)
            self.outcomes["Trouble"] = outcome
            self.receive("Trouble")
            self.run_until(lambda: self.state.pause_error is not None)
            self.assertFalse(self.usable())
            self.assertIs(self.state.provider, OPENAI)
            self.service.save("", DEMO_KEY)
            self.run_until(lambda: self.jobs.model_job is None)
            self.assertTrue(self.usable())

    def test_being_offline_does_not_make_the_key_unusable(self):
        self.outcomes["models"] = httpx.ConnectError("offline")
        self.start_saved(provider=OPENAI)
        self.run_until(lambda: self.jobs.model_job is None)
        self.assertTrue(self.usable())

    def test_openai_cannot_be_chosen_without_a_usable_key(self):
        self.start_saved(key=False)
        before = self.stored()
        self.assertFalse(self.service.choose_service(OPENAI))
        self.assertFalse(self.service.choose_channel_service(("guild", ""), OPENAI))
        self.settle()
        self.assertEqual((self.stored(), self.requests), (before, []))

    def test_a_new_player_gets_openai_after_choosing_a_model(self):
        for provider, expected in ((None, OPENAI), (MICROSOFT, MICROSOFT)):
            with self.subTest(provider=provider):
                self.start_saved(key=False, model="", provider=provider)
                self.service.save("", DEMO_KEY)
                self.run_until(lambda: self.jobs.model_job is None)
                self.assertIs(self.state.provider, provider)
                self.assertFalse(self.usable())
                self.assertTrue(self.service.choose_model(self.service.view().models[0]))
                self.assertTrue(self.usable())
                self.assertIs(self.state.provider, expected)
                self.assertEqual(self.stored().translation_service, expected.value)
                self.assertTrue(self.jobs.ready())

    def test_setup_is_needed_only_while_a_channel_uses_openai(self):
        self.start_with(OPENAI)
        self.assertFalse(self.service.openai_needs_setup())
        self.outcomes["Trouble"] = 401
        self.receive("Trouble")
        self.run_until(lambda: self.state.pause_error is not None)
        self.assertTrue(self.service.openai_needs_setup())
        self.service.choose_service(MICROSOFT)
        self.assertFalse(self.service.openai_needs_setup())


class SendingTests(BrowserServiceCase):
    def test_one_request_at_a_time_one_second_apart(self):
        self.start_with(MICROSOFT)
        self.hold("Line 1")
        self.receive("Line 1", "Line 2", "Line 3")
        self.run_until(lambda: self.sent() == ["Line 1"])
        self.now += 10
        self.settle()
        self.assertEqual(self.sent(), ["Line 1"])
        self.gates["Line 1"].set()
        self.run_until(lambda: self.sent() == ["Line 1", "Line 2"])
        self.run_until(lambda: not self.jobs.live_jobs)
        self.now += BROWSER_INTERVAL - 0.1
        self.settle()
        self.assertEqual(self.sent(), ["Line 1", "Line 2"])
        self.now += 0.2
        self.run_until(lambda: self.sent() == ["Line 1", "Line 2", "Line 3"])

    def test_switching_back_and_forth_keeps_the_interval(self):
        self.start_with(MICROSOFT)
        self.receive("Line 1")
        self.run_until(lambda: self.rows() == [("微软译文", "Line 1")])
        self.service.choose_service(GOOGLE)
        self.service.choose_service(MICROSOFT)
        self.switch_on()
        self.receive("Line 2")
        self.settle()
        self.assertEqual(self.sent(), ["Line 1"])
        self.now += BROWSER_INTERVAL
        self.run_until(lambda: self.sent() == ["Line 1", "Line 2"])

    def test_a_reply_goes_before_waiting_messages(self):
        self.start_with(MICROSOFT)
        self.hold("Line 1")
        self.receive("Line 1", "Line 2")
        self.run_until(lambda: self.sent() == ["Line 1"])
        self.write_reply("等我一下")
        self.gates["Line 1"].set()
        self.run_until(lambda: not self.jobs.live_jobs)
        self.settle()
        self.assertEqual(self.sent(), ["Line 1"])
        self.now += BROWSER_INTERVAL
        self.run_until(lambda: self.sent() == ["Line 1", "等我一下"])
        self.run_until(lambda: self.state.copy_text == "微软译文")
        self.settle()
        self.assertEqual(self.sent(), ["Line 1", "等我一下"])
        self.now += BROWSER_INTERVAL
        self.run_until(lambda: self.sent() == ["Line 1", "等我一下", "Line 2"])

    def test_trade_messages_wait_behind_the_group_and_are_then_shown_as_written(self):
        self.start_with(MICROSOFT)
        self.hold("Line 1")
        self.receive("Line 1")
        self.run_until(lambda: self.sent() == ["Line 1"])
        self.receive("Cheap ore here", channel="trade")
        self.receive("Line 2")
        self.now += 15
        self.settle()
        self.assertIn(("Cheap ore here", None), self.rows())
        self.gates["Line 1"].set()
        self.run_until(lambda: self.rows() == [
            ("微软译文", "Line 1"), ("Cheap ore here", None), ("微软译文", "Line 2"),
        ])
        self.assertEqual(self.sent(), ["Line 1", "Line 2"])

    def test_a_long_draft_is_refused_without_pausing(self):
        self.start_with(MICROSOFT)
        self.write_reply("好" * 1001)
        self.run_until(lambda: self.state.error == "草稿太长，最多 1000 个字符。")
        self.assertEqual(self.state.pause_reason, "")
        self.assertTrue(self.state.live_enabled)
        self.assertEqual(self.sent(), [])


class PauseTests(BrowserServiceCase):
    def test_refusal_pauses_until_retry(self):
        self.start_with(MICROSOFT)
        self.outcomes["Line 1"] = 429
        self.receive("Line 1", "Line 2")
        self.run_until(lambda: isinstance(self.state.pause_error, BrowserRefused))
        self.assertFalse(self.jobs.running())
        self.assertFalse(self.service.needs_setup())
        self.now += 60
        self.receive("Line 3")
        self.settle()
        self.assertEqual(self.sent(), ["Line 1"])
        self.service.retry(MICROSOFT)
        self.assertTrue(self.jobs.running())
        self.assertEqual((self.state.error, self.state.pause_reason), ("", ""))
        self.receive()
        self.receive("Line 4")
        self.run_until(lambda: self.rows() == [("Line 1", None), ("微软译文", "Line 4")])
        self.assertEqual(self.sent(), ["Line 1", "Line 4"])

    def test_retry_restores_the_switch_as_it_was(self):
        self.start_with(MICROSOFT)
        self.state.live_enabled = False
        self.jobs.apply_policy()
        self.outcomes["等我一下"] = 403
        self.write_reply("等我一下")
        self.run_until(lambda: isinstance(self.state.pause_error, BrowserRefused))
        self.service.retry(MICROSOFT)
        self.assertFalse(self.state.live_enabled)
        self.assertEqual(self.state.pause_reason, "")
        self.assertEqual(self.state.reply_draft, "等我一下")

    def test_timeouts_do_not_pause(self):
        self.start_with(MICROSOFT)
        self.outcomes["Line 1"] = httpx.ReadTimeout("slow")
        self.receive("Line 1", "Line 2")
        self.run_until(lambda: self.state.error == "等待 微软 翻译响应超时。")
        self.assertTrue(self.state.live_enabled)
        self.assertEqual(self.rows()[0], ("Line 1", None))
        self.now += BROWSER_INTERVAL
        self.run_until(lambda: self.rows() == [("Line 1", None), ("微软译文", "Line 2")])

    def test_choosing_another_service_ends_the_pause(self):
        self.start_with(MICROSOFT)
        self.outcomes["Line 1"] = 429
        self.receive("Line 1")
        self.run_until(lambda: self.state.pause_error is not None)
        self.assertTrue(self.service.choose_service(GOOGLE))
        self.assertEqual((self.state.error, self.state.pause_reason, self.service.view().error), ("", "", ""))
        self.assertTrue(self.state.live_enabled)


class SwitchingTests(BrowserServiceCase):
    def refuse(self):
        outcome = 401 if self.state.provider is OPENAI else 429
        self.outcomes["Refused"] = outcome
        self.receive("Refused")
        self.run_until(lambda: self.state.pause_error is not None)
        self.now += BROWSER_INTERVAL

    def test_translation_continues_between_all_services(self):
        for old, new in permutations(TranslationProvider, 2):
            for paused in (False, True):
                with self.subTest(old=old.value, new=new.value, paused=paused):
                    self.requests.clear()
                    self.start_with(old)
                    if paused:
                        self.refuse()
                    self.assertTrue(self.service.choose_service(new))
                    if paused:
                        self.receive()
                    self.receive("Pull now")
                    self.run_until(lambda: "Pull now" in [original for _text, original in self.rows()])
                    self.assertEqual(self.requests[-1], (new.value, "Pull now"))
                    self.assertTrue(self.state.live_enabled)
                    self.assertEqual((self.state.error, self.state.pause_reason), ("", ""))

    def test_translation_that_was_off_stays_off(self):
        for old, new in permutations(TranslationProvider, 2):
            with self.subTest(old=old.value, new=new.value):
                self.requests.clear()
                self.start_with(old)
                self.switch_off()
                self.service.choose_service(new)
                self.run_until(self.jobs.ready)
                self.receive("Pull now")
                self.settle()
                self.assertFalse(self.state.live_enabled)
                self.assertEqual(self.sent(), [])

    def switch_off(self):
        self.state.switch_live(False)
        self.jobs.apply_policy()

    def test_unanswered_and_waiting_messages_go_to_the_new_service(self):
        self.start_with(MICROSOFT)
        self.hold("Line 1")
        self.receive("Line 1", "Line 2")
        self.run_until(lambda: self.sent() == ["Line 1"])
        self.service.choose_service(OPENAI)
        self.gates.pop("Line 1").set()
        self.run_until(lambda: [original for _text, original in self.rows()] == ["Line 1", "Line 2"])
        self.settle()
        self.assertNotIn("微软译文", [text for text, _original in self.rows()])
        self.assertEqual(sorted(self.requests[1:]), [("openai", "Line 1"), ("openai", "Line 2"), ("openai", "models")])

    def test_messages_that_arrive_while_the_models_load_are_translated(self):
        self.start_with(MICROSOFT)
        self.hold("models")
        self.service.choose_service(OPENAI)
        self.receive("Line 1")
        self.settle()
        self.assertTrue(self.state.live_enabled)
        self.assertEqual(self.sent(), [])
        self.gates["models"].set()
        self.run_until(lambda: [original for _text, original in self.rows()] == ["Line 1"])

    def test_waiting_whispers_are_dropped_when_their_switch_goes_off(self):
        self.start_with(MICROSOFT)
        self.state.whispers_enabled = True
        self.jobs.apply_policy()
        self.receive()
        self.hold("models")
        self.receive("Secret 1", channel="whisper")
        self.service.choose_service(OPENAI)
        self.receive("Secret 2", channel="whisper")
        self.state.whispers_enabled = False
        self.jobs.apply_policy()
        self.receive("Secret 3", channel="whisper")
        self.gates["models"].set()
        self.run_until(self.jobs.ready)
        self.settle()
        self.assertEqual(self.sent(), [])

    def test_a_waiting_message_without_letters_is_not_sent_to_microsoft(self):
        self.start_with(OPENAI)
        self.receive("666")
        self.service.choose_service(MICROSOFT)
        self.run_until(lambda: self.rows() == [("666", None)])
        self.settle()
        self.assertEqual(self.sent(), [])

    def test_turning_translation_off_while_the_models_load_is_respected(self):
        self.start_with(MICROSOFT)
        self.hold("models")
        self.service.choose_service(OPENAI)
        self.switch_off()
        self.gates["models"].set()
        self.run_until(self.jobs.ready)
        self.settle()
        self.assertFalse(self.state.live_enabled)

    def test_leaving_openai_that_could_not_be_used_continues_with_the_next_service(self):
        self.start_with(MICROSOFT)
        self.outcomes["models"] = 401
        self.service.choose_service(OPENAI)
        self.run_until(lambda: self.state.pause_error is not None)
        self.service.choose_service(GOOGLE)
        self.assertTrue(self.jobs.running())
        self.receive()
        self.receive("Line 1")
        self.run_until(lambda: self.rows() == [("谷歌译文", "Line 1")])

    def test_a_failed_connection_to_openai_stops_with_the_reason_until_it_is_retried(self):
        self.start_with(MICROSOFT)
        self.outcomes["models"] = httpx.ConnectError("offline")
        self.service.choose_service(OPENAI)
        self.run_until(lambda: self.jobs.model_job is None)
        self.assertFalse(self.jobs.running())
        self.assertNotEqual(self.service.view().error, "")
        self.service.retry(OPENAI)
        self.run_until(self.jobs.ready)
        self.assertTrue(self.jobs.running())
        self.assertEqual(self.service.view().error, "")

    def test_an_unusable_address_stops_with_the_reason(self):
        self.store.save(Settings(translation_service="microsoft", api_base_url="ftp://example.test", model_id=MODEL))
        self.credentials.save(DEMO_KEY)
        self.start()
        self.switch_on()
        self.service.choose_service(OPENAI)
        self.settle()
        self.assertFalse(self.jobs.running())
        self.assertNotEqual(self.service.view().error, "")

    def test_a_late_failure_of_the_old_service_is_ignored(self):
        self.start_with(OPENAI)
        self.hold("Line 1", "Line 2", "等我一下")
        self.outcomes["openai", "Line 1"] = 401
        self.outcomes["openai", "等我一下"] = 401
        self.receive("Line 1", "Line 2")
        self.run_until(lambda: sorted(self.sent()) == ["Line 1", "Line 2"])
        self.write_reply("等我一下")
        self.run_until(lambda: len(self.sent()) == 3)
        self.assertTrue(self.service.choose_service(MICROSOFT))
        self.assertFalse(self.jobs.replying())
        for gate in self.gates.values():
            gate.set()
        self.settle()
        self.assertEqual((self.state.error, self.state.pause_error, self.state.copy_text), ("", None, None))
        self.assertTrue(self.state.live_enabled)
        self.assertNotIn("Line 2", [original for _text, original in self.rows()])

    def test_a_failed_message_is_not_shown_once_its_channel_is_off(self):
        self.start_with(MICROSOFT)
        self.hold("Line 1")
        self.outcomes["Line 1"] = 503
        self.receive("Line 1")
        self.run_until(lambda: self.sent() == ["Line 1"])
        self.saved.persist(live_channels=("say",))
        self.gates["Line 1"].set()
        self.run_until(lambda: not self.jobs.live_jobs)
        self.assertEqual(self.rows(), [])

    def test_a_failed_openai_message_is_still_dropped(self):
        self.start_with(OPENAI)
        self.outcomes["Line 1"] = 503
        self.receive("Line 1")
        self.run_until(lambda: self.state.error and not self.jobs.live_jobs)
        self.assertEqual(self.rows(), [])

    def test_a_draft_waiting_for_a_worker_is_not_sent_after_switching(self):
        self.start_with(MICROSOFT)
        gate = Event()
        self.addCleanup(gate.set)
        blockers = [self.jobs.executor.submit(gate.wait, 5) for _ in range(MAX_WORKERS)]
        self.write_reply("等我一下")
        self.tick()
        self.assertIsNotNone(self.jobs.reply_job)
        self.service.choose_service(GOOGLE)
        gate.set()
        for blocker in blockers:
            blocker.result(5)
        self.jobs.executor.submit(int).result(5)
        self.assertEqual(self.sent(), [])

    def test_waiting_messages_are_not_sent_after_switching(self):
        self.start_with(MICROSOFT)
        self.receive("Line 1")
        task = self.jobs.live.take(MICROSOFT)
        self.service.choose_service(GOOGLE)
        self.assertIsNone(self.jobs.live.translate(task))
        self.assertEqual(self.requests, [])

    def test_a_model_list_that_arrives_after_switching_changes_nothing_else(self):
        self.store.save(Settings(translation_service="openai", model_id=MODEL))
        self.credentials.save(DEMO_KEY)
        self.start()
        job = self.jobs.model_job
        self.service.choose_service(MICROSOFT)
        job.result(3)
        self.settle()
        self.assertIs(self.state.provider, MICROSOFT)
        self.assertTrue(self.jobs.ready())
        self.switch_on()
        self.receive("Line 1")
        self.run_until(lambda: self.rows() == [("微软译文", "Line 1")])

    def test_browser_requests_ignore_usage_and_the_daily_limit(self):
        self.start_with(OPENAI)
        self.saved.persist(daily_token_limit=100)
        self.receive("Line 1")
        self.run_until(lambda: self.state.limit_reached)
        self.assertFalse(self.jobs.running())
        used = self.ledger.recent(1)[0][1]
        self.assertEqual(used, DayUsage(1, 60, 40, 0))
        self.service.choose_service(MICROSOFT)
        self.switch_on()
        self.assertTrue(self.jobs.running())
        self.receive("Line 2")
        self.run_until(lambda: ("微软译文", "Line 2") in self.rows())
        self.assertEqual(self.ledger.recent(1)[0][1], used)
        self.service.choose_service(OPENAI)
        self.run_until(self.jobs.ready)
        self.switch_on()
        self.assertFalse(self.jobs.running())
        self.receive("Line 3")
        self.settle()
        self.assertEqual(self.sent(), ["Line 1", "Line 2"])


if __name__ == "__main__":
    unittest.main()
