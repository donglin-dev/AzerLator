import ctypes
import os
import struct
import unittest
import zlib
from pathlib import Path, PureWindowsPath

from test_chat_source import packet, record

from azerlingo.chat_source import (
    decode_snapshot,
    decode_tiles,
    encode_tiles,
    shape_rows,
    tier_rows,
    tile_digit,
)
from azerlingo.window_placement import WindowBounds
from azerlingo.wow_capture import (
    BlockReading,
    Corner,
    WindowsCapture,
    WindowsScreen,
    block_zone,
    decode_capture,
    grid_origin,
    running_game_executable,
)

CLIENT = WindowBounds(100, 50, 1920, 1080)
GRAY = (0x55, 0x55, 0x55)


def digit_color(digit):
    return (digit >> 2) * 255, (digit >> 1 & 1) * 255, (digit & 1) * 255


def compose(digits, rows, width=192, columns=96, left=0):
    capture = bytearray(bytes((0x09, 0x11, 0x1A, 0)) * (width * rows * 2))
    for tile, digit in enumerate(digits):
        row, column = divmod(tile, columns)
        red, green, blue = digit_color(digit)
        for dy in range(2):
            for dx in range(2):
                offset = (((rows - 1 - row) * 2 + dy) * width + left + column * 2 + dx) * 4
                capture[offset:offset + 4] = bytes((blue, green, red, 0))
    return bytes(capture)


class FakeScreen:
    def __init__(self, client=CLIENT):
        self.client = client
        self.pixels = {}
        self.wow = "wow" if client else None
        self.front = self.wow
        self.minimized = False
        self.switch_after_grab = None
        self.grabs = []
        self.own = {"panel", "main"}

    def paint_block(self, corner, data, columns=96):
        x, y = grid_origin(self.client, corner, columns)
        for tile, digit in enumerate(encode_tiles(data)):
            row, column = divmod(tile, columns)
            self.fill(x + column * 2, y - row * 2, digit_color(digit))

    def paint_legacy(self, data):
        digits = [digit for byte in data for digit in (byte >> 6, byte >> 3 & 7, byte & 7)]
        for tile, digit in enumerate(digits):
            row, column = divmod(tile, 96)
            self.fill(self.client.x + 8 + column * 2, self.client.y + 8 + row * 2, digit_color(digit))

    def fill(self, x, y, color):
        for dy in range(2):
            for dx in range(2):
                self.pixels[x + dx, y + dy] = color

    def find_wow(self):
        return self.wow

    def foreground(self):
        return self.front

    def is_minimized(self, window):
        return self.minimized

    def is_own(self, window):
        return window in self.own

    def client_bounds(self, window):
        return self.client

    def grab(self, x, y, width, height):
        self.grabs.append((x, y, width, height))
        if self.switch_after_grab is not None:
            self.front = self.switch_after_grab
        data = bytearray()
        for row in range(y, y + height):
            for column in range(x, x + width):
                red, green, blue = self.pixels.get((column, row), GRAY)
                data += bytes((blue, green, red, 0))
        return bytes(data)


def legacy_packet():
    payload = struct.pack(">QIBII", 1, 1, 1, 0, 0)
    return struct.pack(">4sHI", b"AZL2", len(payload), zlib.adler32(payload)) + payload


