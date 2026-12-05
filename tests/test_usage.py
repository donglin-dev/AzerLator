import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from azerlingo.usage import (
    KEPT_DAYS,
    DayUsage,
    Usage,
    UsageLedger,
    UsageStore,
)


class Calendar:
    def __init__(self, today: date):
        self.today = today

    def __call__(self) -> date:
        return self.today


class UsageCase(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.store = UsageStore(self.directory)
        self.calendar = Calendar(date(2026, 11, 29))
        self.ledger = UsageLedger(self.store, today=self.calendar)

    def stored(self):
        return json.loads(self.store.path.read_text(encoding="utf-8"))


class UsageLedgerTests(UsageCase):
    def test_requests_add_up_within_a_day(self):
        self.ledger.record(Usage(300, 40))
        self.ledger.record(Usage(200, 10))
        self.assertEqual(self.ledger.recent(7), ((date(2026, 11, 29), DayUsage(2, 500, 50, 0)),))
        self.assertEqual(self.ledger.tokens_today(), 550)

    def test_request_without_usage_is_uncounted(self):
        self.ledger.record(Usage(300, 40))
        self.ledger.record(None)
        self.assertEqual(self.ledger.recent(7)[0][1], DayUsage(2, 300, 40, 1))
        self.assertEqual(self.ledger.tokens_today(), 340)

    def test_today_is_listed_before_any_request(self):
        self.assertEqual(self.ledger.recent(7), ((date(2026, 11, 29), DayUsage()),))

    def test_requests_after_midnight_go_to_the_new_day(self):
        self.ledger.record(Usage(300, 40))
        self.calendar.today = date(2026, 11, 30)
        self.assertEqual(self.ledger.tokens_today(), 0)
        self.ledger.record(Usage(7, 3))
        self.assertEqual(self.ledger.recent(7), (
            (date(2026, 11, 30), DayUsage(1, 7, 3, 0)),
            (date(2026, 11, 29), DayUsage(1, 300, 40, 0)),
        ))

    def test_recent_leaves_out_days_before_the_window(self):
        self.ledger.record(Usage(1, 1))
        self.calendar.today = date(2026, 12, 5)
        self.ledger.record(Usage(2, 2))
        self.assertEqual([day for day, _usage in self.ledger.recent(7)], [date(2026, 12, 5), date(2026, 11, 29)])
        self.calendar.today = date(2026, 12, 6)
        self.assertEqual([day for day, _usage in self.ledger.recent(7)], [date(2026, 12, 6), date(2026, 12, 5)])

    def test_recent_leaves_out_days_after_today(self):
        self.ledger.record(Usage(1, 1))
        self.calendar.today = date(2026, 11, 28)
        self.assertEqual(self.ledger.recent(7), ((date(2026, 11, 28), DayUsage()),))

    def test_limit_is_reached_at_the_total_of_input_and_output(self):
        self.ledger.record(Usage(60, 39))
        self.assertFalse(self.ledger.limit_reached(100))
        self.ledger.record(Usage(1, 0))
        self.assertTrue(self.ledger.limit_reached(100))

    def test_no_limit_is_never_reached(self):
        self.ledger.record(Usage(10**9, 10**9))
        self.assertFalse(self.ledger.limit_reached(0))

    def test_limit_lifts_on_the_next_day(self):
        self.ledger.record(Usage(100, 100))
        self.assertTrue(self.ledger.limit_reached(100))
        self.calendar.today = date(2026, 11, 30)
        self.assertFalse(self.ledger.limit_reached(100))


class UsagePersistenceTests(UsageCase):
    def test_flush_writes_the_days(self):
        self.ledger.record(Usage(300, 40))
        self.ledger.record(None)
        self.assertFalse(self.store.path.exists())
        self.assertTrue(self.ledger.flush())
        self.assertEqual(self.stored(), {"days": {"2026-11-29": {
            "requests": 2, "input_tokens": 300, "output_tokens": 40, "uncounted": 1,
        }}})

    def test_flush_without_changes_writes_nothing(self):
        self.assertTrue(self.ledger.flush())
        self.assertFalse(self.store.path.exists())

    def test_saved_days_are_loaded_again(self):
        self.ledger.record(Usage(300, 40))
        self.ledger.flush()
        reopened = UsageLedger(UsageStore(self.directory), today=self.calendar)
        reopened.record(Usage(1, 1))
        self.assertEqual(reopened.recent(7)[0][1], DayUsage(2, 301, 41, 0))

    def test_only_the_latest_days_are_kept(self):
        for offset in range(KEPT_DAYS + 5):
            self.calendar.today = date.fromordinal(date(2026, 1, 1).toordinal() + offset)
            self.ledger.record(Usage(1, 1))
        self.ledger.flush()
        days = sorted(self.stored()["days"])
        self.assertEqual(len(days), KEPT_DAYS)
        self.assertEqual(days[-1], self.calendar.today.isoformat())
        self.assertEqual(days[0], date.fromordinal(self.calendar.today.toordinal() - KEPT_DAYS + 1).isoformat())

    def test_failed_save_keeps_the_old_file_and_is_retried(self):
        self.ledger.record(Usage(300, 40))
        self.ledger.flush()
        before = self.store.path.read_bytes()
        self.ledger.record(Usage(5, 5))
        with patch("azerlingo.usage.Path.replace", side_effect=OSError), self.assertLogs("azerlingo.usage"):
            self.assertFalse(self.ledger.flush())
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual([path.name for path in self.directory.iterdir()], ["usage.json"])
        self.assertEqual(self.ledger.tokens_today(), 350)
        self.assertTrue(self.ledger.flush())
        self.assertEqual(self.stored()["days"]["2026-11-29"]["input_tokens"], 305)

    def test_missing_file_starts_empty(self):
        self.assertEqual(self.store.load(), {})

    def test_unreadable_content_starts_empty(self):
        for content in ("{", "[]", '{"days": []}', '{"other": 1}'):
            with self.subTest(content=content):
                self.store.path.write_text(content, encoding="utf-8")
                with self.assertLogs("azerlingo.usage"):
                    self.assertEqual(self.store.load(), {})

    def test_malformed_days_are_skipped(self):
        good = {"requests": 2, "input_tokens": 300, "output_tokens": 40, "uncounted": 1}
        self.store.path.write_text(json.dumps({"days": {
            "2026-11-29": good,
            "not-a-date": good,
            "2026-11-28": {**good, "requests": -1},
            "2026-11-27": {**good, "input_tokens": True},
            "2026-11-26": {"requests": 1},
            "2026-11-25": [],
            "2026-11-24": {**good, "uncounted": 3},
        }}), encoding="utf-8")
        self.assertEqual(self.store.load(), {date(2026, 11, 29): DayUsage(2, 300, 40, 1)})


if __name__ == "__main__":
    unittest.main()
