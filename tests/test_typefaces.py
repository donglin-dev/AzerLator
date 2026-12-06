import unittest
from unittest.mock import patch

from tk_case import TkCase

from azerlator import interface_text, typefaces
from azerlator.languages import TargetLanguage, UILanguage
from azerlator.typefaces import (
    FONT_FILE,
    LIVE_FAMILY,
    LIVE_TEXT_POINTS,
    kai_family,
    live_font,
    register_private_font,
    ui_family,
)


class TypefaceTests(TkCase):
    def setUp(self):
        self.root = self.make_root()

    def test_bundled_font_and_license_ship_with_the_package(self):
        self.assertTrue(FONT_FILE.is_file())
        license_text = (FONT_FILE.parent / "OFL.txt").read_text(encoding="utf-8")
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", license_text)

    def test_private_registration_uses_fr_private(self):
        for added, expected in ((1, True), (0, False)):
            with self.subTest(added=added), patch.object(typefaces, "_add_font", return_value=added) as add:
                self.assertIs(register_private_font(FONT_FILE), expected)
                add.assert_called_once_with(str(FONT_FILE), 0x10, None)
        self.assertTrue(register_private_font(FONT_FILE))

    def test_live_font_is_noto_medium_at_ten_and_a_half_points(self):
        scaling = float(self.root.tk.call("tk", "scaling"))
        self.assertEqual(live_font(self.root, registered=True), (LIVE_FAMILY, -round(10.5 * scaling)))
        self.assertEqual(LIVE_FAMILY, "Noto Sans SC Medium")

    def test_live_font_falls_back_to_yahei_when_registration_fails(self):
        with patch.object(typefaces.font, "families", return_value=("Microsoft YaHei UI", "KaiTi")):
            self.assertEqual(live_font(self.root, registered=False), ("Microsoft YaHei UI", 10))

    def test_kai_family_falls_back_in_order(self):
        for installed, expected in ((("KaiTi", "STKaiti"), "KaiTi"), (("STKaiti",), "STKaiti"),
                                    (("SimSun",), "Microsoft YaHei UI")):
            with self.subTest(installed=installed), patch.object(typefaces.font, "families", return_value=installed):
                self.assertEqual(kai_family(self.root), expected)

    def test_live_font_follows_the_target_language(self):
        scaling = float(self.root.tk.call("tk", "scaling"))
        pixels = -round(10.5 * scaling)
        expected = {
            TargetLanguage.ZH_HANS: (LIVE_FAMILY, pixels),
            TargetLanguage.ZH_HANT: ("Microsoft JhengHei UI", pixels, "bold"),
            TargetLanguage.JA: ("Yu Gothic UI Semibold", pixels, "normal"),
            TargetLanguage.KO: ("Malgun Gothic", pixels, "bold"),
            TargetLanguage.ES: (LIVE_FAMILY, pixels),
            TargetLanguage.PT_BR: (LIVE_FAMILY, pixels),
        }
        installed = ("Microsoft JhengHei UI", "Yu Gothic UI Semibold", "Malgun Gothic")
        for target, font in expected.items():
            with self.subTest(target=target.value), patch.object(typefaces.font, "families", return_value=installed):
                self.assertEqual(live_font(self.root, registered=True, target=target), font)

    def test_live_font_scales_with_points(self):
        pixels = -round(13.0 * float(self.root.tk.call("tk", "scaling")))
        self.assertEqual(LIVE_TEXT_POINTS, {"standard": 10.5, "large": 13.0})
        self.assertEqual(live_font(self.root, registered=True, points=13.0), (LIVE_FAMILY, pixels))
        with patch.object(typefaces.font, "families", return_value=("Microsoft JhengHei UI",)):
            self.assertEqual(live_font(self.root, registered=True, target=TargetLanguage.ZH_HANT, points=13.0),
                             ("Microsoft JhengHei UI", pixels, "bold"))
            self.assertEqual(live_font(self.root, registered=False, points=13.0), ("Microsoft YaHei UI", 12))

    def test_live_font_without_the_system_family_uses_the_bundled_one(self):
        scaling = float(self.root.tk.call("tk", "scaling"))
        with patch.object(typefaces.font, "families", return_value=("KaiTi",)):
            self.assertEqual(
                live_font(self.root, registered=True, target=TargetLanguage.KO), (LIVE_FAMILY, -round(10.5 * scaling)),
            )

    def test_interface_and_heading_families_follow_the_interface_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        everything = ("Microsoft YaHei UI", "Microsoft JhengHei UI", "Yu Gothic UI", "Segoe UI", "KaiTi", "DFKai-SB",
                      "Yu Mincho", "Georgia")
        expected = {
            UILanguage.ZH_HANS: ("Microsoft YaHei UI", "KaiTi"),
            UILanguage.ZH_HANT: ("Microsoft JhengHei UI", "DFKai-SB"),
            UILanguage.JA: ("Yu Gothic UI", "Yu Mincho"),
            UILanguage.EN: ("Segoe UI", "Georgia"),
        }
        for language, families in expected.items():
            interface_text.use(language)
            with self.subTest(language=language.value), patch.object(typefaces.font, "families", return_value=everything):
                self.assertEqual((ui_family(self.root), kai_family(self.root)), families)
            with self.subTest(language=language.value, missing=True), \
                    patch.object(typefaces.font, "families", return_value=("SimSun",)):
                self.assertEqual((ui_family(self.root), kai_family(self.root)), ("Microsoft YaHei UI",) * 2)

    def test_heading_falls_back_to_the_interface_family_of_the_language(self):
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)
        interface_text.use(UILanguage.JA)
        with patch.object(typefaces.font, "families", return_value=("Yu Gothic UI", "KaiTi")):
            self.assertEqual(kai_family(self.root), "Yu Gothic UI")


if __name__ == "__main__":
    unittest.main()
