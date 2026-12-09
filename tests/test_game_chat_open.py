import unittest
from unittest.mock import patch

from azerlator.chat_source import InputState, MessageOrigin
from azerlator.game_chat_open import (
    ClipboardBusy,
    OpenOutcome,
    WindowsClipboard,
    open_chat_in_game,
    open_command,
    supports_open,
)
from azerlator.overlay_mouse import LinkKind

NONE, EMPTY, TEXT, OTHER = InputState.NONE, InputState.CHAT_EMPTY, InputState.CHAT_TEXT, InputState.OTHER
READY = InputState.OPEN_COMMAND
COMMAND = "/azerlator open 6553f10000000007 42 1a2b3c4d name"


class FakeClipboard:
    def __init__(self, text=None, *, refuse=False):
        self.text = text
        self.busy = False
        self.refuse = refuse

    def read_text(self):
        if self.busy:
            self.busy = False
            raise ClipboardBusy
        return self.text

    def write_text(self, text):
        if not self.refuse:
            self.text = text
        return not self.refuse

    def clear(self):
        self.text = None
        return True


class FakeGame:
    def __init__(self, states, clipboard, *, window=7, front=True, foreground=(), modifiers=(), keys=False):
        self.keys = keys
        self.states = list(states)
        self.clipboard = clipboard
        self.window = window
        self.front = front
        self.foreground = list(foreground)
        self.modifiers = list(modifiers)
        self.presses = []
        self.pasted = []
        self.copied_while_pasting = None

    def find(self):
        return self.window

    def bring_to_front(self, window, timeout):
        return self.front

    def is_foreground(self, window):
        return self.foreground.pop(0) if self.foreground else True

    def keys_held(self):
        return self.keys

    def modifiers_held(self):
        return self.modifiers.pop(0) if self.modifiers else False

    def read_input_state(self, window, timeout):
        return self.states.pop(0) if len(self.states) > 1 else (self.states[0] if self.states else None)

    def press_enter(self):
        self.presses.append("enter")

    def press_escape(self):
        self.presses.append("escape")

    def press_paste(self):
        self.presses.append("paste")
        self.pasted.append(self.clipboard.text)
        if self.copied_while_pasting is not None:
            self.clipboard.text = self.copied_while_pasting


