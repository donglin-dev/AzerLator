import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from itertools import count
from threading import Event

import httpx
from test_chat_source import packet, record
from test_openai_client import completed, sse

from azerlator.channel_services import ChannelServices
from azerlator.chat_source import ChatMessage, ChatSource, ChatTab, decode_snapshot
from azerlator.languages import TargetLanguage
from azerlator.live_translation import (
    MAX_ATTEMPTS,
    QUEUE_LIMIT,
    LiveTranslation,
    LiveTranslationPolicy,
    RateLimitHold,
)
from azerlator.openai_client import OpenAIClient
from azerlator.translation import Direction, TranslationResult, TranslationService
from azerlator.translation_provider import TranslationProvider

MICROSOFT, GOOGLE, OPENAI = TranslationProvider


class RecordingClient:
    provider = "OpenAI"

    def __init__(self):
        self.requests = []

    def respond(self, model_id, *, instructions, input_text, output_format, before_submit=None):
        if before_submit is not None:
            before_submit()
        self.requests.append((model_id, json.loads(input_text)))
        return '{"text":"译文","term_explanation":null}'


def pending_messages(live):
    return tuple(item.message for item in live.pending_items())


def submit_ready(live, **options):
    task = live.take(**options)
    if task is None:
        return None
    try:
        return live.translate(task)
    finally:
        live.finish(task)


