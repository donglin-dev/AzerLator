from threading import Event
from time import monotonic
from tkinter import ttk
from unittest.mock import patch

from panel_case import PanelCase

from azerlator.game_paste import PasteOutcome
from azerlator.panel_reply_page import paste_message
from azerlator.panel_state import View


class PanelReplyPageTests(PanelCase):
    def test_reply_page_follows_the_design(self):
        reply = self.panel._pages[View.REPLY]
        self.assertEqual([label.cget("text") for label in self.headings(reply)], ["草稿", "英文预览"])
        self.assertEqual(self.panel.reply_page.preview.pack_info()["side"], "right")
        self.assertEqual(self.panel.reply_page.copy.pack_info()["side"], "right")
        self.assertIn("复制后到游戏聊天框粘贴", self.texts(self.panel.reply_page.copy.master.winfo_children()))
        self.assertEqual((int(self.panel.reply_page.draft.cget("height")), int(self.panel.reply_page.reply_text.cget("height"))), (4, 4))

    def test_reply_page_points_to_system_voice_typing(self):
        actions = self.panel.reply_page.preview.master
        self.assertEqual(self.texts(actions.winfo_children()), ["语音输入：点一下草稿框，再按 Win + H"])

    def use_game(self, outcome=PasteOutcome.PASTED):
        self.games = []
        self.pastes = []
        self.paste_outcome = outcome

        def make_game():
            game = object()
            self.games.append(game)
            return game

        def paste(game, auto_paste):
            self.pastes.append((game, auto_paste))
            return self.paste_outcome

        self.enterContext(patch("azerlator.panel_reply_page.paste_into_game", side_effect=paste))
        self.panel.reply_page.game_window_factory = make_game
        self.panel.reply_page.paste_switch.invoke()

    def preview_reply(self, draft="我来打断。", english="I'll kick."):
        self.translations[draft] = english
        if self.panel.state.view != View.REPLY:
            self.panel.header.tabs.select(1)
            self.wait_until(lambda: self.panel.state.view == View.REPLY)
        self.panel.reply_page.draft.delete("1.0", "end")
        self.panel.reply_page.draft.insert("1.0", draft)
        self.wait_until(lambda: self.panel.state.reply_draft == draft)
        self.panel.reply_page.preview.invoke()
        self.wait_until(lambda: self.reply_box() == english)

    def reply_box(self):
        return self.panel.reply_page.reply_text.get("1.0", "end-1c")

    def edit_reply(self, text):
        box = self.panel.reply_page.reply_text
        box.delete("1.0", "end")
        box.insert("1.0", text)
        self.root.update()

    def copy_and_wait(self):
        count = len(self.pastes)
        self.panel.reply_page.copy.invoke()
        self.wait_until(lambda: len(self.pastes) > count and self.panel.reply_page.paste_job is None)

    def test_english_box_is_editable_and_copied(self):
        self.use_game()
        self.preview_reply()
        self.assertEqual(str(self.panel.reply_page.reply_text.cget("state")), "normal")
        self.edit_reply("  I'll  kick\n the caster  ")
        self.copy_and_wait()
        self.assertEqual(self.root.clipboard_get(), "I'll kick the caster")
        self.assertEqual(self.pastes[0][1], True)

    def test_reply_hides_term_explanation(self):
        self.explanations["我来打断。"] = "kick：打断施法"
        self.preview_reply()
        self.assertEqual(self.reply_box(), "I'll kick.")
        self.assertNotIn("kick：打断施法", self.texts(self.descendants(self.panel._pages[View.REPLY])))

    def test_new_preview_replaces_edited_english(self):
        self.preview_reply()
        self.edit_reply("Edited by hand")
        self.assertEqual(self.panel.state.copy_text, "Edited by hand")
        self.preview_reply("我去拉怪。", "I'll pull.")
        self.assertEqual(self.panel.state.copy_text, "I'll pull.")

    def test_empty_english_box_disables_copy(self):
        self.preview_reply()
        self.edit_reply("  \n ")
        self.panel._update_controls()
        self.assertTrue(self.panel.reply_page.copy.instate(["disabled"]))

    def test_too_long_copies_without_switching(self):
        self.use_game()
        self.preview_reply()
        self.edit_reply("a" * 256)
        self.panel.reply_page.copy.invoke()
        self.stays(lambda: not self.games and not self.pastes, 0.4)
        self.assertEqual(self.root.clipboard_get(), "a" * 256)
        self.assertEqual(self.panel._status.get(), paste_message(PasteOutcome.TOO_LONG))
        self.edit_reply("a" * 255)
        self.copy_and_wait()
        self.assertEqual(len(self.games), 1)

    def test_clipboard_unchanged_after_paste(self):
        self.use_game()
        self.preview_reply()
        for outcome in PasteOutcome:
            if outcome is PasteOutcome.TOO_LONG:
                continue
            with self.subTest(outcome=outcome):
                self.paste_outcome = outcome
                self.copy_and_wait()
                self.assertEqual(self.root.clipboard_get(), "I'll kick.")

    def test_outcome_message_shown(self):
        self.use_game()
        self.preview_reply()
        with self.assertLogs("azerlator.panel", level="INFO") as logs:
            for outcome in PasteOutcome:
                if outcome is PasteOutcome.TOO_LONG:
                    continue
                with self.subTest(outcome=outcome):
                    self.paste_outcome = outcome
                    self.copy_and_wait()
                    expected = paste_message(outcome)
                    self.wait_until(lambda text=expected: self.panel._status.get() == text)
        self.assertTrue(any("CHAT_HAS_TEXT" in line for line in logs.output))
        self.assertFalse(any("I'll kick." in line for line in logs.output))

    def test_auto_paste_switch_sits_below_copy_button(self):
        page = self.panel._pages[View.REPLY]
        switch = self.panel.reply_page.paste_switch
        self.assertEqual(switch.cget("text"), "自动操作游戏聊天框")
        self.root.deiconify()
        self.panel._show_view(View.REPLY)
        self.root.update()
        self.assertGreater(switch.winfo_rooty(), self.panel.reply_page.copy.winfo_rooty() + self.panel.reply_page.copy.winfo_height() - 1)
        texts = self.texts(self.descendants(page))
        self.assertIn("开启后，点「复制英文」会切回游戏、打开聊天框并粘贴英文；在实时翻译里点名字或频道，"
                      "会打开对应的游戏聊天框。两处都不会替你发送。"
                      "这是模拟按键，可能属于暴雪不允许的自动操作，有一定风险。", texts)
        self.assertIn("语音输入：点一下草稿框，再按 Win + H", texts)
        self.assertFalse(any(isinstance(widget, ttk.Checkbutton) and widget.cget("text") == "自动操作游戏聊天框"
                             for widget in self.descendants(self.panel._pages[View.SETTINGS])))

    def test_auto_paste_is_off_by_default_and_only_copies(self):
        self.use_game()
        self.panel.reply_page.paste_switch.invoke()
        self.assertFalse(self.stored_settings().automate_game_chat)
        self.assertEqual(self.panel.reply_page.copy_note.cget("text"), "复制后到游戏聊天框粘贴")
        self.preview_reply()
        self.panel.reply_page.copy.invoke()
        self.stays(lambda: not self.games and not self.pastes, 0.4)
        self.assertEqual(self.root.clipboard_get(), "I'll kick.")
        self.assertEqual(self.panel._status.get(), "已复制英文，请回到游戏按回车后 Ctrl+V 粘贴")

    def test_auto_paste_switch_turns_pasting_on(self):
        self.assertFalse(self.panel.state.settings.automate_game_chat)
        self.use_game()
        self.assertTrue(self.stored_settings().automate_game_chat)
        self.assertEqual(self.panel.reply_page.copy_note.cget("text"), "复制并粘贴到游戏聊天框，按回车发送")
        self.preview_reply()
        self.copy_and_wait()
        self.assertEqual(self.pastes[-1][1], True)

    def test_paste_does_not_wait_for_busy_translation_workers(self):
        self.use_game()
        self.preview_reply()
        gate = Event()
        self.addCleanup(gate.set)
        for _ in range(8):
            self.panel.jobs.executor.submit(gate.wait, 10)
        started = monotonic()
        self.copy_and_wait()
        self.assertLess(monotonic() - started, 2)

    def test_copy_without_game_window_factory_only_copies(self):
        self.preview_reply()
        self.panel.reply_page.copy.invoke()
        self.root.update()
        self.assertEqual(self.root.clipboard_get(), "I'll kick.")
        self.assertIsNone(self.panel.reply_page.paste_job)
