import unittest
from time import monotonic
from unittest.mock import patch

from azerlator.chat_source import ChatSnapshot, ChatTab, InputState
from azerlator.game_paste import (
    MAX_CHAT_LENGTH,
    PasteOutcome,
    WindowsGameWindow,
    paste_into_game,
    prepare_reply_text,
)
from azerlator.wow_capture import BlockReading, Corner

NONE, EMPTY, TEXT, OTHER = InputState.NONE, InputState.CHAT_EMPTY, InputState.CHAT_TEXT, InputState.OTHER


class FakeGame:
    def __init__(self, states=(), *, window=7, front=True, foreground=(), modifiers=()):
        self.window = window
        self.front = front
        self.states = list(states)
        self.foreground = list(foreground)
        self.modifiers = list(modifiers)
        self.calls = []

    def find(self):
        self.calls.append("find")
        return self.window

    def bring_to_front(self, window, timeout):
        self.calls.append("front")
        return self.front

    def is_foreground(self, window):
        return self.foreground.pop(0) if self.foreground else True

    def modifiers_held(self):
        return self.modifiers.pop(0) if self.modifiers else False

    def read_input_state(self, window, timeout):
        self.calls.append("read")
        return self.states.pop(0) if len(self.states) > 1 else (self.states[0] if self.states else None)

    def press_enter(self):
        self.calls.append("enter")

    def press_paste(self):
        self.calls.append("paste")


def paste(game, auto_paste=True):
    return paste_into_game(game, auto_paste, state_timeout=0.05)


class PrepareTests(unittest.TestCase):
    def test_prepare_reply_text_joins_lines(self):
        self.assertEqual(prepare_reply_text("  Need\n one\t healer  "), "Need one healer")
        self.assertEqual(prepare_reply_text(" \n "), "")
        self.assertEqual(MAX_CHAT_LENGTH, 255)


class PasteIntoGameTests(unittest.TestCase):
    def test_closed_chat_presses_enter_then_paste(self):
        game = FakeGame([NONE, EMPTY])
        self.assertIs(paste(game), PasteOutcome.PASTED)
        self.assertEqual(game.calls, ["find", "front", "read", "enter", "read", "paste"])

    def test_closed_chat_waits_for_the_box_to_open(self):
        game = FakeGame([NONE, NONE, NONE, EMPTY])
        self.assertIs(paste(game), PasteOutcome.PASTED)
        self.assertEqual(game.calls.count("enter"), 1)
        self.assertEqual(game.calls[-1], "paste")

    def test_empty_chat_pastes_without_enter(self):
        game = FakeGame([EMPTY])
        self.assertIs(paste(game), PasteOutcome.PASTED)
        self.assertEqual(game.calls, ["find", "front", "read", "paste"])

    def test_chat_with_text_presses_nothing(self):
        for state in (TEXT, InputState.OPEN_COMMAND):
            self.assert_no_keys(FakeGame([state]), PasteOutcome.CHAT_HAS_TEXT)

    def test_other_input_presses_nothing(self):
        self.assert_no_keys(FakeGame([OTHER]), PasteOutcome.OTHER_INPUT)

    def test_unknown_state_presses_nothing(self):
        self.assert_no_keys(FakeGame([]), PasteOutcome.STATE_UNKNOWN)

    def test_chat_not_opened_skips_paste(self):
        game = FakeGame([NONE])
        self.assertIs(paste(game), PasteOutcome.CHAT_NOT_OPENED)
        self.assertEqual(game.calls.count("enter"), 1)
        self.assertNotIn("paste", game.calls)

    def test_no_window_and_front_failure(self):
        self.assert_no_keys(FakeGame([NONE], window=None), PasteOutcome.NO_GAME_WINDOW)
        game = FakeGame([NONE], front=False)
        self.assert_no_keys(game, PasteOutcome.FOREGROUND_FAILED)
        self.assertNotIn("read", game.calls)

    def test_auto_paste_off_only_brings_game_front(self):
        game = FakeGame([NONE])
        self.assertIs(paste(game, auto_paste=False), PasteOutcome.AUTO_PASTE_OFF)
        self.assertEqual(game.calls, ["find", "front"])

    def test_lost_foreground_or_held_modifier_stops(self):
        cases = (
            (FakeGame([NONE, EMPTY], foreground=[False]), "enter"),
            (FakeGame([NONE, EMPTY], modifiers=[True]), "enter"),
            (FakeGame([EMPTY], foreground=[False]), "paste"),
            (FakeGame([EMPTY], modifiers=[True]), "paste"),
            (FakeGame([NONE, EMPTY], foreground=[True, False]), "paste"),
            (FakeGame([NONE, EMPTY], modifiers=[False, True]), "paste"),
        )
        for game, missing in cases:
            with self.subTest(calls=game.foreground or game.modifiers, missing=missing):
                self.assertIs(paste(game), PasteOutcome.FOREGROUND_FAILED)
                self.assertNotIn(missing, game.calls)
                self.assertNotIn("paste", game.calls)

    def test_at_most_one_enter_and_one_paste(self):
        sequences = ([NONE, EMPTY], [EMPTY], [NONE], [TEXT], [OTHER], [], [NONE, NONE, EMPTY], [NONE, TEXT])
        for states in sequences:
            for auto_paste in (True, False):
                game = FakeGame(states)
                paste(game, auto_paste)
                with self.subTest(states=states, auto_paste=auto_paste):
                    self.assertLessEqual(game.calls.count("enter"), 1)
                    self.assertLessEqual(game.calls.count("paste"), 1)
                    if "paste" in game.calls and "enter" in game.calls:
                        self.assertLess(game.calls.index("enter"), game.calls.index("paste"))

    def assert_no_keys(self, game, outcome):
        self.assertIs(paste(game), outcome)
        self.assertNotIn("enter", game.calls)
        self.assertNotIn("paste", game.calls)