class LiveTranslationTests(unittest.TestCase):
    def setUp(self):
        self.tab = ChatTab(8, 1, 1)
        self.client = RecordingClient()
        self.live = LiveTranslation({OPENAI: TranslationService(self.client)})
        self.live.configure(self.policy())
        self.live.receive(self.tab, [])

    def policy(self, *, enabled=True, whispers=True, channels=None):
        return LiveTranslationPolicy(
            enabled=enabled, whispers=whispers, model_id="gpt-6-luna", style_prompt="",
            channels=channels if channels is not None else frozenset({"say", "party", "whisper"}),
        )

    def message(self, body, channel="say", sender="Tank-Realm"):
        return ChatMessage(channel, sender, body, datetime(2026, 11, 23, tzinfo=UTC))

    def submit(self, *messages):
        self.live.receive(self.tab, list(messages))
        submit_ready(self.live)
        return self.client.requests[-1][1]

    def test_passes_body_without_sender_metadata(self):
        self.submit(self.message("Kick next", "party", "Mage-Realm"))
        result = self.submit(self.message("I got it", "party"))
        self.assertEqual(result, {"current_message": "I got it", "previous_messages": ["Kick next"]})
        self.assertEqual(self.client.requests[-1][0], "gpt-6-luna")

    def test_waiting_whisper_is_dropped_on_disable(self):
        self.live.receive(self.tab, [self.message("Private", "whisper"), self.message("Public")])
        self.live.configure(self.policy(whispers=False))
        self.live.configure(self.policy())
        self.assertEqual(submit_ready(self.live).message.text, "Public")
        self.assertIsNone(submit_ready(self.live))
        self.assertEqual(len(self.client.requests), 1)

    def test_pausing_prevents_queued_submissions(self):
        self.live.receive(self.tab, [self.message("Queued")])
        self.live.configure(self.policy(enabled=False))
        self.live.receive(self.tab, [self.message("While paused")])
        self.live.configure(self.policy())
        self.assertIsNone(submit_ready(self.live))
        self.live.receive(self.tab, [])
        self.assertEqual(self.submit(self.message("Resumed"))["previous_messages"], [])

    def test_pending_preview_follows_the_active_tab_and_channel_permissions(self):
        public = self.message("Public")
        whisper = self.message("Private", "whisper")
        self.live.receive(self.tab, [public, whisper])
        self.assertEqual(pending_messages(self.live), (public, whisper))
        self.live.configure(self.policy(whispers=False))
        self.assertEqual(pending_messages(self.live), (public,))
        self.live.receive(None, [])
        self.assertEqual(pending_messages(self.live), (public,))
        self.live.receive(ChatTab(8, 2, 2), [])
        self.assertEqual(pending_messages(self.live), ())

    def test_pending_preview_remains_after_the_request_until_the_panel_collects_it(self):
        message = self.message("Public")
        self.live.receive(self.tab, [message])
        task = self.live.take()
        self.assertEqual(self.live.translate(task).message, message)
        self.assertEqual(pending_messages(self.live), (message,))
        self.live.finish(task)
        self.assertEqual(pending_messages(self.live), ())

    def test_several_tasks_run_at_once_with_the_context_captured_on_arrival(self):
        messages = [self.message(f"Line {number}") for number in range(1, 5)]
        self.live.receive(self.tab, messages)
        tasks = [self.live.take() for _ in range(3)]
        self.assertEqual([task.item.context for task in tasks], [(), ("Line 1",), ("Line 1", "Line 2")])
        self.assertEqual(pending_messages(self.live), tuple(messages))
        orders = [task.item.order for task in tasks]
        self.assertEqual(orders, sorted(orders))
        results = [self.live.translate(task) for task in reversed(tasks)]
        self.assertEqual([result.order for result in results], list(reversed(orders)))
        self.live.finish(tasks[2])
        self.assertEqual(pending_messages(self.live), (messages[0], messages[1], messages[3]))

    def test_orders_keep_increasing_across_instances_that_share_a_sequence(self):
        sequence = count(1)
        first = LiveTranslation({OPENAI: TranslationService(self.client)}, sequence=sequence)
        second = LiveTranslation({OPENAI: TranslationService(self.client)}, sequence=sequence)
        for live in (first, second):
            live.configure(self.policy())
            live.receive(self.tab, [])
            live.receive(self.tab, [self.message("Hello there")])
        self.assertLess(first.take().item.order, second.take().item.order)

    def test_rate_limited_task_returns_to_its_place_ahead_of_later_messages(self):
        self.live.receive(self.tab, [self.message(f"Line {number}") for number in range(1, 4)])
        first = self.live.take()
        second = self.live.take()
        self.live.finish(first, retry=True)
        self.assertEqual([message.text for message in pending_messages(self.live)], ["Line 1", "Line 2", "Line 3"])
        retried = self.live.take()
        self.assertEqual((retried.item.order, retried.item.context), (first.item.order, first.item.context))
        self.live.finish(second)
        self.assertEqual(self.live.take().message.text, "Line 3")

    def test_retry_into_a_full_queue_counts_overflow_instead_of_failing(self):
        self.live.receive(self.tab, [self.message("Limited")])
        task = self.live.take()
        self.live.receive(self.tab, [self.message(f"Queued {number}") for number in range(QUEUE_LIMIT)])
        self.live.finish(task, retry=True)
        self.assertEqual(self.live.overflow, 1)
        self.assertEqual(len(self.live.pending_items()), QUEUE_LIMIT)

    def test_a_task_is_retried_a_limited_number_of_times(self):
        self.live.receive(self.tab, [self.message("Busy")])
        for _ in range(MAX_ATTEMPTS):
            task = self.live.take()
            self.assertIsNotNone(task)
            self.live.finish(task, retry=True)
        self.assertIsNone(self.live.take())

    def test_retry_is_dropped_after_the_channel_or_tab_changes(self):
        for change in (
            lambda: self.live.configure(self.policy(whispers=False)),
            lambda: self.live.receive(ChatTab(8, 2, 2), []),
        ):
            with self.subTest(change=change):
                self.live.configure(self.policy())
                self.live.receive(self.tab, [])
                self.live.receive(self.tab, [self.message("Private", "whisper")])
                task = self.live.take()
                change()
                self.live.configure(self.policy())
                self.live.receive(self.tab, [])
                self.live.finish(task, retry=True)
                self.assertEqual(pending_messages(self.live), ())

    def test_pausing_keeps_late_results_but_resuming_discards_them(self):
        self.live.receive(self.tab, [self.message("Before pause")])
        task = self.live.take()
        self.live.configure(self.policy(enabled=False))
        self.assertTrue(self.live.is_current(task))
        self.live.configure(self.policy())
        self.assertFalse(self.live.is_current(task))

    def test_revoking_a_channel_discards_its_late_results_even_after_it_is_restored(self):
        self.live.receive(self.tab, [self.message("Private", "whisper"), self.message("Public")])
        whisper = self.live.take()
        public = self.live.take()
        self.live.configure(self.policy(whispers=False))
        self.assertFalse(self.live.is_current(whisper))
        self.live.configure(self.policy())
        self.assertFalse(self.live.is_current(whisper))
        self.assertTrue(self.live.is_current(public))

    def test_scheduled_worker_waits_for_current_model_after_selection_changes(self):
        self.live.receive(self.tab, [self.message("Queued")])
        self.live.configure(replace(self.policy(), model_id="gpt-5-nano"))
        self.assertIsNone(submit_ready(self.live, expected_model_id="gpt-6-luna"))
        self.assertEqual(self.client.requests, [])
        self.assertEqual(submit_ready(self.live, expected_model_id="gpt-5-nano").message.text, "Queued")
        self.assertEqual(self.client.requests[-1][0], "gpt-5-nano")

    def test_bounds_context_to_earlier_messages_in_current_channel(self):
        earlier = [self.message(f"Earlier {n}") for n in range(7)]
        self.live.receive(self.tab, [*earlier, self.message("Other", "party"),
                                     self.message("Current"), self.message("Later")])
        for _ in range(9):
            submit_ready(self.live)
        self.assertEqual(self.client.requests[-1][1], {
            "current_message": "Current",
            "previous_messages": ["Earlier 2", "Earlier 3", "Earlier 4", "Earlier 5", "Earlier 6"],
        })

    def test_submits_without_conversation_context(self):
        self.assertEqual(self.submit(self.message("Pull"))["previous_messages"], [])

    def test_isolates_whisper_context(self):
        self.submit(self.message("My first whisper", "whisper", "Tank-Realm"))
        self.submit(self.message("Another player", "whisper", "Tank-OtherRealm"))
        self.assertEqual(self.submit(self.message("Here", "whisper", "tAnK-Realm"))["previous_messages"],
                         ["My first whisper"])
        self.live.configure(self.policy(whispers=False))
        self.live.configure(self.policy())
        self.live.receive(self.tab, [])
        self.assertEqual(self.submit(self.message("After re-enable", "whisper"))["previous_messages"], [])

    def test_drops_queued_messages_and_context_on_tab_change(self):
        self.submit(self.message("Earlier"))
        self.live.receive(self.tab, [self.message("Old queued")])
        current = ChatTab(8, 2, 2)
        self.live.receive(current, [self.message("New tab")])
        self.assertEqual(submit_ready(self.live).message.text, "New tab")
        self.assertIsNone(submit_ready(self.live))
        self.assertEqual(self.client.requests[-1][1]["previous_messages"], [])

    def test_waits_for_a_valid_tab_before_submitting(self):
        self.live.receive(self.tab, [self.message("Queued")])
        self.live.receive(None, [])
        self.assertIsNone(submit_ready(self.live))
        self.live.receive(self.tab, [])
        self.assertEqual(submit_ready(self.live).message.text, "Queued")

    def test_channel_disable_removes_queued_messages_and_context(self):
        self.submit(self.message("Previous party", "party"))
        self.live.receive(self.tab, [self.message("Waiting for party", "party"), self.message("Nearby")])
        self.live.configure(self.policy(channels=frozenset({"say"})))
        self.live.configure(self.policy())
        self.assertEqual(submit_ready(self.live).message.text, "Nearby")
        self.live.receive(self.tab, [])
        self.assertEqual(self.submit(self.message("New party", "party"))["previous_messages"], [])

    def test_disabled_by_default(self):
        live = LiveTranslation({OPENAI: TranslationService(self.client)})
        live.receive(self.tab, [self.message("No consent")])
        self.assertIsNone(submit_ready(live))
        live.configure(LiveTranslationPolicy(enabled=True, model_id="gpt-6-luna"))
        live.receive(self.tab, [])
        live.receive(self.tab, [self.message("Private", "whisper"), self.message("Battle.net", "bnet_whisper")])
        self.assertIsNone(submit_ready(live))

    def test_switch_controls_both_whisper_types_and_keeps_their_context_separate(self):
        self.live.configure(LiveTranslationPolicy(enabled=True, whispers=True, model_id="gpt-6-luna"))
        self.live.receive(self.tab, [])
        self.submit(self.message("Character whisper", "whisper"))
        self.assertEqual(self.submit(self.message("Battle.net whisper", "bnet_whisper"))["previous_messages"], [])
        self.assertEqual(self.submit(self.message("Another same-name contact", "bnet_whisper"))["previous_messages"],
                         [])
        self.live.receive(self.tab, [self.message("Queued Battle.net whisper", "bnet_whisper")])
        self.live.configure(LiveTranslationPolicy(enabled=True, model_id="gpt-6-luna"))
        self.assertIsNone(submit_ready(self.live))

    def test_custom_channel_context_stays_with_its_channel(self):
        self.live.configure(LiveTranslationPolicy(enabled=True, model_id="gpt-6-luna"))
        self.live.receive(self.tab, [])
        lfg = replace(self.message("Any healers?", "channel"), channel_scope="LookingForGroup")
        self.live.receive(self.tab, [lfg])
        self.assertIsNotNone(submit_ready(self.live))
        self.assertEqual(self.submit(self.message("Unknown channel", "channel"))["previous_messages"], [])
        self.assertEqual(self.submit(self.message("Another unknown channel", "channel"))["previous_messages"], [])
        self.assertEqual(self.submit(replace(lfg, text="Still looking"))["previous_messages"], ["Any healers?"])

    def test_discards_whispers_accumulated_while_capture_was_unavailable(self):
        self.live.configure(self.policy(whispers=False))
        captures = iter([packet(1, 0), None, packet(1, 1, record(6, "Moon", "Private backlog")),
                         packet(1, 2, record(6, "Moon", "After opt-in"))])
        source = ChatSource(lambda: decode_snapshot(data) if (data := next(captures)) else None)
        for _ in range(2):
            messages = source.read_available()
            self.live.receive(source.active_tab, messages)
        self.live.configure(self.policy())
        pending = source.read_available()
        self.live.receive(source.active_tab, pending)
        self.assertIsNone(submit_ready(self.live))
        fresh = source.read_available()
        self.live.receive(source.active_tab, fresh)
        self.assertEqual(submit_ready(self.live).message.text, "After opt-in")
        self.assertEqual(self.client.requests[-1][1]["previous_messages"], [])

    def test_revoking_whispers_while_request_is_prepared_prevents_post(self):
        self.assert_pending_post_cancelled(
            lambda live: (live.configure(self.policy(whispers=False)), live.configure(self.policy())),
        )

    def test_switching_tabs_while_request_is_prepared_prevents_post(self):
        self.assert_pending_post_cancelled(lambda live: live.receive(ChatTab(8, 2, 2), []))

    def test_general_context_stays_with_its_area_on_the_same_tab(self):
        captures = iter([
            packet(1, 0, session=8),
            packet(1, 1, record(7, "Moon\0General - Stormwind", "Who can open the door?"), session=8),
            packet(1, 2, record(7, "Moon\0General - Stormwind", "I can!"), session=8),
            packet(1, 3, record(7, "Moon\0General - Elwynn Forest", "Is anyone by the inn?"), session=8),
        ])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        self.live.configure(self.policy(channels=frozenset({"general"})))
        for _ in range(4):
            messages = source.read_available()
            self.live.receive(source.active_tab, messages)
            submit_ready(self.live)
        self.assertEqual(self.client.requests[1][1]["previous_messages"], ["Who can open the door?"])
        self.assertEqual(self.client.requests[2][1], {
            "current_message": "Is anyone by the inn?", "previous_messages": [],
        })

    def test_disabling_whispers_in_an_http_request_hook_prevents_transport(self):
        before_transport = Event()
        release = Event()
        sent = []

        def wait_at_handoff(request):
            if request.method == "POST":
                before_transport.set()
                if not release.wait(3):
                    raise RuntimeError("Test did not release the HTTP request hook")

        def transport(request):
            if request.method == "GET":
                return httpx.Response(200, json={"data": [{"id": "gpt-6-luna"}]})
            sent.append(request.method)
            return httpx.Response(500, json={"error": {"message": "unexpected POST"}})

        mock = httpx.MockTransport(transport)
        with httpx.Client(transport=mock, event_hooks={"request": [wait_at_handoff]}) as http, ThreadPoolExecutor() as worker:
            live = LiveTranslation({OPENAI: TranslationService(OpenAIClient(http, api_key="test-key"))})
            live.configure(self.policy())
            live.receive(self.tab, [])
            live.receive(self.tab, [self.message("Private while handoff is delayed", "whisper")])
            over_network = worker.submit(submit_ready, live)
            try:
                self.assertTrue(before_transport.wait(3))
                live.configure(self.policy(whispers=False))
            finally:
                release.set()
            over_network.exception(3)
            self.assertEqual(sent, [])
            self.assertIsNone(over_network.result(3))

    def assert_pending_post_cancelled(self, alter_policy):
        building = Event()
        release = Event()
        sent = []

        def transport(request):
            if request.method == "GET":
                building.set()
                if not release.wait(3):
                    raise RuntimeError("Test did not release model selection")
                return httpx.Response(200, json={"data": [{"id": "gpt-6-luna"}]})
            sent.append(request.content)
            return httpx.Response(500, json={"error": {"message": "unexpected POST"}})

        with httpx.Client(transport=httpx.MockTransport(transport)) as http, ThreadPoolExecutor() as worker:
            live = LiveTranslation({OPENAI: TranslationService(OpenAIClient(http, api_key="test-key"))})
            live.configure(self.policy())
            live.receive(self.tab, [])
            live.receive(self.tab, [self.message("Private while preparing", "whisper")])
            over_network = worker.submit(submit_ready, live)
            try:
                self.assertTrue(building.wait(3))
                alter_policy(live)
            finally:
                release.set()
            over_network.exception(3)
            self.assertEqual(sent, [])
            self.assertIsNone(over_network.result(3))


