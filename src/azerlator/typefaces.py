import ctypes as ct
import tkinter as tk
from ctypes import wintypes as wt
from pathlib import Path
from tkinter import font

from azerlator import interface_text
from azerlator.languages import TargetLanguage, UILanguage

FONT_FILE = Path(__file__).with_name("fonts") / "NotoSansSC-VF.ttf"
LIVE_FAMILY = "Noto Sans SC Medium"
LIVE_POINTS = 10.5
LIVE_TEXT_POINTS = {"standard": LIVE_POINTS, "large": 13.0}
FALLBACK_POINTS = 10
UI_FAMILY = "Microsoft YaHei UI"
UI_FAMILIES = {
    UILanguage.ZH_HANS: ("Microsoft YaHei UI",),
    UILanguage.ZH_HANT: ("Microsoft JhengHei UI",),
    UILanguage.JA: ("Yu Gothic UI",),
    UILanguage.EN: ("Segoe UI",),
}
KAI_FAMILIES = {
    UILanguage.ZH_HANS: ("KaiTi", "STKaiti"),
    UILanguage.ZH_HANT: ("DFKai-SB", "KaiTi"),
    UILanguage.JA: (
        "UD デジタル 教科書体 NK", "UD Digi Kyokasho NK", "UD Digi Kyokasho NK-R",
        "游明朝", "Yu Mincho",
    ),
    UILanguage.EN: ("Georgia",),
}
SYSTEM_LIVE_FAMILIES = {
    TargetLanguage.ZH_HANT: ("Microsoft JhengHei UI", "bold"),
    TargetLanguage.JA: ("Yu Gothic UI Semibold", "normal"),
    TargetLanguage.KO: ("Malgun Gothic", "bold"),
}
FR_PRIVATE = 0x10

_add_font = ct.WinDLL("gdi32").AddFontResourceExW
_add_font.argtypes = [wt.LPCWSTR, wt.DWORD, wt.LPVOID]
_add_font.restype = ct.c_int


def register_private_font(path: Path) -> bool:
    return _add_font(str(path), FR_PRIVATE, None) > 0


def live_font(
    root: tk.Misc, *, registered: bool, target: TargetLanguage = TargetLanguage.ZH_HANS,
    points: float = LIVE_POINTS,
) -> tuple[str, int] | tuple[str, int, str]:
    installed = set(font.families(root))
    pixels = -round(points * float(root.tk.call("tk", "scaling")))
    system = SYSTEM_LIVE_FAMILIES.get(target)
    if system is not None and system[0] in installed:
        return system[0], pixels, system[1]
    if registered or LIVE_FAMILY in installed:
        return LIVE_FAMILY, pixels
    return UI_FAMILY, round(FALLBACK_POINTS * points / LIVE_POINTS)


def ui_family(root: tk.Misc) -> str:
    installed = set(font.families(root))
    candidates = UI_FAMILIES[interface_text.current()]
    return next((name for name in candidates if name in installed), UI_FAMILY)


def kai_family(root: tk.Misc) -> str:
    installed = set(font.families(root))
    language = interface_text.current()
    for name in KAI_FAMILIES[language]:
        if name in installed:
            return name
    return next((name for name in UI_FAMILIES[language] if name in installed), UI_FAMILY)
