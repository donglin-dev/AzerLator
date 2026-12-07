import math
import re
import unittest
import zlib
from pathlib import Path

from lupa.lua51 import LuaRuntime

from azerlator import __version__
from azerlator.addon_install import LANGUAGE_FILE, language_file_content
from azerlator.chat_source import (
    ChatSource,
    InputState,
    decode_snapshot,
    decode_tiles,
)
from azerlator.languages import UILanguage
from azerlator.window_placement import WindowBounds

ROOT = Path(__file__).resolve().parents[1]
PHYSICAL_PER_UNIT = 2
GOLD, BROWN, FILL = (0xC9, 0xA8, 0x6A), (0x4A, 0x31, 0x19), (0x1A, 0x11, 0x09)


def decode_digits(digits):
    header = decode_tiles(digits, 10)
    if header is None:
        return None
    size = 10 + (int.from_bytes(header[4:6]) & 0xFFF)
    data = decode_tiles(digits, size)
    return decode_snapshot(data) if data is not None else None


def record_size(record):
    scope = f"\0{record.channel_scope}" if record.channel_scope else ""
    return 4 + len((record.sender + scope).encode()) + len(record.text.encode())


class AddonCase(unittest.TestCase):
    prelude = b""

    def setUp(self):
        self.lua = self.start(self.prelude)

    def start(self, prelude, language_file=None):
        lua = LuaRuntime(encoding=None)
        lua.execute((ROOT / "tests/wow_harness.lua").read_bytes())
        lua.execute(f'addonVersion = "{__version__}"'.encode())
        lua.execute(prelude)
        private = lua.table()
        lua.execute((ROOT / "addon/AzerLator/AzerLator.lua").read_bytes(), b"AzerLator", private)
        if language_file is not None:
            lua.execute(language_file, b"AzerLator", private)
        lua.eval(b"login")()
        return lua

    def update(self, lua=None):
        lua = lua or self.lua
        lua.eval(b"tick")()
        return self.read(lua)

    def read(self, lua=None):
        lua = lua or self.lua
        return decode_digits(list(lua.eval(b"visibleDigits")().values()))

    def advance(self, seconds):
        self.lua.eval(b"advance")(seconds)
        return self.read()

    def physical_point(self, tile):
        point = self.lua.eval(f"tiles[{tile}].points[1]".encode())
        anchored = self.lua.eval(f"tiles[{tile}].points[1].relativeTo == UIParent".encode())
        return (point[b"point"], point[b"relativePoint"], anchored,
                point[b"x"] * PHYSICAL_PER_UNIT, point[b"y"] * PHYSICAL_PER_UNIT)

    def block_frame(self):
        return self.lua.eval(b"frames[1]")

    def setting(self, key, value):
        self.lua.execute(f'registeredSettings.{key}:SetValue("{value}")'.encode())


class AddonVersionTests(AddonCase):
    def version_with(self, prelude):
        return self.read(self.start(prelude)).addon_version

    def test_frame_carries_the_toc_version(self):
        self.assertEqual(self.read().addon_version, tuple(int(part) for part in __version__.split(".")))
        self.assertEqual(self.version_with(b'addonVersion = "15.63.63"'), (15, 63, 63))

    def test_unreadable_version_is_sent_as_zeros(self):
        for version in (b"nil", b'"1.0"', b'"1.0.0-beta"', b'"16.0.0"', b'"1.64.0"', b'"1.0.64"', b'"v1.2.3"', b"SECRET", b"7"):
            with self.subTest(version=version):
                self.assertEqual(self.version_with(b"addonVersion = " + version), (0, 0, 0))

    def test_falls_back_to_the_global_metadata_function(self):
        prelude = b'''
            C_AddOns = nil
            function GetAddOnMetadata(name, field)
                if name == "AzerLator" and field == "Version" then return "2.5.7" end
            end
        '''
        self.assertEqual(self.version_with(prelude), (2, 5, 7))
        self.assertEqual(self.version_with(b"C_AddOns = {}" + prelude.replace(b"C_AddOns = nil", b"")), (2, 5, 7))

    def test_missing_metadata_functions(self):
        self.assertEqual(self.version_with(b"C_AddOns = nil"), (0, 0, 0))


