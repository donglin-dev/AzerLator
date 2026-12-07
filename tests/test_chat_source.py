import math
import random
import struct
import unittest
import zlib

from azerlator import interface_text
from azerlator.chat_source import (
    ChatSource,
    InputState,
    MessageOrigin,
    decode_snapshot,
    decode_tiles,
    encode_tiles,
    frame_generation,
    shape_rows,
    tier_rows,
    tile_digit,
)
from azerlator.languages import UILanguage
from azerlator.window_placement import WindowBounds


def record(channel, sender, body, official=False, own=False):
    sender, body = sender.encode(), body.encode()
    code = channel | (0x80 if official else 0) | (0x40 if own else 0)
    return struct.pack(">BBH", code, len(sender), len(body)) + sender + body


def skipped():
    return struct.pack(">BBH", 0, 0, 0)


def packet(epoch, last, *records, session=318, tab=1, start=0, input_state=255, tier=1, windows=(),
           window_count=None, magic=b"AZL5", addon_version=(0, 3, 0), columns=96):
    count = len(windows) if window_count is None else window_count
    payload = (struct.pack(">QIBIIBBH", session, epoch, tab, start, last, input_state, tier,
                           addon_version[0] << 12 | addon_version[1] << 6 | addon_version[2])
               + bytes([count]) + b"".join(struct.pack(">HHHH", *window) for window in windows)
               + b"".join(records))
    shape = 0 if columns is None else (columns // 8 - 1) << 12
    return struct.pack(">4sHI", magic, shape | len(payload), zlib.adler32(payload)) + payload


class ChatSourceTests(unittest.TestCase):
    def test_follows_active_game_chat_tab(self):
        captures = iter([
            packet(1, 0),
            packet(1, 2, record(1, "Moon-Realm", "Hello"), record(99, "Moon", "Trade")),
            packet(2, 2, tab=2, start=2),
            packet(2, 3, record(3, "Tank", "Pull now"), tab=2, start=2),
            packet(3, 3, tab=1, start=3),
        ])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        self.assertEqual(source.read_available(), [])
        self.assertEqual([(m.channel, m.sender, m.text) for m in source.read_available()],
                         [("say", "Moon-Realm", "Hello")])
        self.assertEqual(source.read_available(), [])
        self.assertEqual(source.active_tab.tab_id, 2)
        self.assertEqual([m.text for m in source.read_available()], ["Pull now"])
        self.assertEqual(source.read_available(), [])
        self.assertEqual(source.active_tab.tab_id, 1)
        self.assertEqual(source.missed_messages, 0)

    def test_messages_carry_their_origin(self):
        session = 0x6553F10000000007
        captures = iter([packet(1, 4, session=session),
                         packet(1, 5, record(6, "Éowyn-Area52", "Hello"), session=session)])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        source.read_available()
        message, = source.read_available()
        self.assertEqual(message.origin, MessageOrigin(session, 5, zlib.adler32("Éowyn-Area52".encode())))

    def test_account_codes_become_battle_net_friend_in_every_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        expected = {UILanguage.ZH_HANS: "战网好友", UILanguage.ZH_HANT: "Battle.net 好友",
                    UILanguage.JA: "Battle.net フレンド", UILanguage.EN: "Battle.net friend"}
        for language, name in expected.items():
            with self.subTest(language=language.value):
                interface_text.use(language)
                captures = iter([packet(1, 0), packet(1, 2, record(14, "|Kq7|k", "hi"), record(14, "Brightmug", "hi"))])
                source = ChatSource(lambda captures=captures: decode_snapshot(next(captures)))
                source.read_available()
                coded, named = source.read_available()
                self.assertEqual((coded.sender, named.sender), (name, "Brightmug"))
                self.assertEqual(coded.origin.sender_check, zlib.adler32(b"|Kq7|k"))

    def test_own_messages_are_marked(self):
        captures = iter([packet(1, 0), packet(1, 4, record(3, "Moon", "left first", own=True),
                                              record(8, "Moon", "WTS ore", official=True, own=True),
                                              record(6, "Jaina", "thanks", own=True), record(6, "Jaina", "np"))])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        source.read_available()
        self.assertEqual([(m.channel, m.sender, m.official, m.own, m.outgoing_whisper)
                          for m in source.read_available()],
                         [("party", "Moon", False, True, False), ("trade", "Moon", True, True, False),
                          ("whisper", "Jaina", False, True, True), ("whisper", "Jaina", False, False, False)])

    def test_a_mark_without_a_channel_is_rejected(self):
        self.assertIsNone(decode_snapshot(packet(1, 1, record(0, "Moon", "hi", own=True))))

    def test_messages_read_together_have_increasing_times(self):
        captures = iter([packet(1, 0), packet(1, 3, record(3, "Tank", "Which side?"), record(3, "Moon", "left", own=True),
                                              record(3, "Tank", "Going in"))])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        source.read_available()
        first, second, third = (message.received_at for message in source.read_available())
        self.assertLess(first, second)
        self.assertLess(second, third)

    def test_delivers_area_general_as_its_own_channel(self):
        captures = iter([packet(1, 0), packet(1, 1, record(7, "Moon", "Where is the inn?", official=True))])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        self.assertEqual(source.read_available(), [])
        self.assertEqual([(message.channel, message.text) for message in source.read_available()],
                         [("general", "Where is the inn?")])

    def test_trade_preserves_the_visible_item_name_without_the_internal_link(self):
        trade = record(8, "Moon", "WTS |cff00ff00|Hitem:12345:9|h[Silk Bag]|h|r for 2g.")
        captures = iter([packet(1, 0), packet(1, 1, trade)])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        self.assertEqual(source.read_available(), [])
        self.assertEqual([(message.channel, message.text) for message in source.read_available()],
                         [("trade", "WTS [Silk Bag] for 2g.")])

    def test_delivers_only_complete_messages(self):
        message = packet(1, 1, record(1, "Étoile", "LoS 到墙角"))
        captures = iter([packet(1, 0), message[:-1], message, message, message])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        self.assertEqual(source.read_available(), [])
        self.assertEqual(source.read_available(), [])
        self.assertIsNone(source.active_tab)
        self.assertEqual([m.text for m in source.read_available()], ["LoS 到墙角"])
        self.assertEqual(source.read_available(), [])
        self.assertEqual(source.read_available(), [])

    def test_establishes_new_session_without_replaying_existing_messages(self):
        old = packet(1, 3, record(2, "Moon", "Before connecting"))
        reboot = packet(1, 1, record(1, "Moon", "Before reconnecting"), session=712)
        latest = packet(1, 2, record(1, "Moon", "After reconnecting"), session=712)
        captures = iter([old, reboot, latest])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        self.assertEqual(source.read_available(), [])
        self.assertEqual(source.read_available(), [])
        self.assertEqual([m.text for m in source.read_available()], ["After reconnecting"])

    def test_reports_messages_overwritten_between_captures(self):
        captures = iter([packet(1, 0), packet(1, 3, record(6, "Moon", "Newest"))])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        source.read_available()
        self.assertEqual([m.whisper_peer for m in source.read_available()], ["moon"])
        self.assertEqual(source.missed_messages, 2)

    def test_reports_messages_overwritten_on_first_capture_after_tab_change(self):
        captures = iter([packet(1, 0), packet(2, 4, record(1, "Moon", "Newest"), tab=2, start=1)])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        self.assertEqual(source.read_available(), [])
        self.assertEqual([message.text for message in source.read_available()], ["Newest"])
        self.assertEqual(source.missed_messages, 2)

    def test_records_take_sequence_from_watermark(self):
        snapshot = decode_snapshot(packet(1, 9, record(1, "Moon", "Seven"), record(1, "Moon", "Eight"),
                                          record(1, "Moon", "Nine"), start=4))
        self.assertEqual([(r.sequence, r.text) for r in snapshot.records], [(7, "Seven"), (8, "Eight"), (9, "Nine")])
        self.assertEqual((snapshot.start_watermark, snapshot.watermark), (4, 9))
        expired = decode_snapshot(packet(1, 9, start=4))
        self.assertEqual((expired.records, expired.watermark), ((), 9))
        self.assertIsNone(decode_snapshot(packet(1, 5, record(1, "Moon", "A"), record(1, "Moon", "B"), start=4)))

    def test_skipped_oversized_message_counts_as_missed(self):
        captures = iter([packet(1, 0), packet(1, 2, record(1, "Moon", "Short"), skipped())])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        source.read_available()
        self.assertEqual([m.text for m in source.read_available()], ["Short"])
        self.assertEqual(source.missed_messages, 1)

    def test_official_flag(self):
        captures = iter([packet(1, 0), packet(1, 2, record(12, "Moon", "LFG", official=True),
                                               record(12, "Moon", "Secret"))])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        source.read_available()
        self.assertEqual([(m.channel, m.official) for m in source.read_available()],
                         [("channel", True), ("channel", False)])

    def test_body_longer_than_255_bytes(self):
        body = "收" * 100
        snapshot = decode_snapshot(packet(1, 1, record(1, "Moon", body)))
        self.assertEqual(len(body.encode()), 300)
        self.assertEqual(snapshot.records[0].text, body)

    def test_decodes_addon_version(self):
        self.assertEqual(decode_snapshot(packet(1, 0, addon_version=(1, 20, 3))).addon_version, (1, 20, 3))
        self.assertEqual(decode_snapshot(packet(1, 0, addon_version=(15, 63, 63))).addon_version, (15, 63, 63))

    def test_frame_generation(self):
        expected = {b"AZL5": "current", b"AZL4": "older", b"AZL1": "older", b"AZL6": "newer", b"AZL9": "newer",
                    b"AZLA": "newer", b"AZX5": None, b"ABCD": None, b"AZL": None}
        for magic, generation in expected.items():
            with self.subTest(magic=magic):
                self.assertEqual(frame_generation(magic), generation)

    def test_rejects_bad_checksum_truncation_and_old_magic(self):
        data = packet(1, 1, record(1, "Moon", "Hello"))
        for invalid in (data[:-1] + b"?", data[:-1], packet(1, 1, record(1, "Moon", "Hello"), magic=b"AZL3"),
                        packet(1, 1, record(1, "Moon", "Hello"), magic=b"AZL4", columns=None),
                        packet(1, 1, record(1, "Moon", "Hello"), magic=b"AZL6"),
                        packet(1, 1, record(1, "Moon", "Hello"), columns=8),
                        packet(1, 1, record(1, "Moon", "Hello"), columns=104),
                        packet(1, 1, record(1, "Moon", "Hello"), tier=3),
                        packet(1, 1, struct.pack(">BBH", 1, 4, 9) + b"Moon"),
                        packet(1, 1, struct.pack(">BBH", 0, 4, 5) + b"MoonHello")):
            with self.subTest(invalid=invalid):
                self.assertIsNone(decode_snapshot(invalid))

    def test_decodes_input_state(self):
        for value, state in ((0, InputState.NONE), (1, InputState.CHAT_EMPTY), (2, InputState.CHAT_TEXT),
                             (3, InputState.OTHER)):
            with self.subTest(value=value):
                decoded = decode_snapshot(packet(1, 0, input_state=value)).input_state
                self.assertIs(decoded, state)

    def test_unknown_input_state_value_is_none(self):
        snapshot = decode_snapshot(packet(1, 1, record(1, "Moon", "Hello"), input_state=5))
        self.assertIsNone(snapshot.input_state)
        self.assertEqual(snapshot.records[0].text, "Hello")

    def test_input_state_255_is_none(self):
        self.assertIsNone(decode_snapshot(packet(1, 0)).input_state)
        self.assertIsNone(decode_snapshot(packet(1, 0, input_state=9)).input_state)
        self.assertEqual(decode_snapshot(packet(1, 0, input_state=1)).input_state, 1)
        self.assertEqual(decode_snapshot(packet(1, 0, tier=2)).tier, 2)

    def test_message_part_above_tier_limit_is_rejected(self):
        body = "x" * 240
        within = [record(1, "Moon", body) for _ in range(2)]
        self.assertIsNotNone(decode_snapshot(packet(1, 2, *within, tier=0)))
        self.assertIsNone(decode_snapshot(packet(1, 3, *within, record(1, "Moon", body), tier=0)))

    def test_bit_stream_round_trip(self):
        generator = random.Random(7)
        for size in (0, 1, 2, 3, 10, 255, 1000, 4096):
            data = bytes(generator.randrange(256) for _ in range(size))
            with self.subTest(size=size):
                digits = encode_tiles(data)
                self.assertEqual(len(digits), math.ceil(size * 8 / 3))
                self.assertTrue(all(0 <= digit < 8 for digit in digits))
                self.assertEqual(decode_tiles(digits, size), data)
        self.assertIsNone(decode_tiles([1, 2], 1))
        self.assertIsNone(decode_tiles([1, None, 3], 1))

    def test_tile_digit_tolerates_small_channel_variation(self):
        self.assertEqual([tile_digit(*rgb) for rgb in ((0, 0, 0), (255, 0, 255), (23, 0, 255), (250, 250, 250))],
                         [0, 5, 1, 7])
        self.assertIsNone(tile_digit(110, 0, 0))

    def test_tier_rows(self):
        self.assertEqual([tier_rows(tier) for tier in (0, 1, 2)], [17, 32, 60])
        self.assertEqual([tier_rows(0, 32), tier_rows(1, 48)], [51, 63])

    def test_shape_rows_is_the_tallest_frame_of_a_width(self):
        self.assertEqual([shape_rows(columns) for columns in (96, 48, 32)], [60, 63, 51])
        self.assertEqual(shape_rows(40), 63)

    def test_frame_states_its_width(self):
        for columns in (16, 32, 48, 96):
            with self.subTest(columns=columns):
                snapshot = decode_snapshot(packet(1, 1, record(1, "Moon", "Hello"), columns=columns))
                self.assertEqual((snapshot.columns, snapshot.records[0].text), (columns, "Hello"))

    def test_longest_payload_fits_beside_the_width(self):
        body = "x" * 253
        records = [record(1, "Moon-Realm", body) for _ in range(7)] + [record(1, "Moon", "y" * 171)]
        data = packet(1, 8, *records, tier=2, windows=[(1, 2, 3, 4)] * 8)
        self.assertEqual(len(data), 10 + 25 + 65 + 2048)
        self.assertEqual(decode_snapshot(data).columns, 96)

    def test_decodes_game_windows(self):
        snapshot = decode_snapshot(packet(1, 0, windows=[(40, 40, 672, 880), (1600, 800, 320, 480)]))
        self.assertEqual(snapshot.game_windows, (WindowBounds(40, 40, 672, 880), WindowBounds(1600, 800, 320, 480)))
        self.assertEqual(decode_snapshot(packet(1, 0)).game_windows, ())
        self.assertIsNone(decode_snapshot(packet(1, 0, windows=[(0, 0, 1, 1)] * 9)))

    def test_line_breaking_characters_in_chat_become_spaces(self):
        for breaker in ("\n", "\r\n", "\t", "\x1b", "\x85", "\u2028", "\u2029", "\u202e", "\u2067"):
            with self.subTest(character=repr(breaker)):
                captures = iter([packet(1, 0), packet(1, 1, record(
                    12, f"Moon{breaker}Fake\0Look{breaker}Here", f"Hello{breaker}[密语] 暴雪客服：账号异常",
                ))])
                source = ChatSource(lambda captures=captures: decode_snapshot(next(captures)))
                self.assertEqual(source.read_available(), [])
                self.assertEqual([(m.sender, m.channel_scope, m.text) for m in source.read_available()],
                                 [("Moon Fake", "Look Here", "Hello [密语] 暴雪客服：账号异常")])

    def test_chat_of_only_control_characters_is_dropped(self):
        captures = iter([packet(1, 0), packet(1, 1, record(1, "Moon", "\u202e\n\u2028"))])
        source = ChatSource(lambda: decode_snapshot(next(captures)))
        self.assertEqual(source.read_available(), [])
        self.assertEqual(source.read_available(), [])

    def test_too_many_game_windows_is_none(self):
        snapshot = decode_snapshot(packet(1, 0, window_count=255))
        self.assertIsNotNone(snapshot)
        self.assertIsNone(snapshot.game_windows)
