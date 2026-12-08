import unittest
from datetime import UTC, datetime
from unittest.mock import patch

import httpx
from test_browser_service import (
    DEMO_KEY,
    GOOGLE,
    MICROSOFT,
    MODEL,
    OPENAI,
    BrowserServiceCase,
)

from azerlator.api_errors import BrowserRefused
from azerlator.auth import APIKeyRejected
from azerlator.channel_services import ROW_CHANNELS
from azerlator.chat_source import ChatMessage
from azerlator.openai_client import ModelUnavailable, QuotaExceeded
from azerlator.panel_jobs import BROWSER_INTERVAL
from azerlator.settings import Settings, SettingsStore

TRADE, GUILD, GENERAL = ("trade", ""), ("guild", ""), ("general", "")
QUOTA = {"error": {"code": "insufficient_quota"}}
NO_MODEL = {"error": {"code": "model_not_found"}}


class ChannelServiceCase(BrowserServiceCase):
    def start_mixed(self, default=OPENAI, live=True, **settings):
        self.store.save(Settings(**{
            "translation_service": default.value, "model_id": MODEL,
            "channel_services": (("trade", "", "microsoft"),), **settings,
        }))
        self.credentials.save(DEMO_KEY)
        self.start()
        if live:
            self.run_until(lambda: self.jobs.model_job is None)
            self.switch_on()

    def originals(self):
        return [original or text for text, original in self.rows()]

    def translated(self, text, channel="party"):
        self.now += BROWSER_INTERVAL
        self.receive()
        self.receive(text, channel=channel)
        self.run_until(lambda: self.originals()[-1:] == [text] and not self.jobs.live_jobs)

    def refuse(self, text="Refused", channel="trade", outcome=429):
        self.now += BROWSER_INTERVAL
        self.outcomes[text] = outcome
        self.receive(text, channel=channel)
        self.run_until(lambda: text in self.sent() and not self.jobs.live_jobs)