class WowAddonTests(AddonCase):
    def test_encodes_only_readable_messages_added_to_the_selected_frame(self):
        self.lua.execute(b'''
            addChat(2, "CHAT_MSG_SAY", "Hidden", "Moon", 10)
            addChat(1, "CHAT_MSG_CHANNEL", "Trade", "Moon", 11)
            addChat(1, "CHAT_MSG_SAY", SECRET, "Moon", 12)
            addChat(1, "CHAT_MSG_SAY", "Censored", "Moon", 13)
            addChat(1, "CHAT_MSG_SAY", "LoS it", "Moon-Realm", 14)
            addChat(1, "CHAT_MSG_SAY", "LoS it", "Moon-Realm", 14)
            addChat(1, "CHAT_MSG_PARTY_LEADER", "Kick", "Tank", 15)
        ''')
        snapshot = self.update()
        self.assertEqual(snapshot.tab.tab_id, 1)
        self.assertEqual((snapshot.input_state, snapshot.tier, snapshot.game_windows), (InputState.NONE, 1, ()))
        self.assertEqual([(r.channel_code, r.sender, r.text) for r in snapshot.records],
                         [(1, "Moon-Realm", "LoS it"), (3, "Tank", "Kick")])

    def test_distinguishes_general_trade_and_other_numbered_channels(self):
        self.lua.execute(b'''
            addChat(1, "CHAT_MSG_CHANNEL", "Trade", "Moon", 20, 2, 1)
            addChat(1, "CHAT_MSG_CHANNEL", "Trade with another local index", "Moon", 28, 2, 9)
            addChat(2, "CHAT_MSG_CHANNEL", "Trade in inactive tab", "Moon", 29, 2, 1)
            addChat(1, "CHAT_MSG_CHANNEL", "Custom", "Moon", 21, 0, 5, "MyChannel")
            addChat(1, "CHAT_MSG_CHANNEL", "Invalid", "Moon", 22, 1, SECRET)
            addChat(2, "CHAT_MSG_CHANNEL", "Inactive tab", "Moon", 23, 1, 5)
            addChat(1, "CHAT_MSG_CHANNEL", "Where is the inn?", "Moon", 24, 1, 5, "General - Stormwind")
            generalChannelIndex = 3
            addChat(1, "CHAT_MSG_CHANNEL", "Looking for a healer", "Moon", 25, 26, 5, "LookingForGroup")
            addChat(1, "CHAT_MSG_CHANNEL", "Thanks for the help!", "Moon", 26, 1, 3, "General - Elwynn")
            generalChannelIndex = nil
            addChat(1, "CHAT_MSG_CHANNEL", "Missing channel", "Moon", 27, 1, nil)
        ''')
        self.assertEqual([(record.channel_code, record.text, record.channel_scope)
                          for record in self.update().records],
                         [(8, "Trade", None), (8, "Trade with another local index", None),
                          (12, "Custom", "MyChannel"), (7, "Where is the inn?", "General - Stormwind"),
                          (12, "Looking for a healer", "LookingForGroup"),
                          (7, "Thanks for the help!", "General - Elwynn")])

    def test_official_flag_follows_zone_channel(self):
        self.lua.execute(b'''
            addChat(1, "CHAT_MSG_CHANNEL", "Trade", "Moon", 20, 2, 1, "Trade - City")
            addChat(1, "CHAT_MSG_CHANNEL", "Inn", "Moon", 21, 1, 5, "General - Stormwind")
            addChat(1, "CHAT_MSG_CHANNEL", "Healer", "Moon", 22, 26, 4, "LookingForGroup")
            addChat(1, "CHAT_MSG_CHANNEL", "Secret", "Moon", 23, 0, 6, "LookingForGroup")
            addChat(1, "CHAT_MSG_SAY", "Hello", "Moon", 24)
        ''')
        self.assertEqual([(record.channel_code, record.official) for record in self.update().records],
                         [(8, True), (7, True), (12, True), (12, False), (1, False)])

    def test_delivers_new_player_chat_types_from_the_active_tab(self):
        source = ChatSource(self.update)
        self.assertEqual(source.read_available(), [])
        self.lua.execute(b'''
            addChat(1, "CHAT_MSG_GUILD", "Good evening!", "Moon", 30)
            addChat(1, "CHAT_MSG_OFFICER", "The roster is ready.", "Moon", 31)
            addChat(1, "CHAT_MSG_RAID_WARNING", "Spread out.", "Moon", 32)
            addChat(1, "CHAT_MSG_EMOTE", "waves at the group.", "Moon", 33)
            addChat(1, "CHAT_MSG_BN_WHISPER", "Are you around?", "Moon", 34)
            addChat(1, "CHAT_MSG_COMMUNITIES_CHANNEL", "Meet at the inn.", "Moon", 35, nil, nil, "Tavern")
            addChat(2, "CHAT_MSG_GUILD", "Other tab", "Moon", 36)
            addChat(1, "CHAT_MSG_GUILD_DISCORD", "On my way.", "Moon", 37)
        ''')
        self.assertEqual([(message.channel, message.text, message.channel_scope)
                          for message in source.read_available()],
                         [("guild", "Good evening!", None), ("officer", "The roster is ready.", None),
                          ("raid_warning", "Spread out.", None), ("emote", "waves at the group.", None),
                          ("bnet_whisper", "Are you around?", None), ("community", "Meet at the inn.", "Tavern"),
                          ("guild", "On my way.", None)])

    def test_marks_own_speech_and_skips_game_generated_lines(self):
        self.lua.execute(b'''
            addChat(1, "CHAT_MSG_GUILD", "Own greeting", "Moon-Realm", 30, nil, nil, nil, "Player-1-0001")
            addChat(1, "CHAT_MSG_SAY", "Own speech", "Moon", 31, nil, nil, nil, "Player-1-0001")
            addChat(1, "CHAT_MSG_SAY", "Another player", "Moon-Realm", 32, nil, nil, nil, "Player-2-0001")
            addChat(1, "CHAT_MSG_MONSTER_SAY", "NPC", "Guard", 33)
            addChat(1, "CHAT_MSG_SYSTEM", "System", "Game", 34)
            addChat(1, "CHAT_MSG_TEXT_EMOTE", "Game emote", "Moon", 35)
            addChat(1, "CHAT_MSG_CHANNEL_NOTICE_USER", "Joined", "Moon", 36, 0, 5, "MyChannel")
        ''')
        self.assertEqual([(record.text, record.own) for record in self.update().records],
                         [("Own greeting", True), ("Own speech", True), ("Another player", False)])

    def test_outgoing_whispers_carry_the_recipient(self):
        self.lua.execute(b'''
            addChat(1, "CHAT_MSG_WHISPER_INFORM", "thanks", "Jaina-Realm", 40, nil, nil, nil, "Player-2-0001")
            addChat(1, "CHAT_MSG_BN_WHISPER_INFORM", "brb", "|Kq7|k", 41, nil, nil, nil, nil, 7)
        ''')
        self.assertEqual([(r.channel_code, r.sender, r.text, r.own) for r in self.update().records],
                         [(6, "Jaina-Realm", "thanks", True), (14, "|Kq7|k", "brb", True)])

    def battle_net_senders(self, *chats):
        for line, (event, sender, account) in enumerate(chats, 40):
            self.lua.eval(b"addChat")(1, event, b"hi", sender, line, None, None, b"Tavern", None, account)
        return [record.sender for record in self.update().records]

    def test_battle_net_friends_are_named_by_the_tag_without_its_number(self):
        self.lua.execute("battleTags[7], battleTags[8] = 'Brightmug#1234', '月光#51234'".encode())
        self.assertEqual(self.battle_net_senders(
            (b"CHAT_MSG_BN_WHISPER", b"|Kq7|k", 7), (b"CHAT_MSG_BN_WHISPER_INFORM", b"|Kq8|k", 8),
            (b"CHAT_MSG_COMMUNITIES_CHANNEL", b"|Kq7|k", 7),
        ), ["Brightmug", "月光", "Brightmug"])

    def test_a_tag_that_cannot_be_read_leaves_the_name_as_it_came(self):
        self.lua.execute(b"battleTags[2], battleTags[3], battleTags[4], battleTags[5] = SECRET, '', '#1234', '|Kq5|k#1'")
        whisper, code = b"CHAT_MSG_BN_WHISPER", b"|Kq9|k"
        accounts = (1, 2, 3, 4, 5, 0, None, self.lua.eval(b"SECRET"))
        self.assertEqual(self.battle_net_senders(*((whisper, code, account) for account in accounts)), ["|Kq9|k"] * 8)
        for broken in (b"function C_BattleNet.GetAccountInfoByID() return SECRET end",
                       b"C_BattleNet.GetAccountInfoByID = nil", b"C_BattleNet = nil"):
            with self.subTest(broken=broken):
                self.lua.execute(broken)
                line = self.lua.eval(b"#printedLines") + 100
                self.lua.eval(b"addChat")(1, whisper, b"hi", code, line, None, None, None, None, 7)
                self.assertEqual(self.update().records[-1].sender, "|Kq9|k")

    def test_character_names_are_not_replaced_by_a_tag(self):
        self.lua.execute(b"battleTags[7] = 'Brightmug#1234'")
        self.assertEqual(self.battle_net_senders((b"CHAT_MSG_COMMUNITIES_CHANNEL", b"Moon", 7)), ["Moon"])

    def test_whisper_to_oneself_is_delivered_once(self):
        self.lua.execute(b'''
            addChat(1, "CHAT_MSG_WHISPER_INFORM", "note", "Moon", 40, nil, nil, nil, "Player-1-0001")
            addChat(1, "CHAT_MSG_WHISPER", "note", "Moon", 41, nil, nil, nil, "Player-1-0001")
        ''')
        self.assertEqual([(r.channel_code, r.own) for r in self.update().records], [(6, True)])

    def test_own_numbered_channel_messages_keep_the_official_mark(self):
        self.lua.execute(b'''
            addChat(1, "CHAT_MSG_CHANNEL", "WTS ore", "Moon", 40, 2, 2, "Trade - City", "Player-1-0001")
        ''')
        self.assertEqual([(r.channel_code, r.official, r.own) for r in self.update().records], [(8, True, True)])

    def test_own_battle_net_community_messages_are_recognized_by_account(self):
        self.lua.execute(b'''
            selfAccounts[7] = true
            addChat(1, "CHAT_MSG_COMMUNITIES_CHANNEL", "mine", "|Kq7|k", 40, nil, nil, "Tavern", nil, 7)
            addChat(1, "CHAT_MSG_COMMUNITIES_CHANNEL", "theirs", "|Kq8|k", 41, nil, nil, "Tavern", nil, 8)
            BNIsSelf = nil
            addChat(1, "CHAT_MSG_COMMUNITIES_CHANNEL", "unknown", "|Kq7|k", 42, nil, nil, "Tavern", nil, 7)
        ''')
        self.assertEqual([(r.text, r.own) for r in self.update().records],
                         [("mine", True), ("theirs", False), ("unknown", False)])

    def test_restricted_account_checks_do_not_mark_a_message_as_own(self):
        self.lua.execute(b'''
            selfAccounts[SECRET], selfAccounts[0] = true, true
            addChat(1, "CHAT_MSG_COMMUNITIES_CHANNEL", "account", "Moon", 40, nil, nil, "Tavern", nil, SECRET)
            addChat(1, "CHAT_MSG_COMMUNITIES_CHANNEL", "zero", "Moon", 41, nil, nil, "Tavern", nil, 0)
            function BNIsSelf() return SECRET end
            addChat(1, "CHAT_MSG_COMMUNITIES_CHANNEL", "answer", "Moon", 42, nil, nil, "Tavern", nil, 7)
        ''')
        self.assertEqual([(r.text, r.own) for r in self.update().records],
                         [("account", False), ("zero", False), ("answer", False)])

    def test_keeps_the_public_channel_label_separate_from_the_sender_and_body(self):
        self.lua.execute(b'''
            addChat(1, "CHAT_MSG_CHANNEL", "Where is the inn?", "Moon", 24, 1, 5, "General - Stormwind")
        ''')
        (record,) = self.update().records
        self.assertEqual((record.sender, record.text, record.channel_scope),
                         ("Moon", "Where is the inn?", "General - Stormwind"))

    def test_switch_discards_previous_frame_and_visits_newly_selected_frame(self):
        self.lua.execute(b'''
            addChat(1, "CHAT_MSG_SAY", "First tab", "Moon", 10)
            activeTab = ChatFrame2
            addChat(2, "CHAT_MSG_WHISPER", "Second tab", "Moon-Realm", 11)
        ''')
        switched = self.update()
        self.assertEqual((switched.tab.epoch, switched.tab.tab_id, switched.watermark), (2, 2, 2))
        self.assertEqual([record.text for record in switched.records], ["Second tab"])
        self.lua.execute(b"activeTab = ChatFrame1")
        self.assertEqual(self.update().records, ())
        self.lua.execute(b"activeTab = nil")
        self.assertEqual(self.update().tab.tab_id, 0)


