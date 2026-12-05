import tkinter as tk
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import ttk
from unittest.mock import patch

from small_screen import (
    decoration_height,
    outer_height_limited_to,
    screen_description,
    tallest_window_the_system_gives,
)
from test_desktop_usage import TODAY, DesktopSettingsCase, FakeStyle, FakeUsage
from test_desktop_window import FakeLanguages

from azerlator import interface_text
from azerlator.desktop_history import HistoryAccess
from azerlator.desktop_text import text as words
from azerlator.history import HistoryStore
from azerlator.languages import UILanguage
from azerlator.settings import Settings
from azerlator.usage import DayUsage

TASKBAR = 48
SCREEN_HEIGHT = 1080
SCALES = (1.0, 1.25, 1.5)
HEIGHT_CAP = 760
WORK_MARGIN = 32
NOTCH_PIXELS = 60
CUT_SHORT = 60
TALLEST_OUTER_WINDOW_ON_A_768_PIXEL_SCREEN = 788
WEEK = tuple((TODAY - timedelta(days=offset), DayUsage(120, 61200, 7950, 1)) for offset in range(7))


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class FullWindowCase(DesktopSettingsCase):
    def setUp(self):
        super().setUp()
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.addCleanup(interface_text.use, UILanguage.ZH_HANS)

    def full_window(self, scale=1.0, language=UILanguage.ZH_HANS):
        interface_text.use(language)
        root = self.make_root()
        root.tk.call("tk", "scaling", scale * 96 / 72)
        usage = FakeUsage()
        usage.days = WEEK
        window = self.window_on(
            root, service=self.service, usage=usage, style=FakeStyle(), languages=FakeLanguages(ui=language).choices(),
            history=HistoryAccess(HistoryStore(self.directory), Settings, lambda **_changes: True),
        )
        return root, window

    def show_window(self, root, window):
        window.show()
        self.settle(root)

    def settle(self, root, seconds=0.15):
        real = self.root
        self.root = root
        try:
            self.pump(seconds)
        finally:
            self.root = real

    def sizes(self, window):
        top = window._top
        return (
            f"height limit {window._height_limit()}, correction {window._correction}, "
            f"geometry {top.geometry()}, {screen_description(top)}"
        )

    def px(self, window, value):
        return max(1, round(value * window._scale))

    def quit_button(self, window):
        return next(widget for widget in descendants(window._pad)
                    if isinstance(widget, ttk.Button) and widget.cget("text") == words.QUIT)

    def inside_viewport(self, window, widget):
        viewport = window._viewport
        return (widget.winfo_rooty() >= viewport.winfo_rooty()
                and widget.winfo_rooty() + widget.winfo_height() <= viewport.winfo_rooty() + viewport.winfo_height())