class AbbreviationTests(unittest.TestCase):
    setUp = LiveTranslationTests.setUp
    policy = LiveTranslationTests.policy
    message = LiveTranslationTests.message

    def own(self, body, channel="say"):
        return replace(self.message(body, channel), own=True)

    def test_own_abbreviation_is_shown_as_typed(self):
        self.live.receive(self.tab, [self.own("brb"), self.own("left first")])
        self.assertEqual([(r.translation.text, r.translation.term_explanation) for r in self.live.take_local()],
                         [("brb", None), ("left first", None)])
        self.assertEqual(pending_messages(self.live), ())
        self.assertIsNone(submit_ready(self.live))
        self.assertEqual(self.client.requests, [])

    def test_own_message_never_becomes_context(self):
        self.live.receive(self.tab, [self.message("Which side?"), self.own("left first"), self.message("On the left side")])
        submit_ready(self.live)
        submit_ready(self.live)
        self.assertEqual(self.client.requests[-1][1],
                         {"current_message": "On the left side", "previous_messages": ["Which side?"]})

    def test_own_messages_follow_channel_and_whisper_permissions(self):
        self.live.configure(self.policy(whispers=False, channels=frozenset({"party"})))
        self.live.receive(self.tab, [])
        self.live.receive(self.tab, [self.own("a", "say"), self.own("b", "whisper"), self.own("c", "bnet_whisper"),
                                     self.own("d", "party")])
        self.assertEqual([r.message.text for r in self.live.take_local()], ["d"])

    def test_own_message_keeps_its_place_after_an_earlier_untranslated_message(self):
        self.live.receive(self.tab, [self.message("Pull now"), self.own("right behind you")])
        [own] = self.live.take_local()
        self.assertLess(submit_ready(self.live).order, own.order)

    def test_dictionary_hit_skips_the_queue_and_the_request(self):
        self.live.receive(self.tab, [self.message("brb")])
        self.assertEqual(pending_messages(self.live), ())
        [result] = self.live.take_local()
        self.assertEqual((result.tab, result.message.text, result.translation.text), (self.tab, "brb", "马上回来"))
        self.assertEqual(self.live.take_local(), ())
        self.assertEqual(self.client.requests, [])

    def test_dictionary_hit_uses_the_target_language(self):
        self.live.configure(replace(self.policy(), target=TargetLanguage.JA))
        self.live.receive(self.tab, [self.message("brb")])
        [result] = self.live.take_local()
        self.assertEqual(result.translation.text, "すぐ戻る")

    def test_request_carries_the_target_language(self):
        requests = []
        service = self.live._services[OPENAI]
        original = service.translate

        def recording(request, **options):
            requests.append(request)
            return original(request, **options)

        service.translate = recording
        self.live.configure(replace(self.policy(), target=TargetLanguage.KO))
        self.live.receive(self.tab, [self.message("Pull the next pack")])
        submit_ready(self.live)
        self.assertEqual([request.target for request in requests], [TargetLanguage.KO])
        self.assertIs(requests[0].direction, Direction.LIVE)

    def test_dictionary_hit_stays_in_the_context_of_later_messages(self):
        self.live.receive(self.tab, [self.message("inc"), self.message("Pull the next pack")])
        submit_ready(self.live)
        self.assertEqual(self.client.requests[-1][1]["previous_messages"], ["inc"])

    def test_trade_dictionary_hit_does_not_become_context(self):
        self.live.configure(self.policy(channels=frozenset({"trade"})))
        self.live.receive(self.tab, [])
        self.live.receive(self.tab, [self.message("ty", "trade"), self.message("WTS ore", "trade")])
        submit_ready(self.live)
        self.assertEqual(self.client.requests[-1][1]["previous_messages"], [])

    def test_dictionary_hit_follows_channel_and_whisper_permissions(self):
        self.live.configure(self.policy(whispers=False, channels=frozenset({"party"})))
        self.live.receive(self.tab, [self.message("ty", "say"), self.message("ty", "whisper")])
        self.assertEqual(self.live.take_local(), ())

    def test_local_and_requested_results_share_message_order(self):
        self.live.receive(self.tab, [self.message("Pull now"), self.message("gg")])
        [local] = self.live.take_local()
        requested = submit_ready(self.live)
        self.assertLess(requested.order, local.order)

    def test_disabling_a_channel_drops_uncollected_local_results(self):
        self.live.receive(self.tab, [self.message("ty", "party"), self.message("ty", "say")])
        self.live.configure(self.policy(channels=frozenset({"say"})))
        self.assertEqual([r.message.channel for r in self.live.take_local()], ["say"])

    def test_tab_change_drops_uncollected_local_results(self):
        self.live.receive(self.tab, [self.message("ty")])
        self.live.receive(ChatTab(9, 1, 1), [])
        self.assertEqual(self.live.take_local(), ())


