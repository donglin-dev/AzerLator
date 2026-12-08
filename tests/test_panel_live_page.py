import tkinter as tk
from ctypes import windll, wintypes
from datetime import UTC, datetime
from threading import Event
from tkinter import ttk
from unittest.mock import DEFAULT, patch

import httpx
from panel_case import (
    GW_HWNDNEXT,
    WS_EX_LAYERED,
    WS_EX_NOACTIVATE,
    WS_EX_TRANSPARENT,
    PanelCase,
)

from azerlator import interface_text
from azerlator.chat_source import (
    ChatMessage,
    ChatRecord,
    ChatSnapshot,
)
from azerlator.languages import UILanguage
from azerlator.live_translation import LiveTranslationResult, PendingTranslation
from azerlator.mouse_hook import reaches_overlay
from azerlator.overlay_mouse import LinkKind
from azerlator.panel_state import TranslationRow, View
from azerlator.translation import TranslationResult
from azerlator.translation_provider import TranslationProvider
from azerlator.window_activation import window_below
from azerlator.window_placement import WindowBounds, screens, to_physical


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

    def test_own_messages_appear_as_one_line_without_a_request(self):
        self.panel._whispers.set(True)
        self.panel._toggle_whispers()
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        self.snapshot = ChatSnapshot(self.tab, 0, 2, (ChatRecord(1, 1, "Moon", "brb", own=True),
                                                      ChatRecord(2, 6, "Jaina", "thanks", own=True)))
        self.wait_until(lambda: len(self.lines()) == 2)
        self.assertEqual(self.lines(), ["[附近] Moon：brb", "[密语] 发给 Jaina：thanks"])
        self.assertEqual(self.sent, [])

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

    def test_the_mouse_over_the_text_belongs_to_the_window_below(self):
        below = tk.Toplevel(self.root, bg="white")
        below.overrideredirect(True)
        below.attributes("-topmost", True)
        below.geometry("700x500+200+200")
        below.update()
        self.show_live_rows(list(self.sample_rows()))
        self.wait_until(self.backdrop_covers_transcript)
        self.wait_until(self.text_fills_its_space)
        transcript = self.panel.live_page.transcript
        window = int(self.root.tk.call("wm", "frame", str(below)), 0)
        screen_list = screens()
        left, top = transcript.winfo_rootx(), transcript.winfo_rooty()
        points = [to_physical(WindowBounds(left + x, top + y, 1, 1), screen_list)
                  for y in range(10, 60, 2) for x in range(8, 200, 2)]
        stopped = [point for point in points if not reaches_overlay(window, window, point.x, point.y)]
        self.assertEqual(stopped, [])

    def test_live_text_window_never_takes_the_mouse_or_the_foreground(self):
        self.show_live_rows(list(self.sample_rows()))
        self.wait_until(self.text_fills_its_space)
        window = self.panel.live_page.window
        self.assertEqual(str(window.attributes("-transparentcolor")), window.cget("background"))
        for geometry in ("420x260+300+300", "500x320+360+340"):
            self.root.geometry(geometry)
            self.settle(0.3)
            style = self.extended_style(str(window))
            for flag in (WS_EX_TRANSPARENT, WS_EX_LAYERED, WS_EX_NOACTIVATE):
                with self.subTest(geometry=geometry, flag=hex(flag)):
                    self.assertTrue(style & flag)

    def test_live_text_follows_the_panel(self):
        self.show_live_rows(list(self.sample_rows()))
        self.wait_until(self.text_fills_its_space)
        self.root.geometry("500x320+360+340")
        self.wait_until(lambda: self.root.winfo_width() == 500 and self.text_fills_its_space())
        for view in (View.REPLY, View.SETTINGS):
            self.panel._show_view(view)
            self.assertEqual(self.panel.live_page.window.state(), "withdrawn")
        self.panel._show_view(View.LIVE)
        self.wait_until(self.text_fills_its_space)
        self.root.withdraw()
        self.wait_until(lambda: self.panel.live_page.window.state() == "withdrawn")
        self.root.deiconify()
        self.wait_until(self.text_fills_its_space)

    def test_live_text_returns_between_the_panel_and_its_backdrop(self):
        self.show_live_rows(list(self.sample_rows()))
        self.wait_until(self.backdrop_covers_transcript)
        page = self.panel.live_page
        text_window, panel, backdrop = (int(self.root.tk.call("wm", "frame", str(window)), 0)
                                        for window in (page.window, self.root, page.backdrop))

        def in_order():
            return window_below(panel) == text_window and window_below(text_window) == backdrop

        self.wait_until(in_order)
        for window in (self.root, page.backdrop):
            window.lift()
            self.wait_until(in_order)

    def test_a_hidden_window_of_the_panel_does_not_cause_endless_restacking(self):
        self.show_live_rows(list(self.sample_rows()))
        self.wait_until(self.text_fills_its_space)
        hidden = tk.Toplevel(self.root)
        hidden.transient(self.root)
        self.root.update()
        hidden.withdraw()
        page = self.panel.live_page
        with patch.object(page, "sync_windows", wraps=page.sync_windows) as syncs:
            syncs.side_effect = lambda: None if syncs.call_count > 40 else DEFAULT
            self.panel._show_view(View.REPLY)
            self.panel._show_view(View.LIVE)
            self.root.lift()
            self.settle(1)
            self.assertLess(syncs.call_count, 30)
        self.assertTrue(self.text_fills_its_space())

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
        self.wait_until(lambda: not transcript.winfo_viewable())
        self.root.geometry("320x200")
        self.wait_until(lambda: self.root.winfo_width() == 320)
        self.panel.state.set_pending_messages((self.waiting(100, "Newest sample " * 12),))
        self.panel.live_page.render()
        self.panel._show_view(View.LIVE)
        self.wait_until(lambda: transcript.winfo_viewable() and transcript.winfo_width() < width)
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

    def show_rows(self, *rows, geometry="420x260+300+300"):
        self.root.geometry(geometry)
        self.root.deiconify()
        transcript = self.render_rows(*rows)
        self.wait_until(self.text_fills_its_space)
        return transcript

    def targets(self):
        return self.panel.live_page.click_targets()

    def test_names_and_channel_tags_become_click_targets(self):
        transcript = self.show_rows(TranslationRow(1, "party", "Alpha", "收到。", None, None),
                                    TranslationRow(2, "say", "Beta", "好。", None, None))
        targets = {(target.order, target.kind): target.bounds for target in self.targets()}
        self.assertEqual(set(targets), {(1, LinkKind.CHANNEL), (1, LinkKind.NAME), (2, LinkKind.NAME)})
        area = self.panel.live_page.text_area()
        for bounds in targets.values():
            self.assertTrue(area.contains(bounds.x, bounds.y))
        for key, first, last in (((1, LinkKind.CHANNEL), "1.0", "1.3"), ((1, LinkKind.NAME), "1.5", "1.9")):
            left, top, _width, _height = transcript.bbox(first)
            right, _top, width, _height = transcript.bbox(last)
            self.assertEqual((targets[key].x - transcript.winfo_rootx(), targets[key].y - transcript.winfo_rooty(),
                              targets[key].width), (left, top, right + width - left))
        self.assertEqual(self.lines(), ["[小队] Alpha：收到。", "[附近] Beta：好。"])

    def test_every_language_marks_the_whole_name(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        for language in UILanguage:
            interface_text.use(language)
            with self.subTest(language=language.value):
                transcript = self.show_rows(TranslationRow(1, "trade", "Alpha", "ok", None, None, "Trade - City"))
                marked = {kind: transcript.get(start, end)
                          for start, end, _order, kind in self.panel.live_page.links()}
                self.assertEqual(marked, {LinkKind.CHANNEL: "[Trade - City]", LinkKind.NAME: "Alpha"})

    def test_outgoing_whisper_marks_only_the_recipient_in_every_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        expected = {UILanguage.ZH_HANS: "[密语] 发给 Jaina：thanks", UILanguage.ZH_HANT: "[悄悄話] 發給 Jaina：thanks",
                    UILanguage.JA: "[ウィスパー] Jaina 宛：thanks", UILanguage.EN: "[Whisper] To Jaina: thanks"}
        for language, line in expected.items():
            interface_text.use(language)
            with self.subTest(language=language.value):
                transcript = self.show_rows(TranslationRow(1, "whisper", "Jaina", "thanks", None, None,
                                                           outgoing_whisper=True))
                self.assertEqual(self.lines(), [line])
                self.assertEqual([(transcript.get(start, end), kind)
                                  for start, end, _order, kind in self.panel.live_page.links()],
                                 [("Jaina", LinkKind.NAME)])

    def test_pending_rows_are_clickable(self):
        self.show_rows(TranslationRow(3, "whisper", "Gamma", None, "hello", None))
        self.assertEqual([(target.order, target.kind) for target in self.targets()], [(3, LinkKind.NAME)])

    def test_wrapped_names_give_one_target_per_line(self):
        self.show_rows(TranslationRow(1, "say", "Wide" * 25, "收到。", None, None), geometry="320x260+300+300")
        targets = self.targets()
        self.assertGreater(len(targets), 1)
        self.assertEqual(len({target.bounds.y for target in targets}), len(targets))

    def test_scrolled_out_rows_have_no_targets(self):
        self.show_rows(*(TranslationRow(order, "say", "Alpha", "收到。", None, None) for order in range(1, 61)))
        orders = [target.order for target in self.targets()]
        self.assertNotIn(1, orders)
        self.assertIn(60, orders)

    def test_scrolling_moves_whole_lines_and_reports_the_new_layout(self):
        transcript = self.show_rows(*(TranslationRow(order, "say", "Alpha", "收到。", None, None)
                                      for order in range(1, 61)))
        transcript.yview("20.0")
        self.root.update()
        changes = []
        self.panel.live_page.on_layout_changed = lambda: changes.append(1)
        self.panel.live_page.scroll_lines(1)
        self.root.update()
        self.assertEqual(transcript.index("@0,0"), "21.0")
        self.panel.live_page.scroll_lines(-3)
        self.root.update()
        self.assertEqual(transcript.index("@0,0"), "18.0")
        self.assertTrue(changes)

    def test_the_wheel_scrolls_one_line_per_notch(self):
        transcript = self.show_rows(*(TranslationRow(order, "say", "Alpha", "收到。", None, None)
                                      for order in range(1, 61)))
        transcript.yview("20.0")
        self.root.update()
        for delta, top in ((-120, "21.0"), (60, "21.0"), (60, "20.0")):
            self.panel.live_page.turn_wheel(delta)
            self.root.update()
            self.assertEqual(transcript.index("@0,0"), top)

    def test_render_resize_and_scrollbar_report_layout_changes(self):
        transcript = self.show_rows(*(TranslationRow(order, "say", "Alpha", "收到。", None, None)
                                      for order in range(1, 61)))
        changes = []
        self.panel.live_page.on_layout_changed = lambda: changes.append(1)
        for change in (self.panel.live_page.render, lambda: self.root.geometry("480x300"),
                       lambda: transcript.yview_moveto(0)):
            changes.clear()
            change()
            self.wait_until(lambda: changes)

    def test_text_size_change_keeps_the_reading_position(self):
        transcript = self.show_rows(*(TranslationRow(order, "say", "Alpha", "收到。", "Hello", None)
                                      for order in range(1, 61)))
        family, pixels = transcript.cget("font").rsplit(" ", 1)
        larger = (family.strip("{}"), int(pixels) - 6)
        for top in ("41.0", None):
            if top is None:
                transcript.yview("end")
            else:
                transcript.yview(top)
            self.root.update()
            changes = []
            self.panel.live_page.on_layout_changed = lambda seen=changes: seen.append(1)
            self.panel.live_page.set_message_font(larger)
            self.root.update()
            with self.subTest(top=top):
                if top is None:
                    self.assertEqual(transcript.yview()[1], 1)
                else:
                    self.assertEqual(transcript.index("@0,0"), top)
                self.assertTrue(changes)
            larger = (larger[0], larger[1] - 4)

    def test_dragging_and_double_clicking_do_not_select_text(self):
        transcript = self.show_rows(TranslationRow(1, "say", "Alpha", "收到。", None, None))
        self.drag(transcript, 60, 0)
        for _ in range(3):
            transcript.event_generate("<ButtonPress-1>", x=20, y=15)
            transcript.event_generate("<ButtonRelease-1>", x=20, y=15)
        self.root.update()
        self.assertEqual(transcript.tag_ranges("sel"), ())

    def waiting(self, order, text):
        return PendingTranslation(order, ChatMessage("say", "New", text, datetime.now(UTC)), (),
                                  TranslationProvider.OPENAI)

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
        scrollbar = next(widget for widget in self.panel.live_page.space.master.winfo_children() if isinstance(widget, ttk.Scrollbar))
        self.assertFalse(scrollbar.winfo_manager())

    def test_overflow_scrollbar_reveals_near_right_edge_and_hides_without_reflow(self):
        self.root.deiconify()
        self.wait_until(self.text_fills_its_space)
        transcript = self.panel.live_page.transcript
        scrollbar = next(widget for widget in self.panel.live_page.space.master.winfo_children() if isinstance(widget, ttk.Scrollbar))
        right = self.panel.live_page.space.master.winfo_rootx() + self.panel.live_page.space.master.winfo_width()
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
