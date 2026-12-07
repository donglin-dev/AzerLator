import csv
import tempfile
import unittest
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from azerlator.chat_source import ChatMessage
from azerlator.history import (
    CHAT,
    REPLY,
    HistoryRecord,
    HistoryRecorder,
    HistoryStore,
    channel_text,
    day_of_file,
    export_csv,
)
from azerlator.settings import Settings

HEADER = ("时间", "频道", "玩家名", "原文", "译文")
REPLY_LABEL = "我的回复"


def local(year, month, day, hour=12, minute=0, second=0):
    return datetime(year, month, day, hour, minute, second).astimezone()


def chat(time, original="WTS boost", translation="出售代练", *, channel="trade", sender="Seller-Realm",
         channel_name=""):
    return HistoryRecord(time, CHAT, channel, channel_name, sender, original, translation)


class HistoryCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name)
        self.store = HistoryStore(self.data)
        self.folder = self.data / "history"


class HistoryStoreTests(HistoryCase):
    def test_new_store_has_no_days(self):
        self.assertEqual(self.store.days(), [])
        self.assertFalse(self.folder.exists())

    def test_appended_records_read_back_in_order(self):
        first = chat(local(2026, 11, 29, 20, 2, 11))
        second = HistoryRecord(local(2026, 11, 29, 20, 4, 5), REPLY, "", "", "", "好的，我跟着你", "ok, following you")
        self.store.append(first)
        self.store.append(second)
        self.assertEqual(self.store.days(), [date(2026, 11, 29)])
        day = self.store.read(date(2026, 11, 29))
        self.assertEqual(day.records, (first, second))
        self.assertEqual(day.unreadable, 0)

    def test_account_codes_in_older_records_are_not_shown(self):
        for sender in ("|Kq7|k", "发给 |Kq7|k"):
            self.store.append(chat(local(2026, 11, 29), channel="bnet_whisper", sender=sender))
        self.assertEqual([record.sender for record in self.store.read(date(2026, 11, 29)).records],
                         ["战网好友", "发给 战网好友"])

    def test_each_local_day_gets_its_own_file(self):
        self.store.append(chat(local(2026, 11, 28)))
        self.store.append(chat(local(2026, 11, 29)))
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()),
                         ["2026-11-28.dpapi", "2026-11-29.dpapi"])
        self.assertEqual(self.store.days(), [date(2026, 11, 28), date(2026, 11, 29)])

    def test_utc_times_are_filed_under_the_local_day(self):
        moment = local(2026, 11, 29, 0, 30).astimezone(UTC)
        self.store.append(chat(moment))
        self.assertEqual(self.store.days(), [date(2026, 11, 29)])
        self.assertEqual(self.store.read(date(2026, 11, 29)).records[0].time, moment)

    def test_file_holds_no_readable_chat(self):
        self.store.append(chat(local(2026, 11, 29), "Secret raid plan", "秘密团本计划", sender="Moon-Realm"))
        content = (self.folder / "2026-11-29.dpapi").read_bytes()
        for word in ("Secret raid plan", "秘密团本计划", "Moon-Realm", "trade"):
            for encoding in ("utf-8", "utf-16-le"):
                self.assertNotIn(word.encode(encoding), content)
        self.assertTrue(content.endswith(b"\n"))
        self.assertEqual(content.count(b"\n"), 1)

    def test_broken_last_line_is_skipped_and_later_records_survive(self):
        first = chat(local(2026, 11, 29, 20, 0, 0), "one", "一")
        second = chat(local(2026, 11, 29, 20, 0, 1), "two", "二")
        third = chat(local(2026, 11, 29, 20, 0, 2), "three", "三")
        self.store.append(first)
        self.store.append(second)
        path = self.folder / "2026-11-29.dpapi"
        content = path.read_bytes()
        path.write_bytes(content[:-40])
        day = self.store.read(date(2026, 11, 29))
        self.assertEqual(day.records, (first,))
        self.assertEqual(day.unreadable, 1)
        self.store.append(third)
        day = self.store.read(date(2026, 11, 29))
        self.assertEqual(day.records, (first, third))
        self.assertEqual(day.unreadable, 1)

    def test_lines_that_are_not_records_count_as_unreadable(self):
        self.store.append(chat(local(2026, 11, 29)))
        path = self.folder / "2026-11-29.dpapi"
        with path.open("ab") as handle:
            handle.write(b"not base64 !!\n")
            handle.write(b"aGVsbG8=\n")
        day = self.store.read(date(2026, 11, 29))
        self.assertEqual(len(day.records), 1)
        self.assertEqual(day.unreadable, 2)

    def test_reading_a_day_without_a_file_is_empty(self):
        day = self.store.read(date(2026, 11, 29))
        self.assertEqual(day.records, ())
        self.assertEqual(day.unreadable, 0)

    def test_days_ignore_other_files(self):
        self.store.append(chat(local(2026, 11, 29)))
        (self.folder / "notes.txt").write_text("x", encoding="utf-8")
        (self.folder / "2026-13-45.dpapi").write_bytes(b"")
        (self.folder / "2026-11-30.dpapi.bak").write_bytes(b"")
        (self.folder / "2026-11-27.dpapi").mkdir()
        self.assertEqual(self.store.days(), [date(2026, 11, 29)])

    def test_prune_keeps_today_and_the_days_before_it_within_the_limit(self):
        today = date(2026, 11, 29)
        for back in (0, 6, 7, 40):
            moment = datetime.combine(today - timedelta(days=back), datetime.min.time()).replace(hour=12)
            self.store.append(chat(moment.astimezone()))
        (self.folder / "notes.txt").write_text("x", encoding="utf-8")
        self.assertTrue(self.store.prune(7, today=today))
        self.assertEqual(self.store.days(), [today - timedelta(days=6), today])
        self.assertTrue((self.folder / "notes.txt").exists())

    def test_prune_without_a_folder_does_nothing(self):
        self.assertTrue(self.store.prune(7, today=date(2026, 11, 29)))
        self.assertFalse(self.folder.exists())

    def test_clear_removes_every_history_file_and_nothing_else(self):
        self.store.append(chat(local(2026, 11, 28)))
        self.store.append(chat(local(2026, 11, 29)))
        (self.folder / "notes.txt").write_text("x", encoding="utf-8")
        self.assertTrue(self.store.clear())
        self.assertEqual(self.store.days(), [])
        self.assertEqual([path.name for path in self.folder.iterdir()], ["notes.txt"])

    def test_clear_removes_the_folder_when_it_is_empty(self):
        self.store.append(chat(local(2026, 11, 29)))
        self.assertTrue(self.store.clear())
        self.assertFalse(self.folder.exists())

    def test_clear_reports_files_it_could_not_remove(self):
        self.store.append(chat(local(2026, 11, 28)))
        self.store.append(chat(local(2026, 11, 29)))
        with (self.folder / "2026-11-28.dpapi").open("rb"):
            self.assertFalse(self.store.clear())
        self.assertEqual(self.store.days(), [date(2026, 11, 28)])

    def test_file_names_map_to_days(self):
        self.assertEqual(day_of_file("2026-11-29.dpapi"), date(2026, 11, 29))
        for name in ("2026-11-29.txt", "2026-1-2.dpapi", "x2026-11-29.dpapi", "2026-02-30.dpapi",
                     "2026-11-29.dpapi.tmp", "２０２６-11-29.dpapi"):
            self.assertIsNone(day_of_file(name), name)