class PlayerLanguageTests(unittest.TestCase):
    setUp = LiveTranslationTests.setUp
    policy = LiveTranslationTests.policy
    message = LiveTranslationTests.message

    def test_message_in_the_players_language_is_shown_without_a_request(self):
        self.live.receive(self.tab, [self.message("谢谢老板")])
        self.assertEqual(pending_messages(self.live), ())
        [result] = self.live.take_local()
        self.assertEqual(result.translation, TranslationResult("谢谢老板"))
        self.assertEqual(self.client.requests, [])

    def test_uncertain_message_is_still_sent(self):
        self.live.receive(self.tab, [self.message("大丈夫")])
        self.assertEqual(self.live.take_local(), ())
        self.assertEqual([m.text for m in pending_messages(self.live)], ["大丈夫"])

    def test_message_in_the_players_language_stays_in_the_context(self):
        self.live.receive(self.tab, [self.message("谢谢老板"), self.message("Pull the next pack")])
        submit_ready(self.live)
        self.assertEqual(self.client.requests[-1][1]["previous_messages"], ["谢谢老板"])

    def test_changing_the_target_changes_the_decision(self):
        self.live.configure(replace(self.policy(), target=TargetLanguage.JA))
        self.live.receive(self.tab, [self.message("谢谢老板"), self.message("了解です")])
        self.assertEqual([r.message.text for r in self.live.take_local()], ["了解です"])

    def test_players_language_follows_channel_and_whisper_permissions(self):
        self.live.configure(self.policy(whispers=False, channels=frozenset({"party"})))
        self.live.receive(self.tab, [self.message("谢谢老板", "say"), self.message("谢谢老板", "whisper")])
        self.assertEqual(self.live.take_local(), ())

    def test_own_message_in_the_players_language_is_shown_once(self):
        self.live.receive(self.tab, [replace(self.message("谢谢老板"), own=True), self.message("Pull the next pack")])
        self.assertEqual([r.message.text for r in self.live.take_local()], ["谢谢老板"])
        submit_ready(self.live)
        self.assertEqual(self.client.requests[-1][1]["previous_messages"], [])


