import json
import tkinter as tk
from ctypes import windll, wintypes
from tkinter import font, ttk
from unittest.mock import patch

import httpx
from panel_case import (
    PanelCase,
)

from azerlator import diagnostics, interface_text
from azerlator.auth import APIKeyRequired
from azerlator.block_presence import Presence
from azerlator.chat_source import (
    ChatRecord,
    ChatSnapshot,
    ChatSource,
)
from azerlator.credentials import CredentialStore
from azerlator.languages import TargetLanguage, UILanguage
from azerlator.openai_client import QuotaExceeded, StreamInterrupted
from azerlator.panel import Panel
from azerlator.panel_state import View
from azerlator.settings import SettingsStore
from azerlator.theme import ALERT, PARCHMENT


class PanelTests(PanelCase):
    def test_live_window_has_no_system_title_bar_and_uses_a_clear_background(self):
        transcript = self.panel.live_page.transcript
        self.assertTrue(self.root.overrideredirect())
        self.assertTrue(self.root.attributes("-topmost"))
        self.assertEqual(str(self.root.attributes("-transparentcolor")), transcript.cget("background"))

    def test_capture_command_is_removed(self):
        import azerlator.panel as panel_module
        self.assertFalse(hasattr(panel_module, "CAPTURE_COMMAND"))
        self.assertFalse(hasattr(panel_module, "COPY_CAPTURE_COMMAND"))
        self.assertNotIn("<<CopyCaptureCommand>>", self.root.event_info())
        buttons = [widget.cget("text") for widget in self.descendants(self.root) if isinstance(widget, ttk.Button)]
        self.assertNotIn("复制插件开启命令", buttons)

    def test_status_button_shows_its_whole_label_in_every_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        self.show_wide()
        button = self.panel._resume_button
        label_font = font.nametofont(ttk.Style(self.root).lookup("TButton", "font"))
        for language in UILanguage:
            for error in (APIKeyRequired("x"), QuotaExceeded("x")):
                with self.subTest(language=language, error=type(error).__name__):
                    interface_text.use(language)
                    self.panel.state.record_error(error)
                    self.panel._update_controls()
                    self.root.update()
                    self.assertGreaterEqual(button.winfo_width(), label_font.measure(button.cget("text")) + 8)
                    remaining = button.master.winfo_width() - button.winfo_width()
                    self.assertLessEqual(int(self.panel._status_label.cget("wraplength")), remaining)

    def test_key_problem_offers_the_main_window(self):
        self.show_wide()
        self.panel.state.record_error(APIKeyRequired("请配置有效的 API Key。"))
        self.panel._update_controls()
        button = self.panel._resume_button
        self.assertEqual(button.cget("text"), "在主窗口设置")
        button.invoke()
        self.assertEqual(self.service_requests, 1)
        self.assertEqual(self.panel.state.view, View.LIVE)

    def test_missing_model_is_explained_on_the_live_page(self):
        self.panel.jobs.models = {}
        self.panel._update_controls()
        self.assertEqual(self.panel._status.get(), "请在 AzerLator 主窗口的「翻译服务」一栏选择模型。")
        self.assertTrue(self.panel._status_label.winfo_manager())
        self.assertEqual(self.panel._resume_button.cget("text"), "在主窗口设置")
        self.assertTrue(self.panel._resume_button.winfo_manager())

    def test_failed_connection_offers_a_retry_that_loads_models_again(self):
        self.panel.jobs.connect(None)
        self.panel.jobs.models = {}
        self.panel._update_controls()
        self.assertEqual(self.panel._status.get(), "还没有连上翻译服务。")
        button = self.panel._resume_button
        self.assertEqual(button.cget("text"), "重试")
        button.invoke()
        self.assertEqual(self.service_requests, 0)
        self.assertFalse(button.winfo_manager())
        self.wait_until(lambda: self.panel.jobs.model_job is None and self.panel.jobs.ready())
        self.panel._update_controls()
        self.assertEqual(self.panel._status.get(), "")

    def test_forms_use_parchment_and_live_page_stays_clear(self):
        self.show_wide()
        clear = str(self.root.attributes("-transparentcolor"))
        footer = self.panel._status_label.master
        for view in (View.REPLY, View.SETTINGS):
            with self.subTest(view=view):
                self.panel._show_view(view)
                self.root.update()
                page = self.panel._pages[view]
                viewport = self.panel._viewports[page]
                self.assertEqual(viewport.cget("background").upper(), PARCHMENT)
                self.assertEqual(footer.cget("background").upper(), PARCHMENT)
        self.panel._show_view(View.LIVE)
        self.root.update()
        self.assertEqual(footer.cget("background"), clear)
        self.panel.state.record_error(StreamInterrupted("连接中断"))
        self.panel._update_controls()
        self.assertEqual(footer.cget("background").upper(), PARCHMENT)
        self.assertEqual(str(self.panel._status_label.cget("foreground")).upper(), ALERT)

    def test_panel_has_no_close_button(self):
        self.assertFalse(self.panel._dismiss_button.winfo_manager())
        self.assertFalse(any(
            isinstance(widget, ttk.Button) and widget.cget("text") in {"×", "关闭小窗"}
            and widget is not self.panel._dismiss_button
            for widget in [*self.descendants(self.panel.header.window), *self.descendants(self.root)]
        ))

    def test_live_footer_has_no_routine_status_and_shows_errors(self):
        footer = self.panel._status_label.master
        self.assertEqual(footer.cget("background"), str(self.root.attributes("-transparentcolor")))
        for enabled in (False, True):
            self.panel.state.live_enabled = enabled
            self.panel._update_controls()
            self.assertEqual(self.panel._status.get(), "")
            self.assertFalse(self.panel._status_label.winfo_manager())
        self.panel.state.record_error(StreamInterrupted("连接中断"))
        self.panel._update_controls()
        self.assertEqual(self.panel._status.get(), "连接中断")
        self.assertTrue(self.panel._status_label.winfo_manager())

    def test_clicking_an_input_takes_the_keyboard(self):
        self.root.deiconify()
        self.root.update()
        forced = self.enterContext(patch.object(tk.Misc, "focus_force", autospec=True))
        for view, field in ((View.REPLY, self.panel.reply_page.draft), (View.REPLY, self.panel.reply_page.reply_text)):
            with self.subTest(view=view, field=field.winfo_class()):
                self.panel._show_view(view)
                self.root.update()
                forced.reset_mock()
                field.event_generate("<ButtonPress-1>", x=5, y=5)
                self.root.update()
                forced.assert_called_once_with(field)

    def test_chat_tab_uses_kaiti_and_live_text_uses_noto_sans_medium(self):
        if "KaiTi" not in font.families(self.root):
            self.skipTest("KaiTi is not installed")
        style = ttk.Style(self.root)
        tab_style = style.lookup("Chat.TNotebook.Tab", "font")
        self.assertEqual(font.Font(root=self.root, font=tab_style).actual("family"), "KaiTi")
        message_font = font.Font(root=self.root, font=self.panel.live_page.transcript.cget("font"))
        scaling = float(self.root.tk.call("tk", "scaling"))
        self.assertEqual(message_font.actual("family"), "Noto Sans SC Medium")
        self.assertEqual(int(self.root.tk.splitlist(self.panel.live_page.transcript.cget("font"))[1]), -round(10.5 * scaling))

    def test_both_forms_scroll_at_compact_size_without_horizontal_clipping(self):
        self.root.geometry("320x200")
        self.root.deiconify()
        for view in (View.SETTINGS, View.REPLY):
            with self.subTest(view=view):
                self.panel._show_view(view)
                self.root.update()
                self.assertEqual((self.root.winfo_width(), self.root.winfo_height()), (320, 200))
                page = self.panel._pages[view]
                viewport = next(widget for widget in page.winfo_children() if isinstance(widget, tk.Canvas))
                scrollbar = next(widget for widget in page.winfo_children() if isinstance(widget, ttk.Scrollbar))
                self.wait_until(scrollbar.winfo_ismapped)
                top = viewport.yview()
                self.assertLess(top[1], 1)
                viewport.event_generate("<MouseWheel>", delta=-120)
                self.root.update_idletasks()
                self.assertGreater(viewport.yview()[0], top[0])
                self.root.tk.call(scrollbar.cget("command"), "moveto", 1)
                self.root.update_idletasks()
                self.assertEqual(viewport.yview()[1], 1)
                viewport_right = viewport.winfo_rootx() + viewport.winfo_width()
                for widget in self.descendants(viewport):
                    self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(), viewport_right, str(widget))

    def test_only_selected_page_is_mapped_and_reply_draft_survives(self):
        self.panel.header.tabs.select(1)
        self.wait_until(lambda: self.panel.state.view == View.REPLY)
        self.panel.reply_page.draft.insert("1.0", "我来打断。")
        self.panel.header.tabs.select(0)
        self.wait_until(lambda: self.panel.state.view == View.LIVE)
        self.assertFalse(self.panel._pages[View.REPLY].winfo_manager())
        self.panel.header.tabs.select(1)
        self.wait_until(lambda: self.panel.state.view == View.REPLY)
        self.assertEqual(self.panel.reply_page.draft.get("1.0", "end-1c"), "我来打断。")

    def test_windows_close_request_keeps_window(self):
        target = self.primary_target()
        self.show_at(target)
        self.root.update()
        header = int(self.panel.header.window.frame(), 0)
        user = windll.user32
        user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user.PostMessageW.restype = wintypes.BOOL
        user.IsWindow.argtypes = [wintypes.HWND]
        user.IsWindow.restype = wintypes.BOOL
        self.assertTrue(user.PostMessageW(header, 0x0010, 0, 0))
        self.settle()
        self.assertTrue(user.IsWindow(header))
        self.assertTrue(self.root.winfo_exists())

    def test_view_chosen_before_the_first_update_is_kept(self):
        self.close_root(self.root)
        self.root = self.make_root()
        self.panel = Panel(self.root, self.client, CredentialStore(self.profile), SettingsStore(self.profile),
                           ChatSource(lambda: self.snapshot))
        self.addCleanup(self.panel.jobs.executor.shutdown)
        self.panel._show_view(View.SETTINGS)
        self.root.deiconify()
        self.root.update()
        self.assertEqual(self.panel.state.view, View.SETTINGS)
        self.assertTrue(self.panel._pages[View.SETTINGS].winfo_ismapped())

    def test_tick_keeps_running_after_unexpected_error(self):
        self.start_live()
        self.read_failures = 1
        self.wait_until(lambda: self.panel.state.error == "发生错误，已记入日志")
        self.assertEqual(self.panel._status.get(), "发生错误，已记入日志")
        self.add_messages(("Alpha", "After the failure."))
        self.wait_until(lambda: any(row.text == "收到。" for row in self.panel.state.visible_translations()))

    def test_worker_unexpected_error_fails_only_that_task(self):
        def broken(_request):
            raise RuntimeError

        self.outcomes["Line 1"] = broken
        self.hold("Line 1")
        self.translations = {"Line 2": "二", "Line 3": "三"}
        self.panel.settings_page.original.set(False)
        self.panel.settings_page.toggle_original()
        self.start_live()
        self.add_messages(("A", "Line 1"), ("B", "Line 2"), ("C", "Line 3"))
        self.wait_until(lambda: self.lines() == ["[附近] B：二", "[附近] C：三"])
        self.gates["Line 1"].set()
        self.wait_until(lambda: not self.panel.jobs.live_jobs)
        self.assertEqual(self.panel.state.error, "发生错误，已记入日志")
        self.settle()
        self.assertEqual(sorted(self.sent), ["Line 1", "Line 2", "Line 3"])
        self.assertEqual(self.panel.jobs.free_slots(), 3)

    def test_panel_has_no_log_folder_entry(self):
        buttons = [widget.cget("text") for widget in self.descendants(self.root) if isinstance(widget, ttk.Button)]
        self.assertNotIn("打开日志文件夹", buttons)
        self.assertFalse(hasattr(self.panel, "_open_log_folder"))

    def test_language_choices_are_saved_and_the_target_applies_at_once(self):
        self.assertIs(self.panel.ui_language(), UILanguage.ZH_HANS)
        self.assertIs(self.panel.target_language(), TargetLanguage.ZH_HANS)
        self.assertTrue(self.panel.choose_target_language(TargetLanguage.JA))
        self.assertTrue(self.panel.choose_ui_language(UILanguage.EN))
        saved = self.stored_settings()
        self.assertEqual((saved.ui_language, saved.target_language, saved.model_id), ("en", "ja", "gpt-6-luna"))
        self.assertIs(self.panel.ui_language(), UILanguage.EN)
        self.assertIs(self.panel.target_language(), TargetLanguage.JA)
        self.start_live()
        self.add_messages(("Tank", "brb"), ("Tank", "Pull the next pack"))
        self.wait_until(lambda: len(self.requests) == 1)
        self.assertIn("into Japanese", self.requests[0]["instructions"])
        self.wait_until(lambda: any("すぐ戻る" in line for line in self.lines()))

    def test_unsaved_language_choice_reports_failure(self):
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.assertFalse(self.panel.choose_target_language(TargetLanguage.KO))
        self.assertIs(self.panel.target_language(), TargetLanguage.ZH_HANS)

    def test_log_contains_no_private_markers(self):
        logs = diagnostics.configure_logging(self.profile / "logs")
        self.addCleanup(diagnostics.finish_logging)
        markers = {
            "chat": "ChatMarkerQ7", "player": "PlayerMarkerQ7", "custom": "CustomChanMarkerQ7",
            "community": "CommunityMarkerQ7", "draft": "草稿标记Q7", "server": "ServerSaysMarkerQ7",
            "key": "KeyMarkerQ7abcdefghijklmnop", "translation": "译文标记Q7",
        }
        self.panel.service.save("", markers["key"])
        self.wait_until(lambda: self.panel.jobs.model_job is None and self.panel.jobs.ready())

        def chat(suffix):
            return f"{markers['chat']} {suffix}"

        self.translations = {chat("ok"): markers["translation"]}

        def api_error(status, code):
            return lambda _request: httpx.Response(status, json={"error": {
                "message": markers["server"], "code": code, "type": "x"}}, headers={"x-request-id": "req_q7"})

        def timed_out(request):
            raise httpx.ReadTimeout(markers["chat"], request=request)

        def invalid(_request):
            response = json.dumps({"type": "response.completed", "response": {
                "status": "completed", "output": [{"type": "message", "role": "assistant", "status": "completed",
                                                   "content": [{"type": "output_text", "text": markers["chat"]}]}]}})
            return httpx.Response(200, text=f"data: {response}\n\n")

        def broken(_request):
            raise RuntimeError

        self.outcomes.update({
            chat("limited"): api_error(429, "rate_limit_exceeded"),
            chat("timeout"): timed_out,
            chat("invalid"): invalid,
            chat("broken"): broken,
            chat("custom"): api_error(500, "server_error"),
            chat("community"): api_error(500, "server_error"),
            chat("trade"): api_error(500, "server_error"),
        })
        self.start_live()
        start = self.snapshot.watermark
        records = tuple(
            ChatRecord(start + index, code, markers["player"], body, scope)
            for index, (code, scope, body) in enumerate((
                (1, None, chat("ok")), (1, None, chat("limited")), (1, None, chat("timeout")),
                (1, None, chat("invalid")), (1, None, chat("broken")),
                (12, markers["custom"], chat("custom")), (15, markers["community"], chat("community")),
                (8, "交易 - 英语 3", chat("trade")),
            ), 1)
        )
        self.snapshot = ChatSnapshot(self.tab, 0, records[-1].sequence, records)
        self.wait_until(lambda: len(self.sent) >= 9 and not self.panel.jobs.live_jobs)
        self.panel.header.tabs.select(1)
        self.wait_until(lambda: self.panel.state.view == View.REPLY)
        self.panel.reply_page.draft.insert("1.0", markers["draft"])
        self.wait_until(lambda: self.panel.state.reply_draft == markers["draft"])
        self.outcomes[markers["draft"]] = api_error(429, "insufficient_quota")
        self.panel.reply_page.preview.invoke()
        self.wait_until(lambda: self.panel.state.pause_reason)
        self.panel._resume()
        self.wait_until(lambda: not self.panel.state.pause_reason)
        self.outcomes[markers["draft"]] = api_error(401, "invalid_api_key")
        self.wait_until(lambda: self.panel.reply_page.preview.instate(["!disabled"]))
        self.panel.reply_page.preview.invoke()
        self.wait_until(lambda: self.panel.state.pause_reason)
        diagnostics.finish_logging()

        text = "".join(path.read_text("utf-8") for path in logs.glob("azerlator.log*"))
        for name, marker in markers.items():
            with self.subTest(marker=name):
                self.assertNotIn(marker, text)
        for expected in ("RateLimited", "StreamInterrupted", "InvalidTranslation", "RuntimeError",
                         "QuotaExceeded", "APIKeyRejected", "status=401", "status=429", "req_q7",
                         "custom channel", "community channel", "交易 - 英语 3"):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_show_request_calls_back_once_and_keeps_panel_state(self):
        self.open_with_blocks("missing")
        self.stays(self.panel_hidden, 0.6)
        self.instance.requests = 1
        self.wait_until(lambda: self.show_calls == 1)
        self.stays(self.panel_hidden, 0.6)
        self.assertEqual(self.show_calls, 1)
        self.assertEqual(self.panel.presence(), Presence.WAITING)

    def test_block_changes_never_request_the_main_window(self):
        self.open_with_blocks("missing")
        self.set_block("ok")
        self.wait_until(lambda: self.panel.presence() == Presence.SHOWN)
        self.set_block("missing")
        self.wait_until(lambda: self.panel.presence() == Presence.WAITING)
        self.stays(lambda: self.show_calls == 0, 0.6)

    def test_quit_request_calls_back_once(self):
        self.open_with_blocks("missing")
        self.instance.quit_requests = 1
        self.wait_until(lambda: self.quit_calls == 1)
        self.stays(lambda: self.quit_calls == 1, 0.6)
        self.assertEqual(self.show_calls, 0)
        self.assertTrue(self.root.winfo_exists())

    def test_requests_without_callbacks_do_nothing(self):
        self.open_with_blocks("missing")
        self.panel._on_show_request = None
        self.panel._on_quit_request = None
        self.instance.requests = 1
        self.instance.quit_requests = 1
        self.wait_until(lambda: self.instance.requests == 0 and self.instance.quit_requests == 0)
        self.stays(self.panel_hidden, 0.3)

    def test_window_close_requests_do_nothing(self):
        self.root.deiconify()
        self.root.update()
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)
        self.assertTrue(self.panel.state.live_enabled)
        for window in (self.root, self.panel.header.window):
            self.root.tk.call(window.protocol("WM_DELETE_WINDOW"))
            self.root.update()
            self.assertTrue(self.root.winfo_exists())
            self.assertTrue(self.panel.state.live_enabled)

    def test_shutdown_stops_executors_and_destroys_window(self):
        self.panel.shutdown()
        with self.assertRaises(RuntimeError):
            self.panel.jobs.executor.submit(int)
        with self.assertRaises(RuntimeError):
            self.panel.reply_page.paste_executor.submit(int)
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists()