class SideBySideTests(ChannelServiceCase):
    def test_trade_goes_to_microsoft_and_party_to_openai(self):
        self.start_mixed()
        self.hold("Cheap ore")
        self.receive("Cheap ore", channel="trade")
        self.receive("need help")
        self.run_until(lambda: self.originals() == ["need help"])
        self.gates["Cheap ore"].set()
        self.run_until(lambda: len(self.rows()) == 2)
        self.assertEqual(sorted(self.requests[1:]), [("microsoft", "Cheap ore"), ("openai", "need help")])
        self.assertEqual(self.rows(), [("微软译文", "Cheap ore"), ("收到。", "need help")])

    def test_openai_sends_three_while_microsoft_hangs(self):
        self.start_mixed()
        self.hold("Ore 1", "Line 1", "Line 2", "Line 3")
        self.receive("Ore 1", "Ore 2", channel="trade")
        self.receive("Line 1", "Line 2", "Line 3", "Line 4")
        self.now += 5
        self.run_until(lambda: len(self.sent()) == 4)
        self.settle()
        self.assertEqual(sorted(self.sent()), ["Line 1", "Line 2", "Line 3", "Ore 1"])

    def test_microsoft_sends_every_second_while_openai_hangs(self):
        self.start_mixed()
        self.hold("Line 1", "Line 2", "Line 3")
        self.receive("Line 1", "Line 2", "Line 3", "Line 4")
        self.run_until(lambda: len(self.sent()) == 3)
        self.receive("Ore 1", "Ore 2", "Ore 3", channel="trade")
        for number in (1, 2, 3):
            self.run_until(lambda number=number: len(self.rows()) == number)
            self.settle()
            self.assertEqual(self.sent()[3:], [f"Ore {sent}" for sent in range(1, number + 1)])
            self.now += BROWSER_INTERVAL

    def test_microsoft_and_google_each_keep_their_own_second(self):
        self.start_mixed(channel_services=(("trade", "", "microsoft"), ("general", "", "google")))
        self.receive("Ore 1", "Ore 2", channel="trade")
        self.receive("Hi 1", "Hi 2", channel="general")
        self.run_until(lambda: len(self.rows()) == 2)
        self.settle()
        self.assertEqual(sorted(self.requests[1:]), [("google", "Hi 1"), ("microsoft", "Ore 1")])
        self.now += BROWSER_INTERVAL
        self.run_until(lambda: len(self.rows()) == 4)

    def test_a_request_left_behind_still_occupies_its_service(self):
        self.start_mixed()
        self.hold("Ore 1")
        self.receive("Ore 1", channel="trade")
        self.run_until(lambda: self.sent() == ["Ore 1"])
        self.service.choose_channel_service(TRADE, GOOGLE)
        self.service.choose_channel_service(GUILD, MICROSOFT)
        self.now += BROWSER_INTERVAL
        self.receive("Raid tonight", channel="guild")
        self.settle()
        self.assertNotIn("Raid tonight", self.sent())
        self.gates["Ore 1"].set()
        self.run_until(lambda: self.rows() == [("谷歌译文", "Ore 1"), ("微软译文", "Raid tonight")])

    def test_replies_follow_the_default_service(self):
        self.start_mixed(channel_services=(("trade", "", "microsoft"), ("guild", "", "openai")))
        self.refuse()
        self.write_reply("等我一下")
        self.run_until(lambda: self.state.copy_text == "收到。")
        self.assertIn(("openai", "等我一下"), self.requests)
        self.assertTrue(self.service.choose_service(MICROSOFT))
        self.now += BROWSER_INTERVAL
        self.receive()
        self.receive("Ore 1", channel="trade")
        self.run_until(lambda: "Ore 1" in self.sent() and not self.jobs.live_jobs)
        self.write_reply("马上就来")
        self.receive("Ore 2", channel="trade")
        self.receive("Raid tonight", channel="guild")
        self.run_until(lambda: ("openai", "Raid tonight") in self.requests)
        self.assertNotIn("马上就来", self.sent())
        self.now += BROWSER_INTERVAL
        self.run_until(lambda: self.state.copy_text == "微软译文")
        self.assertEqual(self.requests[-1], ("microsoft", "马上就来"))
        self.now += BROWSER_INTERVAL
        self.run_until(lambda: self.requests[-1] == ("microsoft", "Ore 2"))