class UrgentFirstTests(unittest.TestCase):
    message = LiveTranslationTests.message

    def setUp(self):
        self.now = 100.0
        self.tab = ChatTab(8, 1, 1)
        self.live = LiveTranslation({provider: TranslationService(RecordingClient()) for provider in TranslationProvider},
                                    clock=lambda: self.now)
        self.use(services=ChannelServices(MICROSOFT))
        self.live.receive(self.tab, [])

    def use(self, **changes):
        self.provider = changes.get("services", ChannelServices(OPENAI)).default
        self.live.configure(LiveTranslationPolicy(**{
            "enabled": True, "whispers": True, "model_id": "gpt-6-luna", **changes,
        }))

    def receive(self, *messages):
        self.live.receive(self.tab, [self.message(body, channel) for channel, body in messages])

    def taken(self):
        texts = []
        while (task := self.live.take(self.provider)) is not None:
            texts.append(task.message.text)
            self.live.finish(task)
        return texts

    def test_urgent_channels_are_taken_before_busy_ones(self):
        arrived = (("trade", "Ore A"), ("party", "Pull B"), ("general", "Where C"), ("channel", "World D"),
                   ("whisper", "Hello E"), ("yell", "Dragon F"))
        self.receive(*arrived)
        self.assertEqual(self.taken(), ["Pull B", "Hello E", "Dragon F", "Ore A", "Where C", "World D"])
        self.use()
        self.live.receive(self.tab, [])
        self.receive(*arrived)
        self.assertEqual(self.taken(), ["Ore A", "Pull B", "Where C", "World D", "Hello E", "Dragon F"])

    def test_a_busy_message_that_waited_too_long_is_shown_as_written(self):
        self.receive(("trade", "Ore A"))
        self.now += 14.9
        self.assertEqual(self.live.take_local(), ())
        self.assertEqual(self.taken(), ["Ore A"])
        self.receive(("trade", "Ore B"), ("say", "Behind you"))
        order = self.live.pending_items()[0].order
        self.now += 15
        self.assertEqual(self.taken(), ["Behind you"])
        self.assertIsNone(self.live.take(self.provider))
        [result] = self.live.take_local()
        self.assertEqual((result.tab, result.order, result.message.text, result.translation),
                         (self.tab, order, "Ore B", TranslationResult("Ore B")))
        self.assertEqual(self.live.pending_items(), ())
        self.assertEqual(self.live.take_local(), ())

    def test_a_message_without_letters_is_shown_as_written(self):
        self.receive(("party", "666"), ("trade", "39"), ("party", ":)"))
        self.assertEqual([r.translation.text for r in self.live.take_local()], ["666", "39", ":)"])
        self.assertEqual(self.taken(), [])
        self.use()
        self.live.receive(self.tab, [])
        self.receive(("party", "666"), ("party", ":)"))
        self.assertEqual([r.translation.text for r in self.live.take_local()], [":)"])
        self.assertEqual(self.taken(), ["666"])

    def test_a_message_already_taken_waits_for_its_answer(self):
        self.receive(("trade", "Ore A"))
        task = self.live.take(self.provider)
        self.now += 60
        self.assertEqual(self.live.take_local(), ())
        self.assertEqual(self.live.translate(task).message.text, "Ore A")

    def test_urgent_messages_never_expire(self):
        self.receive(("party", "Pull B"))
        self.now += 60
        self.assertEqual(self.live.take_local(), ())
        self.assertEqual(self.taken(), ["Pull B"])

    def test_nothing_expires_at_openai(self):
        self.use()
        self.live.receive(self.tab, [])
        self.receive(("trade", "Ore A"))
        self.now += 60
        self.assertEqual(self.live.take_local(), ())
        self.assertEqual(self.taken(), ["Ore A"])

    def test_switched_off_channels_drop_expired_messages(self):
        self.receive(("trade", "Ore A"))
        self.now += 15
        self.assertIsNone(self.live.take(self.provider))
        self.use(services=ChannelServices(MICROSOFT), channels=frozenset({"party"}))
        self.assertEqual(self.live.take_local(), ())


