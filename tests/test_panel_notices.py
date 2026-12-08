import unittest
from datetime import UTC, datetime

import httpx
from test_browser_service import GOOGLE, MICROSOFT, OPENAI, TAB
from test_channel_service_jobs import NO_MODEL, QUOTA, ChannelServiceCase

from azerlator.chat_source import ChatMessage
from azerlator.panel_notices import StopAction, stop_notices
from azerlator.panel_state import View

ALL_MICROSOFT = (("trade", "", "microsoft"), ("channel", "World", "microsoft"))
THREE = (("trade", "", "microsoft"), ("general", "", "google"))
REFUSED = "微软翻译拒绝了请求，已暂停。过一会儿再试，或换一个翻译服务。"
TRADE_REFUSED = "微软翻译拒绝了请求，交易频道已暂停。"


class StopNoticeTests(ChannelServiceCase):
    def notices(self):
        return stop_notices(self.state, self.jobs, self.service)

    def texts(self):
        return [notice.text for notice in self.notices()]

    def limit(self):
        self.saved.persist(daily_token_limit=1)
        self.refuse("Costly", "party", None)

    def retick(self, *channels, names=()):
        self.saved.persist(live_channels=channels, live_channel_names=names)

    def test_one_stopped_channel_is_named(self):
        for outcome, expected in ((429, TRADE_REFUSED), (404, "微软翻译的接口可能变了，交易频道已暂停。")):
            self.requests.clear()
            self.start_mixed()
            self.assertEqual(self.notices(), ())
            self.refuse(outcome=outcome)
            notice, = self.notices()
            self.assertEqual((notice.provider, notice.text), (MICROSOFT, expected))
            self.assertEqual((notice.action, notice.browser, notice.dismissible), (StopAction.RETRY, True, True))
        self.requests.clear()
        self.start_mixed(channel_services=(("channel", "World", "microsoft"),), live_channels=("party", "channel"))
        self.outcomes["Refused"] = 429
        self.jobs.live.receive(TAB, [ChatMessage("channel", "Example", "Refused", datetime.now(UTC),
                                                 channel_scope="World")])
        self.run_until(lambda: self.state.stops)
        self.assertEqual(self.texts(), ["微软翻译拒绝了请求，World频道已暂停。"])

    def test_several_channels_share_one_notice(self):
        shared = ["微软翻译拒绝了请求，用它翻译的频道已暂停。"]
        self.start_mixed(channel_services=ALL_MICROSOFT, live_channels=("party", "trade", "channel"))
        self.refuse()
        self.assertEqual(self.texts(), shared)
        self.requests.clear()
        self.start_mixed(MICROSOFT, channel_services=(("guild", "", "openai"),), live_channels=("trade", "guild"))
        self.refuse()
        self.assertEqual(self.texts(), shared)

    def test_openai_reasons_name_the_channels(self):
        paused = "公会频道已暂停。"
        for outcome, expected, action in (
            (httpx.Response(429, json=QUOTA), "OpenAI API 额度不足，请检查用量和账单。" + paused, StopAction.RETRY),
            (401, "请检查 OpenAI API Key 和项目权限。" + paused, StopAction.SETUP),
            (httpx.Response(404, json=NO_MODEL), None, StopAction.SETUP),
        ):
            with self.subTest(expected=expected):
                self.requests.clear()
                self.start_mixed(MICROSOFT, channel_services=(("guild", "", "openai"),))
                self.refuse("Trouble", "guild", outcome)
                notice, = self.notices()
                self.assertEqual((notice.text, notice.action), (expected or notice.text, action))
                self.assertTrue(notice.text.endswith("。" + paused) and not notice.browser and notice.dismissible)
        self.requests.clear()
        self.start_mixed(MICROSOFT, channel_services=(("guild", "", "openai"),))
        self.saved.persist(daily_token_limit=1)
        self.refuse("Costly", "guild", None)
        notice, = self.notices()
        self.assertEqual((notice.text, notice.action), (
            "OpenAI 今天的用量已达到每日上限，公会频道已暂停，明天自动恢复。", StopAction.USAGE))

    def test_an_unconnected_openai_is_told_for_its_channels(self):
        self.outcomes["models"] = httpx.ConnectError("offline")
        self.start_mixed(MICROSOFT, channel_services=(("guild", "", "openai"),))
        notice, = self.notices()
        self.assertEqual((notice.text, notice.action),
                         ("无法连接 OpenAI 模型服务。公会频道已暂停。", StopAction.RETRY))

    def test_a_single_service_keeps_the_present_wording(self):
        self.start_mixed(MICROSOFT, channel_services=())
        self.refuse(channel="party")
        notice, = self.notices()
        self.assertEqual((notice.text, notice.action, notice.browser, notice.dismissible),
                         (REFUSED, StopAction.RETRY, True, False))
        for outcome, expected, action in (
            (httpx.Response(429, json=QUOTA), "翻译已暂停 · OpenAI API 额度不足，请检查用量和账单。", StopAction.RETRY),
            (401, "翻译已暂停 · 请检查 OpenAI API Key 和项目权限。", StopAction.SETUP),
        ):
            with self.subTest(expected=expected):
                self.requests.clear()
                self.start_mixed(channel_services=())
                self.refuse("Trouble", "party", outcome)
                notice, = self.notices()
                self.assertEqual((notice.text, notice.action, notice.browser, notice.dismissible),
                                 (expected, action, False, False))
        self.requests.clear()
        self.start_mixed(channel_services=())
        self.limit()
        notice, = self.notices()
        self.assertEqual((notice.action, notice.dismissible), (StopAction.USAGE, False))
        self.assertIn("每日上限", notice.text)

    def test_two_stopped_services_are_shown_one_at_a_time(self):
        self.start_mixed(channel_services=THREE)
        self.refuse()
        self.refuse("Refused too", "general")
        self.assertEqual(self.texts()[0], TRADE_REFUSED + "（1/2）")
        self.service.retry(MICROSOFT)
        self.assertEqual(self.texts(), ["谷歌翻译拒绝了请求，区域综合频道已暂停。"])

    def test_the_default_comes_first_and_the_daily_limit_last(self):
        self.start_mixed(GOOGLE, channel_services=(("trade", "", "microsoft"), ("guild", "", "openai")))
        self.refuse()
        self.refuse("Refused too", "party")
        self.assertEqual([notice.provider for notice in self.notices()], [GOOGLE, MICROSOFT])
        self.requests.clear()
        self.start_mixed(channel_services=THREE)
        self.limit()
        self.refuse()
        self.assertEqual([notice.provider for notice in self.notices()], [MICROSOFT, OPENAI])

    def test_all_stopped_cannot_be_dismissed(self):
        self.start_mixed(channel_services=THREE)
        self.refuse()
        self.state.dismissed.add(MICROSOFT)
        self.refuse("Refused too", "general")
        self.assertEqual([notice.provider for notice in self.notices()], [GOOGLE])
        self.refuse("Trouble", "party", httpx.Response(429, json=QUOTA))
        notices = self.notices()
        self.assertEqual([notice.provider for notice in notices], [OPENAI, MICROSOFT, GOOGLE])
        self.assertTrue(notices[0].text.endswith("（1/3）"))
        self.assertFalse(any(notice.dismissible for notice in notices))
        self.assertTrue(notices[1].text.startswith(REFUSED))
        self.service.retry(OPENAI)
        self.assertEqual([notice.provider for notice in self.notices()], [MICROSOFT, GOOGLE])

    def test_unticking_the_channel_removes_the_notice(self):
        self.start_mixed(live_channels=("party", "trade"))
        self.refuse()
        self.retick("party")
        self.assertEqual(self.notices(), ())
        self.retick("party", "trade")
        self.assertEqual(self.texts(), [TRADE_REFUSED])
        self.requests.clear()
        self.start_mixed(channel_services=ALL_MICROSOFT, live_channels=("party", "trade"),
                         live_channel_names=(("channel", "World"),))
        self.refuse()
        self.retick("party", names=(("channel", "World"),))
        self.assertEqual(self.texts(), ["微软翻译拒绝了请求，World频道已暂停。"])

    def test_a_dismissed_notice_returns_when_it_should(self):
        def switch_off_and_on():
            self.state.switch_live(False)
            self.jobs.apply_policy()
            self.assertEqual(self.notices(), ())
            self.state.switch_live(True)
            self.jobs.apply_policy()

        def tick_another_channel():
            self.retick("party", "trade", names=(("channel", "World"),))

        def be_refused_again():
            self.service.retry(MICROSOFT)
            self.receive()
            self.refuse("Refused again")

        for bring_back in (switch_off_and_on, tick_another_channel, be_refused_again):
            with self.subTest(case=bring_back.__name__):
                self.requests.clear()
                self.start_mixed(channel_services=ALL_MICROSOFT, live_channels=("party", "say", "trade"))
                self.refuse()
                self.state.dismissed.add(MICROSOFT)
                self.assertEqual(self.notices(), ())
                self.retick("party", "trade")
                self.now += 60
                self.receive("Ore 1", channel="trade")
                self.settle()
                self.assertEqual(self.notices(), ())
                self.assertIn(MICROSOFT, self.state.stops)
                self.assertEqual(self.sent(), ["Refused"])
                bring_back()
                self.assertEqual(len(self.notices()), 1)

    def test_the_reply_page_always_tells_why_the_default_stopped(self):
        self.start_mixed(MICROSOFT, channel_services=(("guild", "", "openai"),), live_channels=("trade", "guild"))
        self.refuse()
        self.state.dismissed.add(MICROSOFT)
        self.assertEqual(self.notices(), ())
        self.state.change_view(View.REPLY)
        self.assertEqual(len(self.notices()), 1)

    def test_a_stopped_default_without_channels_is_still_told(self):
        self.start_mixed(MICROSOFT, channel_services=(("guild", "", "openai"),), live_channels=("guild",))
        self.outcomes["等我一下"] = 429
        self.write_reply("等我一下")
        self.run_until(lambda: self.state.stops)
        notice, = self.notices()
        self.assertEqual((notice.text, notice.dismissible), (REFUSED, True))
        self.assertTrue(self.jobs.running())


if __name__ == "__main__":
    unittest.main()
