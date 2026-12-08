import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from panel_case import WS_EX_NOACTIVATE, WS_EX_TRANSPARENT, PanelCase

from azerlator.mouse_hook import reaches_overlay
from azerlator.panel_state import TranslationRow, View
from azerlator.settings import SettingsStore
from azerlator.window_placement import WindowBounds, screens, to_physical

SIDE = 26
START = WindowBounds(300, 300, 420, 260)
BELOW = "700x560+200+200"


class PanelGripTests(PanelCase):
    def setUp(self):
        super().setUp()
        self.lay_game_window()

    def lay_game_window(self):
        self.game = tk.Toplevel(self.root, bg="white")
        self.game.overrideredirect(True)
        self.game.attributes("-topmost", True)
        self.game.geometry(BELOW)
        self.game.update()

    def open_live(self, *rows):
        self.show_live_rows(list(rows))
        self.wait_until(lambda: self.window_bounds() == START)
        self.wait_until(self.text_fills_its_space)

    def long_rows(self):
        return [TranslationRow(order, "party", "Alpha", "收到。" * 40, None, None) for order in range(1, 61)]

    def handle(self, window):
        return int(self.root.tk.call("wm", "frame", str(window)), 0)

    def owners(self, area):
        windows = [self.root, *(widget for widget in self.root.winfo_children() if isinstance(widget, tk.Toplevel))]
        screen_list = screens()
        found = set()
        for y in range(area.y, area.y + area.height):
            for x in range(area.x, area.x + area.width):
                point = to_physical(WindowBounds(x, y, 1, 1), screen_list)
                found.add(next((window for window in windows
                                if reaches_overlay(self.handle(window), 0, point.x, point.y)), None))
        return found

    def corner(self, bounds=None):
        bounds = bounds or self.window_bounds()
        return WindowBounds(bounds.x + bounds.width - SIDE, bounds.y + bounds.height - SIDE, SIDE, SIDE)

    def bounds_of(self, widget):
        return WindowBounds(widget.winfo_rootx(), widget.winfo_rooty(), widget.winfo_width(), widget.winfo_height())

    def corner_is_solid(self):
        owners = self.owners(self.corner())
        return self.game not in owners and None not in owners

    def wait_for_solid_corner(self):
        self.wait_until(self.corner_is_solid)

    def under_the_corner(self):
        corner = self.corner()
        return self.root.winfo_containing(corner.x + 2, corner.y + 2)

    def test_no_point_of_the_corner_lets_the_mouse_through(self):
        for rows in ((), self.sample_rows()):
            with self.subTest(messages=len(rows)):
                self.open_live(*rows)
                self.wait_for_solid_corner()

    def test_every_point_of_the_corner_shows_the_resize_cursor(self):
        self.open_live()
        corner = self.corner()
        cursors = {str(self.root.winfo_containing(x, y).cget("cursor"))
                   for x in range(corner.x, corner.x + SIDE) for y in range(corner.y, corner.y + SIDE)}
        self.assertEqual(cursors, {"size_nw_se"})

    def test_dragging_a_transparent_point_resizes_and_saves(self):
        self.open_live()
        self.drag(self.under_the_corner(), 70, 40)
        resized = WindowBounds(START.x, START.y, START.width + 70, START.height + 40)
        self.assertEqual(self.window_bounds(), resized)
        self.assertEqual(SettingsStore(self.profile).load().window, resized)
        self.wait_for_solid_corner()

    def test_the_rest_of_the_overlay_still_lets_the_mouse_through(self):
        self.open_live(*self.long_rows())
        self.wait_for_solid_corner()
        corner = self.corner()
        text = self.panel.live_page.text_area()
        self.assertEqual(self.owners(WindowBounds(corner.x - 60, corner.y, 60, SIDE)), {self.game})
        self.assertEqual(self.owners(WindowBounds(text.x + 8, text.y + 8, 120, 60)), {self.game})

    def test_messages_never_reach_under_the_corner(self):
        self.open_live(*self.long_rows())
        transcript = self.panel.live_page.transcript
        side, end = (int(str(transcript.cget(option))) for option in ("padx", "pady"))
        outside = self.bounds_of(transcript)
        text = WindowBounds(outside.x + side, outside.y + end, outside.width - 2 * side, outside.height - 2 * end)
        self.assertEqual(text.overlap(self.corner()), 0)

    def test_the_corner_follows_the_overlay(self):
        self.open_live()
        self.wait_for_solid_corner()
        self.root.geometry("360x220+260+260")
        self.wait_until(lambda: self.window_bounds() == WindowBounds(260, 260, 360, 220))
        self.wait_for_solid_corner()
        self.assertEqual(self.owners(self.corner(START)), {self.game})

    def test_nothing_is_left_when_the_overlay_is_hidden(self):
        self.open_live(*self.sample_rows())
        self.wait_for_solid_corner()
        corner = self.corner()
        self.root.withdraw()
        self.wait_until(lambda: self.owners(corner) == {self.game})
        self.root.deiconify()
        self.wait_for_solid_corner()

    def test_nothing_is_left_when_a_game_window_covers_the_overlay(self):
        self.save_window(START)
        self.open_with_blocks("ok")
        self.lay_game_window()
        self.root.lift()
        self.wait_until(self.panel_shown)
        self.panel.live_page.render()
        self.root.geometry("+301+300")
        self.wait_for_solid_corner()
        corner = self.corner()
        self.set_block("ok", windows=(START,))
        self.wait_until(self.panel_hidden)
        self.assertEqual(self.owners(corner), {self.game})
        self.set_block("ok")
        self.wait_until(self.panel_shown)

    def test_other_pages_keep_their_own_corner(self):
        self.open_live()
        self.wait_for_solid_corner()
        for view in (View.REPLY, View.SETTINGS):
            with self.subTest(view=view):
                self.panel._show_view(view)
                self.root.update()
                self.assertLessEqual(self.owners(self.corner()), {self.root, self.game})
                self.panel._show_view(View.LIVE)
                self.wait_for_solid_corner()

    def test_status_text_and_buttons_stay_on_top(self):
        self.open_live(*self.sample_rows())
        self.wait_for_solid_corner()
        self.panel.state.error = "翻译失败。" * 12
        self.panel._update_controls()
        self.panel._show_buttons(self.panel._resume_button)
        self.root.update_idletasks()
        for part in (self.panel._status_label, self.panel._resume_button, self.panel._grip):
            with self.subTest(part=str(part)):
                self.assertTrue(part.winfo_ismapped())
                self.assertEqual(self.owners(self.bounds_of(part)), {self.root})
        self.root.update()
        self.assertEqual(self.owners(self.bounds_of(self.panel._status_label)), {self.root})

    def test_the_scrollbar_stays_on_top(self):
        self.open_live(*self.long_rows())
        self.wait_for_solid_corner()
        page = self.panel.live_page.space.master
        pointer = (page.winfo_rootx() + page.winfo_width() - 8, page.winfo_rooty() + 30)
        self.enterContext(patch.object(self.root, "winfo_pointerxy", side_effect=lambda: pointer))
        scrollbar = next(widget for widget in page.winfo_children() if isinstance(widget, ttk.Scrollbar))
        self.wait_until(scrollbar.winfo_ismapped)
        self.root.update()
        self.assertEqual(self.owners(self.bounds_of(scrollbar)), {self.root})

    def test_the_wheel_over_the_corner_scrolls_the_messages(self):
        self.open_live(*self.long_rows())
        transcript = self.panel.live_page.transcript
        transcript.yview("20.0")
        self.root.update()
        before = transcript.index("@0,0")
        target = self.under_the_corner()
        target.event_generate("<MouseWheel>", delta=-120)
        self.root.update()
        self.assertTrue(transcript.compare("@0,0", ">", before))
        target.event_generate("<MouseWheel>", delta=120)
        self.root.update()
        self.assertEqual(transcript.index("@0,0"), before)

    def test_the_corner_is_almost_invisible_and_never_takes_the_foreground(self):
        self.open_live()
        for geometry in ("420x260+300+300", "500x320+260+240"):
            self.root.geometry(geometry)
            self.settle(0.3)
            window = self.under_the_corner().winfo_toplevel()
            self.assertNotIn(window, (self.root, self.game))
            style = self.extended_style(str(window))
            self.assertTrue(style & WS_EX_NOACTIVATE)
            self.assertFalse(style & WS_EX_TRANSPARENT)
            self.assertLess(float(window.attributes("-alpha")), 0.005)

    def test_the_corner_costs_nothing_while_the_overlay_rests(self):
        self.open_live(*self.sample_rows())
        self.wait_for_solid_corner()
        self.settle(0.3)
        with patch.object(self.panel.grip_area, "sync", wraps=self.panel.grip_area.sync) as sync:
            self.settle(0.8)
        sync.assert_not_called()