class ChannelServiceTests(unittest.TestCase):
    message = LiveTranslationTests.message

    def setUp(self):
        self.now = 100.0
        self.tab = ChatTab(8, 1, 1)
        self.clients = {provider: RecordingClient() for provider in TranslationProvider}
        self.live = LiveTranslation({provider: TranslationService(client) for provider, client in self.clients.items()},
                                    clock=lambda: self.now)
        self.use()
        self.live.receive(self.tab, [])

    def use(self, default=OPENAI, trade=MICROSOFT, whisper=None, **changes):
        services = ChannelServices(default).with_choice(("trade", ""), trade).with_choice(("whisper", ""), whisper)
        self.live.configure(LiveTranslationPolicy(**{
            "enabled": True, "whispers": True, "model_id": "gpt-6-luna", "services": services, **changes,
        }))

    def receive(self, *messages):
        self.live.receive(self.tab, [self.message(body, channel) for channel, body in messages])

    def taken(self, provider):
        tasks = []
        while (task := self.live.take(provider)) is not None:
            tasks.append(task)
        return tasks

    def texts(self, provider):
        return [task.message.text for task in self.taken(provider)]

    def sent(self, provider):
        return [request["current_message"] for _model, request in self.clients[provider].requests]

    def test_each_service_takes_only_its_own_channels(self):
        self.receive(("trade", "Ore A"), ("party", "Pull B"))
        self.assertIsNone(self.live.take(GOOGLE))
        party, trade = self.live.take(OPENAI), self.live.take(MICROSOFT)
        self.assertEqual((trade.message.text, trade.service, party.message.text, party.service),
                         ("Ore A", MICROSOFT, "Pull B", OPENAI))
        self.assertLess(trade.item.order, party.item.order)

    def test_a_trade_flood_leaves_the_party_queue_alone(self):
        self.receive(("party", "Pull B"), *(("trade", f"Ore {number}") for number in range(200)))
        self.assertEqual(self.live.overflow, 72)
        self.assertEqual(self.texts(OPENAI), ["Pull B"])
        self.assertEqual(self.texts(MICROSOFT), [f"Ore {number}" for number in range(72, 200)])

    def test_busy_channel_rules_apply_only_to_browser_services(self):
        self.receive(("general", "Where is it"), ("party", "666"), ("trade", "Ore A"), ("trade", "666"))
        self.assertEqual([result.translation.text for result in self.live.take_local()], ["666"])
        self.now += 60
        self.assertEqual([result.translation.text for result in self.live.take_local()], ["Ore A"])
        self.assertEqual((self.texts(OPENAI), self.texts(MICROSOFT)), (["Where is it", "666"], []))

    def test_a_stopped_service_drops_only_its_messages(self):
        self.receive(("trade", "Ore A"), ("party", "Pull B"))
        self.use(stopped=frozenset({MICROSOFT}))
        self.live.receive(self.tab, [])
        self.receive(("trade", "Ore C"), ("party", "Pull D"))
        self.assertEqual([message.text for message in pending_messages(self.live)], ["Pull B", "Pull D"])
        self.use()
        self.live.receive(self.tab, [])
        self.receive(("trade", "Ore E"))
        self.assertEqual((self.texts(MICROSOFT), self.texts(OPENAI)), (["Ore E"], ["Pull B", "Pull D"]))

    def test_changing_a_channel_hands_over_its_messages_without_context(self):
        self.use(whisper=MICROSOFT)
        self.live.receive(self.tab, [])
        self.receive(("whisper", "One"), ("whisper", "Two"), ("party", "Pull"))
        for task in self.taken(MICROSOFT):
            self.live.translate(task)
            self.live.finish(task)
        self.receive(("whisper", "Three"), ("whisper", "Four"), ("party", "Five"))
        taken = self.live.take(MICROSOFT)
        self.assertEqual(taken.item.context, ("One", "Two"))
        self.use()
        tasks = {task.message.text: task.item for task in self.taken(OPENAI)}
        self.assertEqual(list(tasks), ["Pull", "Three", "Four", "Five"])
        self.assertEqual(tasks["Three"].order, taken.item.order)
        for name, context in (("Three", ()), ("Four", ()), ("Five", ("Pull",))):
            self.assertEqual((tasks[name].context, tasks[name].attempts), (context, 0))
        self.receive(("whisper", "Five"))
        self.assertEqual(self.live.take(OPENAI).item.context, ())

    def test_changing_the_default_moves_only_followers(self):
        self.receive(("trade", "Ore A"), ("party", "Pull B"))
        self.use(default=GOOGLE)
        self.assertEqual([self.texts(provider) for provider in (MICROSOFT, GOOGLE, OPENAI)], [["Ore A"], ["Pull B"], []])

    def test_a_worker_of_the_old_service_cannot_send_a_reassigned_message(self):
        self.receive(("trade", "Ore A"))
        old = self.live.take(MICROSOFT)
        self.use(trade=None)
        new = self.live.take(OPENAI)
        self.assertIsNone(self.live.translate(old))
        self.assertEqual(self.live.translate(new).message.text, "Ore A")
        self.assertEqual((self.sent(MICROSOFT), self.sent(OPENAI)), ([], ["Ore A"]))

    def test_a_second_submission_of_a_reassigned_message_is_cancelled(self):
        sent = []

        class TwiceSubmitting:
            def translate(_self, request, *, before_submit):
                before_submit()
                sent.append(request.text)
                self.live.receive(None, [])
                if request.text == "Ore B":
                    self.use(trade=OPENAI)
                before_submit()
                sent.append(request.text)
                return TranslationResult("译文")

        self.live.connect(MICROSOFT, TwiceSubmitting())
        for text in ("Ore A", "Ore B"):
            self.receive(("trade", text))
            self.live.translate(self.live.take(MICROSOFT))
        self.assertEqual(sent, ["Ore A", "Ore A", "Ore B"])

    def test_a_late_finish_does_not_touch_the_new_attempt(self):
        self.receive(("trade", "Ore A"))
        old = self.live.take(MICROSOFT)
        self.live.translate(old)
        self.use(trade=GOOGLE)
        self.use()
        new = self.live.take(MICROSOFT)
        self.assertFalse(self.live.is_current(old))
        self.live.finish(old)
        self.live.finish(old, retry=True)
        self.assertEqual([message.text for message in pending_messages(self.live)], ["Ore A"])
        self.assertIsNotNone(self.live.translate(new))
        self.assertTrue(self.live.is_current(new))
        self.live.finish(new)
        self.assertEqual(pending_messages(self.live), ())

    def test_another_connection_of_the_same_service_gets_no_earlier_messages(self):
        self.receive(("party", "One"), ("party", "Two"))
        old = self.live.take(OPENAI)
        client = RecordingClient()
        self.live.connect(OPENAI, TranslationService(client))
        self.assertIsNone(self.live.translate(old))
        self.receive(("party", "Three"))
        for task in self.taken(OPENAI):
            self.live.translate(task)
        self.assertEqual([request for _model, request in client.requests],
                         [{"current_message": text, "previous_messages": []} for text in ("One", "Two", "Three")])
        self.assertEqual(self.sent(OPENAI), [])

    def test_an_unconnected_service_keeps_its_messages_waiting(self):
        live = self.live = LiveTranslation()
        self.use()
        live.receive(self.tab, [])
        self.receive(("party", "One"))
        self.assertIsNone(live.take(OPENAI))
        live.connect(OPENAI, TranslationService(self.clients[OPENAI]))
        self.assertEqual(live.translate(live.take(OPENAI)).message.text, "One")


class RateLimitHoldTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.hold = RateLimitHold(clock=lambda: self.now)

    def limit_later(self, requested=None):
        self.now += 100
        return self.hold.limit(requested, sent_at=self.now)

    def test_waits_for_the_delay_given_by_the_api(self):
        self.assertTrue(self.hold.ready())
        self.assertEqual(self.hold.limit(2.5, sent_at=self.now), 2.5)
        self.now += 2.4
        self.assertFalse(self.hold.ready())
        self.now += 0.1
        self.assertTrue(self.hold.ready())

    def test_backs_off_with_a_bounded_delay_when_the_api_gives_none(self):
        self.assertEqual([self.limit_later() for _ in range(8)], [1, 2, 4, 8, 16, 30, 30, 30])
        self.hold.succeed(sent_at=self.now)
        self.assertEqual(self.limit_later(), 1)

    def test_caps_long_or_invalid_api_delays(self):
        self.assertEqual(self.limit_later(600), 60)
        self.assertEqual(self.limit_later(-3), 1)

    def test_limits_from_requests_sent_before_the_hold_count_once(self):
        sent = self.now
        self.now += 0.2
        self.assertEqual(self.hold.limit(None, sent_at=sent), 1)
        self.hold.limit(None, sent_at=sent)
        self.hold.limit(None, sent_at=sent)
        self.now += 1
        self.assertEqual(self.hold.limit(None, sent_at=self.now), 2)

    def test_success_of_a_request_sent_before_the_hold_keeps_the_backoff(self):
        sent = self.now
        self.now += 0.2
        self.hold.limit(None, sent_at=self.now)
        self.hold.succeed(sent_at=sent)
        self.assertEqual(self.limit_later(), 2)

    def test_success_keeps_the_current_wait(self):
        self.hold.limit(5, sent_at=self.now)
        self.hold.succeed(sent_at=self.now)
        self.assertFalse(self.hold.ready())