class HistoryRecorderTests(HistoryCase):
    def setUp(self):
        super().setUp()
        self.settings = Settings(save_history=True)
        self.now = local(2026, 11, 29, 21, 0, 0)
        self.recorder = HistoryRecorder(self.store, lambda: self.settings, clock=lambda: self.now)

    def message(self, channel="party", text="pull left", sender="Tank-Realm", scope=None):
        return ChatMessage(channel, sender, text, local(2026, 11, 29, 20, 3, 40, ).astimezone(UTC), scope)

    def records(self, day=date(2026, 11, 29)):
        return self.store.read(day).records

    def test_chat_is_saved_with_its_fields(self):
        self.recorder.record_chat(self.message(), "先拉左边")
        self.assertEqual(self.records(), (HistoryRecord(
            local(2026, 11, 29, 20, 3, 40), CHAT, "party", "", "Tank-Realm", "pull left", "先拉左边"),))

    def test_scoped_channels_keep_their_name(self):
        self.recorder.record_chat(self.message("channel", scope="LookingForGroup"), "找队伍")
        self.recorder.record_chat(self.message("party", scope="ignored"), "找队伍")
        self.assertEqual([record.channel_name for record in self.records()], ["LookingForGroup", ""])

    def test_nothing_is_saved_while_saving_is_off(self):
        self.settings = Settings()
        self.recorder.record_chat(self.message(), "先拉左边")
        self.recorder.record_reply("好的", "ok")
        self.assertFalse(self.folder.exists())

    def test_whispers_are_saved_only_when_included(self):
        for channel in ("whisper", "bnet_whisper"):
            self.recorder.record_chat(self.message(channel), "悄悄话")
        self.assertFalse(self.folder.exists())
        self.settings = Settings(save_history=True, history_whispers=True)
        for channel in ("whisper", "bnet_whisper"):
            self.recorder.record_chat(self.message(channel), "悄悄话")
        self.assertEqual([record.channel for record in self.records()], ["whisper", "bnet_whisper"])

    def test_outgoing_whispers_are_saved_with_the_recipient_only_when_included(self):
        message = replace(self.message("whisper", "thanks", "Jaina"), own=True)
        self.recorder.record_chat(message, "thanks")
        self.assertFalse(self.folder.exists())
        self.settings = Settings(save_history=True, history_whispers=True)
        self.recorder.record_chat(message, "thanks")
        self.recorder.record_chat(replace(self.message("party", "left first", "Moon"), own=True), "left first")
        self.assertEqual([(r.sender, r.original, r.translation) for r in self.records()],
                         [("发给 Jaina", "thanks", "thanks"), ("Moon", "left first", "left first")])

    def test_an_answer_saved_before_the_translated_question_stays_after_it(self):
        question = self.message("party", "Which side?", "Tank")
        answer = replace(self.message("party", "left first", "Moon"), own=True,
                         received_at=question.received_at + timedelta(microseconds=1))
        self.recorder.record_chat(answer, "left first")
        self.recorder.record_chat(question, "哪边？")
        self.assertEqual([r.original for r in self.records()], ["Which side?", "left first"])

    def test_reply_is_saved_at_the_current_time(self):
        self.recorder.record_reply("好的，我跟着你", "ok, following you")
        self.assertEqual(self.records(), (HistoryRecord(
            self.now, REPLY, "", "", "", "好的，我跟着你", "ok, following you"),))

    def test_expired_days_are_removed_when_asked_and_when_a_new_day_starts(self):
        self.store.append(chat(local(2026, 10, 1)))
        self.store.append(chat(local(2026, 11, 20)))
        self.recorder.prune()
        self.assertEqual(self.store.days(), [date(2026, 11, 20)])
        self.settings = Settings(save_history=True, history_days=7)
        self.recorder.record_chat(self.message(), "先拉左边")
        self.assertEqual(self.store.days(), [date(2026, 11, 20), date(2026, 11, 29)])
        self.now = local(2026, 11, 30, 0, 0, 5)
        self.recorder.record_reply("好的", "ok")
        self.assertEqual(self.store.days(), [date(2026, 11, 29), date(2026, 11, 30)])

    def test_expired_days_are_removed_even_when_saving_is_off(self):
        self.store.append(chat(local(2026, 10, 1)))
        self.settings = Settings(save_history=False)
        self.recorder.prune()
        self.assertEqual(self.store.days(), [])

    def test_write_failure_is_logged_once_without_content(self):
        self.folder.parent.mkdir(exist_ok=True)
        self.folder.write_text("in the way", encoding="utf-8")
        with self.assertLogs("azerlator.history", "WARNING") as logs:
            self.recorder.record_chat(self.message(text="Secret raid plan"), "秘密团本计划")
            self.recorder.record_reply("好的", "ok")
        self.assertEqual(len(logs.output), 1)
        for word in ("Secret", "秘密", "Tank", "好的", "ok"):
            self.assertNotIn(word, logs.output[0])

    def test_saving_logs_nothing(self):
        with self.assertNoLogs("azerlator", "DEBUG"):
            self.recorder.record_chat(self.message(text="Secret raid plan"), "秘密团本计划")
            self.recorder.prune()
            self.store.read(date(2026, 11, 29))
            self.store.clear()