class GeometryTests(unittest.TestCase):
    def test_grid_origin(self):
        self.assertEqual(grid_origin(CLIENT, Corner.BOTTOM_RIGHT), (100 + 1920 - 8 - 3 - 192, 50 + 1080 - 8 - 3 - 2))
        self.assertEqual(grid_origin(CLIENT, Corner.BOTTOM_LEFT), (100 + 8 + 3, 50 + 1080 - 8 - 3 - 2))
        self.assertEqual(grid_origin(CLIENT, Corner.BOTTOM_RIGHT, 48), (100 + 1920 - 8 - 3 - 96, 50 + 1080 - 8 - 3 - 2))
        self.assertEqual(grid_origin(CLIENT, Corner.BOTTOM_LEFT, 32), (100 + 8 + 3, 50 + 1080 - 8 - 3 - 2))

    def test_block_zone_follows_the_width(self):
        for columns in (48, 32):
            with self.subTest(columns=columns):
                width, height = columns * 2 + 6, shape_rows(columns) * 2 + 6
                self.assertEqual(block_zone(CLIENT, Corner.BOTTOM_RIGHT, columns),
                                 WindowBounds(100 + 1920 - 8 - width - 8, 50 + 1080 - 8 - height - 8,
                                              width + 16, height + 16))
                self.assertEqual(block_zone(CLIENT, Corner.BOTTOM_LEFT, columns),
                                 WindowBounds(100, 50 + 1080 - 8 - height - 8, width + 16, height + 16))

    def test_narrow_shapes_clear_the_1080p_action_bar_and_edit_box(self):
        first_button, page_arrow, edit_box_bottom, bags_bar_right = 114.8, 83.9, 156.1, 1789.0
        medium, small = block_zone(CLIENT, Corner.BOTTOM_LEFT, 48), block_zone(CLIENT, Corner.BOTTOM_LEFT, 32)
        for zone, right_limit in ((medium, first_button), (small, page_arrow)):
            with self.subTest(zone=zone):
                frame_right = zone.x + zone.width - 8 - CLIENT.x
                frame_top = CLIENT.y + CLIENT.height - (zone.y + 8)
                self.assertLess(frame_right, right_limit)
                self.assertLess(frame_top, edit_box_bottom)
        right = block_zone(CLIENT, Corner.BOTTOM_RIGHT, 48)
        self.assertGreater(right.x + 8 - CLIENT.x, bags_bar_right)

    def test_block_zone(self):
        height = tier_rows(2) * 2 + 6
        self.assertEqual(block_zone(CLIENT, Corner.BOTTOM_RIGHT),
                         WindowBounds(100 + 1920 - 8 - 198 - 8, 50 + 1080 - 8 - height - 8, 198 + 16, height + 16))
        self.assertEqual(block_zone(CLIENT, Corner.BOTTOM_LEFT),
                         WindowBounds(100, 50 + 1080 - 8 - height - 8, 198 + 16, height + 16))