ENGLISH_TRADE = "交易 - 英语 3"
CITY_TRADE = "交易 - 城市 2"


class ChannelSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tab = ChatTab(8, 1, 1)
        self.client = RecordingClient()
        self.live = LiveTranslation({OPENAI: TranslationService(self.client)})

    def policy(self, channels=frozenset(), names=frozenset(), *, whispers=False):
        return LiveTranslationPolicy(
            enabled=True, whispers=whispers, model_id="gpt-6-luna", channels=channels, channel_names=names,
        )

    def message(self, body, channel="trade", scope=None):
        return ChatMessage(channel, "Seller-Realm", body, datetime(2026, 11, 26, tzinfo=UTC), scope)

    def start(self, policy):
        self.live.configure(policy)
        self.live.receive(self.tab, [])

    def drain(self):
        while submit_ready(self.live) is not None:
            pass
        return [request["current_message"] for _, request in self.client.requests]

    def mixed_tab(self, suffix=""):
        return [
            self.message(f"WTS boost{suffix}", "trade", ENGLISH_TRADE),
            self.message(f"LF tank{suffix}", "party"),
            self.message(f"WTB ore{suffix}", "trade", CITY_TRADE),
            self.message(f"LFG M+{suffix}", "channel", "LookingForGroup"),
        ]

    def test_only_the_checked_name_is_submitted_from_a_mixed_tab(self):
        self.start(self.policy(names=frozenset({("trade", ENGLISH_TRADE)})))
        self.live.receive(self.tab, self.mixed_tab())
        self.assertEqual(self.drain(), ["WTS boost"])

    def test_a_checked_name_does_not_enable_new_channels_of_the_same_type(self):
        self.start(self.policy(names=frozenset({("trade", ENGLISH_TRADE)})))
        self.live.receive(self.tab, [
            self.message("New trade channel", "trade", "交易 - 英语 4"),
            self.message("Unnamed trade", "trade"),
        ])
        self.assertEqual(self.drain(), [])

    def test_checking_a_type_translates_every_name_of_that_type(self):
        self.start(self.policy(channels=frozenset({"trade", "party"})))
        self.live.receive(self.tab, self.mixed_tab())
        self.assertEqual(self.drain(), ["WTS boost", "LF tank", "WTB ore"])

    def test_clearing_every_channel_submits_nothing(self):
        self.start(self.policy())
        self.live.receive(self.tab, self.mixed_tab())
        self.assertEqual(self.drain(), [])

    def test_whispers_follow_their_own_switch_not_the_channel_selection(self):
        self.start(self.policy())
        self.live.receive(self.tab, [self.message("Private", "whisper")])
        self.assertEqual(self.drain(), [])
        self.start(self.policy(whispers=True))
        self.live.receive(self.tab, [self.message("Private again", "whisper")])
        self.assertEqual(self.drain(), ["Private again"])

    def test_trade_messages_are_sent_without_context_while_general_keeps_its_own(self):
        self.start(self.policy(channels=frozenset({"trade", "general"})))
        self.live.receive(self.tab, [
            self.message("WTS boost", "trade", ENGLISH_TRADE),
            self.message("Who can open the door?", "general", "General - Stormwind"),
            self.message("WTB ore", "trade", ENGLISH_TRADE),
            self.message("I can!", "general", "General - Stormwind"),
            self.message("WTS mats", "trade", ENGLISH_TRADE),
        ])
        self.drain()
        contexts = {request["current_message"]: request["previous_messages"] for _, request in self.client.requests}
        self.assertEqual(contexts, {
            "WTS boost": [], "Who can open the door?": [], "WTB ore": [],
            "I can!": ["Who can open the door?"], "WTS mats": [],
        })

    def test_unchecking_one_name_drops_its_queue_and_keeps_the_other_names(self):
        names = frozenset({("trade", ENGLISH_TRADE), ("channel", "LookingForGroup")})
        self.start(self.policy(names=names))
        self.live.receive(self.tab, [self.message("LFG first", "channel", "LookingForGroup")])
        self.drain()
        self.live.receive(self.tab, self.mixed_tab())
        self.live.configure(self.policy(names=frozenset({("channel", "LookingForGroup")})))
        self.assertEqual(pending_messages(self.live), (self.message("LFG M+", "channel", "LookingForGroup"),))
        self.live.configure(self.policy(names=names))
        self.live.receive(self.tab, [])
        self.live.receive(self.tab, self.mixed_tab(" again"))
        self.drain()
        self.assertEqual([request["current_message"] for _, request in self.client.requests],
                         ["LFG first", "LFG M+", "WTS boost again", "LFG M+ again"])
        self.assertEqual(self.client.requests[2][1]["previous_messages"], [])
        self.assertEqual(self.client.requests[3][1]["previous_messages"], ["LFG first", "LFG M+"])

    def test_checking_a_name_starts_from_the_next_snapshot_without_touching_other_channels(self):
        self.start(self.policy(channels=frozenset({"party"})))
        self.live.configure(self.policy(channels=frozenset({"party"}), names=frozenset({("trade", ENGLISH_TRADE)})))
        self.live.receive(self.tab, self.mixed_tab())
        self.assertEqual(self.drain(), ["LF tank"])
        self.live.receive(self.tab, self.mixed_tab(" later"))
        self.assertEqual(self.drain(), ["LF tank", "WTS boost later", "LF tank later"])

    def test_unchecking_a_name_discards_its_running_result_only(self):
        both = self.policy(channels=frozenset({"party"}), names=frozenset({("trade", ENGLISH_TRADE)}))
        self.start(both)
        self.live.receive(self.tab, self.mixed_tab())
        trade = self.live.take()
        party = self.live.take()
        self.live.configure(self.policy(channels=frozenset({"party"})))
        self.live.configure(both)
        self.assertFalse(self.live.is_current(trade))
        self.assertTrue(self.live.is_current(party))
        self.assertIsNone(self.live.translate(trade))
        self.assertIsNotNone(self.live.translate(party))

    def test_unchecking_the_type_discards_results_of_its_checked_names(self):
        self.start(self.policy(channels=frozenset({"trade"})))
        self.live.receive(self.tab, [self.message("WTS boost", "trade", ENGLISH_TRADE)])
        trade = self.live.take()
        self.live.configure(self.policy(names=frozenset({("trade", ENGLISH_TRADE)})))
        self.assertTrue(self.live.is_current(trade))
        self.live.configure(self.policy())
        self.assertFalse(self.live.is_current(trade))

    def test_name_checked_while_capture_is_unavailable_starts_after_the_first_valid_snapshot(self):
        self.start(self.policy(channels=frozenset({"party"})))
        self.live.receive(None, [])
        self.live.configure(self.policy(channels=frozenset({"party"}), names=frozenset({("trade", ENGLISH_TRADE)})))
        self.live.receive(None, [])
        self.live.receive(self.tab, [self.message("Backlog", "trade", ENGLISH_TRADE), self.message("Party", "party")])
        self.assertEqual(self.drain(), ["Party"])
        self.live.receive(self.tab, [self.message("Fresh", "trade", ENGLISH_TRADE)])
        self.assertEqual(self.drain(), ["Party", "Fresh"])


