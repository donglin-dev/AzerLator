from ctypes import windll, wintypes
from datetime import UTC, datetime
from threading import Event
from tkinter import ttk
from unittest.mock import patch

import httpx
from panel_case import (
    GW_HWNDNEXT,
    WS_EX_LAYERED,
    WS_EX_NOACTIVATE,
    WS_EX_TRANSPARENT,
    PanelCase,
)

from azerlingo.chat_source import (
    ChatMessage,
    ChatRecord,
    ChatSnapshot,
)
from azerlingo.live_translation import LiveTranslationResult, PendingTranslation
from azerlingo.panel_state import View
from azerlingo.translation import TranslationResult


class PanelLivePageTests(PanelCase):
    def test_transcript_wraps_and_places_messages_on_consecutive_lines(self):
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        self.add_messages(("Alpha", "First message."), ("Beta", "A long message " * 12 + "ends here."))
        self.wait_until(lambda: sum(row.text == "收到。" for row in self.panel.state.visible_translations()) == 2)
        transcript = self.panel.live_page.transcript
        self.assertEqual(transcript.cget("wrap"), "word")
        self.assertEqual(transcript.get("1.0", "end-1c").splitlines(), [
            "[附近] Alpha：收到。", "First message.",
            "[附近] Beta：收到。", "A long message " * 12 + "ends here.",
        ])
        self.assertEqual(transcript.tag_names("1.end"), ())
        original = next(widget for widget in self.descendants(self.panel._pages[View.SETTINGS])
                        if isinstance(widget, ttk.Checkbutton) and widget.cget("text") == "显示原文")
        original.invoke()
        self.assertEqual(transcript.get("1.0", "end-1c").splitlines(), ["[附近] Alpha：收到。", "[附近] Beta：收到。"])

    def render_rows(self, *rows):
        self.enterContext(patch.object(self.panel.state, "visible_translations", return_value=rows))
        self.panel.live_page.render()
        return self.panel.live_page.transcript

    def style_at(self, transcript, index, option):
        values = [transcript.tag_cget(tag, option) for tag in transcript.tag_names(index)]
        return next((str(value) for value in reversed(values) if str(value)), "")

    def test_live_backdrop_follows_transcript_when_moved_and_resized(self):
        self.show_live_rows(list(self.sample_rows()))
        self.wait_until(self.backdrop_covers_transcript)
        self.assertTrue(self.backdrop_covers_transcript())
        self.root.geometry("500x320+360+340")
        self.wait_until(lambda: self.panel.live_page.transcript.winfo_width() > 420 and self.backdrop_covers_transcript())
        self.assertTrue(self.backdrop_covers_transcript())

    def test_live_backdrop_is_hidden_without_messages_and_after_clear(self):
        rows = []
        self.show_live_rows(rows)
        self.assertEqual(self.panel.live_page.backdrop.state(), "withdrawn")
        rows.extend(self.sample_rows())
        self.panel.live_page.render()
        self.wait_until(self.backdrop_covers_transcript)
        self.assertTrue(self.backdrop_covers_transcript())
        rows.clear()
        self.panel.settings_page.clear_live()
        self.root.update()
        self.assertEqual(self.panel.live_page.backdrop.state(), "withdrawn")

    def test_live_backdrop_appears_only_on_the_live_page(self):
        self.show_live_rows(list(self.sample_rows()))
        for view in (View.REPLY, View.SETTINGS):
            with self.subTest(view=view):
                self.panel._show_view(view)
                self.root.update()
                self.assertEqual(self.panel.live_page.backdrop.state(), "withdrawn")
        self.panel._show_view(View.LIVE)
        self.wait_until(self.backdrop_covers_transcript)
        self.assertTrue(self.backdrop_covers_transcript())

    def test_live_backdrop_is_hidden_with_the_panel(self):
        self.show_live_rows(list(self.sample_rows()))
        self.wait_until(self.backdrop_covers_transcript)
        self.root.withdraw()
        self.root.update()
        self.assertEqual(self.panel.live_page.backdrop.state(), "withdrawn")
        self.root.deiconify()
        self.wait_until(self.backdrop_covers_transcript)
        self.assertTrue(self.backdrop_covers_transcript())

    def test_live_backdrop_is_faint_black_and_lets_clicks_through_without_activation(self):
        self.show_live_rows(list(self.sample_rows()))
        self.wait_until(self.backdrop_covers_transcript)
        backdrop = self.panel.live_page.backdrop
        self.assertEqual(backdrop.cget("background").upper(), "#000000")
        self.assertAlmostEqual(float(backdrop.attributes("-alpha")), 0.25, places=2)
        style = self.extended_style(str(backdrop))
        for flag in (WS_EX_TRANSPARENT, WS_EX_LAYERED, WS_EX_NOACTIVATE):
            with self.subTest(flag=hex(flag)):
                self.assertTrue(style & flag)

    def test_live_backdrop_stays_below_the_live_text(self):
        self.show_live_rows(list(self.sample_rows()))
        self.wait_until(self.backdrop_covers_transcript)
        self.root.lift()
        self.panel.header.window.lift()
        self.root.update()
        next_window = windll.user32.GetWindow
        next_window.argtypes = [wintypes.HWND, wintypes.UINT]
        next_window.restype = wintypes.HWND
        backdrop = int(self.root.tk.call("wm", "frame", str(self.panel.live_page.backdrop)), 0)

        def backdrop_below_text():
            window = next_window(int(self.root.tk.call("wm", "frame", str(self.root)), 0), GW_HWNDNEXT)
            while window and window != backdrop:
                window = next_window(window, GW_HWNDNEXT)
            return bool(window)

        self.wait_until(backdrop_below_text)
        self.assertTrue(backdrop_below_text())

    def test_live_text_styles_have_no_background(self):
        transcript = self.render_rows(*self.sample_rows())
        self.assertEqual(transcript.cget("background"), str(self.root.attributes("-transparentcolor")))
        tags = [tag for tag in transcript.tag_names() if tag != "sel"]
        self.assertTrue(tags)
        for tag in tags:
            with self.subTest(tag=tag):
                self.assertEqual(str(transcript.tag_cget(tag, "background")), "")
                self.assertEqual(str(transcript.tag_cget(tag, "bgstipple")), "")

    def test_live_rows_use_channel_colors(self):
        transcript = self.render_rows(*self.sample_rows())
        lines = transcript.get("1.0", "end-1c").splitlines()
        self.assertEqual(lines[0], "[交易 - 英语 3] Sellnova：出售钥石。")
        for column in (0, 12, len(lines[0]) - 1):
            self.assertEqual(self.style_at(transcript, f"1.{column}", "foreground").upper(), "#FFC0C0")
        self.assertEqual(self.style_at(transcript, "2.0", "foreground").upper(), "#D9D9D9")
        self.assertEqual(self.style_at(transcript, "3.0", "foreground").upper(), "#D9D9D9")
        self.assertEqual(lines[3], "[公会] Healer：翻译中…")
        self.assertEqual(self.style_at(transcript, "4.0", "foreground").upper(), "#40FF40")
        self.assertEqual(self.style_at(transcript, "4.end-1c", "foreground").upper(), "#A0A0A0")
        self.assertEqual(self.style_at(transcript, "6.3", "foreground").upper(), "#FFFFFF")
        self.assertEqual(self.style_at(transcript, "6.end-1c", "foreground").upper(), "#FFFFFF")

    def test_each_message_starts_with_four_pixels_of_space(self):
        transcript = self.render_rows(*self.sample_rows())
        for line, spacing in ((1, "4"), (2, ""), (3, ""), (4, "4"), (5, ""), (6, "4"), (7, "")):
            with self.subTest(line=line):
                self.assertEqual(self.style_at(transcript, f"{line}.0", "spacing1"), spacing)

    def test_trade_originals_appear_before_translation_and_keep_their_order(self):
        gate = self.response_gate = Event()
        self.addCleanup(gate.set)
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        self.snapshot = ChatSnapshot(self.tab, 0, 2, (
            ChatRecord(1, 8, "Alpha", "First trade message.", "交易 - 英语 3"),
            ChatRecord(2, 8, "Beta", "Second trade message.", "交易 - 英语 3"),
        ))
        transcript = self.panel.live_page.transcript
        self.wait_until(lambda: "Second trade message." in transcript.get("1.0", "end-1c"))
        self.assertEqual(transcript.get("1.0", "end-1c").splitlines(), [
            "[交易 - 英语 3] Alpha：翻译中…", "First trade message.",
            "[交易 - 英语 3] Beta：翻译中…", "Second trade message.",
        ])
        gate.set()
        self.wait_until(lambda: transcript.get("1.0", "end-1c").count("收到。") == 2)
        self.assertEqual(transcript.get("1.0", "end-1c").splitlines(), [
            "[交易 - 英语 3] Alpha：收到。", "First trade message.",
            "[交易 - 英语 3] Beta：收到。", "Second trade message.",
        ])

    def test_turning_off_originals_hides_waiting_rows(self):
        gate = self.response_gate = Event()
        self.addCleanup(gate.set)
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        self.add_messages(("Alpha", "First message."))
        transcript = self.panel.live_page.transcript
        self.wait_until(lambda: "First message." in transcript.get("1.0", "end-1c"))
        self.panel.settings_page.original.set(False)
        self.panel.settings_page.toggle_original()
        self.assertEqual(transcript.get("1.0", "end-1c"), "")
        gate.set()
        self.wait_until(lambda: transcript.get("1.0", "end-1c") == "[附近] Alpha：收到。")

    def test_a_timed_out_translation_does_not_leave_a_waiting_row_or_block_the_next_message(self):
        self.hold("First message.", "Second message.")

        def timed_out(request):
            raise httpx.ReadTimeout("test response timeout", request=request)

        self.outcomes["First message."] = timed_out
        self.start_live()
        self.add_messages(("Alpha", "First message."), ("Beta", "Second message."))
        self.wait_until(lambda: len(self.sent) == 2 and self.lines()[::2] == [
            "[附近] Alpha：翻译中…", "[附近] Beta：翻译中…",
        ])
        self.gates["First message."].set()
        self.wait_until(lambda: self.panel.state.error == "等待 OpenAI 翻译响应超时。")
        self.assertEqual(self.lines(), ["[附近] Beta：翻译中…", "Second message."])
        self.gates["Second message."].set()
        self.wait_until(lambda: self.lines() == ["[附近] Beta：收到。", "Second message."])
        self.assertEqual(len(self.sent), 2)

    def test_pausing_clears_waiting_originals_but_keeps_already_submitted_translation(self):
        texts = ("Line 1", "Line 2", "Line 3", "Line 4")
        self.hold(*texts)
        self.start_live()
        self.add_messages(*zip("ABCD", texts, strict=True))
        self.wait_until(lambda: len(self.sent) == 3 and "Line 4" in self.lines())
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.lines() == [])
        for text in texts:
            self.gates[text].set()
        self.wait_until(lambda: self.lines() == [
            "[附近] A：收到。", "Line 1", "[附近] B：收到。", "Line 2", "[附近] C：收到。", "Line 3",
        ])
        self.assertEqual(len(self.sent), 3)

    def show_wrapped_transcript(self):
        self.root.geometry("500x390")
        self.root.deiconify()
        self.panel.state.observe_tab(self.tab)
        for index in range(35):
            message = ChatMessage("say", "Example", f"Public sample {index} " * 7, datetime.now(UTC))
            self.panel.state.add_live_result(
                LiveTranslationResult(self.tab, message, TranslationResult("收到。"), index + 10),
            )
        self.root.update()
        self.panel.live_page.render()
        transcript = self.panel.live_page.transcript
        self.wait_until(lambda: transcript.yview()[0] > 0 and transcript.yview()[1] == 1)
        return transcript

    def test_resize_keeps_latest_visible_and_following_new_originals(self):
        transcript = self.show_wrapped_transcript()
        width = transcript.winfo_width()
        self.root.geometry("320x200")
        self.wait_until(lambda: transcript.winfo_width() < width)
        self.wait_until(lambda: transcript.yview()[1] == 1)
        self.panel.state.set_pending_messages((self.waiting(100, "Newest sample " * 12),))
        self.panel.live_page.render()
        self.wait_until(lambda: transcript.yview()[1] == 1)
        self.assertIsNotNone(transcript.bbox("end-2c"))

    def test_return_from_resized_reply_keeps_latest_visible(self):
        transcript = self.show_wrapped_transcript()
        width = transcript.winfo_width()
        self.panel._show_view(View.REPLY)
        self.wait_until(lambda: not transcript.winfo_ismapped())
        self.root.geometry("320x200")
        self.wait_until(lambda: self.root.winfo_width() == 320)
        self.panel.state.set_pending_messages((self.waiting(100, "Newest sample " * 12),))
        self.panel.live_page.render()
        self.panel._show_view(View.LIVE)
        self.wait_until(lambda: transcript.winfo_ismapped() and transcript.winfo_width() < width)
        self.wait_until(lambda: transcript.yview()[1] == 1)
        self.assertIsNotNone(transcript.bbox("end-2c"))

    def test_new_originals_do_not_jump_to_the_bottom_while_reading_history(self):
        transcript = self.show_wrapped_transcript()
        transcript.yview("11.0")
        self.root.update_idletasks()
        width = transcript.winfo_width()
        self.root.geometry("320x200")
        self.wait_until(lambda: transcript.winfo_width() < width)
        self.assertLess(transcript.yview()[1], 1)
        top_line = transcript.index("@0,0")
        self.panel.state.set_pending_messages((self.waiting(100, "Newest sample"),))
        self.panel.live_page.render()
        self.root.update_idletasks()
        self.assertEqual(transcript.index("@0,0"), top_line)

    def waiting(self, order, text):
        return PendingTranslation(order, ChatMessage("say", "New", text, datetime.now(UTC)), ())

    def test_completed_translation_above_the_view_keeps_the_reading_position(self):
        transcript = self.show_wrapped_transcript()
        transcript.yview("30.0")
        self.root.update_idletasks()
        top_text = transcript.get("@0,0 linestart", "@0,0 lineend")
        message = ChatMessage("say", "Early", "An earlier message", datetime.now(UTC))
        self.panel.state.add_live_result(LiveTranslationResult(
            self.tab, message, TranslationResult("较早的消息", "说明。"), 1,
        ))
        self.panel.live_page.render()
        self.root.update_idletasks()
        self.assertEqual(transcript.get("@0,0 linestart", "@0,0 lineend"), top_text)

    def test_empty_transcript_has_no_visible_scrollbar(self):
        transcript = self.panel.live_page.transcript
        scrollbar = next(widget for widget in transcript.master.winfo_children() if isinstance(widget, ttk.Scrollbar))
        self.assertFalse(scrollbar.winfo_manager())

    def test_overflow_scrollbar_reveals_near_right_edge_and_hides_without_reflow(self):
        self.root.deiconify()
        self.root.update()
        transcript = self.panel.live_page.transcript
        scrollbar = next(widget for widget in transcript.master.winfo_children() if isinstance(widget, ttk.Scrollbar))
        right = transcript.master.winfo_rootx() + transcript.master.winfo_width()
        top = transcript.winfo_rooty()
        pointer = [right - 100, top + 30]
        self.enterContext(patch.object(self.root, "winfo_pointerxy", side_effect=lambda: tuple(pointer)))
        transcript.configure(state="normal")
        transcript.insert("1.0", "[附近] Example：收到。\n" * 60)
        transcript.configure(state="disabled")
        self.root.update_idletasks()
        width = transcript.winfo_width()
        self.assertFalse(scrollbar.winfo_ismapped())
        pointer[0] = right - 8
        self.wait_until(scrollbar.winfo_ismapped)
        self.assertEqual(transcript.winfo_width(), width)
        pointer[0] = right - 100
        self.wait_until(lambda: not scrollbar.winfo_ismapped())
        self.assertEqual(transcript.winfo_width(), width)