class InputStateTests(AddonCase):
    def test_input_state_follows_keyboard_focus(self):
        cases = (
            (b"keyboardFocus = nil", InputState.NONE),
            (b'keyboardFocus = chatEditBox chatEditBox.text = ""', InputState.CHAT_EMPTY),
            (b'keyboardFocus = chatEditBox chatEditBox.text = "abc"', InputState.CHAT_TEXT),
            (b"keyboardFocus = otherEditBox", InputState.OTHER),
            (b'keyboardFocus = chatEditBox chatEditBox.text = SECRET', None),
        )
        for script, expected in cases:
            with self.subTest(script=script):
                self.lua.execute(script)
                self.assertIs(self.update().input_state, expected)

    def test_visible_confirmation_popup_counts_as_other_input(self):
        self.lua.execute(b"keyboardFocus = nil StaticPopup2.shown = true")
        self.assertIs(self.update().input_state, InputState.OTHER)
        self.lua.execute(b"StaticPopup2.shown = false")
        self.assertIs(self.update().input_state, InputState.NONE)

    def test_named_chat_edit_box_counts_as_chat(self):
        self.lua.execute(b'ChatEdit_GetActiveWindow = nil keyboardFocus = chatEditBox chatEditBox.text = ""')
        self.assertIs(self.update().input_state, InputState.CHAT_EMPTY)

    def test_input_state_change_repaints(self):
        self.update()
        self.lua.execute(b"keyboardFocus = chatEditBox")
        self.assertIs(self.update().input_state, InputState.CHAT_EMPTY)
        self.lua.execute(b'chatEditBox.text = "a"')
        self.assertIs(self.update().input_state, InputState.CHAT_TEXT)


class RetentionTests(AddonCase):
    def test_expired_messages_leave_the_block(self):
        self.lua.execute(b'addChat(1, "CHAT_MSG_SAY", "Hello", "Moon", 10)')
        self.update()
        self.assertEqual([record.text for record in self.advance(29.9).records], ["Hello"])
        expired = self.advance(0.2)
        self.assertEqual((expired.records, expired.watermark), ((), 1))
        self.assertEqual(len(self.lua.eval(b"visibleDigits")()), math.ceil(36 * 8 / 3))
        self.assertEqual(expired.columns, 96)

    def test_length_limit_drops_oldest(self):
        self.lua.execute(b'''
            for index = 1, 20 do
                local body = "WTS [Ashen Hide] x20 and more leather, whisper me for prices " .. index
                    .. string.rep(".", 30)
                addChat(1, "CHAT_MSG_CHANNEL", body, "Seller-Stormrage", 100 + index, 2, 1, "Trade - English 3")
            end
        ''')
        snapshot = self.update()
        sizes = [record_size(record) for record in snapshot.records]
        self.assertLessEqual(sum(sizes), 1024)
        self.assertGreater(sum(sizes) + sizes[0], 1024)
        self.assertEqual([record.sequence for record in snapshot.records], list(range(21 - len(sizes), 21)))
        self.assertTrue(snapshot.records[-1].text.startswith("WTS [Ashen Hide] x20 and more leather, whisper me for prices 20"))

    def test_strips_link_codes_before_encoding(self):
        self.lua.execute(rb'''
            addChat(1, "CHAT_MSG_SAY", "WTS |cff1eff00|Hitem:2934::::::::60:::::|h[Ashen Hide]|h|r |TInterface\\Icons\\Coin:0|t5g",
                "Moon", 10)
        ''')
        (record,) = self.update().records
        self.assertEqual(record.text, "WTS [Ashen Hide] 5g")

    def test_message_empty_after_stripping_is_ignored(self):
        self.lua.execute(rb'addChat(1, "CHAT_MSG_SAY", "|TInterface\\Icons\\Coin:0|t", "Moon", 10)')
        snapshot = self.update()
        self.assertEqual((snapshot.records, snapshot.watermark), ((), 0))


class LargeTierTests(AddonCase):
    prelude = b'AzerLatorSettings = {size = "large", position = "bottomright"}'

    def test_large_tier_keeps_a_minute(self):
        self.lua.execute(b'addChat(1, "CHAT_MSG_SAY", "Hello", "Moon", 10)')
        self.assertEqual(self.update().tier, 2)
        self.assertEqual(len(self.advance(59.9).records), 1)
        self.assertEqual(self.advance(0.2).records, ())


class SmallTierTests(AddonCase):
    prelude = b'AzerLatorSettings = {size = "small", position = "bottomright"}'

    def test_small_tier_keeps_ten_seconds(self):
        self.lua.execute(b'addChat(1, "CHAT_MSG_SAY", "Hello", "Moon", 10)')
        self.assertEqual(self.update().tier, 0)
        self.assertEqual(len(self.advance(9.9).records), 1)
        self.assertEqual(self.advance(0.2).records, ())

    def test_oversized_message_counts_as_missed(self):
        source = ChatSource(self.update)
        self.assertEqual(source.read_available(), [])
        self.lua.execute(b'addChat(1, "CHAT_MSG_SAY", string.rep("\\230\\148\\182", 200), "Moon", 10)')
        snapshot = self.update()
        self.assertEqual((snapshot.tier, snapshot.records, snapshot.watermark), (0, (), 1))
        self.assertEqual(source.read_available(), [])
        self.assertEqual(source.missed_messages, 1)
        self.lua.execute(b'addChat(1, "CHAT_MSG_SAY", "After", "Moon", 11)')
        self.assertEqual([message.text for message in source.read_available()], ["After"])
        self.assertEqual(source.missed_messages, 1)