class InstructionRecordingClient(RecordingClient):
    def __init__(self):
        super().__init__()
        self.instructions = []

    def respond(self, model_id, *, instructions, input_text, output_format, before_submit=None):
        result = super().respond(
            model_id, instructions=instructions, input_text=input_text,
            output_format=output_format, before_submit=before_submit,
        )
        self.instructions.append(instructions)
        return result


class DisplayControlTests(unittest.TestCase):
    def setUp(self):
        self.tab = ChatTab(8, 1, 1)
        self.client = InstructionRecordingClient()
        self.live = LiveTranslation({OPENAI: TranslationService(self.client)})
        self.live.configure(self.policy())
        self.live.receive(self.tab, [])

    def policy(self, *, explain_terms=True):
        return LiveTranslationPolicy(
            enabled=True, model_id="gpt-6-luna", channels=frozenset({"say", "general"}),
            explain_terms=explain_terms,
        )

    def message(self, body, channel="general", scope="General - Stormwind"):
        return ChatMessage(channel, "Tank-Realm", body, datetime(2026, 11, 26, tzinfo=UTC), scope)

    def test_policy_without_explanations_reaches_the_request(self):
        self.live.receive(self.tab, [self.message("Queued before the switch"), self.message("Second in line")])
        self.live.configure(self.policy(explain_terms=False))
        submit_ready(self.live)
        self.assertIn("Always set term_explanation to null.", self.client.instructions[-1])
        self.live.configure(self.policy())
        submit_ready(self.live)
        self.assertNotIn("Always set term_explanation to null.", self.client.instructions[-1])
        self.assertIn("explanation for an unfamiliar term", self.client.instructions[-1])
        self.assertEqual(
            [request["current_message"] for _, request in self.client.requests],
            ["Queued before the switch", "Second in line"],
        )

    def test_explanation_switch_keeps_channel_grants(self):
        self.live.receive(self.tab, [self.message("Running while switched")])
        task = self.live.take()
        self.live.configure(self.policy(explain_terms=False))
        self.assertTrue(self.live.is_current(task))

    def test_clear_drops_queue_local_results_and_context(self):
        self.live.receive(self.tab, [self.message("Who opens the door?"), self.message("brb"), self.message("Me")])
        self.live.clear()
        self.assertEqual(self.live.pending_items(), ())
        self.assertEqual(self.live.take_local(), ())
        self.live.receive(self.tab, [self.message("Anyone at the inn?")])
        submit_ready(self.live)
        self.assertEqual(self.client.requests, [
            ("gpt-6-luna", {"current_message": "Anyone at the inn?", "previous_messages": []}),
        ])

    def test_clear_discards_late_results(self):
        self.live.receive(self.tab, [self.message("Waiting in transport")])
        task = self.live.take()
        self.assertIsNotNone(self.live.translate(task))
        self.live.clear()
        self.assertFalse(self.live.is_current(task))
        self.live.finish(task, retry=True)
        self.assertEqual(self.live.pending_items(), ())
        self.assertIsNone(self.live.take())

    def test_clear_discards_a_result_returned_by_a_waiting_transport(self):
        arrived = Event()
        release = Event()

        def transport(request):
            if request.method == "GET":
                return httpx.Response(200, json={"data": [{"id": "gpt-6-luna"}]})
            arrived.set()
            if not release.wait(3):
                raise RuntimeError("Test did not release the request")
            return sse(completed('{"text":"译文","term_explanation":null}'))

        with httpx.Client(transport=httpx.MockTransport(transport)) as http, ThreadPoolExecutor() as worker:
            live = LiveTranslation({OPENAI: TranslationService(OpenAIClient(http, api_key="test-key"))})
            live.configure(self.policy())
            live.receive(self.tab, [])
            live.receive(self.tab, [self.message("Waiting in transport")])
            task = live.take()
            over_network = worker.submit(live.translate, task)
            try:
                self.assertTrue(arrived.wait(3))
                live.clear()
            finally:
                release.set()
            over_network.exception(3)
            self.assertFalse(live.is_current(task))
            live.finish(task, retry=True)
            self.assertEqual(live.pending_items(), ())

    def test_clear_cancels_tasks_not_yet_submitted(self):
        self.live.receive(self.tab, [self.message("Taken but not sent")])
        task = self.live.take()
        self.live.clear()
        self.assertIsNone(self.live.translate(task))
        self.assertEqual(self.client.requests, [])

    def test_messages_after_clear_are_translated(self):
        self.live.receive(self.tab, [self.message("Before clear")])
        self.live.clear()
        self.live.receive(self.tab, [self.message("After clear")])
        self.assertEqual(pending_messages(self.live), (self.message("After clear"),))
        task = self.live.take()
        result = self.live.translate(task)
        self.assertTrue(self.live.is_current(task))
        self.live.finish(task)
        self.assertEqual((result.message.text, result.translation.text), ("After clear", "译文"))