class ExportTests(HistoryCase):
    def export(self):
        target = self.data / "out.csv"
        count = export_csv(self.store, target, header=HEADER, reply_label=REPLY_LABEL)
        raw = target.read_bytes()
        with target.open(encoding="utf-8-sig", newline="") as handle:
            return count, raw, list(csv.reader(handle))

    def test_rows_hold_time_channel_sender_original_and_translation(self):
        self.store.append(chat(local(2026, 11, 29, 20, 2, 11)))
        self.store.append(chat(local(2026, 11, 28, 9, 5, 0), "lfm", "找人", channel="channel",
                               sender="Moon-Realm", channel_name="LookingForGroup"))
        self.store.append(HistoryRecord(local(2026, 11, 29, 20, 4, 5), REPLY, "", "", "", "好的，我跟着你",
                                        "ok, following you"))
        count, raw, rows = self.export()
        self.assertEqual(count, 3)
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(rows, [
            list(HEADER),
            ["2026-11-28 09:05:00", "LookingForGroup", "Moon-Realm", "lfm", "找人"],
            ["2026-11-29 20:02:11", "交易", "Seller-Realm", "WTS boost", "出售代练"],
            ["2026-11-29 20:04:05", "我的回复", "", "好的，我跟着你", "ok, following you"],
        ])

    def test_times_are_written_in_local_time(self):
        moment = local(2026, 11, 29, 20, 2, 11)
        self.store.append(chat(moment.astimezone(UTC)))
        self.assertEqual(self.export()[2][1][0], "2026-11-29 20:02:11")

    def test_cells_that_look_like_formulas_are_neutralised(self):
        self.store.append(chat(local(2026, 11, 29), "=HYPERLINK(\"http://x\")", "+1", sender="@Moon"))
        self.store.append(chat(local(2026, 11, 29), "-2", "\tx", sender="Plain", channel="channel",
                               channel_name="=cmd"))
        _, _, rows = self.export()
        self.assertEqual(rows[1][1:], ["交易", "'@Moon", "'=HYPERLINK(\"http://x\")", "'+1"])
        self.assertEqual(rows[2][1:], ["'=cmd", "Plain", "'-2", "'\tx"])

    def test_commas_quotes_and_line_breaks_stay_in_one_cell(self):
        self.store.append(chat(local(2026, 11, 29), "a, \"b\"\nc", "甲，乙"))
        _, _, rows = self.export()
        self.assertEqual(rows[1][3:], ["a, \"b\"\nc", "甲，乙"])

    def test_empty_history_exports_only_the_header(self):
        count, _, rows = self.export()
        self.assertEqual(count, 0)
        self.assertEqual(rows, [list(HEADER)])

    def test_failed_export_leaves_no_partial_file(self):
        self.store.append(chat(local(2026, 11, 29)))

        def failing(day):
            raise OSError("disk")

        self.store.read = failing
        target = self.data / "out.csv"
        with self.assertRaises(OSError):
            export_csv(self.store, target, header=HEADER, reply_label=REPLY_LABEL)
        self.assertFalse(target.exists())

    def test_channel_text_uses_chinese_labels(self):
        self.assertEqual(channel_text(chat(local(2026, 11, 29), channel="guild"), REPLY_LABEL), "公会")
        self.assertEqual(channel_text(chat(local(2026, 11, 29), channel="unknown"), REPLY_LABEL), "unknown")


if __name__ == "__main__":
    unittest.main()
