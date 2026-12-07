import tkinter as tk
import weakref
from tkinter import font, ttk

from azerlator.typefaces import ui_family

CLEAR = "#010203"
PARCHMENT = "#E3D3AA"
PARCHMENT_LIGHT = "#ECDFBD"
PARCHMENT_SHADE = "#D3C08F"
INK = "#2B1D0E"
NOTE = "#6B5640"
HEADING = "#5A1A0A"
RULE = "#8A6A42"
FIELD = "#F6EFD9"
FIELD_DISABLED = "#E4DAC0"
FIELD_EDGE = "#8A6D48"
BOX_EDGE = "#6B4A28"
WOOD = "#3C2713"
WOOD_DIM = "#30200F"
WOOD_LIT = "#54391F"
ICON = "#D8BF86"
TAB_TEXT = "#E0CFA6"
BUTTON_TEXT = "#F3E2B5"
ALERT = "#8C1C13"
GOLD = "#FFD100"
LIVE_BACKDROP = "#000000"
LIVE_DETAIL = "#D9D9D9"
LIVE_WAITING = "#A0A0A0"
LIVE_ON = "#40FF40"
FRAME_DARK = "#4A3119"
FRAME_LIGHT = "#C9A86A"
UI_FONT = "AzerLatorUI"
NOTE_FONT = "AzerLatorNote"
UI_POINTS = 10
NOTE_POINTS = 9
CHANNEL_COLORS = {
    "say": "#FFFFFF", "yell": "#FF4040", "party": "#AAAAFF", "raid": "#FF7F00",
    "instance": "#FF7F00", "whisper": "#FF80FF", "bnet_whisper": "#00FAF6",
    "general": "#FFC0C0", "trade": "#FFC0C0", "channel": "#FFC0C0", "guild": "#40FF40",
    "officer": "#40C040", "raid_warning": "#FF4800", "emote": "#FF8040", "community": "#FFC0C0",
}
BUTTON = ("#5A3D20", "#3A2612", "#2E1D0E")
BUTTON_PRESSED = ("#7A5530", "#4A3119", "#2E1D0E")
BUTTON_DISABLED = ("#9C8662", "#86704E", "#6B5A40")
ACTION = ("#A3241A", "#6A120C", "#3A1206")
ACTION_PRESSED = ("#BD3527", "#7E1A12", "#3A1206")
TAB_SELECTED = (PARCHMENT_LIGHT, FRAME_LIGHT)
IDLE_TABS = "Idle.Chat.TNotebook"
TAB_NORMAL = (WOOD_DIM, BOX_EDGE)
TAB_HOVER = (WOOD_LIT, BOX_EDGE)
RUN_GREEN = "#2E7D1E"
STYLE_MARKER_ELEMENT = "Parchment.Button.face"
_installed_styles: weakref.WeakKeyDictionary[tk.Misc, list[tk.PhotoImage]] = weakref.WeakKeyDictionary()
_installed_fonts: weakref.WeakKeyDictionary[tk.Misc, list[font.Font]] = weakref.WeakKeyDictionary()


def blend(start: str, end: str, amount: float) -> str:
    first = [int(start[index:index + 2], 16) for index in (1, 3, 5)]
    second = [int(end[index:index + 2], 16) for index in (1, 3, 5)]
    return "#{:02X}{:02X}{:02X}".format(*(round(a + (b - a) * amount) for a, b in zip(first, second, strict=True)))


def vertical_gradient(master: tk.Misc, top: str, bottom: str, edge: str, *, width: int, height: int) -> tk.PhotoImage:
    image = tk.PhotoImage(master=master, width=width, height=height)
    image.put(edge, (0, 0, width, height))
    inner = max(1, height - 3)
    for y in range(1, height - 1):
        image.put(blend(top, bottom, (y - 1) / inner), (1, y, width - 1, y + 1))
    return image


def pixel_icon(master: tk.Misc, rows: tuple[str, ...], color: str) -> tk.PhotoImage:
    image = tk.PhotoImage(master=master, width=len(rows[0]), height=len(rows))
    for y, row in enumerate(rows):
        for x, mark in enumerate(row):
            if mark == "#":
                image.put(color, (x, y))
    return image


def swatch(master: tk.Misc, color: str, size: int = 8) -> tk.PhotoImage:
    image = tk.PhotoImage(master=master, width=size, height=size)
    image.put(color, (0, 0, size, size))
    return image


def status_dot(master: tk.Misc, *, on: bool) -> tk.PhotoImage:
    image = tk.PhotoImage(master=master, width=11, height=11)
    for y in range(11):
        for x in range(11):
            distance = ((x - 5) ** 2 + (y - 5) ** 2) ** 0.5
            if distance <= 4.5 and (on or distance > 3.2):
                image.put(LIVE_ON if on else NOTE, (x, y))
    return image


