import tkinter as tk
import unittest
from tkinter import font, ttk

from tk_case import TkCase

from azerlator import interface_text, theme
from azerlator.chat_source import CHANNELS
from azerlator.languages import UILanguage

INSTALLED_FAMILY = "Times New Roman"


def pixel(image, x, y):
    return "#{:02X}{:02X}{:02X}".format(*image.get(x, y))


class ThemeTests(TkCase):
    def setUp(self):
        self.root = self.make_root()

    def test_interface_fonts_use_the_family_of_the_interface_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        interface_text.use(UILanguage.JA)
        theme.ensure_styles(self.root, kai="KaiTi")
        face = font.Font(root=self.root, name=theme.UI_FONT, exists=True)
        note = font.Font(root=self.root, name=theme.NOTE_FONT, exists=True)
        self.assertEqual((face.cget("family"), face.cget("size")), ("Yu Gothic UI", 10))
        self.assertEqual((note.cget("family"), note.cget("size")), ("Yu Gothic UI", 9))
        label = tk.Label(self.root, font=theme.UI_FONT)
        self.assertEqual(font.Font(root=self.root, font=label.cget("font")).actual("family"), "Yu Gothic UI")

    def test_interface_fonts_default_to_yahei(self):
        theme.ensure_styles(self.root, kai="KaiTi")
        face = font.Font(root=self.root, name=theme.UI_FONT, exists=True)
        self.assertEqual((face.cget("family"), face.cget("size")), ("Microsoft YaHei UI", 10))
        theme.ensure_styles(self.root, kai="KaiTi")

    def test_channel_colors_match_wow_defaults(self):
        self.assertEqual(theme.CHANNEL_COLORS, {
            "say": "#FFFFFF", "yell": "#FF4040", "party": "#AAAAFF", "raid": "#FF7F00",
            "instance": "#FF7F00", "whisper": "#FF80FF", "bnet_whisper": "#00FAF6",
            "general": "#FFC0C0", "trade": "#FFC0C0", "channel": "#FFC0C0", "guild": "#40FF40",
            "officer": "#40C040", "raid_warning": "#FF4800", "emote": "#FF8040", "community": "#FFC0C0",
        })
        self.assertEqual(set(theme.CHANNEL_COLORS), set(CHANNELS))

    def test_gradient_runs_from_top_to_bottom_inside_its_edge(self):
        image = theme.vertical_gradient(self.root, "#A3241A", "#6A120C", "#3A1206", width=8, height=10)
        for x, y in ((0, 0), (7, 0), (0, 9), (7, 9), (0, 5), (7, 5), (3, 0), (3, 9)):
            self.assertEqual(pixel(image, x, y), "#3A1206", (x, y))
        self.assertEqual(pixel(image, 3, 1), "#A3241A")
        self.assertEqual(pixel(image, 3, 8), "#6A120C")

    def test_status_dot_is_filled_when_on_and_hollow_when_off(self):
        on = theme.status_dot(self.root, on=True)
        off = theme.status_dot(self.root, on=False)
        self.assertEqual(pixel(on, 5, 5), theme.LIVE_ON)
        self.assertTrue(off.transparency_get(5, 5))
        self.assertEqual(pixel(off, 5, 1), theme.NOTE)

    def test_styles_use_parchment_buttons_and_kai_tabs(self):
        images = theme.install_styles(self.root, kai=INSTALLED_FAMILY)
        self.assertTrue(images)
        style = ttk.Style(self.root)
        tab_font = font.Font(root=self.root, font=style.lookup("Chat.TNotebook.Tab", "font"))
        self.assertIn(INSTALLED_FAMILY, font.families(self.root))
        self.assertEqual(tab_font.cget("family"), INSTALLED_FAMILY)
        self.assertEqual(style.lookup("Action.TButton", "foreground").upper(), theme.GOLD)
        self.assertEqual(style.lookup("TCheckbutton", "background").upper(), theme.PARCHMENT)


if __name__ == "__main__":
    unittest.main()
