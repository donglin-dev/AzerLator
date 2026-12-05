from datetime import date, datetime, timedelta
from unittest.mock import patch

import httpx
from panel_case import PanelCase

from azerlator.chat_source import ChatRecord, ChatSnapshot
from azerlator.history import CHAT, REPLY, HistoryRecord, HistoryRecorder
from azerlator.panel_state import View

WHISPER_CODE = 6


class PanelHistoryTests(PanelCase):
    def saved(self):
        return [record for day in self.history.days() for record in self.history.read(day).records]

    def fields(self):
        return [(record.kind, record.channel, record.sender, record.original, record.translation)
                for record in self.saved()]

    def preview_reply(self, draft):
        self.panel.header.tabs.select(1)
        self.wait_until(lambda: self.panel.state.view == View.REPLY)
        self.panel.reply_page.draft.insert("1.0", draft)
        self.wait_until(lambda: self.panel.state.reply_draft == draft)
        self.panel.reply_page.preview.invoke()
        self.wait_until(lambda: self.panel.state.copy_text == "收到。")

    def test_nothing_is_saved_by_default(self):
        self.start_live()
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.lines() == ["[附近] A：收到。", "Line 1"])
        self.preview_reply("我来了。")
        self.assertEqual(self.history.days(), [])

    def test_finished_live_translations_are_saved_once(self):
        self.assertTrue(self.panel.change_history(save_history=True))
        self.translations = {"Line 1": "一", "Line 2": "二"}
        self.start_live()
        before = datetime.now().astimezone() - timedelta(seconds=1)
        self.add_messages(("A", "Line 1"), ("B", "Line 2"))
        self.wait_until(lambda: len(self.saved()) == 2)
        self.stays(lambda: len(self.saved()) == 2, 0.4)
        self.assertEqual(sorted(self.fields()), [
            (CHAT, "say", "A", "Line 1", "一"), (CHAT, "say", "B", "Line 2", "二"),
        ])
        for record in self.saved():
            self.assertLess(before, record.time)
            self.assertLess(record.time, datetime.now().astimezone() + timedelta(seconds=1))

    def test_messages_answered_from_the_abbreviation_list_are_saved(self):
        self.panel.change_history(save_history=True)
        self.start_live()
        self.add_messages(("A", "brb"))
        self.wait_until(lambda: len(self.saved()) == 1)
        record = self.saved()[0]
        self.assertEqual((record.sender, record.original), ("A", "brb"))
        self.assertTrue(record.translation)
        self.assertEqual(self.sent, [])

    def test_failed_translations_are_not_saved(self):
        self.panel.change_history(save_history=True)

        def timed_out(request):
            raise httpx.ReadTimeout("timeout", request=request)

        self.outcomes["Line 1"] = timed_out
        self.start_live()
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: bool(self.panel.state.error))
        self.assertEqual(self.saved(), [])

    def test_reply_translation_is_saved(self):
        self.panel.change_history(save_history=True)
        self.preview_reply("我来了。")
        self.assertEqual(self.fields(), [(REPLY, "", "", "我来了。", "收到。")])

    def test_whispers_are_saved_only_when_included(self):
        self.panel.change_history(save_history=True)
        self.panel._whispers.set(True)
        self.panel._toggle_whispers()
        self.start_live()
        self.snapshot = ChatSnapshot(self.tab, 0, 1, (ChatRecord(1, WHISPER_CODE, "A", "Line 1"),))
        self.wait_until(lambda: len(self.lines()) == 2 and "收到。" in self.lines()[0])
        self.assertEqual(self.saved(), [])
        self.panel.change_history(history_whispers=True)
        self.snapshot = ChatSnapshot(self.tab, 0, 2, (ChatRecord(2, WHISPER_CODE, "A", "Line 2"),))
        self.wait_until(lambda: len(self.saved()) == 1)
        self.assertEqual(self.fields(), [(CHAT, "whisper", "A", "Line 2", "收到。")])

    def test_turning_saving_off_keeps_what_was_saved(self):
        self.panel.change_history(save_history=True)
        self.start_live()
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: len(self.saved()) == 1)
        self.panel.change_history(save_history=False)
        self.snapshot = ChatSnapshot(self.tab, 0, 2, (ChatRecord(2, 1, "B", "Line 2"),))
        self.wait_until(lambda: self.lines()[2:] == ["[附近] B：收到。", "Line 2"])
        self.assertEqual(len(self.saved()), 1)

    def test_history_settings_are_stored(self):
        self.panel.change_history(save_history=True, history_whispers=True, history_days=90)
        stored = self.stored_settings()
        self.assertEqual((stored.save_history, stored.history_whispers, stored.history_days), (True, True, 90))

    def test_shortening_the_limit_removes_expired_days_at_once(self):
        today = date.today()
        for back in (0, 10, 40):
            moment = datetime.combine(today - timedelta(days=back), datetime.min.time()).replace(hour=12)
            self.history.append(HistoryRecord(moment.astimezone(), CHAT, "say", "", "A", "x", "y"))
        self.panel.change_history(history_days=7)
        self.assertEqual(self.history.days(), [today])


class PanelStartupTests(PanelCase):
    def setUp(self):
        with patch.object(HistoryRecorder, "prune", autospec=True) as prune:
            super().setUp()
            self.prunes_at_startup = prune.call_count

    def test_expired_history_is_removed_when_the_panel_starts(self):
        self.assertEqual(self.prunes_at_startup, 1)
