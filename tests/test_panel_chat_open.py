from threading import Event
from unittest.mock import patch

from test_game_chat_open import FakeClipboard, FakeGame
from test_panel_mouse import MousePanelCase

from azerlator import __version__
from azerlator.chat_source import InputState, MessageOrigin
from azerlator.game_chat_open import OpenOutcome
from azerlator.overlay_mouse import LinkClicked, LinkKind
from azerlator.panel_chat_open import open_message
from azerlator.panel_state import TranslationRow

EMPTY, READY = InputState.CHAT_EMPTY, InputState.OPEN_COMMAND
ORIGIN = MessageOrigin(11, 5, 0x1A2B3C4D)
SWITCH_OFF = "在「写英文回复」页打开「自动操作游戏聊天框」后，点名字或频道可以打开游戏聊天框"


class ChatOpeningTests(MousePanelCase):
    def setUp(self):
        super().setUp()
        self.clipboard = FakeClipboard("English reply")
        self.game = FakeGame([EMPTY, READY], self.clipboard)
        self.open_with_mouse(TranslationRow(1, "party", "Alpha", "收到。", None, None, None, ORIGIN),
                             TranslationRow(2, "say", "Beta", "好。", None, None, None, ORIGIN),
                             TranslationRow(3, "say", "Old", "好。", None, None),
                             game_window_factory=lambda: self.game, clipboard_factory=lambda: self.clipboard)
        self.version = tuple(int(part) for part in __version__.split("."))
        self.enterContext(patch.object(self.panel.settings_page, "_addon_version_seen", self.version))

    def click(self, order=1, kind=LinkKind.NAME):
        self.panel.chat_opening.request(LinkClicked(order, kind))

    def turn_on(self):
        self.panel.reply_page.paste_switch.invoke()

    def finish(self):
        self.wait_until(lambda: self.panel.chat_opening.job is None)

    def wait_for_status(self, text):
        self.wait_until(lambda: self.panel._status.get() == text)

    def test_click_with_switch_off_only_shows_where_the_switch_is(self):
        self.click()
        self.wait_for_status(SWITCH_OFF)
        self.assertEqual(self.game.presses, [])
        self.assertIsNone(self.panel.chat_opening.job)

    def test_click_runs_the_open_flow_with_the_row_origin(self):
        self.turn_on()
        for kind in (LinkKind.NAME, LinkKind.CHANNEL):
            self.game.states = [EMPTY, READY]
            self.click(1, kind)
            self.finish()
        self.assertEqual(self.game.pasted, ["/azerlator open 000000000000000b 5 1a2b3c4d name",
                                            "/azerlator open 000000000000000b 5 1a2b3c4d channel"])
        self.settle(0.3)
        self.assertEqual(self.panel._status.get(), "")
        self.assertEqual(self.clipboard.text, "English reply")

    def hold_game(self):
        gate = Event()
        self.addCleanup(gate.set)
        read = self.game.read_input_state

        def held(window, timeout):
            gate.wait(5)
            return read(window, timeout)

        self.game.read_input_state = held
        return gate

    def test_click_while_a_previous_open_is_running_is_ignored(self):
        self.turn_on()
        gate = self.hold_game()
        self.click()
        self.click(2)
        gate.set()
        self.finish()
        self.assertEqual(self.game.presses, ["paste", "enter"])

    def test_click_while_a_reply_is_being_pasted_is_ignored(self):
        self.turn_on()
        with patch.object(self.panel.reply_page, "paste_job", self.panel.reply_page.paste_executor.submit(int)), \
                patch.object(self.panel.reply_page, "collect_paste"):
            self.click()
        self.assertIsNone(self.panel.chat_opening.job)

    def test_copying_a_reply_while_an_open_is_running_only_copies(self):
        self.turn_on()
        gate = self.hold_game()
        self.click()
        with patch.object(type(self.panel.state), "copy_text", "I'll kick."):
            self.panel.reply_page._copy_reply()
        self.assertIsNone(self.panel.reply_page.paste_job)
        self.assertEqual(self.root.clipboard_get(), "I'll kick.")
        gate.set()
        self.finish()

    def test_old_color_block_gets_an_update_hint(self):
        self.turn_on()
        for version in ((0, 6, 0), (0, 0, 0), None):
            self.panel._notice = ("", 0)
            self.wait_for_status("")
            with patch.object(self.panel.settings_page, "_addon_version_seen", version):
                self.click()
                self.wait_for_status("游戏里的色块版本较旧，请在主窗口更新色块后再点名字")
        self.assertEqual(self.game.presses, [])

    def test_row_without_origin_says_so(self):
        self.turn_on()
        self.click(3)
        self.wait_for_status("这一行不能打开游戏聊天框")

    def test_failure_outcomes_are_shown_on_the_live_page(self):
        self.turn_on()
        self.game.states = [InputState.OTHER]
        self.click()
        self.wait_for_status(open_message(OpenOutcome.OTHER_INPUT))

    def test_unexpected_errors_are_reported_and_do_not_block_later_clicks(self):
        self.turn_on()
        with patch.object(self.game, "find", side_effect=RuntimeError), self.assertLogs("azerlator.panel", "ERROR"):
            self.click()
            self.finish()
        self.wait_for_status(open_message(OpenOutcome.FOREGROUND_FAILED))
        self.click()
        self.finish()
        self.assertEqual(self.game.presses, ["paste", "enter"])

    def test_clicks_that_lead_nowhere_are_ignored(self):
        self.turn_on()
        self.click(2, LinkKind.CHANNEL)
        self.click(99)
        self.assertIsNone(self.panel.chat_opening.job)
        self.assertEqual(self.panel._notice[0], "")