class WindowHeightTests(FullWindowCase):
    def test_window_fits_a_1080p_work_area_at_every_scale_and_language_and_reaches_the_bottom(self):
        for scale in SCALES:
            self.limit_work_area(SCREEN_HEIGHT - round(TASKBAR * scale))
            for language in UILanguage:
                with self.subTest(scale=scale, language=language.value):
                    root, window = self.full_window(scale, language)
                    self.show_window(root, window)
                    top = window._top
                    work = SCREEN_HEIGHT - round(TASKBAR * scale)
                    self.assertAlmostEqual(window._scale, scale, places=2)
                    self.assertLessEqual(top.winfo_height(), work - self.px(window, WORK_MARGIN))
                    self.assertLessEqual(top.winfo_height(), self.px(window, HEIGHT_CAP))
                    self.assertGreaterEqual(top.winfo_rooty(), 0)
                    self.assertTrue(window._scrollbar.winfo_ismapped())
                    self.assertTrue(window._more.winfo_ismapped())
                    self.assertFalse(self.inside_viewport(window, self.quit_button(window)))
                    window._viewport.yview_moveto(1)
                    self.settle(root, 0.05)
                    self.assertTrue(self.inside_viewport(window, self.quit_button(window)))
                    self.assertTrue(self.inside_viewport(window, window._version))
                    self.assertFalse(window._more.winfo_ismapped())
                    self.close_root(root)

    def test_window_is_no_taller_than_the_cap_on_a_large_screen(self):
        self.limit_work_area(3000)
        root, window = self.full_window()
        self.show_window(root, window)
        top = window._top
        expected = min(self.px(window, HEIGHT_CAP), tallest_window_the_system_gives())
        self.assertGreater(window._pad.winfo_reqheight(), self.px(window, HEIGHT_CAP))
        self.assertEqual(top.winfo_height(), expected, self.sizes(window))
        self.assertTrue(window._scrollbar.winfo_ismapped())

    def test_window_on_a_screen_too_short_for_the_cap_takes_the_tallest_height_the_system_gives(self):
        self.limit_work_area(3000)
        root, window = self.full_window()
        top = window._top
        with outer_height_limited_to(top, TALLEST_OUTER_WINDOW_ON_A_768_PIXEL_SCREEN) as tallest:
            self.assertLess(tallest, self.px(window, HEIGHT_CAP))
            self.show_window(root, window)
            self.assertEqual(top.winfo_height(), tallest, self.sizes(window))
            self.assertTrue(window._scrollbar.winfo_ismapped())
            for _ in range(3):
                window._fit()
                self.assertEqual(top.winfo_height(), tallest, self.sizes(window))
            self.assertEqual(top.winfo_width(), window._width)

    def test_window_returns_to_its_height_after_the_system_cut_it_short(self):
        self.limit_work_area(3000)
        root, window = self.full_window()
        top = window._top
        cap = self.px(window, HEIGHT_CAP)
        with outer_height_limited_to(top, cap - CUT_SHORT + decoration_height()) as tallest:
            self.assertEqual(tallest, cap - CUT_SHORT)
            self.show_window(root, window)
            for _ in range(3):
                window._fit()
                self.assertEqual(top.winfo_height(), tallest, self.sizes(window))
        window._fit()
        self.assertEqual(top.winfo_height(), min(cap, tallest_window_the_system_gives()), self.sizes(window))
        self.assertEqual(top.winfo_width(), window._width)

    def test_getting_less_than_asked_once_does_not_spoil_later_sizes(self):
        self.limit_work_area(3000)
        root, window = self.full_window()
        top = window._top
        self.show_window(root, window)
        cap = self.px(window, HEIGHT_CAP)
        width, usual = top.maxsize()
        top.maxsize(width, cap - CUT_SHORT)
        with patch.object(window, "_height_limit", lambda: cap):
            for _ in range(3):
                window._fit()
        self.assertEqual(top.winfo_height(), cap - CUT_SHORT, self.sizes(window))
        top.maxsize(width, usual)
        with outer_height_limited_to(top, TALLEST_OUTER_WINDOW_ON_A_768_PIXEL_SCREEN) as tallest:
            window._fit()
            self.assertEqual(top.winfo_height(), tallest, self.sizes(window))

    def test_short_work_area_leaves_a_margin(self):
        self.limit_work_area(500)
        root, window = self.full_window()
        self.show_window(root, window)
        self.assertEqual(window._top.winfo_height(), 500 - self.px(window, WORK_MARGIN))

    def test_window_whose_content_fits_follows_the_content_without_scrollbar_or_mark(self):
        root = self.make_root()
        window = self.window_on(root)
        self.show_window(root, window)
        self.assertLess(window._frame.winfo_reqheight(), self.px(window, HEIGHT_CAP))
        self.assertEqual(window._top.winfo_height(), window._frame.winfo_reqheight())
        self.assertFalse(window._scrollbar.winfo_ismapped())
        self.assertFalse(window._more.winfo_ismapped())

    def test_scrollbar_is_as_wide_as_the_scale_asks(self):
        for scale in (1.0, 1.5):
            with self.subTest(scale=scale):
                self.limit_work_area(600)
                root, window = self.full_window(scale)
                self.show_window(root, window)
                self.assertGreaterEqual(window._scrollbar.winfo_width(), round(12 * scale))
                content = window._content
                self.assertLessEqual(content.winfo_rootx() + content.winfo_width(), window._scrollbar.winfo_rootx())
                self.close_root(root)