class DecodeCaptureTests(unittest.TestCase):
    def test_reads_every_tier_from_the_bottom_row_up(self):
        for tier in (0, 1, 2):
            body = "A multi-row message " * 12
            data = packet(1, 2, record(1, "Moon", body), record(8, "Seller", body[:200], official=True), tier=tier)
            for rows in (tier_rows(tier), tier_rows(2)):
                with self.subTest(tier=tier, rows=rows):
                    self.assertEqual(decode_capture(compose(encode_tiles(data), rows), 192, rows),
                                     decode_snapshot(data))

    def test_reads_when_the_border_only_wraps_the_content(self):
        capture_rows = tier_rows(2)
        noise = [(255, 255, 255), (255, 0, 0), (0, 255, 255), (255, 0, 255)]
        for body in ("", "Hi", "A multi-row message " * 12, "x" * 900):
            records = [record(1, "Moon", body)] if body else []
            data = packet(1, len(records), *records, tier=1)
            digits = encode_tiles(data)
            content_rows = -(-len(digits) // 96)
            with self.subTest(content_rows=content_rows):
                capture = bytearray(compose(digits, capture_rows))
                border_top = (capture_rows - content_rows) * 2 - 3
                for y in range((capture_rows - content_rows) * 2):
                    for x in range(192):
                        red, green, blue = (0xC9, 0xA8, 0x6A) if y >= border_top else noise[(x + y) % 4]
                        offset = (y * 192 + x) * 4
                        capture[offset:offset + 4] = bytes((blue, green, red, 0))
                self.assertEqual(decode_capture(bytes(capture), 192, capture_rows), decode_snapshot(data))

    def test_longest_frame_of_the_large_tier_fits(self):
        body = "x" * 253
        records = [record(1, "Moon-Realm", body) for _ in range(7)] + [record(1, "Moon", "y" * 171)]
        data = packet(1, 8, *records, tier=2, windows=[(1, 2, 3, 4)] * 8)
        self.assertEqual(len(data), 10 + 25 + 65 + 2048)
        rows = tier_rows(2)
        self.assertEqual(decode_capture(compose(encode_tiles(data), rows), 192, rows), decode_snapshot(data))
        self.assertIsNotNone(decode_snapshot(data))

    def test_reads_narrow_frames_by_their_stated_width(self):
        body = "A multi-row message " * 12
        for tier, columns in ((0, 32), (1, 48), (1, 16), (2, 96)):
            data = packet(1, 2, record(1, "Moon", body), record(8, "Seller", body[:200]), tier=tier, columns=columns)
            rows = max(shape_rows(48), -(-len(encode_tiles(data)) // columns))
            for corner, left in ((Corner.BOTTOM_LEFT, 0), (Corner.BOTTOM_RIGHT, 192 - columns * 2)):
                with self.subTest(columns=columns, corner=corner):
                    capture = compose(encode_tiles(data), rows, columns=columns, left=left)
                    snapshot = decode_capture(capture, 192, rows, corner)
                    self.assertEqual(snapshot, decode_snapshot(data))
                    self.assertEqual(snapshot.columns, columns)

    def test_longest_narrow_frames_fit_the_capture(self):
        body = "x" * 248
        for tier, columns, count in ((0, 32, 2), (1, 48, 4)):
            records = [record(1, "Moon", body) for _ in range(count)]
            data = packet(1, count, *records, tier=tier, columns=columns, windows=[(1, 2, 3, 4)] * 8)
            self.assertEqual(len(data), 10 + 25 + 65 + (512, 1024)[tier])
            rows = shape_rows(columns)
            with self.subTest(columns=columns):
                self.assertEqual(-(-len(encode_tiles(data)) // columns), rows)
                self.assertEqual(decode_capture(compose(encode_tiles(data), rows, columns=columns), 192, rows),
                                 decode_snapshot(data))

    def test_frame_painted_at_another_width_than_stated_is_rejected(self):
        data = packet(1, 1, record(1, "Moon", "Hello " * 30), columns=48)
        rows = shape_rows(48)
        self.assertIsNone(decode_capture(compose(encode_tiles(data), rows, columns=96), 192, rows))
        right = compose(encode_tiles(data), rows, columns=48, left=192 - 64)
        self.assertIsNone(decode_capture(right, 192, rows, Corner.BOTTOM_RIGHT))

    def test_bad_tile_in_bottom_row_rejects_frame(self):
        data = packet(1, 1, record(1, "Moon", "Hello"))
        rows = tier_rows(2)
        capture = bytearray(compose(encode_tiles(data), rows))
        offset = (((rows - 1) * 2 + 1) * 192 + 5 * 2 + 1) * 4
        capture[offset:offset + 4] = bytes((110, 110, 110, 0))
        self.assertIsNone(decode_capture(bytes(capture), 192, rows))

    def test_rejects_frame_taller_than_capture_and_empty_capture(self):
        data = packet(1, 1, record(1, "Moon", "Hello " * 60))
        self.assertIsNone(decode_capture(compose(encode_tiles(data), 3), 192, 3))
        self.assertIsNone(decode_capture(bytes(192 * 4 * 4), 192, 2))
        self.assertIsNone(decode_capture(b"", 192, 2))


class ReadBlockTests(unittest.TestCase):
    def setUp(self):
        self.screen = FakeScreen()
        self.capture = WindowsCapture(self.screen)
        self.zones = (block_zone(CLIENT, Corner.BOTTOM_RIGHT), block_zone(CLIENT, Corner.BOTTOM_LEFT))

    def test_reads_preferred_corner_first(self):
        data = packet(1, 1, record(1, "Moon", "Hello"))
        self.screen.paint_block(Corner.BOTTOM_RIGHT, data)
        reading = self.capture.read_block(Corner.BOTTOM_RIGHT)
        self.assertEqual(reading, BlockReading("ok", decode_snapshot(data), Corner.BOTTOM_RIGHT, self.zones, CLIENT))
        self.assertEqual(len(self.screen.grabs), 1)
        rows = shape_rows(48)
        x, y = grid_origin(CLIENT, Corner.BOTTOM_RIGHT)
        self.assertEqual(self.screen.grabs[0], (x, y + 2 - rows * 2, 192, rows * 2))

    def narrow_zones(self, columns):
        return (block_zone(CLIENT, Corner.BOTTOM_RIGHT, columns), block_zone(CLIENT, Corner.BOTTOM_LEFT, columns))

    def test_reads_narrow_blocks_in_both_corners(self):
        for tier, columns in ((0, 32), (1, 48)):
            data = packet(1, 1, record(1, "Moon", "Hello " * 40), tier=tier, columns=columns)
            for corner in Corner:
                with self.subTest(columns=columns, corner=corner):
                    screen = FakeScreen()
                    screen.paint_block(corner, data, columns)
                    reading = WindowsCapture(screen).read_block(None)
                    self.assertEqual(reading, BlockReading("ok", decode_snapshot(data), corner,
                                                           self.narrow_zones(columns), CLIENT))

    def test_zones_keep_the_last_width_read_and_follow_a_change(self):
        narrow = packet(1, 1, record(1, "Moon", "Hello"), columns=48)
        self.screen.paint_block(Corner.BOTTOM_LEFT, narrow, 48)
        self.assertEqual(self.capture.read_block(None).zones, self.narrow_zones(48))
        self.screen.pixels.clear()
        self.assertEqual(self.capture.read_block(Corner.BOTTOM_LEFT),
                         BlockReading("missing", None, None, self.narrow_zones(48), CLIENT))
        self.screen.front = "editor"
        self.assertEqual(self.capture.read_block(Corner.BOTTOM_LEFT).zones, self.narrow_zones(48))
        self.screen.front = "wow"
        self.screen.paint_block(Corner.BOTTOM_LEFT, packet(1, 1, record(1, "Moon", "Hello")))
        self.assertEqual(self.capture.read_block(Corner.BOTTOM_LEFT).zones, self.zones)

    def test_block_of_0_4_1_reports_legacy(self):
        old = packet(1, 1, record(1, "Moon", "Hello " * 40), magic=b"AZL4", columns=None)
        for corner in Corner:
            with self.subTest(corner=corner):
                screen = FakeScreen()
                screen.paint_block(corner, old)
                self.assertEqual(WindowsCapture(screen).read_block(None),
                                 BlockReading("legacy", None, None, self.zones, CLIENT))

    def marker_seen_by_0_4_1(self, screen, corner):
        x, y = grid_origin(CLIENT, corner)
        digits = []
        for tile in range(11):
            red, green, blue = screen.pixels.get((x + tile * 2 + 1, y + 1), GRAY)
            digits.append(tile_digit(red, green, blue))
        return decode_tiles(digits, 4)

    def test_0_4_1_finds_a_newer_marker_where_it_looks(self):
        cases = ((Corner.BOTTOM_LEFT, 96), (Corner.BOTTOM_RIGHT, 96), (Corner.BOTTOM_LEFT, 48),
                 (Corner.BOTTOM_LEFT, 32))
        for corner, columns in cases:
            with self.subTest(corner=corner, columns=columns):
                screen = FakeScreen()
                screen.paint_block(corner, packet(1, 1, record(1, "Moon", "Hello " * 40), columns=columns), columns)
                marker = self.marker_seen_by_0_4_1(screen, corner)
                self.assertEqual(marker, b"AZL5")
                self.assertGreater(marker, b"AZL4")

    def test_0_4_1_sees_nothing_of_a_narrow_block_in_the_bottom_right(self):
        for columns in (32, 48):
            with self.subTest(columns=columns):
                screen = FakeScreen()
                screen.paint_block(Corner.BOTTOM_RIGHT, packet(1, 1, record(1, "Moon", "Hello " * 40),
                                                               columns=columns), columns)
                self.assertIsNone(self.marker_seen_by_0_4_1(screen, Corner.BOTTOM_RIGHT))

    def test_newer_narrow_block_in_the_bottom_right_reports_newer(self):
        screen = FakeScreen()
        screen.paint_block(Corner.BOTTOM_RIGHT, b"AZL6" + bytes(range(40)), 48)
        self.assertEqual(WindowsCapture(screen).read_block(None),
                         BlockReading("newer", None, None, self.zones, CLIENT))

    def test_without_a_preference_the_default_corner_is_read_first(self):
        data = packet(1, 1, record(1, "Moon", "Hello"))
        self.screen.paint_block(Corner.BOTTOM_LEFT, data)
        reading = self.capture.read_block(None)
        self.assertEqual((reading.status, reading.corner), ("ok", Corner.BOTTOM_LEFT))
        self.assertEqual(len(self.screen.grabs), 1)

    def test_falls_back_to_the_other_corner(self):
        data = packet(1, 1, record(1, "Moon", "Hello"))
        for painted, prefer in ((Corner.BOTTOM_LEFT, Corner.BOTTOM_RIGHT), (Corner.BOTTOM_RIGHT, Corner.BOTTOM_LEFT),
                                (Corner.BOTTOM_RIGHT, None)):
            with self.subTest(painted=painted, prefer=prefer):
                screen = FakeScreen()
                screen.paint_block(painted, data)
                reading = WindowsCapture(screen).read_block(prefer)
                self.assertEqual((reading.status, reading.corner, reading.snapshot),
                                 ("ok", painted, decode_snapshot(data)))
                self.assertEqual(len(screen.grabs), 2)

    def test_missing_block_or_window(self):
        reading = self.capture.read_block(None)
        self.assertEqual(reading, BlockReading("missing", None, None, self.zones, CLIENT))
        self.assertEqual(WindowsCapture(FakeScreen(None)).read_block(None), BlockReading("missing", None, None, ()))

    def test_legacy_frame_reports_legacy(self):
        self.screen.paint_legacy(legacy_packet())
        self.assertEqual(self.capture.read_block(None), BlockReading("legacy", None, None, self.zones, CLIENT))
        self.assertEqual(self.screen.grabs[-1], (CLIENT.x + 8, CLIENT.y + 8, 192, 2))

    def test_older_frame_in_a_corner_reports_legacy(self):
        for corner in Corner:
            with self.subTest(corner=corner):
                screen = FakeScreen()
                screen.paint_block(corner, packet(1, 1, record(1, "Moon", "Hello"), magic=b"AZL3"))
                self.assertEqual(WindowsCapture(screen).read_block(None),
                                 BlockReading("legacy", None, None, self.zones, CLIENT))

    def test_newer_frame_reports_newer(self):
        for corner in Corner:
            with self.subTest(corner=corner):
                screen = FakeScreen()
                screen.paint_block(corner, b"AZL6" + bytes(range(40)))
                self.assertEqual(WindowsCapture(screen).read_block(None),
                                 BlockReading("newer", None, None, self.zones, CLIENT))

    def test_current_frame_wins_over_another_generation_in_the_other_corner(self):
        data = packet(1, 1, record(1, "Moon", "Hello"))
        for other in (b"AZL4", b"AZL6"):
            for prefer in (Corner.BOTTOM_LEFT, Corner.BOTTOM_RIGHT, None):
                with self.subTest(other=other, prefer=prefer):
                    screen = FakeScreen()
                    screen.paint_block(Corner.BOTTOM_LEFT, other + bytes(40))
                    screen.paint_block(Corner.BOTTOM_RIGHT, data)
                    reading = WindowsCapture(screen).read_block(prefer)
                    self.assertEqual((reading.status, reading.corner), ("ok", Corner.BOTTOM_RIGHT))

    def test_unrelated_or_damaged_header_counts_as_missing(self):
        damaged = packet(1, 1, record(1, "Moon", "Hello"))[:-1] + b"?"
        for data in (b"AZX5" + bytes(40), b"AZX6" + bytes(40), damaged):
            with self.subTest(data=data[:4]):
                screen = FakeScreen()
                screen.paint_block(Corner.BOTTOM_RIGHT, data)
                self.assertEqual(WindowsCapture(screen).read_block(None),
                                 BlockReading("missing", None, None, self.zones, CLIENT))

    def test_background_when_wow_is_not_in_front(self):
        self.screen.paint_block(Corner.BOTTOM_RIGHT, packet(1, 0))
        self.screen.front = "editor"
        self.assertEqual(self.capture.read_block(None), BlockReading("background", None, None, self.zones, CLIENT))
        self.assertEqual(self.screen.grabs, [])
        self.screen.front = "wow"
        self.screen.minimized = False
        self.screen.switch_after_grab = "editor"
        self.assertEqual(self.capture.read_block(None), BlockReading("background", None, None, self.zones, CLIENT))

    def test_reads_while_an_own_window_is_in_front(self):
        data = packet(1, 1, record(1, "Moon", "Hello"))
        self.screen.paint_block(Corner.BOTTOM_RIGHT, data)
        for front in ("panel", "main"):
            with self.subTest(front=front):
                self.screen.front = front
                self.assertEqual(
                    self.capture.read_block(Corner.BOTTOM_RIGHT),
                    BlockReading("ok", decode_snapshot(data), Corner.BOTTOM_RIGHT, self.zones, CLIENT,
                                 game_in_front=False),
                )

    def test_game_in_front_is_reported(self):
        self.screen.paint_block(Corner.BOTTOM_RIGHT, packet(1, 0))
        self.assertTrue(self.capture.read_block(None).game_in_front)

    def test_focus_moving_between_game_and_own_window_during_capture(self):
        data = packet(1, 1, record(1, "Moon", "Hello"))
        self.screen.paint_block(Corner.BOTTOM_RIGHT, data)
        for before, after in (("wow", "panel"), ("panel", "wow")):
            with self.subTest(before=before, after=after):
                self.screen.front = before
                self.screen.switch_after_grab = after
                reading = self.capture.read_block(Corner.BOTTOM_RIGHT)
                self.assertEqual((reading.status, reading.snapshot, reading.game_in_front),
                                 ("ok", decode_snapshot(data), False))

    def test_unreadable_block_behind_an_own_window_counts_as_background(self):
        damaged = packet(1, 1, record(1, "Moon", "Hello"))[:-1] + b"?"
        older = packet(1, 1, record(1, "Moon", "Hello"), magic=b"AZL3")
        for data in (None, damaged, older, b"AZL6" + bytes(range(40))):
            with self.subTest(data=data and data[:4]):
                screen = FakeScreen()
                if data is not None:
                    screen.paint_block(Corner.BOTTOM_RIGHT, data)
                screen.front = "panel"
                self.assertEqual(WindowsCapture(screen).read_block(None),
                                 BlockReading("background", None, None, self.zones, CLIENT))
                self.assertTrue(screen.grabs)

    def test_legacy_block_behind_an_own_window_counts_as_background(self):
        self.screen.paint_legacy(legacy_packet())
        self.screen.front = "main"
        self.assertEqual(self.capture.read_block(None), BlockReading("background", None, None, self.zones, CLIENT))

    def test_own_window_partly_covering_the_block_counts_as_background(self):
        self.screen.paint_block(Corner.BOTTOM_RIGHT, packet(1, 1, record(1, "Moon", "Hello " * 30)))
        x, y = grid_origin(CLIENT, Corner.BOTTOM_RIGHT)
        for column in range(40, 120, 2):
            self.screen.fill(x + column, y - 2, (0x2B, 0x1D, 0x0E))
        self.screen.front = "panel"
        self.assertEqual(self.capture.read_block(None), BlockReading("background", None, None, self.zones, CLIENT))

    def test_focus_leaving_for_another_program_during_capture_counts_as_background(self):
        self.screen.paint_block(Corner.BOTTOM_RIGHT, packet(1, 0))
        self.screen.front = "panel"
        self.screen.switch_after_grab = "editor"
        self.assertEqual(self.capture.read_block(None), BlockReading("background", None, None, self.zones, CLIENT))

    def test_minimized_wow_stays_missing_while_an_own_window_is_in_front(self):
        self.screen.paint_block(Corner.BOTTOM_RIGHT, packet(1, 0))
        self.screen.minimized = True
        self.screen.front = "panel"
        self.assertEqual(self.capture.read_block(None), BlockReading("missing", None, None, self.zones, CLIENT))
        self.assertEqual(self.screen.grabs, [])

    def test_minimized_wow_counts_as_missing(self):
        self.screen.paint_block(Corner.BOTTOM_RIGHT, packet(1, 0))
        self.screen.minimized = True
        self.assertEqual(self.capture.read_block(None), BlockReading("missing", None, None, self.zones, CLIENT))


class FindWowTests(unittest.TestCase):
    def test_reused_process_ids_are_checked_again(self):
        screen = WindowsScreen()
        owners = {1: 7}
        forever = {7: False}
        screen._foreground = lambda: None
        screen._is_window = lambda window: window in owners
        screen._is_visible = lambda window: True
        screen._enum_windows = lambda callback, _: [callback(window, 0) for window in list(owners)]
        screen._enum_callback = lambda function: function
        screen._process_id = lambda window, pointer: setattr(pointer._obj, "value", owners[window])
        screen._query_forever = lambda process_id: forever[process_id]
        self.assertIsNone(screen.find_wow())
        forever[7] = True
        self.assertEqual(screen.find_wow(), 1)
        forever[7] = False
        self.assertIsNone(screen.find_wow())


class OwnWindowTests(unittest.TestCase):
    def test_own_window_belongs_to_this_process(self):
        screen = WindowsScreen()
        owners = {1: os.getpid(), 2: os.getpid() + 1}
        screen._process_id = lambda window, pointer: setattr(pointer._obj, "value", owners[window])
        self.assertTrue(screen.is_own(1))
        self.assertFalse(screen.is_own(2))


GAME = r"D:\Games\World of Warcraft\_forever_\Wow.exe"
LAUNCHER = r"D:\Games\Battle.net\Battle.net.exe"


def stub_screen(foreground, images, visible=None):
    screen = WindowsScreen()
    owners = {window: window for window in images}
    shown = set(images) if visible is None else set(visible)
    screen._foreground = lambda: foreground
    screen._is_visible = lambda window: window in shown
    screen._enum_windows = lambda callback, _: [callback(window, 0) for window in list(owners)]
    screen._enum_callback = lambda function: function
    screen._process_id = lambda window, pointer: setattr(pointer._obj, "value", owners[window])
    screen._process_image = lambda process_id: (
        PureWindowsPath(images[process_id]) if images[process_id] is not None else None
    )
    return screen


class RunningGameTests(unittest.TestCase):
    def test_query_forever_checks_the_process_image(self):
        screen = stub_screen(None, {1: GAME, 2: LAUNCHER, 3: None})
        self.assertTrue(screen._query_forever(1))
        self.assertFalse(screen._query_forever(2))
        self.assertFalse(screen._query_forever(3))

    def test_foreground_game_path_comes_first(self):
        other = r"E:\WoW\_forever_\Wow.exe"
        screen = stub_screen(2, {1: other, 2: GAME})
        self.assertEqual(screen.forever_executable(), Path(GAME))

    def test_falls_back_to_any_visible_game_window(self):
        screen = stub_screen(1, {1: LAUNCHER, 2: None, 3: GAME})
        self.assertEqual(screen.forever_executable(), Path(GAME))

    def test_hidden_windows_and_other_programs_are_ignored(self):
        screen = stub_screen(None, {1: LAUNCHER, 2: GAME}, visible={1})
        self.assertIsNone(screen.forever_executable())

    def test_running_game_executable_uses_the_screen(self):
        screen = stub_screen(None, {1: GAME})
        self.assertEqual(running_game_executable(lambda: screen), Path(GAME))

    def test_running_game_executable_returns_none_on_errors(self):
        def broken():
            raise OSError("user32 unavailable")

        with self.assertLogs("azerlingo.wow_capture") as logs:
            self.assertIsNone(running_game_executable(broken))
        self.assertNotIn("World of Warcraft", "\n".join(logs.output))

    def test_running_game_failure_logs_a_short_warning(self):
        def broken():
            raise OSError(GAME)

        with self.assertLogs("azerlingo.wow_capture") as logs:
            running_game_executable(broken)
        [record] = logs.records
        self.assertEqual(record.levelname, "WARNING")
        self.assertIsNone(record.exc_info)
        self.assertIn("OSError", record.getMessage())
        self.assertNotIn("Traceback", "\n".join(logs.output))
        self.assertNotIn("World of Warcraft", "\n".join(logs.output))

    def test_running_game_executable_covers_ctypes_failures(self):
        for error in (AttributeError("SetThreadDpiAwarenessContext"), ValueError("bad"),
                      ctypes.ArgumentError("bad argument")):
            def broken(error=error):
                raise error

            with self.assertLogs("azerlingo.wow_capture", "WARNING"):
                self.assertIsNone(running_game_executable(broken))

    def test_is_forever_reads_the_window_process_image(self):
        screen = stub_screen(None, {1: GAME, 2: LAUNCHER, 3: None})
        self.assertTrue(screen._is_forever(1))
        self.assertFalse(screen._is_forever(2))
        self.assertFalse(screen._is_forever(3))
