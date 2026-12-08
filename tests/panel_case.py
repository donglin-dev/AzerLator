import json
import os
import tkinter as tk
from ctypes import windll, wintypes
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from tkinter import font, ttk
from unittest.mock import patch

import httpx
from tk_case import TkCase

from azerlator.chat_source import (
    ChatRecord,
    ChatSnapshot,
    ChatSource,
    ChatTab,
)
from azerlator.credentials import CredentialStore
from azerlator.history import HistoryStore
from azerlator.panel import Panel
from azerlator.panel_state import TranslationRow
from azerlator.settings import Settings, SettingsStore
from azerlator.typefaces import kai_family
from azerlator.window_placement import WindowBounds, screens, to_physical
from azerlator.wow_capture import BlockReading, Corner

WS_EX_NOACTIVATE = 0x08000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
GW_HWNDNEXT = 2
BROWSER_HOSTS = frozenset({"edge.microsoft.com", "translate.googleapis.com"})


class PanelCase(TkCase):
    def setUp(self):
        self.root = self.make_root()
        profile = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"OPENAI_API_KEY": "sk-panel-test"}))
        self.profile = profile
        settings = SettingsStore(profile)
        settings.save(Settings(model_id="gpt-6-luna"))
        self.tab = ChatTab(11, 1, 1)
        self.snapshot = ChatSnapshot(self.tab, 0, 0, ())
        self.requests = []
        self.compatible_requests = []
        self.compatible_models = httpx.Response(200, json={"data": [{"id": "deepseek-chat"}, {"id": "deepseek-reasoner"}]})
        self.response_gate: Event | None = None
        self.sent = []
        self.gates = {}
        self.outcomes = {}
        self.translations = {}
        self.explanations = {}
        self.browser_statuses = {}
        self.detected = {}
        self.read_failures = 0
        self.mouse_down = [False]
        for module in ("panel_channel_menu", "panel_widgets"):
            self.enterContext(patch(f"azerlator.{module}.mouse_pressed", side_effect=lambda: self.mouse_down[0]))
        self.client = client = self.enterContext(httpx.Client(transport=httpx.MockTransport(self.respond)))
        self.history = HistoryStore(profile)
        self.service_requests = 0
        self.usage_requests = 0
        self.show_calls = 0
        self.panel = Panel(self.root, client, CredentialStore(profile), settings, ChatSource(self.read_snapshot),
                           history_store=self.history, on_service_request=self.count_service_request,
                           on_usage_request=self.count_usage_request, on_show_request=self.count_show)
        self.addCleanup(self.panel.jobs.executor.shutdown)
        self.wait_until(lambda: self.panel.jobs.ready())

    def count_service_request(self):
        self.service_requests += 1

    def count_usage_request(self):
        self.usage_requests += 1

    def read_snapshot(self):
        if self.read_failures:
            self.read_failures -= 1
            raise RuntimeError
        return self.snapshot

    def respond_browser(self, request):
        microsoft = request.url.host == "edge.microsoft.com"
        text = json.loads(request.content)[0] if microsoft else request.url.params["q"]
        self.sent.append(text)
        status = self.browser_statuses.pop(text, 200)
        if status != 200:
            return httpx.Response(status)
        translated, language = self.translations.get(text, "收到。"), self.detected.get(text, "en")
        if microsoft:
            return httpx.Response(200, json=[{
                "detectedLanguage": {"language": language}, "translations": [{"text": translated}],
            }])
        return httpx.Response(200, json=[[[translated, text]], None, language])

    def respond(self, request):
        if request.url.host in BROWSER_HOSTS:
            return self.respond_browser(request)
        if request.url.host != "api.openai.com":
            return self.respond_compatible(request)
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-6-luna"}]})
        payload = json.loads(request.content)
        self.requests.append(payload)
        text = json.loads(payload["input"][0]["content"])["current_message"]
        self.sent.append(text)
        if self.response_gate is not None:
            self.response_gate.wait(5)
        if text in self.gates:
            self.gates[text].wait(5)
        outcome = self.outcomes.pop(text, None)
        if outcome is not None:
            return outcome(request)
        result = json.dumps({
            "text": self.translations.get(text, "收到。"), "term_explanation": self.explanations.get(text),
        })
        response = json.dumps({"type": "response.completed", "response": {
            "status": "completed", "output": [{
                "type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": result}],
            }],
        }})
        return httpx.Response(200, text=f"data: {response}\n\n")

    def respond_compatible(self, request):
        self.compatible_requests.append(request)
        if request.url.path.endswith("/models"):
            return self.compatible_models
        payload = json.loads(request.content)
        self.sent.append(json.loads(payload["messages"][1]["content"])["current_message"])
        content = json.dumps({"text": "兼容接口译文"}, ensure_ascii=False)
        chunks = [
            {"choices": [{"index": 0, "delta": {"content": content}, "finish_reason": None}]},
            {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
        ]
        body = "".join(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n" for chunk in chunks)
        return httpx.Response(200, text=body + "data: [DONE]\n\n")

    def stored_settings(self):
        return SettingsStore(self.profile).load()

    def wait_until(self, condition):
        deadline = monotonic() + 3
        while not condition() and monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.assertTrue(condition(), self.panel.state.error)

    def add_messages(self, *messages):
        records = tuple(ChatRecord(index, 1, name, body) for index, (name, body) in enumerate(messages, 1))
        self.snapshot = ChatSnapshot(self.tab, 0, len(records), records)

    def sample_rows(self):
        return (
            TranslationRow(1, "trade", "Sellnova", "出售钥石。", "WTS keys", "M+ 指钥石副本。", "交易 - 英语 3"),
            TranslationRow(2, "guild", "Healer", None, "LF tank", None),
            TranslationRow(3, "say", "Walker", "很长的一句话。" * 20, "A long sentence " * 20, None),
        )

    def show_live_rows(self, rows):
        self.enterContext(patch.object(self.panel.state, "visible_translations", side_effect=lambda: tuple(rows)))
        self.root.geometry("420x260+300+300")
        self.root.deiconify()
        self.panel.live_page.render()
        self.root.update()

    def backdrop_covers_transcript(self):
        root, transcript, backdrop = self.root, self.panel.live_page.transcript, self.panel.live_page.backdrop
        header = self.panel.header.window
        top = transcript.winfo_rooty()
        return backdrop.state() == "normal" and (
            backdrop.winfo_rootx(), backdrop.winfo_rooty(), backdrop.winfo_width(), backdrop.winfo_height(),
        ) == (root.winfo_rootx(), top, root.winfo_width(), root.winfo_rooty() + root.winfo_height() - top) and (
            header.winfo_rootx(), header.winfo_width()) == (backdrop.winfo_rootx(), backdrop.winfo_width())

    def text_fills_its_space(self):
        page = self.panel.live_page
        return page.window.state() == "normal" and all(
            getattr(page.transcript, measure)() == getattr(page.space, measure)()
            for measure in ("winfo_rootx", "winfo_rooty", "winfo_width", "winfo_height"))

    def start_live(self):
        self.panel.settings_page.live_button.invoke()
        self.wait_until(lambda: self.panel._capture_available)

    def hold(self, *texts):
        for text in texts:
            gate = self.gates[text] = Event()
            self.addCleanup(gate.set)

    def lines(self):
        return self.panel.live_page.transcript.get("1.0", "end-1c").splitlines()

    def stays(self, condition, seconds):
        deadline = monotonic() + seconds
        while monotonic() < deadline:
            self.root.update()
            self.assertTrue(condition())
            sleep(0.01)

    def headings(self, parent):
        found = []
        for widget in self.descendants(parent):
            if isinstance(widget, tk.Label):
                actual = font.Font(root=self.root, font=widget.cget("font")).actual()
                if actual["weight"] == "bold" and actual["family"] == kai_family(self.root):
                    found.append(widget)
        return found

    def descendants(self, parent):
        for widget in parent.winfo_children():
            yield widget
            yield from self.descendants(widget)

    def extended_style(self, path):
        get_style = windll.user32.GetWindowLongPtrW
        get_style.argtypes = [wintypes.HWND, wintypes.INT]
        get_style.restype = wintypes.LPARAM
        return get_style(int(self.root.tk.call("wm", "frame", path), 0), -20)

    def show_wide(self, width=560):
        self.root.geometry(f"{width}x420")
        self.root.deiconify()
        self.root.update()
        self.panel.header.fit()
        self.root.update()

    def window_bounds(self):
        root = self.root
        return WindowBounds(root.winfo_x(), root.winfo_y(), root.winfo_width(), root.winfo_height())

    def show_at(self, bounds):
        self.root.deiconify()
        self.root.geometry(f"{bounds.width}x{bounds.height}+{bounds.x}+{bounds.y}")
        self.wait_until(lambda: self.window_bounds() == bounds)

    def reopen(self):
        self.close_root(self.root)
        self.root = self.make_root()
        self.panel = Panel(self.root, self.client, CredentialStore(self.profile), SettingsStore(self.profile),
                           ChatSource(lambda: self.snapshot))
        self.addCleanup(self.panel.jobs.executor.shutdown)
        self.root.deiconify()
        self.root.update()

    def header_control(self, cursor):
        return next(widget for widget in self.descendants(self.root)
                    if isinstance(widget, tk.Canvas) and widget.cget("cursor") == cursor)

    def drag(self, widget, dx, dy):
        x, y = widget.winfo_rootx() + 5, widget.winfo_rooty() + 5
        widget.event_generate("<ButtonPress-1>", x=5, y=5, rootx=x, rooty=y)
        widget.event_generate("<B1-Motion>", x=5 + dx, y=5 + dy, rootx=x + dx, rooty=y + dy)
        widget.event_generate("<ButtonRelease-1>", x=5 + dx, y=5 + dy, rootx=x + dx, rooty=y + dy)
        self.root.update()

    def primary_target(self):
        area = screens()[0].work
        return WindowBounds(area.x + 40, area.y + 30, 560, 420)

    def settle(self, seconds=0.45):
        deadline = monotonic() + seconds
        while monotonic() < deadline:
            self.root.update()
            sleep(0.01)

    def texts(self, widgets):
        return [str(widget.cget("text")) for widget in widgets if isinstance(widget, (tk.Label, ttk.Label))]

    def press_mouse_at(self, point):
        self.enterContext(patch.object(self.root, "winfo_pointerxy", side_effect=lambda: point))
        self.mouse_down[0] = True
        deadline = monotonic() + 0.5
        while monotonic() < deadline:
            self.root.update()
            sleep(0.01)
        self.mouse_down[0] = False
        self.root.update()

    def open_with_blocks(self, status="missing", **block):
        self.block_prefers = []
        self.instance = FakeInstance()
        self.show_calls = 0
        self.quit_calls = 0
        self.set_block(status, **block)
        self.close_root(self.root)
        self.root = self.make_root(withdrawn=False)
        self.panel = Panel(self.root, self.client, CredentialStore(self.profile), SettingsStore(self.profile),
                           ChatSource(lambda: self.snapshot), block_reader=self.read_block, instance=self.instance,
                           on_show_request=self.count_show, on_quit_request=self.count_quit)
        self.addCleanup(self.panel.jobs.executor.shutdown)
        self.root.update()

    def count_show(self):
        self.show_calls += 1

    def count_quit(self):
        self.quit_calls += 1

    def read_block(self, prefer):
        self.block_prefers.append(prefer)
        return self.block

    def set_block(self, status, *, windows=(), zones=(), corner=Corner.BOTTOM_RIGHT, addon_version=(0, 3, 0),
                  game_in_front=True):
        screen_list = screens()
        if windows is not None:
            windows = tuple(to_physical(window, screen_list) for window in windows)
        zones = tuple(to_physical(zone, screen_list) for zone in zones)
        snapshot = (replace(self.snapshot, game_windows=windows, addon_version=addon_version)
                    if status == "ok" else None)
        client = screen_list[0].physical_monitor
        self.block = BlockReading(status, snapshot, corner if status == "ok" else None, zones, client,
                                  game_in_front)

    def panel_shown(self):
        return self.root.winfo_ismapped() and self.panel.header.window.winfo_ismapped()

    def panel_hidden(self):
        return all(window.state() == "withdrawn" for window in (
            self.root, self.panel.header.window, self.panel.live_page.window, self.panel.live_page.backdrop,
            self.panel.channel_menu.window, self.panel.grip_area.window))

    def save_window(self, bounds, **settings):
        SettingsStore(self.profile).save(Settings(model_id="gpt-6-luna", window=bounds, **settings))


class FakeInstance:
    def __init__(self):
        self.requests = 0
        self.quit_requests = 0

    def show_requested(self):
        if not self.requests:
            return False
        self.requests -= 1
        return True

    def quit_requested(self):
        if not self.quit_requests:
            return False
        self.quit_requests -= 1
        return True
