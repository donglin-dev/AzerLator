import tkinter as tk
from collections.abc import Iterator
from tkinter import ttk

from azerlator.game_chat_open import CLICKABLE_CHANNELS
from azerlator.overlay_mouse import ClickTarget, LinkKind, wheel_lines
from azerlator.panel_state import PanelState, TranslationRow, View
from azerlator.panel_text import channel_label, text
from azerlator.panel_widgets import text_box
from azerlator.theme import (
    CHANNEL_COLORS,
    CLEAR,
    LIVE_BACKDROP,
    LIVE_DETAIL,
    LIVE_WAITING,
)
from azerlator.window_activation import (
    let_clicks_through,
    show_without_activation,
    window_below,
)
from azerlator.window_placement import WindowBounds

SCROLL_REVEAL_DISTANCE = 24

type LiveFont = tuple[str, int] | tuple[str, int, str]


def ignore_layout_change() -> None:
    return None


class LivePage:
    def __init__(self, root: tk.Tk, state: PanelState, message_font: LiveFont,
                 detail_font: LiveFont) -> None:
        self._root = root
        self._state = state
        self._message_font = message_font
        self._detail_font = detail_font
        self._row_starts: list[tuple[int, str]] = []
        self._links: list[tuple[str, str, int, LinkKind]] = []
        self._pending_wheel = 0
        self.on_layout_changed = ignore_layout_change
        self._scrollbar_dragging = False
        backdrop = self.backdrop = tk.Toplevel(root, bg=LIVE_BACKDROP)
        backdrop.withdraw()
        backdrop.title(text.BACKDROP_TITLE)
        backdrop.overrideredirect(True)
        backdrop.attributes("-topmost", True)
        backdrop.attributes("-alpha", state.settings.backdrop_alpha)
        backdrop.bind("<Map>", lambda event: let_clicks_through(backdrop, str(backdrop))
                      if event.widget is backdrop else None)

    def build(self, page: tk.Frame) -> None:
        page.configure(bg=CLEAR)
        scrollbar = self._scrollbar = ttk.Scrollbar(page, style="Vertical.TScrollbar")
        page.rowconfigure(0, weight=1)
        page.columnconfigure(0, weight=1)
        page.columnconfigure(1, minsize=scrollbar.winfo_reqwidth())
        self.transcript = text_box(page, height=3)
        self.transcript.grid(row=0, column=0, sticky="nsew")
        self.transcript.configure(bg=CLEAR, highlightthickness=0, state="disabled", yscrollcommand=self._view_moved)
        self.transcript.bind("<Configure>", self._follow_transcript_on_resize)
        self.transcript.bind("<Configure>", lambda _event: self.sync_backdrop(), add="+")
        self.transcript.bind("<Configure>", lambda _event: self.on_layout_changed(), add="+")
        self.transcript.bindtags(tuple(tag for tag in self.transcript.bindtags() if tag != "Text"))
        self.transcript.bind("<MouseWheel>", lambda event: self.turn_wheel(event.delta))
        scrollbar.configure(command=self.transcript.yview)
        scrollbar.bind("<ButtonPress-1>", lambda _event: self._set_scrollbar_dragging(True))
        scrollbar.bind("<ButtonRelease-1>", lambda _event: self._set_scrollbar_dragging(False))
        self.transcript.configure(font=self._detail_font)
        for channel, color in CHANNEL_COLORS.items():
            self.transcript.tag_configure(f"channel:{channel}", foreground=color, wrap="char")
        self.transcript.tag_configure("waiting", foreground=LIVE_WAITING, wrap="char")
        self.transcript.tag_configure("detail", foreground=LIVE_DETAIL)
        self.transcript.tag_configure("message", spacing1=4, font=self._message_font)

    def _view_moved(self, first: str, last: str) -> None:
        self._scrollbar.set(first, last)
        self.on_layout_changed()

    def has_messages(self) -> bool:
        return bool(self.transcript.compare("end-1c", ">", "1.0"))

    def text_area(self) -> WindowBounds:
        root, top = self._root, self.transcript.winfo_rooty()
        return WindowBounds(root.winfo_rootx(), top, root.winfo_width(), root.winfo_rooty() + root.winfo_height() - top)

    def turn_wheel(self, delta: int) -> None:
        lines, self._pending_wheel = wheel_lines(self._pending_wheel, delta)
        if lines:
            self.scroll_lines(lines)

    def scroll_lines(self, lines: int) -> None:
        self.transcript.yview_scroll(lines, "units")
        self.on_layout_changed()

    def links(self) -> tuple[tuple[str, str, int, LinkKind], ...]:
        return tuple(self._links)

    def click_targets(self) -> tuple[ClickTarget, ...]:
        output = self.transcript
        top, bottom = output.index("@0,0"), output.index(f"@{output.winfo_width()},{output.winfo_height()}")
        return tuple(
            ClickTarget(bounds, order, kind) for start, end, order, kind in self._links
            if output.compare(end, ">", top) and output.compare(start, "<=", bottom)
            for bounds in self._visible_parts(start, end)
        )

    def _visible_parts(self, start: str, end: str) -> Iterator[WindowBounds]:
        output = self.transcript
        left, top = output.winfo_rootx(), output.winfo_rooty()
        lines: dict[int, tuple[int, int, int]] = {}
        index = start
        while output.compare(index, "<", end):
            box = output.bbox(index)
            if box:
                x, y, width, height = box
                first, _last, tallest = lines.get(y, (x, x, 0))
                lines[y] = min(first, x), x + width, max(tallest, height)
            index = output.index(f"{index} + 1 chars")
        for y, (first, last, height) in lines.items():
            yield WindowBounds(left + first, top + y, last - first, height)

    def sync_backdrop(self) -> None:
        backdrop = self.backdrop
        shown = (self._root.winfo_ismapped() and self._state.view == View.LIVE
                 and self._state.settings.backdrop_alpha > 0 and self.has_messages())
        if not shown:
            if backdrop.state() != "withdrawn":
                backdrop.withdraw()
            return
        area = self.text_area()
        geometry = f"{area.width}x{area.height}+{area.x}+{area.y}"
        if backdrop.geometry() != geometry:
            backdrop.geometry(geometry)
        if backdrop.state() == "withdrawn":
            show_without_activation(backdrop, str(backdrop))
        if not self._backdrop_below_text():
            backdrop.lower(self._root)

    def _backdrop_below_text(self) -> bool:
        backdrop = int(self._root.tk.call("wm", "frame", str(self.backdrop)), 0)
        return window_below(int(self._root.tk.call("wm", "frame", str(self._root)), 0)) == backdrop

    def set_backdrop_alpha(self, level: float) -> None:
        self.backdrop.attributes("-alpha", level)
        self.sync_backdrop()

    def _follow_transcript_on_resize(self, _event: tk.Event) -> None:
        if self._scrollbar.get()[1] == 1:
            self.transcript.yview("end")

    def _set_scrollbar_dragging(self, dragging: bool) -> None:
        self._scrollbar_dragging = dragging

    def stop_scrollbar_drag(self) -> None:
        self._scrollbar_dragging = False

    def update_scrollbar(self) -> None:
        scrollbar = self._scrollbar
        transcript = self.transcript
        first, last = scrollbar.get()
        overflow = (first > 0 or last < 1) and transcript.compare("end-1c", ">", "1.0")
        if transcript.winfo_ismapped() and overflow:
            page = transcript.master
            right = page.winfo_rootx() + page.winfo_width()
            top = page.winfo_rooty()
            x, y = self._root.winfo_pointerxy()
            if self._scrollbar_dragging or (abs(x - right) <= SCROLL_REVEAL_DISTANCE and top <= y < top + page.winfo_height()):
                scrollbar.grid(row=0, column=1, sticky="ns")
                return
        scrollbar.grid_remove()

    def _reading_anchor(self) -> tuple[int, int] | None:
        output = self.transcript
        top = output.index("@0,0")
        row = next(((order, start) for order, start in reversed(self._row_starts)
                    if output.compare(start, "<=", top)), None)
        if row is None:
            return None
        order, start = row
        offset = output.count(start, top, "chars") if output.compare(start, "<", top) else None
        return order, offset[0] if offset else 0

    def _restore_anchor(self, anchor: tuple[int, int]) -> None:
        order, offset = anchor
        row = next(((kept, start) for kept, start in self._row_starts if kept >= order), None)
        if row is None:
            self.transcript.see("end")
        else:
            self.transcript.yview(f"{row[1]} + {offset if row[0] == order else 0} chars")

    def _position(self) -> tuple[int, int] | None:
        return None if self.transcript.yview()[1] == 1 else self._reading_anchor()

    def _return_to(self, position: tuple[int, int] | None) -> None:
        if position is None:
            self.transcript.see("end")
        else:
            self._restore_anchor(position)

    def set_message_font(self, message_font: LiveFont) -> None:
        position = self._position()
        self.transcript.tag_configure("message", font=message_font)
        self._return_to(position)
        self.on_layout_changed()

    def render(self, *, follow_latest: bool = False) -> None:
        output = self.transcript
        position = None if follow_latest else self._position()
        output.configure(state="normal")
        output.delete("1.0", "end")
        self._row_starts = []
        self._links = []
        for index, row in enumerate(self._state.visible_translations()):
            if index:
                output.insert("end", "\n", ())
            self._row_starts.append((row.order, output.index("end-1c")))
            colored = (f"channel:{row.channel}", "message")
            self._insert_prefix(row, colored)
            output.insert("end", row.text or text.WAITING_TRANSLATION, ("waiting", "message") if row.text is None else colored)
            for detail in (row.original, row.explanation):
                if detail:
                    output.insert("end", "\n", ())
                    output.insert("end", detail, "detail")
        self._return_to(position)
        output.configure(state="disabled")
        self.sync_backdrop()
        self.on_layout_changed()

    def _insert_prefix(self, row: TranslationRow, tags: tuple[str, ...]) -> None:
        before, between, after = text.MESSAGE_PREFIX.split("{}")
        channel = f"{before}{row.channel_name or channel_label(row.channel)}{between.rstrip()}"
        gap = between[len(between.rstrip()):]
        before_name, after_name = (text.WHISPER_TO if row.outgoing_whisper else "{}").split("{}")
        channel_start = self._insert(channel, tags)
        channel_end = self._insert(gap + before_name, tags)
        name_start = self._insert(row.sender, tags)
        name_end = self._insert(after_name + after, tags)
        if row.channel in CLICKABLE_CHANNELS:
            self._links.append((channel_start, channel_end, row.order, LinkKind.CHANNEL))
        self._links.append((name_start, name_end, row.order, LinkKind.NAME))

    def _insert(self, part: str, tags: tuple[str, ...]) -> str:
        start = self.transcript.index("end-1c")
        self.transcript.insert("end", part, tags)
        return start