def status_mark(master: tk.Misc, *, filled: bool, square: bool, color: str, size: int = 11) -> tk.PhotoImage:
    image = tk.PhotoImage(master=master, width=size, height=size)
    if square:
        inset = max(1, round(size * 0.12))
        image.put(color, (inset, inset, size - inset, size - inset))
        return image
    center = (size - 1) / 2
    radius = size / 2 - 0.5
    ring = radius - max(1.3, size * 0.12)
    for y in range(size):
        for x in range(size):
            distance = ((x - center) ** 2 + (y - center) ** 2) ** 0.5
            if distance <= radius and (filled or distance > ring):
                image.put(color, (x, y))
    return image


def _check_box(master: tk.Misc, *, checked: bool, field: str, edge: str, mark: str) -> tk.PhotoImage:
    image = tk.PhotoImage(master=master, width=18, height=13)
    image.put(edge, (0, 0, 13, 13))
    image.put(field, (1, 1, 12, 12))
    if checked:
        for x, y in ((3, 6), (4, 7), (5, 8), (6, 7), (7, 6), (8, 5), (9, 4), (10, 3)):
            image.put(mark, (x, y, x + 1, y + 2))
    return image


def _switch(master: tk.Misc, *, on: bool, enabled: bool = True) -> tk.PhotoImage:
    track = vertical_gradient(master, *ACTION, width=30, height=16) if on else vertical_gradient(
        master, "#B8A47E", "#A08A62", BOX_EDGE, width=30, height=16)
    knob = GOLD if on else (FIELD if enabled else "#CFC3A6")
    left = 16 if on else 2
    for y in range(16):
        for x in range(12):
            if ((x - 5.5) ** 2 + (y - 7.5) ** 2) <= 30:
                track.put(knob, (left + x, y))
    return track


def _tab_face(master: tk.Misc, fill: str, edge: str) -> tk.PhotoImage:
    picture = tk.PhotoImage(master=master, width=12, height=10)
    for y in range(10):
        inset = max(0, 3 - y)
        picture.put(fill, (inset, y, 12 - inset, y + 1))
        if y == 0:
            picture.put(edge, (inset, y, 12 - inset, y + 1))
        else:
            picture.put(edge, (inset, y))
            picture.put(edge, (11 - inset, y))
    return picture