class PlacementTests(AddonCase):
    def test_block_anchors_bottom_left_by_default(self):
        self.lua.execute(b'addChat(1, "CHAT_MSG_SAY", "A message long enough for a second row", "Moon", 10)')
        self.update()
        self.assertEqual(self.physical_point(1), (b"TOPLEFT", b"BOTTOMLEFT", True, 8 + 3, 8 + 3 + 2))
        self.assertEqual(self.physical_point(2), (b"TOPLEFT", b"BOTTOMLEFT", True, 8 + 3 + 2, 8 + 3 + 2))
        self.assertEqual(self.physical_point(97), (b"TOPLEFT", b"BOTTOMLEFT", True, 8 + 3, 8 + 3 + 4))
        tile = self.lua.eval(b"tiles[1]")
        self.assertEqual((tile[b"width"] * 2, tile[b"height"] * 2), (2, 2))

    def content_rows(self):
        return math.ceil(len(self.lua.eval(b"visibleDigits")()) / 96)

    def frame_size(self, per_unit=PHYSICAL_PER_UNIT):
        frame = self.block_frame()
        return round(frame[b"width"] * per_unit), round(frame[b"height"] * per_unit)

    def test_idle_border_wraps_only_the_header_row(self):
        self.update()
        self.assertEqual(self.content_rows(), 1)
        self.assertEqual(self.frame_size(), (198, 2 + 6))
        frame = self.block_frame()
        point = frame[b"points"][1]
        self.assertEqual((point[b"point"], point[b"relativePoint"], point[b"x"] * 2, point[b"y"] * 2),
                         (b"BOTTOMLEFT", b"BOTTOMLEFT", 8, 8))
        self.assertEqual((frame[b"strata"], frame[b"level"]), (b"TOOLTIP", 100))

    def test_border_height_follows_content_rows(self):
        self.update()
        heights = [self.frame_size()[1]]
        self.lua.execute(b'addChat(1, "CHAT_MSG_SAY", string.rep("Need a healer ", 20), "Moon", 10)')
        self.update()
        rows = self.content_rows()
        self.assertGreater(rows, 2)
        heights.append(self.frame_size()[1])
        self.assertEqual(heights[-1], rows * 2 + 6)
        self.advance(31)
        heights.append(self.frame_size()[1])
        self.assertEqual(heights, [8, rows * 2 + 6, 8])

    def test_header_row_stays_in_the_bottom_row_of_the_border(self):
        for body in (None, "short", "x" * 200):
            with self.subTest(body=body):
                if body:
                    self.lua.execute(f'addChat(1, "CHAT_MSG_SAY", "{body}", "Moon", {len(body)})'.encode())
                self.update()
                frame = self.block_frame()
                bottom = frame[b"points"][1][b"y"] * 2
                top = bottom + frame[b"height"] * 2
                self.assertEqual(bottom, 8)
                self.assertEqual(self.physical_point(1)[4], bottom + 3 + 2)
                last = len(self.lua.eval(b"visibleDigits")())
                self.assertEqual(self.physical_point(last)[4], top - 3)

    def test_border_follows_content_after_scale_change(self):
        self.lua.execute(b'addChat(1, "CHAT_MSG_SAY", string.rep("Need a healer ", 20), "Moon", 10)')
        self.update()
        self.lua.execute(b"screenWidth, uiWidth, uiHeight = 2560, 1706.6666, 960")
        self.update()
        per_unit = 1440 / 960
        self.assertEqual(self.frame_size(per_unit), (198, self.content_rows() * 2 + 6))

    def test_bottom_right_position(self):
        lua = self.start(b'AzerLatorSettings = {size = "medium", position = "bottomright"}')
        lua.eval(b"tick")()
        point = lua.eval(b"tiles[1].points[1]")
        self.assertEqual((point[b"point"], point[b"relativePoint"], point[b"x"] * 2, point[b"y"] * 2),
                         (b"TOPLEFT", b"BOTTOMRIGHT", -(8 + 3 + 192), 8 + 3 + 2))
        second = lua.eval(b"tiles[2].points[1]")
        self.assertEqual(second[b"x"] * 2, -(8 + 3 + 190))
        frame = lua.eval(b"frames[1].points[1]")
        self.assertEqual((frame[b"point"], frame[b"relativePoint"], frame[b"x"] * 2, frame[b"y"] * 2),
                         (b"BOTTOMRIGHT", b"BOTTOMRIGHT", -8, 8))

    def test_gold_border_and_dark_fill(self):
        colors = []
        for texture in self.lua.eval(b"textures").values():
            rgb = tuple(round(value * 255) for value in texture[b"rgb"].values())
            colors.append((texture[b"layer"], texture[b"sublevel"], rgb))
        self.assertEqual(sorted(colors), [(b"BACKGROUND", 0, GOLD), (b"BACKGROUND", 1, BROWN), (b"BACKGROUND", 2, FILL)])
        insets = {}
        for texture in self.lua.eval(b"textures").values():
            rgb = tuple(round(value * 255) for value in texture[b"rgb"].values())
            points = texture[b"points"]
            insets[rgb] = (points[1][b"x"] * 2, points[1][b"y"] * 2, points[2][b"x"] * 2, points[2][b"y"] * 2)
        self.assertEqual(insets, {GOLD: (0, 0, 0, 0), BROWN: (1, -1, -1, 1), FILL: (3, -3, -3, 3)})


SCREENS = {
    "1080p": (1920, 1080, 1365.3333, 768),
    "1440p": (2560, 1440, 1706.6667, 960),
    "2160p": (3840, 2160, 2133.3333, 1200),
}


def screen_script(name):
    return "screenWidth, screenHeight, uiWidth, uiHeight = {}, {}, {}, {}".format(*SCREENS[name]).encode()


