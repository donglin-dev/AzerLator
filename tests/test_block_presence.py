import unittest

from azerlator.block_presence import (
    HIDE_AFTER_MS,
    SHOWN_INTERVAL_MS,
    WAIT_INTERVAL_MS,
    BlockPresence,
    BlockReader,
    Presence,
)
from azerlator.chat_source import ChatSnapshot, ChatTab
from azerlator.window_placement import WindowBounds
from azerlator.wow_capture import BlockReading, Corner

SNAPSHOT = ChatSnapshot(ChatTab(1, 1, 1), 0, 0, ())


def ok(corner=Corner.BOTTOM_RIGHT):
    return BlockReading("ok", SNAPSHOT, corner, ())


MISSING = BlockReading("missing", None, None, ())
BACKGROUND = BlockReading("background", None, None, ())
LEGACY = BlockReading("legacy", None, None, ())
NEWER = BlockReading("newer", None, None, ())


class BlockPresenceTests(unittest.TestCase):
    def setUp(self):
        self.presence = BlockPresence()

    def feed(self, reading, now_ms, *, dragging=False):
        return self.presence.update(reading, dragging=dragging, now_ms=now_ms)

    def test_starts_waiting(self):
        self.assertEqual((self.presence.state, self.presence.corner), (Presence.WAITING, None))
        self.assertEqual(self.feed(MISSING, 0), Presence.WAITING)

    def test_first_ok_shows(self):
        self.assertEqual(self.feed(ok(), 0), Presence.SHOWN)

    def test_one_second_of_misses_hides(self):
        self.feed(ok(), 0)
        self.assertEqual(self.feed(MISSING, 100), Presence.SHOWN)
        self.assertEqual(self.feed(MISSING, 100 + HIDE_AFTER_MS - 1), Presence.SHOWN)
        self.assertEqual(self.feed(MISSING, 100 + HIDE_AFTER_MS), Presence.WAITING)

    def test_bad_frame_burst_does_not_hide(self):
        self.feed(ok(), 0)
        self.feed(MISSING, 100)
        self.feed(MISSING, 500)
        self.feed(ok(), 640)
        self.feed(MISSING, 780)
        self.assertEqual(self.feed(MISSING, 1380), Presence.SHOWN)

    def test_background_keeps_state(self):
        self.feed(ok(), 0)
        self.feed(MISSING, 100)
        for index in range(10):
            self.assertEqual(self.feed(BACKGROUND, 200 + index * 500), Presence.SHOWN)
        self.assertEqual(self.feed(MISSING, 6000), Presence.SHOWN)
        self.assertEqual(self.feed(MISSING, 6000 + HIDE_AFTER_MS), Presence.WAITING)

    def test_dragging_does_not_count(self):
        self.feed(ok(), 0)
        for now in range(100, 3000, 140):
            self.assertEqual(self.feed(MISSING, now, dragging=True), Presence.SHOWN)
        self.assertEqual(self.feed(MISSING, 3100), Presence.SHOWN)

    def test_legacy_state(self):
        self.assertEqual(self.feed(LEGACY, 0), Presence.WAITING)
        self.assertEqual(self.feed(LEGACY, 50), Presence.LEGACY)
        self.assertEqual(self.feed(ok(), 100), Presence.SHOWN)
        self.assertEqual(self.feed(LEGACY, 150), Presence.SHOWN)
        self.assertEqual(self.feed(LEGACY, 200), Presence.LEGACY)
        self.feed(MISSING, 300)
        self.assertEqual(self.feed(MISSING, 300 + HIDE_AFTER_MS), Presence.WAITING)

    def test_newer_state(self):
        self.assertEqual(self.feed(NEWER, 0), Presence.WAITING)
        self.assertEqual(self.feed(NEWER, 50), Presence.NEWER)
        self.assertEqual(self.presence.interval_ms(), WAIT_INTERVAL_MS)
        self.assertEqual(self.feed(ok(), 100), Presence.SHOWN)
        self.assertEqual(self.feed(NEWER, 150), Presence.SHOWN)
        self.assertEqual(self.feed(NEWER, 200), Presence.NEWER)
        self.assertEqual(self.presence.state, Presence.NEWER)
        self.assertEqual(self.feed(LEGACY, 250), Presence.NEWER)
        self.assertEqual(self.feed(LEGACY, 260), Presence.LEGACY)
        self.feed(NEWER, 280)
        self.feed(NEWER, 290)
        self.feed(MISSING, 300)
        self.assertEqual(self.feed(MISSING, 300 + HIDE_AFTER_MS), Presence.WAITING)

    def test_one_misread_frame_does_not_report_an_incompatible_addon(self):
        self.feed(ok(), 0)
        for now, reading in ((140, NEWER), (280, ok()), (420, LEGACY), (560, MISSING), (700, NEWER), (840, ok())):
            self.assertEqual(self.feed(reading, now), Presence.SHOWN)
        self.assertEqual(self.feed(NEWER, 980), Presence.SHOWN)
        self.assertEqual(self.feed(BACKGROUND, 1000), Presence.SHOWN)
        self.assertEqual(self.feed(NEWER, 1120), Presence.NEWER)

    def test_interval_follows_state(self):
        self.assertEqual(self.presence.interval_ms(), WAIT_INTERVAL_MS)
        self.feed(ok(), 0)
        self.assertEqual(self.presence.interval_ms(), SHOWN_INTERVAL_MS)
        self.feed(LEGACY, 100)
        self.feed(LEGACY, 150)
        self.assertEqual(self.presence.interval_ms(), WAIT_INTERVAL_MS)
        self.assertEqual((WAIT_INTERVAL_MS, SHOWN_INTERVAL_MS, HIDE_AFTER_MS), (500, 140, 1000))

    def test_remembers_corner(self):
        self.feed(ok(Corner.BOTTOM_LEFT), 0)
        self.feed(MISSING, 100)
        self.assertEqual(self.presence.corner, Corner.BOTTOM_LEFT)
        self.feed(ok(Corner.BOTTOM_RIGHT), 200)
        self.assertEqual(self.presence.corner, Corner.BOTTOM_RIGHT)


class BlockReaderTests(unittest.TestCase):
    def test_keeps_latest_snapshot_and_reading(self):
        zones = (WindowBounds(0, 0, 1, 1),)
        readings = iter([BlockReading("ok", SNAPSHOT, Corner.BOTTOM_LEFT, zones), MISSING])
        prefers = []
        reader = BlockReader(lambda prefer: prefers.append(prefer) or next(readings))
        self.assertIsNone(reader.snapshot())
        self.assertEqual(reader(Corner.BOTTOM_RIGHT).corner, Corner.BOTTOM_LEFT)
        self.assertIs(reader.snapshot(), SNAPSHOT)
        self.assertEqual(reader(None).status, "missing")
        self.assertIsNone(reader.snapshot())
        self.assertEqual(prefers, [Corner.BOTTOM_RIGHT, None])