class TroubleTests(ChannelServiceCase):
    def test_a_refusal_stops_only_its_channels(self):
        self.start_mixed()
        self.refuse()
        self.assertIsInstance(self.state.stops[MICROSOFT], BrowserRefused)
        self.assertIsNone(self.state.pause_error)
        self.assertEqual(self.state.error, "")
        self.assertTrue(self.state.live_enabled and self.jobs.running())
        self.translated("Pull now")
        self.now += 60
        self.receive("Ore 1", channel="trade")
        self.settle()
        self.assertEqual(self.sent(), ["Refused", "Pull now"])
        self.service.retry(MICROSOFT)
        self.translated("Ore 2", "trade")
        self.assertNotIn("Ore 1", self.sent())

    def test_openai_trouble_leaves_microsoft_running(self):
        for outcome, error in ((401, APIKeyRejected), (httpx.Response(429, json=QUOTA), QuotaExceeded),
                               (httpx.Response(404, json=NO_MODEL), ModelUnavailable), (None, None)):
            with self.subTest(error=error):
                self.requests.clear()
                self.start_mixed()
                if error is None:
                    self.saved.persist(daily_token_limit=1)
                self.refuse("Trouble", "party", outcome)
                if error is None:
                    self.assertTrue(self.state.limit_reached)
                    self.assertEqual(self.state.stops, {})
                else:
                    self.assertIsInstance(self.state.pause_error, error)
                self.receive("Line 2")
                self.translated("Ore 1", "trade")
                self.settle()
                self.assertEqual(self.sent(), ["Trouble", "Ore 1"])
                self.assertTrue(self.jobs.running())

    def test_a_rate_limit_holds_only_openai(self):
        self.start_mixed()
        self.outcomes["Line 1"] = httpx.Response(429, headers={"retry-after": "30"},
                                                 json={"error": {"code": "rate_limit_exceeded"}})
        self.receive("Line 1")
        self.run_until(lambda: self.state.error)
        error = self.state.error
        self.translated("Ore 1", "trade")
        self.assertEqual((self.sent(), self.state.error), (["Line 1", "Ore 1"], error))

    def test_openai_continues_by_itself_after_the_fix(self):
        def save_a_key():
            self.assertEqual(self.service.save("", "sk-browser-service-new"), "")

        def retry():
            self.service.retry(OPENAI)

        for outcome, fix in ((401, save_a_key), (httpx.Response(429, json=QUOTA), retry)):
            with self.subTest(fix=fix.__name__):
                self.requests.clear()
                self.start_mixed(channel_services=())
                self.refuse("Trouble", "party", outcome)
                self.assertIsNotNone(self.state.pause_error)
                self.assertFalse(self.jobs.running())
                fix()
                self.run_until(lambda: self.jobs.model_job is None)
                self.assertTrue(self.jobs.running())
                self.translated("Line 2")

    def test_an_error_of_a_replaced_connection_is_ignored(self):
        self.start_mixed()
        self.hold("Line 1", "等我一下")
        self.outcomes["Line 1"] = self.outcomes["等我一下"] = 401
        self.receive("Line 1")
        self.run_until(lambda: self.sent() == ["Line 1"])
        self.write_reply("等我一下")
        self.run_until(lambda: len(self.sent()) == 2)
        old = list(self.gates.values())
        self.hold("Line 1")
        self.service.save("", "sk-browser-service-new")
        self.run_until(lambda: self.sent().count("Line 1") == 2)
        for gate in old:
            gate.set()
        self.run_until(lambda: len(self.jobs.live_jobs) == 1 and not self.jobs.replying())
        self.gates["Line 1"].set()
        self.run_until(lambda: self.originals() == ["Line 1"])
        self.assertEqual((self.state.stops, self.state.error), ({}, ""))

    def test_a_transient_error_of_a_service_left_behind_is_not_shown(self):
        self.start_mixed()
        self.hold("Ore 1")
        self.outcomes["microsoft", "Ore 1"] = 503
        self.receive("Ore 1", channel="trade")
        self.run_until(lambda: self.sent() == ["Ore 1"])
        self.service.choose_channel_service(TRADE, GOOGLE)
        self.gates["Ore 1"].set()
        self.run_until(lambda: self.rows() == [("谷歌译文", "Ore 1")] and not self.jobs.live_jobs)
        self.assertEqual(self.state.error, "")

    def test_a_failed_message_is_forgotten_after_a_success_of_the_same_service(self):
        self.start_mixed()
        self.refuse("Ore 1", outcome=503)
        error = self.state.error
        self.assertNotEqual(error, "")
        self.translated("Line 1")
        self.assertEqual(self.state.error, error)
        self.translated("Ore 2", "trade")
        self.assertEqual(self.state.error, "")