class NarrowScreenTests(AddonCase):
    prelude = screen_script("1080p")
    per_unit = 1080 / 768

    def started(self, settings, screen="1080p"):
        return self.start(screen_script(screen) + b"\nAzerLatorSettings = " + settings)

    def frame_pixels(self, lua):
        frame = lua.eval(b"frames[1]")
        return round(frame[b"width"] * self.per_unit), round(frame[b"height"] * self.per_unit)

    def tile_pixels(self, lua, tile):
        point = lua.eval(f"tiles[{tile}].points[1]".encode())
        return point[b"relativePoint"], round(point[b"x"] * self.per_unit), round(point[b"y"] * self.per_unit)

    def fill(self, lua, count=20):
        lua.execute(f'''
            for index = 1, {count} do
                addChat(1, "CHAT_MSG_SAY", string.rep("x", 120), "Moon", 100 + index)
            end
        '''.encode())

    def test_shape_follows_the_room_left_of_the_action_bar(self):
        cases = (("1080p", 48), ("1440p", 96), ("2160p", 96))
        for screen, columns in cases:
            with self.subTest(screen=screen):
                lua = self.started(b'{size = "medium"}', screen)
                self.assertEqual(self.read(lua).columns, columns)
        for size, columns in ((2560, 1080, 1820.4444, 768), 96), ((1920, 1080, 2133.3333, 1200), 96), \
                ((1600, 900, 1365.3333, 768), 48), ((1920, 1200, 1228.8, 768), 48):
            with self.subTest(size=size):
                script = "screenWidth, screenHeight, uiWidth, uiHeight = {}, {}, {}, {}".format(*size).encode()
                self.assertEqual(self.read(self.start(script)).columns, columns)

    def test_medium_is_48_tiles_wide(self):
        snapshot = self.update()
        self.assertEqual((snapshot.columns, snapshot.tier), (48, 1))
        self.assertEqual(self.frame_pixels(self.lua), (48 * 2 + 6, 2 * 2 + 6))
        self.assertEqual(self.tile_pixels(self.lua, 1), (b"BOTTOMLEFT", 8 + 3, 8 + 3 + 2))
        self.assertEqual(self.tile_pixels(self.lua, 48), (b"BOTTOMLEFT", 8 + 3 + 94, 8 + 3 + 2))
        self.assertEqual(self.tile_pixels(self.lua, 49), (b"BOTTOMLEFT", 8 + 3, 8 + 3 + 4))

    def test_small_is_32_tiles_wide(self):
        lua = self.started(b'{size = "small"}')
        snapshot = self.read(lua)
        self.assertEqual((snapshot.columns, snapshot.tier), (32, 0))
        self.assertEqual(self.frame_pixels(lua), (32 * 2 + 6, 3 * 2 + 6))
        self.assertEqual(self.tile_pixels(lua, 33), (b"BOTTOMLEFT", 8 + 3, 8 + 3 + 4))

    def test_bottom_right_uses_the_same_narrow_shape(self):
        lua = self.started(b'{size = "medium", position = "bottomright"}')
        self.assertEqual(self.read(lua).columns, 48)
        self.assertEqual(self.tile_pixels(lua, 1), (b"BOTTOMRIGHT", -(8 + 3 + 96), 8 + 3 + 2))
        self.assertEqual(self.tile_pixels(lua, 49), (b"BOTTOMRIGHT", -(8 + 3 + 96), 8 + 3 + 4))
        frame = lua.eval(b"frames[1].points[1]")
        self.assertEqual((frame[b"relativePoint"], round(frame[b"x"] * self.per_unit)), (b"BOTTOMRIGHT", -8))

    def test_saved_large_is_shown_as_medium_and_kept(self):
        lua = self.started(b'{size = "large"}')
        self.fill(lua)
        snapshot = self.update(lua)
        self.assertEqual((snapshot.columns, snapshot.tier), (48, 1))
        self.assertLessEqual(sum(map(record_size, snapshot.records)), 1024)
        self.assertEqual(snapshot.watermark, 20)
        self.assertEqual(lua.eval(b"AzerLatorSettings.size"), b"large")
        self.assertEqual(len(self.update(lua).records), len(snapshot.records))
        lua.eval(b"advance")(31)
        self.assertEqual(self.read(lua).records, ())

    def test_choosing_large_on_a_narrow_screen_keeps_medium(self):
        self.update()
        self.setting("size", "large")
        snapshot = self.update()
        self.assertEqual((snapshot.columns, snapshot.tier), (48, 1))
        self.assertEqual(self.lua.eval(b"AzerLatorSettings.size"), b"large")

    def test_large_returns_when_the_screen_gets_wide(self):
        lua = self.started(b'{size = "large"}')
        self.assertEqual(self.read(lua).tier, 1)
        lua.execute(screen_script("1440p"))
        snapshot = self.update(lua)
        self.assertEqual((snapshot.columns, snapshot.tier), (96, 2))
        frame = lua.eval(b"frames[1]")
        self.assertEqual((round(frame[b"width"] * 1.5), round(frame[b"height"] * 1.5)), (198, 8))
        lua.execute(screen_script("1080p"))
        snapshot = self.update(lua)
        self.assertEqual((snapshot.columns, snapshot.tier), (48, 1))
        self.assertEqual(self.frame_pixels(lua), (102, 10))

    def test_narrowing_the_screen_applies_the_medium_limit(self):
        lua = self.started(b'{size = "large"}', "2160p")
        self.fill(lua, 16)
        before = self.update(lua)
        self.assertGreater(sum(map(record_size, before.records)), 1024)
        lua.execute(screen_script("1080p"))
        after = self.update(lua)
        self.assertEqual((after.columns, after.tier, after.watermark), (48, 1, 16))
        self.assertLessEqual(sum(map(record_size, after.records)), 1024)
        self.assertEqual(after.tab.epoch, before.tab.epoch)

    def test_full_medium_with_eight_windows_stays_clear_of_the_bar_and_edit_box(self):
        self.lua.execute(b"uiPanels.left = MerchantFrame uiPanels.center = BankFrame")
        self.lua.execute("".join(f"{name}.shown = true\n" for name in (
            "MerchantFrame", "CharacterFrame", "BankFrame", "WorldMapFrame", "GameMenuFrame", "SettingsPanel",
            "StaticPopup1", "ContainerFrame1")).encode())
        self.lua.execute(b'''
            for index = 1, 4 do addChat(1, "CHAT_MSG_SAY", string.rep("x", 248), "Moon", 100 + index) end
        ''')
        self.lua.eval(b"advance")(0.2)
        snapshot = self.update()
        self.assertEqual(len(snapshot.game_windows), 8)
        self.assertEqual(sum(map(record_size, snapshot.records)), 1024)
        width, height = self.frame_pixels(self.lua)
        self.assertEqual((width, height), (102, 63 * 2 + 6))
        self.assertLess(8 + width, 114.8)
        self.assertLess(8 + height, 156.1)

    def test_full_small_stays_clear_of_the_page_arrow(self):
        lua = self.started(b'{size = "small"}')
        lua.execute(b'for index = 1, 2 do addChat(1, "CHAT_MSG_SAY", string.rep("x", 248), "Moon", 100 + index) end')
        self.assertEqual(sum(map(record_size, self.update(lua).records)), 512)
        width, height = self.frame_pixels(lua)
        self.assertLess(8 + width, 83.9)
        self.assertLessEqual(height, 51 * 2 + 6)