def install_styles(root: tk.Tk, *, kai: str) -> list[tk.PhotoImage]:
    style = ttk.Style(root)
    style.theme_use("clam")
    images: list[tk.PhotoImage] = []

    def keep(image: tk.PhotoImage) -> tk.PhotoImage:
        images.append(image)
        return image

    def face(colors: tuple[str, str, str]) -> tk.PhotoImage:
        return keep(vertical_gradient(root, *colors, width=16, height=24))

    disabled = face(BUTTON_DISABLED)
    style.element_create("Parchment.Button.face", "image", face(BUTTON), ("disabled", disabled),
                         ("pressed", face(BUTTON_PRESSED)), ("active", face(BUTTON_PRESSED)),
                         border=3, sticky="nsew")
    style.element_create("Action.Button.face", "image", face(ACTION), ("disabled", disabled),
                         ("pressed", face(ACTION_PRESSED)), ("active", face(ACTION_PRESSED)),
                         border=3, sticky="nsew")
    for name, element in (("TButton", "Parchment.Button.face"), ("Action.TButton", "Action.Button.face")):
        style.layout(name, [(element, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [
                ("Button.focus", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]}),
            ]}),
        ]})])
    style.configure("TButton", font=UI_FONT, padding=(10, 3), foreground=BUTTON_TEXT, focuscolor=GOLD,
                    anchor="center")
    style.map("TButton", foreground=[("disabled", "#E6D8B8")])
    style.configure("Action.TButton", font=(ui_family(root), UI_POINTS, "bold"), foreground=GOLD)
    style.map("Action.TButton", foreground=[("disabled", "#E6D8B8")])

    def box(checked: bool, enabled: bool) -> tk.PhotoImage:
        return keep(_check_box(root, checked=checked, field=FIELD if enabled else FIELD_DISABLED,
                               edge=BOX_EDGE if enabled else "#A08A6A", mark=HEADING if enabled else "#9C7E66"))

    style.element_create("Parchment.Checkbutton.indicator", "image", box(False, True),
                         ("disabled", "selected", box(True, False)), ("selected", box(True, True)),
                         ("disabled", box(False, False)), sticky="")
    style.element_create("Switch.Checkbutton.indicator", "image", keep(_switch(root, on=False)),
                         ("disabled", "selected", keep(_switch(root, on=True))),
                         ("selected", keep(_switch(root, on=True))),
                         ("disabled", keep(_switch(root, on=False, enabled=False))), sticky="", padding=(0, 0, 6, 0))
    for name, element in (("TCheckbutton", "Parchment.Checkbutton.indicator"),
                          ("Switch.TCheckbutton", "Switch.Checkbutton.indicator")):
        style.layout(name, [("Checkbutton.padding", {"sticky": "nsew", "children": [
            (element, {"side": "left", "sticky": ""}),
            ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                ("Checkbutton.label", {"sticky": "nsew"}),
            ]}),
        ]})])
    style.configure("TCheckbutton", font=UI_FONT, foreground=INK, background=PARCHMENT, focuscolor=RULE,
                    padding=(0, 2))
    style.map("TCheckbutton", background=[("active", PARCHMENT)], foreground=[("disabled", NOTE)])
    style.configure("Switch.TCheckbutton", font=UI_FONT, foreground=INK, background=PARCHMENT)
    style.map("Switch.TCheckbutton", background=[("active", PARCHMENT)], foreground=[("disabled", NOTE)])

    style.configure("TRadiobutton", font=UI_FONT, foreground=INK, background=PARCHMENT, focuscolor=RULE,
                    indicatorbackground=FIELD, indicatorforeground=HEADING, upperbordercolor=BOX_EDGE,
                    lowerbordercolor=BOX_EDGE, padding=(0, 2))
    style.map("TRadiobutton", background=[("active", PARCHMENT)], foreground=[("disabled", NOTE)],
              indicatorbackground=[("pressed", FIELD)])

    style.configure("TCombobox", font=UI_FONT, padding=3, foreground=INK, fieldbackground=FIELD,
                    background=PARCHMENT_SHADE, bordercolor=FIELD_EDGE, lightcolor=FIELD, darkcolor=FIELD,
                    arrowcolor=HEADING, selectbackground=FIELD, selectforeground=INK)
    style.map("TCombobox", fieldbackground=[("readonly", FIELD), ("disabled", FIELD_DISABLED)],
              foreground=[("readonly", INK), ("disabled", NOTE)], selectbackground=[("readonly", FIELD)],
              selectforeground=[("readonly", INK)])

    normal_tab = keep(_tab_face(root, *TAB_NORMAL))
    hover_tab = keep(_tab_face(root, *TAB_HOVER))
    style.element_create("ChatTab.face", "image", normal_tab, ("selected", keep(_tab_face(root, *TAB_SELECTED))),
                         ("active", hover_tab), border=(4, 4, 4, 1), sticky="nsew")
    style.element_create("IdleChatTab.face", "image", normal_tab, ("active", hover_tab), border=(4, 4, 4, 1),
                         sticky="nsew")
    for notebook, face, selected in (("Chat.TNotebook", "ChatTab.face", [("selected", HEADING)]),
                                     (IDLE_TABS, "IdleChatTab.face", [])):
        style.configure(notebook, background=WOOD, borderwidth=0, tabmargins=0)
        style.layout(notebook, [("Notebook.padding", {"sticky": "nsew"})])
        style.layout(f"{notebook}.Tab", [(face, {"sticky": "nsew", "children": [
            ("Notebook.padding", {"sticky": "nsew", "children": [
                ("Notebook.focus", {"sticky": "nsew", "children": [("Notebook.label", {"sticky": ""})]}),
            ]}),
        ]})])
        style.configure(f"{notebook}.Tab", font=(kai, 11), padding=(6, 2), foreground=TAB_TEXT,
                        focuscolor=FRAME_LIGHT)
        style.map(f"{notebook}.Tab", foreground=[*selected, ("active", BUTTON_TEXT)], padding=[("selected", (6, 2))])

    style.configure("Chrome.TButton", font=UI_FONT, padding=(5, 1), background=WOOD, foreground=TAB_TEXT,
                    bordercolor=WOOD, lightcolor=WOOD, darkcolor=WOOD, focuscolor=FRAME_LIGHT)
    style.layout("Chrome.TButton", [("Button.border", {"sticky": "nsew", "border": "1", "children": [
        ("Button.padding", {"sticky": "nsew", "children": [
            ("Button.focus", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]}),
        ]}),
    ]})])
    style.map("Chrome.TButton", background=[("selected", WOOD_LIT), ("active", WOOD_LIT)],
              bordercolor=[("selected", BOX_EDGE)], lightcolor=[("selected", WOOD_LIT), ("active", WOOD_LIT)],
              darkcolor=[("selected", WOOD_LIT), ("active", WOOD_LIT)],
              foreground=[("selected", GOLD), ("active", BUTTON_TEXT)])

    style.configure("Vertical.TScrollbar", background="#A88B5C", troughcolor=PARCHMENT_SHADE, bordercolor=BOX_EDGE,
                    arrowcolor=HEADING, lightcolor="#BFA273", darkcolor="#8A6D48", width=10, arrowsize=11,
                    gripcount=0)
    style.map("Vertical.TScrollbar", background=[("pressed", "#7A5A34"), ("active", "#96784A")])
    _installed_styles[root] = images
    return images


def ensure_fonts(root: tk.Tk) -> None:
    if root in _installed_fonts:
        return
    family = ui_family(root)
    _installed_fonts[root] = [
        font.Font(root=root, name=UI_FONT, family=family, size=UI_POINTS),
        font.Font(root=root, name=NOTE_FONT, family=family, size=NOTE_POINTS),
    ]


def ensure_styles(root: tk.Tk, *, kai: str) -> list[tk.PhotoImage]:
    ensure_fonts(root)
    images = _installed_styles.get(root)
    if images is None:
        installed = STYLE_MARKER_ELEMENT in ttk.Style(root).element_names()
        images = [] if installed else install_styles(root, kai=kai)
        _installed_styles[root] = images
    return images