class ConnectingTests(ChannelServiceCase):
    def test_a_failed_load_is_forgotten_once_openai_is_not_used(self):
        self.outcomes["models"] = httpx.ConnectError("offline")
        self.start_mixed(MICROSOFT, channel_services=(("guild", "", "openai"),))
        self.assertNotEqual(self.service.view().error, "")
        self.service.choose_channel_service(GUILD, None)
        self.assertEqual(self.service.view().error, "")

    def test_a_load_left_behind_fails_silently_unless_the_player_asked_for_it(self):
        for asked in (False, True):
            with self.subTest(asked=asked):
                self.gates.clear()
                self.hold("models")
                self.outcomes["models"] = httpx.ConnectError("offline")
                self.start_mixed(MICROSOFT if asked else OPENAI, live=False, channel_services=())
                if asked:
                    self.service.save("", "")
                self.service.choose_service(GOOGLE)
                self.gates["models"].set()
                self.run_until(lambda: self.jobs.model_job is None)
                self.assertEqual(bool(self.service.view().error), asked)

    def test_messages_that_wait_for_another_address_are_kept(self):
        self.outcomes["models"] = httpx.ConnectError("offline")
        self.start_mixed(live=False)
        self.run_until(lambda: self.jobs.model_job is None)
        self.hold("models")
        self.assertEqual(self.service.save("https://example.test/v1", DEMO_KEY), "")
        self.switch_on()
        self.receive("Line 1")
        self.gates["models"].set()
        self.run_until(lambda: self.jobs.model_job is None)
        self.assertEqual([item.message.text for item in self.jobs.live.pending_items()], ["Line 1"])

    def test_a_failed_reply_is_forgotten_after_any_success(self):
        self.start_mixed(MICROSOFT, channel_services=(("party", "", "openai"),))
        self.outcomes["等我一下"] = 503
        self.write_reply("等我一下")
        self.run_until(lambda: self.state.error)
        self.translated("Line 1")
        self.assertEqual(self.state.error, "")

    def test_refreshing_models_lets_other_channels_run(self):
        self.start_mixed()
        self.hold("models")
        self.service.reload()
        self.receive("Line 1")
        self.translated("Ore 1", "trade")
        self.receive("Line 2")
        self.settle()
        self.assertEqual(self.sent(), ["Ore 1"])
        self.assertTrue(self.state.live_enabled)
        self.gates["models"].set()
        self.run_until(lambda: self.originals() == ["Line 1", "Ore 1", "Line 2"])

    def test_a_failed_refresh_stops_openai_until_it_is_retried(self):
        self.start_mixed()
        self.outcomes["models"] = httpx.ConnectError("offline")
        self.service.reload()
        self.run_until(lambda: self.jobs.model_job is None)
        self.receive("Line 1")
        self.translated("Ore 1", "trade")
        self.assertEqual(self.sent(), ["Ore 1"])
        self.assertNotEqual(self.service.view().error, "")
        self.service.retry(OPENAI)
        self.run_until(lambda: self.jobs.model_job is None)
        self.assertEqual(self.service.view().error, "")
        self.translated("Line 2")

    def test_a_wrong_key_does_not_disturb_microsoft(self):
        self.store.save(Settings(translation_service="microsoft"))
        self.start()
        self.switch_on()
        self.outcomes["models"] = 401
        self.assertEqual(self.service.save("", "sk-wrong"), "")
        self.run_until(lambda: self.jobs.model_job is None)
        self.assertEqual((self.state.pause_error, self.state.error), (None, ""))
        self.assertIn("API Key", self.service.view().error)
        self.translated("Pull now")
        self.assertEqual(self.requests, [("openai", "models"), ("microsoft", "Pull now")])
        self.assertIsNone(self.credentials.load())

    def test_only_used_services_are_connected_at_start(self):
        self.start_mixed(MICROSOFT, channel_services=())
        self.settle()
        self.assertEqual(self.requests, [])
        self.hold("models")
        self.start_mixed(MICROSOFT, live=False, channel_services=(("guild", "", "openai"),))
        self.switch_on()
        self.run_until(lambda: self.requests)
        self.receive("Raid tonight", channel="guild")
        self.translated("Pull now")
        self.assertEqual(self.requests, [("openai", "models"), ("microsoft", "Pull now")])
        self.gates["models"].set()
        self.run_until(lambda: self.originals() == ["Raid tonight", "Pull now"])
        self.assertEqual(self.requests[2:], [("openai", "Raid tonight")])

    def test_choosing_openai_for_a_channel_connects_it(self):
        self.start_mixed(MICROSOFT, channel_services=())
        self.receive("Raid tonight", channel="guild")
        self.assertTrue(self.service.choose_channel_service(GUILD, OPENAI))
        self.assertEqual(self.stored().channel_services, (("guild", "", "openai"),))
        self.run_until(lambda: self.originals() == ["Raid tonight"])
        self.assertEqual(self.requests, [("openai", "models"), ("openai", "Raid tonight")])

    def test_choosing_a_stopped_service_retries_it(self):
        for choose in (lambda: self.service.choose_channel_service(TRADE, MICROSOFT),
                       lambda: self.service.choose_service(MICROSOFT)):
            self.requests.clear()
            self.start_mixed()
            self.refuse()
            self.assertIn(MICROSOFT, self.state.stops)
            self.assertTrue(choose())
            self.assertEqual(self.state.stops, {})
            self.translated("Ore 1", "trade")

    def test_choosing_another_service_does_not_retry_a_stopped_one(self):
        self.start_mixed()
        self.refuse("Trouble", "party", httpx.Response(429, json=QUOTA))
        self.refuse()
        self.assertTrue(self.service.choose_channel_service(GUILD, GOOGLE))
        self.settle()
        self.assertEqual(set(self.state.stops), {OPENAI, MICROSOFT})
        self.assertEqual(self.requests.count(("openai", "models")), 1)

    def test_a_choice_that_cannot_be_saved_changes_nothing(self):
        self.start_mixed()
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.assertFalse(self.service.choose_channel_service(TRADE, GOOGLE))
        self.assertEqual(self.stored().channel_services, (("trade", "", "microsoft"),))
        self.translated("Ore 1", "trade")
        self.assertEqual(self.requests[-1], ("microsoft", "Ore 1"))