class SettingsTests(AddonCase):
    def test_toc_declares_saved_settings(self):
        toc = (ROOT / "addon/AzerLator/AzerLator.toc").read_text(encoding="utf-8")
        self.assertIn("## SavedVariables: AzerLatorSettings", toc.splitlines())

    def test_missing_or_unknown_settings_fall_back(self):
        for prelude in (b"", b'AzerLatorSettings = {size = "huge"}', b"AzerLatorSettings = {position = 3}",
                        b'AzerLatorSettings = "broken"'):
            with self.subTest(prelude=prelude):
                lua = self.start(prelude)
                self.assertEqual((lua.eval(b"AzerLatorSettings.size"), lua.eval(b"AzerLatorSettings.position")),
                                 (b"medium", b"bottomleft"))
                self.assertEqual(self.update(lua).tier, 1)
                self.assertEqual(lua.eval(b"tiles[1].points[1].relativePoint"), b"BOTTOMLEFT")

    def test_changing_size_repaints_immediately(self):
        self.update()
        self.setting("size", "large")
        snapshot = self.update()
        self.assertEqual(snapshot.tier, 2)
        self.assertEqual(self.block_frame()[b"height"] * 2, 2 + 6)
        self.assertEqual(self.lua.eval(b"AzerLatorSettings.size"), b"large")

    def test_shrinking_size_applies_the_smaller_limit(self):
        self.lua.execute(b'''
            for index = 1, 8 do addChat(1, "CHAT_MSG_SAY", string.rep("x", 100), "Moon", 20 + index) end
        ''')
        self.assertGreater(sum(map(record_size, self.update().records)), 512)
        self.setting("size", "small")
        snapshot = self.update()
        self.assertLessEqual(sum(map(record_size, snapshot.records)), 512)
        self.assertEqual(snapshot.watermark, 8)

    def test_changing_position_starts_new_epoch(self):
        self.lua.execute(b'addChat(1, "CHAT_MSG_SAY", "Hello", "Moon", 10)')
        before = self.update()
        self.setting("position", "bottomright")
        after = self.update()
        self.assertEqual(after.tab.epoch, before.tab.epoch + 1)
        self.assertEqual((after.records, after.start_watermark, after.watermark), ((), 1, 1))
        self.assertEqual(self.physical_point(1)[:2], (b"TOPLEFT", b"BOTTOMRIGHT"))
        self.assertEqual(self.lua.eval(b"frames[1].points[1].relativePoint"), b"BOTTOMRIGHT")

    def test_slash_command_opens_settings(self):
        self.assertEqual(self.lua.eval(b"SLASH_AZERLATOR1"), b"/azerlator")
        self.lua.execute(b'SlashCmdList.AZERLATOR("")')
        self.assertEqual(self.lua.eval(b"openedCategory"), 4242)
        self.assertTrue(self.lua.eval(b"registeredCategory == settingsCategory"))
        self.assertEqual(self.lua.eval(b"settingsCategory.name"), b"AzerLator")

    def labels(self, lua, key):
        setting = lua.eval(f"registeredSettings.{key}".encode())
        options = [(option[b"value"].decode(), option[b"label"].decode())
                   for option in setting[b"options"]().values()]
        return setting[b"name"].decode(), setting[b"tooltip"].decode(), options

    def size_options(self, lua):
        options = lua.eval(b"registeredSettings.size.options")().values()
        return [(option[b"value"].decode(), option[b"label"].decode(), option[b"text"].decode(),
                 option[b"disabled"].decode() if option[b"disabled"] else None) for option in options]

    def started_in(self, language, prelude=b""):
        return self.start(prelude, language_file_content(language))

    def test_large_is_marked_unavailable_on_a_narrow_screen(self):
        for language, (label, reason) in NARROW_LARGE.items():
            with self.subTest(language=language.value):
                self.assertLessEqual(half_width(label), 18)
                small, medium, large = (option for _, option in LABELS[language][0][2])
                lua = self.started_in(language, b'locale = "enUS"\n' + screen_script("1080p"))
                self.assertEqual(self.size_options(lua),
                                 [("small", small, small, None), ("medium", medium, medium, None),
                                  ("large", label, label, reason)])
                lua.execute(screen_script("1440p"))
                lua.eval(b"tick")()
                self.assertEqual(self.size_options(lua),
                                 [("small", small, small, None), ("medium", medium, medium, None),
                                  ("large", large, large, None)])

    def test_labels_follow_the_language_file(self):
        for language in UILanguage:
            for locale in ("zhCN", "zhTW", "enUS", "koKR"):
                with self.subTest(language=language.value, locale=locale):
                    lua = self.started_in(language, f'locale = "{locale}"'.encode())
                    self.assertEqual((self.labels(lua, "size"), self.labels(lua, "position")), LABELS[language])

    def test_labels_follow_locale_without_a_language_file(self):
        for locale, language in (("zhCN", UILanguage.ZH_HANS), ("zhTW", UILanguage.ZH_HANT),
                                 ("enUS", UILanguage.EN), ("deDE", UILanguage.EN), ("koKR", UILanguage.EN),
                                 ("ptBR", UILanguage.EN)):
            with self.subTest(locale=locale):
                lua = self.start(f'locale = "{locale}"'.encode())
                self.assertEqual((self.labels(lua, "size"), self.labels(lua, "position")), LABELS[language])
                self.assertEqual(lua.eval(b"registeredSettings.size.default"), b"medium")
                self.assertEqual(lua.eval(b"registeredSettings.position.default"), b"bottomleft")

    def test_invalid_language_file_falls_back_to_locale(self):
        broken = (b"", b'local _, addon = ...\naddon.language = "ko"\n', b"local _, addon = ...\naddon.language = 3\n",
                  b'local _, addon = ...\naddon.language = "JA"\n', b'AzerLatorLanguage = "ja"\n',
                  b"local _, addon = ...\naddon.language = {}\n", b"local _, addon = ...\naddon = nil\n")
        for content in broken:
            with self.subTest(content=content):
                lua = self.start(b'locale = "zhTW"', content)
                self.assertEqual(self.labels(lua, "size"), LABELS[UILanguage.ZH_HANT][0])

    def test_every_file_the_toc_lists_is_in_the_addon_folder(self):
        toc = (ROOT / "addon/AzerLator/AzerLator.toc").read_text(encoding="utf-8").splitlines()
        for name in (line for line in toc if line and not line.startswith("#")):
            with self.subTest(name=name):
                self.assertTrue((ROOT / "addon/AzerLator" / name).is_file())

    def test_bundled_language_file_falls_back_to_locale(self):
        bundled = (ROOT / "addon/AzerLator" / LANGUAGE_FILE).read_bytes()
        lua = self.start(b'locale = "zhTW"', bundled)
        self.assertEqual(self.labels(lua, "size"), LABELS[UILanguage.ZH_HANT][0])

    def test_language_file_is_listed_last_in_the_toc(self):
        toc = (ROOT / "addon/AzerLator/AzerLator.toc").read_text(encoding="utf-8").splitlines()
        files = [line for line in toc if line and not line.startswith("#")]
        self.assertEqual(files, ["AzerLator.lua", LANGUAGE_FILE])


def lua_labels():
    source = (ROOT / "addon/AzerLator/AzerLator.lua").read_text(encoding="utf-8")
    block = re.search(r"^local labels = (\{\n.*?\n\})\n", source, re.DOTALL | re.MULTILINE)
    lua = LuaRuntime()
    table = lua.execute("return " + block.group(1))
    return {language: dict(entries.items()) for language, entries in table.items()}


class SettingsTextTests(unittest.TestCase):
    def test_every_label_is_written_in_all_four_languages(self):
        labels = lua_labels()
        self.assertEqual(set(labels), {language.value for language in UILanguage})
        keys = set(labels[UILanguage.ZH_HANS.value])
        self.assertTrue(keys)
        for language, entries in labels.items():
            with self.subTest(language=language):
                self.assertEqual(set(entries), keys)
                for key, value in entries.items():
                    self.assertIsInstance(value, str, key)
                    self.assertTrue(value.strip(), key)

    def test_every_label_key_used_by_the_settings_page_exists(self):
        source = (ROOT / "addon/AzerLator/AzerLator.lua").read_text(encoding="utf-8")
        used = set(re.findall(r"\btext\.(\w+)", source))
        used |= {"size", "position", "small", "medium", "large", "bottomright", "bottomleft"}
        self.assertLessEqual(used, set(lua_labels()[UILanguage.EN.value]))

    def test_narrow_large_label_fits_the_dropdown_in_every_language(self):
        for language, entries in lua_labels().items():
            with self.subTest(language=language):
                self.assertLessEqual(half_width(entries["largeNarrow"]), 18)


def half_width(label):
    return sum(2 if ord(character) > 255 else 1 for character in label)