class FakeCapture:
    def __init__(self, readings):
        self.readings = list(readings)

    def read_block(self, prefer):
        return self.readings.pop(0) if len(self.readings) > 1 else self.readings[0]


def reading(status, state=None):
    snapshot = ChatSnapshot(ChatTab(1, 1, 1), 0, 0, (), state) if status == "ok" else None
    return BlockReading(status, snapshot, Corner.BOTTOM_RIGHT if status == "ok" else None, ())


class KeyTests(unittest.TestCase):
    def test_escape_is_pressed_and_released(self):
        game = WindowsGameWindow()
        with patch.object(game, "_send_input") as send:
            game.press_escape()
        count, events, _size = send.call_args.args
        self.assertEqual([(event.value.keyboard.vk, event.value.keyboard.scan, event.value.keyboard.flags)
                          for event in events], [(0x1B, 0x01, 0), (0x1B, 0x01, 2)])
        self.assertEqual(count, 2)


class HeldKeyTests(unittest.TestCase):
    def test_typing_keys_and_modifiers_count_but_mouse_buttons_do_not(self):
        game = WindowsGameWindow()
        for key, held in ((0x57, True), (0x20, True), (0x10, True), (0x01, False), (0x02, False), (None, False)):
            with self.subTest(key=key), patch.object(game, "_key_state", side_effect=lambda code, key=key: -0x8000 if code == key else 0):
                self.assertIs(game.keys_held(), held)


class ReadInputStateTests(unittest.TestCase):
    def game(self, *readings):
        return WindowsGameWindow(capture=FakeCapture(readings))

    def test_reads_state_from_a_fresh_block(self):
        game = self.game(reading("background"), reading("missing"), reading("ok", EMPTY))
        self.assertIs(game.read_input_state(7, 0.5), EMPTY)

    def test_old_plugin_or_unknown_state_is_none(self):
        self.assertIsNone(self.game(reading("legacy")).read_input_state(7, 0.5))
        started = monotonic()
        self.assertIsNone(self.game(reading("newer")).read_input_state(7, 5))
        self.assertLess(monotonic() - started, 1)
        self.assertIsNone(self.game(reading("ok", None)).read_input_state(7, 0.5))

    def test_times_out_without_a_block(self):
        self.assertIsNone(self.game(reading("missing")).read_input_state(7, 0.05))