class ChannelRowTests(ChannelServiceCase):
    def named(self):
        return [(row.label, row.chosen) for row in self.service.channel_rows() if row.entry[0] == "channel"]

    def hear(self, *scopes, channel="channel"):
        self.state.hear([ChatMessage(channel, "Example", "Hi", datetime.now(UTC), channel_scope=scope)
                         for scope in scopes])

    def test_rows_list_every_channel(self):
        self.start_mixed(live=False)
        rows = self.service.channel_rows()
        self.assertEqual([row.entry for row in rows], [(channel, "") for channel in ROW_CHANNELS])
        self.assertEqual(len(rows), 13)
        self.assertEqual([rows[0].label, rows[6].label, rows[-1].label], ["附近", "交易", "密语（角色和战网）"])
        self.assertEqual([row.chosen for row in rows if row.chosen], [MICROSOFT])
        self.assertIs(rows[6].chosen, MICROSOFT)

    def test_numbered_channels_come_from_three_places(self):
        self.start_mixed(live=False, channel_services=(("channel", "World", "microsoft"),),
                         live_channel_names=(("channel", "LocalDefense - Westfall"), ("trade", "Trade - City")))
        self.hear("LookingForGroup", "world", "LocalDefense - Elwynn Forest", None)
        self.hear("General - Westfall", channel="general")
        self.assertEqual(self.named(), [("LocalDefense", None), ("LookingForGroup", None), ("World", MICROSOFT)])
        self.saved.persist(show_original=False)
        self.start()
        self.assertEqual(self.named(), [("LocalDefense", None), ("World", MICROSOFT)])
        self.assertNotIn("LookingForGroup", self.store.path.read_text(encoding="utf-8"))


class TranslatingTests(ChannelServiceCase):
    def test_translating_counts_only_ticked_channels(self):
        everything = (("trade", "", "microsoft"), ("channel", "World", "google"), ("whisper", "", "google"))
        self.start_mixed(live=False, channel_services=everything, live_channels=("party", "trade"),
                         live_channel_names=())
        translating = self.state.translating
        self.assertEqual(translating(), {OPENAI: {("party", "")}, MICROSOFT: {TRADE}})
        self.saved.persist(live_channels=("party",))
        self.assertEqual(translating(), {OPENAI: {("party", "")}})
        self.state.whispers_enabled = True
        self.assertEqual(translating(), {OPENAI: {("party", "")}, GOOGLE: {("whisper", "")}})
        self.state.whispers_enabled = False
        self.saved.persist(live_channels=(), live_channel_names=(("channel", "World"),))
        self.assertEqual(translating(), {GOOGLE: {("channel", "World")}})
        self.saved.persist(live_channel_names=(("trade", "Trade - City"),))
        self.assertEqual(translating(), {MICROSOFT: {TRADE}})
        self.saved.persist(live_channels=("channel",), live_channel_names=())
        self.assertEqual(translating(), {OPENAI: {("channel", "")}, GOOGLE: {("channel", "World")}})
        self.saved.persist(live_channels=())
        self.assertEqual(translating(), {OPENAI: frozenset()})


if __name__ == "__main__":
    unittest.main()