LABELS = {
    UILanguage.ZH_HANS: (("色块大小", "色块越小越不显眼，但更容易漏掉消息。",
                          [("small", "小"), ("medium", "中"), ("large", "大")]),
                         ("色块位置", "色块所在的画面角落。", [("bottomright", "右下角"), ("bottomleft", "左下角")])),
    UILanguage.ZH_HANT: (("色塊大小", "色塊越小越不顯眼，但更容易漏掉訊息。",
                          [("small", "小"), ("medium", "中"), ("large", "大")]),
                         ("色塊位置", "色塊所在的畫面角落。", [("bottomright", "右下角"), ("bottomleft", "左下角")])),
    UILanguage.JA: (("カラーブロックの大きさ", "小さいほど目立ちませんが、メッセージを取りこぼしやすくなります。",
                     [("small", "小"), ("medium", "中"), ("large", "大")]),
                    ("カラーブロックの位置", "カラーブロックを置く画面の隅です。",
                     [("bottomright", "右下"), ("bottomleft", "左下")])),
    UILanguage.EN: (("Color block size", "Smaller blocks are less noticeable but more likely to miss messages.",
                     [("small", "Small"), ("medium", "Medium"), ("large", "Large")]),
                    ("Color block position", "Screen corner for the color block.",
                     [("bottomright", "Bottom right"), ("bottomleft", "Bottom left")])),
}
NARROW_LARGE = {
    UILanguage.ZH_HANS: ("大（按「中」显示）", "画面较窄，角落里放不下「大」，色块按「中」显示。"),
    UILanguage.ZH_HANT: ("大（以「中」顯示）", "畫面較窄，角落裡放不下「大」，色塊以「中」顯示。"),
    UILanguage.JA: ("大（「中」で表示）", "画面が狭く、隅に「大」が収まらないため、「中」で表示しています。"),
    UILanguage.EN: ("Large (as Medium)",
                    "The screen is too narrow to fit Large in the corner, so the block is shown as Medium."),
}


class GameWindowTests(AddonCase):
    def open(self, *names):
        self.lua.execute("".join(f"{name}.shown = true\n" for name in names).encode())

    def test_open_windows_are_reported(self):
        self.update()
        self.lua.execute(b"uiPanels.left = MerchantFrame")
        self.open("MerchantFrame", "ContainerFrame1")
        snapshot = self.advance(0.2)
        self.assertEqual(sorted(snapshot.game_windows, key=lambda bounds: bounds.x),
                         [WindowBounds(40, 40, 672, 880), WindowBounds(1600, 802, 320, 480)])

    def test_tooltip_and_hud_are_not_reported(self):
        self.open("GameTooltip", "MainMenuBar")
        self.assertEqual(self.advance(0.2).game_windows, ())

    def test_closing_window_clears_area(self):
        self.open("CharacterFrame")
        self.assertEqual(self.advance(0.2).game_windows, (WindowBounds(40, 40, 676, 848),))
        self.lua.execute(b"CharacterFrame.shown = false")
        self.assertEqual(self.advance(0.2).game_windows, ())

    def test_more_than_eight_windows_writes_255(self):
        self.lua.execute(b"uiPanels.left = MerchantFrame uiPanels.center = BankFrame")
        self.open("MerchantFrame", "CharacterFrame", "BankFrame", "WorldMapFrame", "GameMenuFrame",
                  "SettingsPanel", "StaticPopup1", "ContainerFrame1")
        self.assertEqual(len(self.advance(0.2).game_windows), 8)
        self.open("ContainerFrameCombinedBags")
        self.assertIsNone(self.advance(0.2).game_windows)

    def test_visible_bottom_tabs_extend_the_window(self):
        self.lua.execute(b"CharacterFrame.numTabs = 3")
        self.open("CharacterFrame", "CharacterFrameTab1", "CharacterFrameTab2")
        self.assertEqual(self.advance(0.2).game_windows, (WindowBounds(40, 40, 676, 908),))

    def test_tabs_listed_on_the_window_extend_it(self):
        self.lua.execute(b"""
            local buy = gameWindow("AuctionHouseFrameBuyTab", 120, 90, 90, 32)
            local sell = gameWindow("AuctionHouseFrameSellTab", 880, 90, 90, 32)
            AuctionHouseFrame.Tabs = {buy, sell}
            AuctionHouseFrame.numTabs = 2
            uiPanels.doublewide = AuctionHouseFrame
        """)
        self.open("AuctionHouseFrame", "AuctionHouseFrameBuyTab", "AuctionHouseFrameSellTab")
        self.assertEqual(self.advance(0.2).game_windows, (WindowBounds(200, 240, 1740, 1084),))

    def test_scaled_tab_uses_its_own_scale(self):
        self.lua.execute(b"CharacterFrame.numTabs = 1 CharacterFrameTab1.scale = 0.5 CharacterFrameTab1.top = 500")
        self.open("CharacterFrame", "CharacterFrameTab1")
        self.assertEqual(self.advance(0.2).game_windows, (WindowBounds(31, 40, 685, 932),))

    def test_unreadable_or_missing_tabs_are_skipped(self):
        self.lua.execute(b"CharacterFrame.numTabs = 9 CharacterFrameTab1.left = SECRET CharacterFrameTab2 = 5")
        self.open("CharacterFrame", "CharacterFrameTab1")
        self.assertEqual(self.advance(0.2).game_windows, (WindowBounds(40, 40, 676, 848),))
        self.lua.execute(b"CharacterFrame.numTabs = SECRET")
        self.lua.execute(b"CharacterFrame.shown = false")
        self.advance(0.2)
        self.open("CharacterFrame")
        self.assertEqual(self.advance(0.2).game_windows, (WindowBounds(40, 40, 676, 848),))


OPEN_MISSING = {
    UILanguage.ZH_HANS: "AzerLator：找不到这条消息，可能是重载界面前的记录，没有打开聊天框。",
    UILanguage.ZH_HANT: "AzerLator：找不到這則訊息，可能是重新載入介面前的記錄，沒有打開聊天框。",
    UILanguage.JA: "AzerLator：このメッセージが見つかりません。UI を再読み込みする前の記録の可能性があります。チャット欄は開いていません。",
    UILanguage.EN: "AzerLator: This message was not found. It may be from before the UI was reloaded. "
                   "The chat box was not opened.",
}
OPEN_UNAVAILABLE = "AzerLator：这条消息没有可以打开的聊天框。"


