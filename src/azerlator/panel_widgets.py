import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk

from azerlator.theme import (
    CLEAR,
    FIELD,
    FIELD_EDGE,
    FRAME_DARK,
    FRAME_LIGHT,
    HEADING,
    INK,
    NOTE,
    NOTE_FONT,
    PARCHMENT,
    RULE,
    UI_FONT,
    blend,
)
from azerlator.window_activation import keep_inactive_on_click, mouse_pressed

MENU_CLICK_POLL_MS = 30
CORNER = 10


def ignore_close_request() -> None:
    return None


def entry(parent: tk.Misc, *, show: str = "", textvariable: tk.StringVar | None = None) -> tk.Entry:
    return tk.Entry(parent, show=show, textvariable=textvariable, bg=FIELD, fg=INK, insertbackground=INK, font=UI_FONT,
                    highlightthickness=1, highlightbackground=FIELD_EDGE, highlightcolor=HEADING,
                    relief="flat", bd=4, width=1)


def take_keyboard_on_click(field: tk.Misc) -> None:
    field.bind("<ButtonPress-1>", lambda _event: field.focus_force(), add="+")


def label(parent: tk.Misc, text: str, *, color: str = INK,
          face: str | tuple[str, int] | tuple[str, int, str] = UI_FONT) -> tk.Label:
    return tk.Label(parent, text=text, font=face, bg=PARCHMENT, fg=color, anchor="w", justify="left")


def note(parent: tk.Misc, text: str) -> tk.Label:
    line = label(parent, text, color=NOTE, face=NOTE_FONT)
    line.configure(wraplength=240)
    line.bind("<Configure>", lambda event: line.configure(wraplength=max(1, event.width)))
    return line


def heading(parent: tk.Misc, text: str, kai: str) -> tk.Frame:
    row = tk.Frame(parent, bg=PARCHMENT)
    label(row, text, color=HEADING, face=(kai, 11, "bold")).pack(side="left")
    rule = tk.Canvas(row, height=3, width=1, bg=PARCHMENT, borderwidth=0, highlightthickness=0)
    rule.pack(side="left", fill="x", expand=True, padx=(8, 0))
    rule.bind("<Configure>", draw_rule)
    return row