class OpenChatInGameTests(unittest.TestCase):
    def open(self, states, *, kept="English reply", refuse=False, copied=None, **game):
        self.clipboard = FakeClipboard(kept, refuse=refuse)
        self.game = FakeGame(states, self.clipboard, **game)
        self.game.copied_while_pasting = copied
        return open_chat_in_game(self.game, self.clipboard, COMMAND, state_timeout=0.05)

    def test_opens_from_closed_chat(self):
        self.assertIs(self.open([NONE, EMPTY, READY]), OpenOutcome.OPENED)
        self.assertEqual(self.game.presses, ["enter", "paste", "enter"])
        self.assertEqual(self.game.pasted, [COMMAND])
        self.assertEqual(self.clipboard.text, "English reply")

    def test_opens_from_empty_chat_without_extra_enter(self):
        self.assertIs(self.open([EMPTY, READY]), OpenOutcome.OPENED)
        self.assertEqual(self.game.presses, ["paste", "enter"])

    def test_clears_half_written_text_with_escape_first(self):
        self.assertIs(self.open([TEXT, NONE, EMPTY, READY]), OpenOutcome.OPENED)
        self.assertEqual(self.game.presses, ["escape", "enter", "paste", "enter"])

    def test_gives_up_when_escape_does_not_clear(self):
        self.assertIs(self.open([TEXT]), OpenOutcome.CHAT_NOT_CLEARED)
        self.assertEqual(self.game.presses, ["escape"])

    def test_gives_up_when_the_chat_box_does_not_open(self):
        self.assertIs(self.open([NONE]), OpenOutcome.CHAT_NOT_OPENED)
        self.assertEqual(self.game.presses, ["enter"])

    def test_nothing_is_pressed_without_a_known_chat_state_or_window(self):
        cases = (([OTHER], {}, OpenOutcome.OTHER_INPUT), ([], {}, OpenOutcome.STATE_UNKNOWN),
                 ([EMPTY], {"keys": True}, OpenOutcome.KEYS_HELD),
                 ([EMPTY], {"window": None}, OpenOutcome.NO_GAME_WINDOW),
                 ([EMPTY], {"front": False}, OpenOutcome.FOREGROUND_FAILED))
        for states, game, outcome in cases:
            with self.subTest(outcome=outcome.name):
                self.assertIs(self.open(states, **game), outcome)
                self.assertEqual(self.game.presses, [])
                self.assertEqual(self.clipboard.text, "English reply")

    def test_stops_when_paste_never_shows_up(self):
        self.assertIs(self.open([EMPTY]), OpenOutcome.PASTE_NOT_SEEN)
        self.assertEqual(self.game.presses, ["paste"])

    def test_a_frozen_game_can_only_paste_the_command_later(self):
        for states in ([EMPTY], [EMPTY, TEXT], [EMPTY, NONE], [EMPTY, OTHER], [EMPTY, None]):
            for kept in ("Old secret", None):
                with self.subTest(states=states, kept=kept):
                    self.assertIs(self.open(states, kept=kept), OpenOutcome.PASTE_NOT_SEEN)
                    self.assertEqual(self.clipboard.text, COMMAND)

    def test_a_second_click_while_the_game_is_frozen_does_not_bring_the_old_text_back(self):
        self.open([EMPTY], kept="Old secret")
        for states, outcome in (([EMPTY], OpenOutcome.PASTE_NOT_SEEN), ([EMPTY, READY], OpenOutcome.OPENED)):
            self.game.states = states
            self.assertIs(open_chat_in_game(self.game, self.clipboard, COMMAND + "x", state_timeout=0.05), outcome)
            self.assertIn(self.clipboard.text, (COMMAND, COMMAND + "x"))

    def test_an_error_while_waiting_for_the_paste_leaves_the_command(self):
        with patch("azerlator.game_chat_open.wait_for_state", side_effect=OSError), self.assertRaises(OSError):
            self.open([EMPTY])
        self.assertEqual((self.game.presses, self.clipboard.text), (["paste"], COMMAND))

    def test_text_copied_while_the_game_is_frozen_is_kept(self):
        self.assertIs(self.open([EMPTY], copied="Copied just now"), OpenOutcome.PASTE_NOT_SEEN)
        self.assertEqual(self.clipboard.text, "Copied just now")

    def test_does_not_press_enter_when_typed_text_got_into_the_command(self):
        self.assertIs(self.open([EMPTY, TEXT]), OpenOutcome.PASTE_NOT_SEEN)
        self.assertEqual(self.game.presses, ["paste"])

    def test_a_command_left_in_the_chat_box_is_cleared_first(self):
        self.assertIs(self.open([READY, NONE, EMPTY, READY]), OpenOutcome.OPENED)
        self.assertEqual(self.game.presses, ["escape", "enter", "paste", "enter"])

    def test_does_not_paste_when_clipboard_refuses(self):
        self.assertIs(self.open([NONE, EMPTY], refuse=True), OpenOutcome.CLIPBOARD_FAILED)
        self.assertEqual(self.game.presses, ["enter"])

    def test_clipboard_that_cannot_be_read_is_not_replaced(self):
        clipboard = FakeClipboard("English reply")
        clipboard.busy = True
        game = FakeGame([EMPTY, READY], clipboard)
        self.assertIs(open_chat_in_game(game, clipboard, COMMAND, state_timeout=0.05), OpenOutcome.CLIPBOARD_FAILED)
        self.assertEqual((game.presses, clipboard.text), ([], "English reply"))

    def test_restores_clipboard_only_if_it_still_holds_the_command(self):
        self.assertIs(self.open([EMPTY, READY], copied="Copied just now"), OpenOutcome.OPENED)
        self.assertEqual(self.clipboard.text, "Copied just now")

    def test_empty_clipboard_is_cleared_afterwards(self):
        self.assertIs(self.open([EMPTY, READY], kept=None), OpenOutcome.OPENED)
        self.assertIsNone(self.clipboard.text)

    def test_checks_foreground_and_modifiers_before_every_key(self):
        full = ["escape", "enter", "paste", "enter"]
        for pressed in range(4):
            for blocked in ({"foreground": [True] * pressed + [False]}, {"modifiers": [False] * pressed + [True]}):
                with self.subTest(pressed=pressed, blocked=list(blocked)):
                    self.assertIs(self.open([TEXT, NONE, EMPTY, READY], **blocked), OpenOutcome.FOREGROUND_FAILED)
                    self.assertEqual(self.game.presses, full[:pressed])
                    self.assertEqual(self.clipboard.text, "English reply")


class OpenCommandTests(unittest.TestCase):
    def test_open_command_format(self):
        self.assertEqual(open_command(MessageOrigin(0x6553F10000000007, 42, 0x1A2B3C4D), LinkKind.CHANNEL),
                         "/azerlator open 6553f10000000007 42 1a2b3c4d channel")
        self.assertEqual(open_command(MessageOrigin(11, 5, 7), LinkKind.NAME),
                         "/azerlator open 000000000000000b 5 00000007 name")

    def test_supports_open_needs_the_program_version(self):
        with patch("azerlator.game_chat_open.__version__", "0.6.0"):
            self.assertEqual([supports_open(version) for version in (None, (0, 0, 0), (0, 5, 9), (0, 6, 0), (0, 7, 1))],
                             [False, False, False, True, True])


class WindowsClipboardTests(unittest.TestCase):
    def setUp(self):
        self.clipboard = WindowsClipboard()
        kept = self.clipboard.read_text()
        self.addCleanup(lambda: self.clipboard.clear() if kept is None else self.clipboard.write_text(kept))

    def test_round_trip_keeps_unicode_text(self):
        for text in ("AzerLator 测试 Éowyn", "", "emoji 🎮"):
            with self.subTest(text=text):
                self.assertTrue(self.clipboard.write_text(text))
                self.assertEqual(self.clipboard.read_text(), text)

    def test_busy_clipboard_is_told_apart_from_an_empty_one(self):
        with patch.object(self.clipboard, "_open", return_value=0):
            with self.assertRaises(ClipboardBusy):
                self.clipboard.read_text()
            self.assertFalse(self.clipboard.write_text("AzerLator"))

    def test_text_is_kept_out_of_the_clipboard_history(self):
        self.assertTrue(self.clipboard.write_text("AzerLator"))
        self.assertTrue(self.clipboard.hidden_from_history())

    def test_cleared_clipboard_has_no_text(self):
        self.clipboard.write_text("AzerLator")
        self.assertTrue(self.clipboard.clear())
        self.assertIsNone(self.clipboard.read_text())
