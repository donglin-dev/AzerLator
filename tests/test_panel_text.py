import unittest

from azerlator import interface_text
from azerlator.chat_source import CHANNELS
from azerlator.game_chat_open import OpenOutcome
from azerlator.game_paste import PasteOutcome
from azerlator.languages import UILanguage
from azerlator.panel_chat_open import open_message
from azerlator.panel_header import view_name
from azerlator.panel_reply_page import paste_message
from azerlator.panel_state import View
from azerlator.panel_text import channel_label, text


class PanelTextTests(unittest.TestCase):
    def tearDown(self):
        interface_text.use(UILanguage.ZH_HANS)

    def test_paste_messages_follow_the_design(self):
        self.assertEqual({outcome: paste_message(outcome) for outcome in PasteOutcome}, {
            PasteOutcome.PASTED: "已粘贴到游戏聊天框，按回车发送",
            PasteOutcome.TOO_LONG: "英文超过 255 个字符，游戏会截断，请删短后再复制",
            PasteOutcome.NO_GAME_WINDOW: "已复制英文，未找到游戏窗口",
            PasteOutcome.FOREGROUND_FAILED: "已复制英文，请切回游戏后按回车、Ctrl+V",
            PasteOutcome.AUTO_PASTE_OFF: "已复制英文，请回到游戏按回车后 Ctrl+V 粘贴",
            PasteOutcome.CHAT_HAS_TEXT: "游戏聊天框里已有文字，英文已复制，可按 Ctrl+V 粘贴",
            PasteOutcome.OTHER_INPUT: "游戏里有其他输入框在输入，英文已复制",
            PasteOutcome.STATE_UNKNOWN: "已复制英文，请按回车后 Ctrl+V 粘贴",
            PasteOutcome.CHAT_NOT_OPENED: "未能打开聊天框，请手动按回车后 Ctrl+V",
        })

    def test_paste_messages_exist_in_every_language(self):
        for language in UILanguage:
            interface_text.use(language)
            for outcome in PasteOutcome:
                with self.subTest(language=language.value, outcome=outcome.name):
                    self.assertTrue(paste_message(outcome))
            self.assertIn("255", paste_message(PasteOutcome.TOO_LONG))

    def test_open_messages_exist_in_every_language(self):
        self.assertIsNone(open_message(OpenOutcome.OPENED))
        for language in UILanguage:
            interface_text.use(language)
            for outcome in set(OpenOutcome) - {OpenOutcome.OPENED}:
                with self.subTest(language=language.value, outcome=outcome.name):
                    self.assertTrue(open_message(outcome))
            self.assertIn(text.GAME_CHAT_SWITCH_LABEL, text.OPEN_SWITCH_OFF)
            self.assertIn(text.VIEW_REPLY, text.OPEN_SWITCH_OFF)

    def test_every_channel_has_a_label_in_every_language(self):
        self.assertEqual(channel_label("party"), "小队")
        for language in UILanguage:
            interface_text.use(language)
            for channel in CHANNELS:
                with self.subTest(language=language.value, channel=channel):
                    self.assertTrue(channel_label(channel))
        self.assertEqual(channel_label("raid_warning"), "Raid Warning")

    def test_view_names_follow_the_interface_language(self):
        self.assertEqual([view_name(view) for view in View], ["实时翻译", "写英文回复", "设置"])
        interface_text.use(UILanguage.JA)
        self.assertEqual([view_name(view) for view in View], ["リアルタイム翻訳", "英語で返信", "設定"])
        interface_text.use(UILanguage.EN)
        self.assertEqual([view_name(view) for view in View], ["Live", "Reply", "Settings"])


if __name__ == "__main__":
    unittest.main()