class WheelTests(FullWindowCase):
    def setUp(self):
        super().setUp()
        self.limit_work_area(SCREEN_HEIGHT - TASKBAR)
        self.root_shown, self.shown = self.full_window()
        self.show_window(self.root_shown, self.shown)

    def page(self):
        return self.shown._viewport.canvasy(0)

    def reset(self, fraction=0.0):
        self.shown._viewport.yview_moveto(fraction)
        self.root_shown.update()

    def test_one_notch_moves_the_page_by_the_same_distance_over_every_widget(self):
        window = self.shown
        kinds = set()
        widgets = [window._top, window._viewport, window._scrollbar, window._more,
                   *descendants(window._title_bar), *descendants(window._pad)]
        for widget in widgets:
            if not widget.winfo_ismapped():
                continue
            kinds.add(widget.winfo_class())
            self.reset()
            widget.event_generate("<MouseWheel>", delta=-120)
            self.root_shown.update()
            self.assertEqual(self.page(), NOTCH_PIXELS, widget)
            widget.event_generate("<MouseWheel>", delta=120)
            self.root_shown.update()
            self.assertEqual(self.page(), 0, widget)
        self.assertGreaterEqual(kinds, {"Toplevel", "Canvas", "Frame", "Label", "Entry", "Text", "TButton",
                                        "TCheckbutton", "TCombobox", "TScrollbar"})

    def test_wheel_never_changes_what_a_box_has_chosen(self):
        window = self.shown
        boxes = [widget for widget in descendants(window._pad) if isinstance(widget, ttk.Combobox)]
        self.assertGreaterEqual(len(boxes), 3)
        chosen = [box.get() for box in boxes]
        for box in boxes:
            for delta in (-120, 120, -120):
                box.event_generate("<MouseWheel>", delta=delta)
        self.root_shown.update()
        self.assertEqual([box.get() for box in boxes], chosen)

    def test_small_wheel_movements_add_up_to_whole_steps(self):
        label = self.shown._status_note
        for _ in range(3):
            label.event_generate("<MouseWheel>", delta=-10)
        self.root_shown.update()
        self.assertEqual(self.page(), 0)
        label.event_generate("<MouseWheel>", delta=-10)
        self.root_shown.update()
        self.assertEqual(self.page(), NOTCH_PIXELS // 3)

    def test_wheel_reaches_the_quit_button_from_the_top(self):
        window = self.shown
        label = window._status_note
        for _ in range(40):
            label.event_generate("<MouseWheel>", delta=-120)
        self.root_shown.update()
        self.assertEqual(window._viewport.yview()[1], 1)
        self.assertTrue(self.inside_viewport(window, self.quit_button(window)))

    def test_mark_at_the_bottom_tells_there_is_more_and_scrolls_a_page_when_clicked(self):
        window = self.shown
        mark = window._more
        viewport = window._viewport
        self.assertTrue(mark.winfo_ismapped())
        self.assertEqual(mark.winfo_rooty() + mark.winfo_height(), viewport.winfo_rooty() + viewport.winfo_height())
        self.assertGreaterEqual(mark.winfo_width(), viewport.winfo_width() - window._scrollbar.winfo_width() - 1)
        mark.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.root_shown.update()
        self.assertGreater(self.page(), viewport.winfo_height() // 2)
        self.reset(1.0)
        self.assertFalse(mark.winfo_ismapped())
        self.reset(0.0)
        self.assertTrue(mark.winfo_ismapped())


class TextInputTests(FullWindowCase):
    def test_every_field_and_button_stays_inside_the_window_in_every_language(self):
        self.limit_work_area(SCREEN_HEIGHT - TASKBAR)
        for language in UILanguage:
            with self.subTest(language=language.value):
                root, window = self.full_window(1.0, language)
                self.show_window(root, window)
                right = window._content.winfo_rootx() + window._content.winfo_width()
                left = window._content.winfo_rootx()
                for widget in descendants(window._content):
                    if not widget.winfo_ismapped():
                        continue
                    self.assertGreaterEqual(widget.winfo_rootx(), left, widget)
                    self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(), right, widget)
                    if isinstance(widget, tk.Label) and widget.cget("wraplength"):
                        self.assertGreaterEqual(widget.winfo_height(), widget.winfo_reqheight(), widget.cget("text"))
                    if widget.winfo_class() == "TButton":
                        self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth(), widget.cget("text"))
                self.close_root(root)