def draw_rule(event: tk.Event) -> None:
    canvas = event.widget
    canvas.delete("all")
    steps = max(1, event.width // 4)
    for step in range(steps):
        color = blend(RULE, PARCHMENT, step / steps)
        canvas.create_line(step * 4, 1, step * 4 + 4, 1, fill=color)


def text_box(parent: tk.Misc, *, height: int) -> tk.Text:
    return tk.Text(parent, height=height, width=1, font=UI_FONT, wrap="word", bg=FIELD, fg=INK,
                   insertbackground=INK, selectbackground=FRAME_LIGHT, selectforeground=INK,
                   highlightthickness=1, highlightbackground=FIELD_EDGE, highlightcolor=HEADING,
                   borderwidth=0, padx=8, pady=6)


def corner(parent: tk.Frame) -> tk.Canvas:
    canvas = tk.Canvas(parent, width=CORNER, height=CORNER, bg=CLEAR, borderwidth=0, highlightthickness=0)
    middle = CORNER // 2
    canvas.create_polygon(middle, 0, CORNER - 1, middle, middle, CORNER - 1, 0, middle,
                          fill=FRAME_DARK, outline=FRAME_LIGHT)
    return canvas


def popup(root: tk.Tk, title: str) -> tuple[tk.Toplevel, tk.Frame]:
    menu = tk.Toplevel(root, bg=FRAME_DARK)
    menu.withdraw()
    menu.title(title)
    menu.overrideredirect(True)
    menu.attributes("-topmost", True)
    menu.bind("<Map>", lambda event: keep_inactive_on_click(menu, str(menu)) if event.widget is menu else None)
    edge = tk.Frame(menu, bg=FRAME_LIGHT)
    edge.pack(fill="both", expand=True, padx=2, pady=2)
    content = tk.Frame(edge, bg=PARCHMENT, padx=8, pady=6)
    content.pack(fill="both", expand=True, padx=1, pady=1)
    return menu, content


def scrolling_form(page: tk.Frame, build: Callable[[tk.Frame], None]) -> tk.Canvas:
    page.columnconfigure(0, weight=1)
    page.rowconfigure(0, weight=1)
    viewport = tk.Canvas(page, bg=PARCHMENT, highlightthickness=0, borderwidth=0, yscrollincrement=20)
    viewport.grid(row=0, column=0, sticky="nsew")
    scrollbar = ttk.Scrollbar(page, command=viewport.yview)
    page.columnconfigure(1, minsize=scrollbar.winfo_reqwidth())
    content = tk.Frame(viewport, bg=PARCHMENT, padx=10, pady=8)
    window = viewport.create_window(0, 0, window=content, anchor="nw")
    viewport.bind("<Configure>", lambda event: viewport.itemconfigure(window, width=event.width))
    content.bind("<Configure>", lambda _event: viewport.configure(scrollregion=viewport.bbox(window)))

    def show_scrollbar(first: str, last: str) -> None:
        scrollbar.set(first, last)
        if float(first) > 0 or float(last) < 1:
            scrollbar.grid(row=0, column=1, sticky="ns")
        else:
            scrollbar.grid_remove()

    def scroll(event: tk.Event) -> str | None:
        if not event.delta:
            return None
        if isinstance(event.widget, tk.Text):
            first, last = event.widget.yview()
            if (event.delta < 0 and last < 1) or (event.delta > 0 and first > 0):
                return None
        steps = max(1, abs(event.delta) // 120)
        viewport.yview_scroll(steps if event.delta < 0 else -steps, "units")
        return "break"

    def reveal_focused(event: tk.Event) -> None:
        focused = event.widget

        def reveal() -> None:
            if not viewport.winfo_viewable() or viewport.focus_displayof() != focused:
                return
            top = focused.winfo_rooty() - viewport.winfo_rooty()
            bottom = top + focused.winfo_height() - viewport.winfo_height()
            if top < 0 or bottom > 0:
                viewport.yview_moveto((viewport.canvasy(0) + (top if top < 0 else bottom)) / content.winfo_height())

        viewport.after_idle(reveal)

    def bind_control(widget: tk.Misc) -> None:
        widget.bind("<MouseWheel>", scroll)
        widget.bind("<FocusIn>", reveal_focused, add="+")
        for child in widget.winfo_children():
            bind_control(child)

    viewport.configure(yscrollcommand=show_scrollbar)
    viewport.bind("<MouseWheel>", scroll)
    build(content)
    for widget in viewport.winfo_children():
        bind_control(widget)
    return viewport


class OutsidePressWatch:
    def __init__(self, root: tk.Tk, windows: tuple[tk.Misc, ...], close: Callable[[], None]) -> None:
        self._root = root
        self._windows = windows
        self._close = close
        self._press_seen = False
        self._poll: str | None = None

    def start(self) -> None:
        self.stop()
        self._press_seen = mouse_pressed()
        self._schedule()

    def stop(self) -> None:
        if self._poll is not None:
            self._root.after_cancel(self._poll)
            self._poll = None

    def _schedule(self) -> None:
        self._poll = self._root.after(MENU_CLICK_POLL_MS, self._check)

    def _check(self) -> None:
        self._poll = None
        pressed = mouse_pressed()
        if pressed and not self._press_seen and not self._pointer_inside():
            self._close()
            return
        self._press_seen = pressed
        self._schedule()

    def _pointer_inside(self) -> bool:
        x, y = self._root.winfo_pointerxy()
        return any(widget.winfo_rootx() <= x < widget.winfo_rootx() + widget.winfo_width()
                   and widget.winfo_rooty() <= y < widget.winfo_rooty() + widget.winfo_height()
                   for widget in self._windows)


class ChoiceMenu:
    def __init__(self, root: tk.Tk, parent: tk.Misc, title: str, labels: Sequence[str],
                 on_choose: Callable[[int], None]) -> None:
        self._on_choose = on_choose
        self.button = ttk.Button(parent, command=self.toggle)
        self.menu, content = popup(root, title)
        self._chosen = tk.IntVar(self.menu)
        self.items = [ttk.Radiobutton(content, text=name, value=index, variable=self._chosen, command=self._choose)
                      for index, name in enumerate(labels)]
        for item in self.items:
            item.pack(anchor="w")
        self._watch = OutsidePressWatch(root, (self.menu, self.button), self.close)

    def show(self, index: int) -> None:
        self._chosen.set(index)
        self.button.configure(text=f"{self.items[index].cget('text')} ▾")

    def toggle(self) -> None:
        if self.menu.state() != "withdrawn":
            self.close()
            return
        button = self.button
        self.menu.geometry(f"+{button.winfo_rootx()}+{button.winfo_rooty() + button.winfo_height()}")
        self.menu.deiconify()
        self.menu.lift()
        self._watch.start()

    def close(self) -> None:
        self._watch.stop()
        if self.menu.state() != "withdrawn":
            self.menu.withdraw()

    def _choose(self) -> None:
        self.close()
        self._on_choose(self._chosen.get())