class OpenCommandTests(AddonCase):
    def chat(self, event, sender, line=101, zone=None, index=None, account=None, discord=None):
        self.lua.eval(b"addChat")(1, event.encode(), b"hi", sender.encode(), line, zone, index, None, None, account,
                                   discord)

    def run_open(self, sequence, sender, kind, session=None, lua=None):
        lua = lua or self.lua
        session = self.update(lua).tab.session if session is None else session
        command = f"open {session:016x} {sequence} {zlib.adler32(sender.encode()):08x} {kind}"
        lua.eval(b"SlashCmdList.AZERLATOR")(command.encode())

    def calls(self, name, lua=None):
        return [value.decode() for value in (lua or self.lua).eval(name.encode()).values()]

    def opened(self):
        self.lua.eval(b"runTimers")()
        return [self.calls(name) for name in ("tellCalls", "bnetTellCalls", "openChatCalls")]

    def test_open_command_whispers_the_sender_on_the_next_frame(self):
        self.chat("CHAT_MSG_WHISPER", "Éowyn-Area52")
        self.run_open(1, "Éowyn-Area52", "name")
        self.assertEqual(self.calls("tellCalls"), [])
        self.assertEqual(self.opened(), [["Éowyn-Area52"], [], []])
        self.assertIsNone(self.lua.eval(b"openedCategory"))

    def test_check_matches_for_chinese_names(self):
        self.chat("CHAT_MSG_SAY", "小明-燃烧之刃")
        self.run_open(1, "小明-燃烧之刃", "name")
        self.assertEqual(self.opened(), [["小明-燃烧之刃"], [], []])

    def test_battle_net_friends_get_a_battle_net_whisper(self):
        self.lua.execute(b"friendAccounts[7] = true")
        for line, account, expected in ((101, 7, "|Kq7|k"), (102, 8, "Display-8"), (103, None, "|Kq9|k")):
            sender = f"|Kq{account or 9}|k"
            self.chat("CHAT_MSG_BN_WHISPER", sender, line, account=account)
            self.run_open(line - 100, sender, "name")
            with self.subTest(account=account):
                self.assertEqual(self.opened()[1][-1], expected)
        self.assertEqual(self.calls("tellCalls"), [])

    def test_outgoing_whispers_open_a_whisper_to_the_recipient(self):
        self.lua.execute(b"friendAccounts[7] = true")
        self.chat("CHAT_MSG_WHISPER_INFORM", "Jaina-Realm", 101)
        self.chat("CHAT_MSG_BN_WHISPER_INFORM", "|Kq7|k", 102, account=7)
        self.run_open(1, "Jaina-Realm", "name")
        self.run_open(2, "|Kq7|k", "name")
        self.assertEqual(self.opened(), [["Jaina-Realm"], ["|Kq7|k"], []])

    def test_friends_with_the_same_tag_name_are_told_apart(self):
        self.lua.execute(b"friendAccounts[7], friendAccounts[8] = true, true")
        self.lua.execute(b"battleTags[7], battleTags[8] = 'Moon#1111', 'Moon#2222'")
        for line, account in ((101, 7), (102, 8)):
            self.chat("CHAT_MSG_BN_WHISPER", f"|Kq{account}|k", line, account=account)
        self.run_open(2, "Moon", "name")
        self.run_open(1, "Moon", "name")
        self.assertEqual(self.opened(), [[], ["|Kq8|k", "|Kq7|k"], []])

    def test_restricted_account_is_not_used(self):
        self.chat("CHAT_MSG_BN_WHISPER", "|Kq7|k", account=self.lua.eval(b"SECRET"))
        self.run_open(1, "|Kq7|k", "name")
        self.assertEqual(self.opened()[1], ["|Kq7|k"])

    def test_numbered_channels_open_by_local_index_only_while_joined(self):
        self.chat("CHAT_MSG_CHANNEL", "Seller", zone=2, index=2)
        self.run_open(1, "Seller", "channel")
        self.assertEqual(self.opened(), [[], [], []])
        self.lua.execute(b"joinedChannels[2] = 2")
        self.run_open(1, "Seller", "channel")
        self.assertEqual(self.opened(), [[], [], ["/2"]])

    def test_group_channels_open_by_type(self):
        types = ("PARTY", "RAID", "INSTANCE_CHAT", "GUILD", "OFFICER")
        for number, name in enumerate(types, 1):
            self.chat(f"CHAT_MSG_{name}", "Healer", 100 + number)
            self.run_open(number, "Healer", "channel")
        self.assertEqual(self.opened(), [[], [], [f"/{name}" for name in types]])

    def test_discord_senders_are_never_whispered_in_the_game(self):
        self.chat("CHAT_MSG_GUILD_DISCORD", "Moon", 101)
        self.chat("CHAT_MSG_GUILD", "Moon", 102, discord=99)
        self.chat("CHAT_MSG_GUILD", "Moon", 103, discord=0)
        for number, tells in ((1, []), (2, []), (3, ["Moon"])):
            with self.subTest(number=number):
                self.run_open(number, "Moon", "name")
                self.assertEqual(self.opened(), [tells, [], []])
        for number in (1, 2):
            self.run_open(number, "Moon", "channel")
        self.assertEqual(self.opened()[2], ["/GUILD_DISCORD", "/GUILD"])

    def test_battle_net_community_names_get_a_battle_net_whisper(self):
        self.lua.execute(b"friendAccounts[7] = true")
        self.chat("CHAT_MSG_COMMUNITIES_CHANNEL", "|Kq7|k", 101, account=7)
        self.chat("CHAT_MSG_COMMUNITIES_CHANNEL", "Moon", 102, account=0)
        self.run_open(1, "|Kq7|k", "name")
        self.run_open(2, "Moon", "name")
        self.assertEqual(self.opened(), [["Moon"], ["|Kq7|k"], []])

    def test_channels_without_a_chat_box_say_so(self):
        self.chat("CHAT_MSG_SAY", "Walker")
        self.run_open(1, "Walker", "channel")
        self.assertEqual(self.opened(), [[], [], []])
        self.assertEqual(self.calls("printedLines")[-1], OPEN_UNAVAILABLE)

    def test_stale_session_unknown_sequence_and_wrong_check_open_nothing(self):
        self.chat("CHAT_MSG_WHISPER", "Friend")
        session = self.update().tab.session
        for sequence, sender, stale in ((1, "Friend", session + 1), (2, "Friend", session), (1, "Stranger", session)):
            with self.subTest(sequence=sequence, sender=sender):
                self.lua.execute(b"printedLines = {}")
                self.run_open(sequence, sender, "name", stale)
                self.assertEqual(self.opened(), [[], [], []])
                self.assertEqual(self.calls("printedLines"), [OPEN_MISSING[UILanguage.ZH_HANS]])

    def test_refusal_follows_the_language_file(self):
        for language, expected in OPEN_MISSING.items():
            with self.subTest(language=language.value):
                lua = self.start(b"", language_file_content(language))
                self.run_open(1, "Nobody", "name", lua=lua)
                self.assertEqual(self.calls("printedLines", lua)[-1], expected)

    def test_older_clients_use_the_global_chat_functions(self):
        self.lua.execute(b"ChatFrameUtil = nil function ChatFrame_SendTell(name) table.insert(tellCalls, name) end")
        self.chat("CHAT_MSG_WHISPER", "Friend")
        self.run_open(1, "Friend", "name")
        self.assertEqual(self.opened(), [["Friend"], [], []])

    def test_the_latest_512_messages_of_each_channel_can_be_opened(self):
        self.chat("CHAT_MSG_GUILD", "Healer")
        for number in range(1, 514):
            self.chat("CHAT_MSG_SAY", "Walker", 1000 + number)
        self.run_open(2, "Walker", "name")
        self.assertEqual(self.opened()[0], [])
        self.run_open(3, "Walker", "name")
        self.run_open(1, "Healer", "name")
        self.assertEqual(self.opened()[0], ["Walker", "Healer"])

    def test_chat_box_holding_exactly_the_command_is_reported(self):
        command = "/azerlator open 6553f10000000007 42 1a2b3c4d name"
        for typed, state in ((command, InputState.OPEN_COMMAND), (f"hi{command}", InputState.CHAT_TEXT),
                             (f"{command} hi", InputState.CHAT_TEXT), ("/azerlator", InputState.CHAT_TEXT)):
            with self.subTest(typed=typed):
                self.lua.execute(f'chatEditBox.text = "{typed}" keyboardFocus = chatEditBox'.encode())
                self.assertIs(self.update().input_state, state)
