import unittest
from queue import Empty

from azerlator.mouse_hook import (
    WM_LBUTTONDOWN,
    WM_LBUTTONUP,
    WM_MOUSEHWHEEL,
    WM_MOUSEMOVE,
    WM_MOUSEWHEEL,
    WM_RBUTTONDOWN,
    MouseInput,
)
from azerlator.overlay_mouse import (
    ClickTarget,
    LinkClicked,
    LinkKind,
    MouseFilter,
    MouseLayout,
    WheelTurned,
    wheel_lines,
)
from azerlator.window_placement import WindowBounds

AREA = WindowBounds(100, 100, 400, 300)
NAME = ClickTarget(WindowBounds(120, 120, 40, 16), 7, LinkKind.NAME)


class MouseFilterTests(unittest.TestCase):
    def setUp(self):
        self.right = False
        self.cover = False
        self.responsive = True
        self.covered_calls = 0
        self.filter = MouseFilter(right_held=lambda: self.right, reaches_overlay=self.reaches,
                                  overlay_responds=lambda: self.responsive)
        self.filter.layout = MouseLayout(42, 43, AREA, (NAME,))

    def reaches(self, overlay, game, x, y):
        self.assertEqual((overlay, game), (42, 43))
        self.covered_calls += 1
        return not self.cover

    def queued(self):
        found = []
        while True:
            try:
                found.append(self.filter.events.get_nowait())
            except Empty:
                return found

    def test_wheel_inside_area_is_swallowed_and_queued(self):
        self.assertTrue(self.filter.decide(MouseInput(WM_MOUSEWHEEL, 150, 150, -120)))
        self.assertEqual(self.queued(), [WheelTurned(-120)])

    def test_wheel_outside_area_passes(self):
        self.assertFalse(self.filter.decide(MouseInput(WM_MOUSEWHEEL, 50, 50, -120)))
        self.assertEqual(self.queued(), [])

    def test_nothing_is_swallowed_without_layout(self):
        self.filter.layout = None
        self.assertFalse(self.filter.decide(MouseInput(WM_MOUSEWHEEL, 150, 150, 120)))
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONDOWN, 130, 125)))

    def test_left_press_on_name_is_swallowed_with_its_release(self):
        self.assertTrue(self.filter.decide(MouseInput(WM_LBUTTONDOWN, 130, 125)))
        self.assertTrue(self.filter.decide(MouseInput(WM_LBUTTONUP, 900, 900)))
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONUP, 130, 125)))
        self.assertEqual(self.queued(), [LinkClicked(7, LinkKind.NAME)])

    def test_left_press_off_targets_passes(self):
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONDOWN, 300, 300)))
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONUP, 300, 300)))
        self.assertEqual(self.queued(), [])

    def test_release_is_swallowed_even_if_layout_changed_between(self):
        self.filter.decide(MouseInput(WM_LBUTTONDOWN, 130, 125))
        self.filter.layout = None
        self.responsive = False
        self.assertTrue(self.filter.decide(MouseInput(WM_LBUTTONUP, 130, 125)))

    def test_a_new_press_forgets_a_release_that_never_came(self):
        self.filter.decide(MouseInput(WM_LBUTTONDOWN, 130, 125))
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONDOWN, 300, 300)))
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONUP, 300, 300)))

    def test_a_reset_forgets_a_taken_press(self):
        self.filter.decide(MouseInput(WM_LBUTTONDOWN, 130, 125))
        self.filter.forget_press()
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONUP, 130, 125)))

    def test_left_press_passes_while_right_button_held(self):
        self.right = True
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONDOWN, 130, 125)))

    def test_covered_points_pass(self):
        self.cover = True
        self.assertFalse(self.filter.decide(MouseInput(WM_MOUSEWHEEL, 150, 150, -120)))
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONDOWN, 130, 125)))

    def test_events_pass_while_the_overlay_does_not_respond(self):
        self.responsive = False
        self.assertFalse(self.filter.decide(MouseInput(WM_MOUSEWHEEL, 150, 150, -120)))
        self.assertFalse(self.filter.decide(MouseInput(WM_LBUTTONDOWN, 130, 125)))

    def test_moves_and_other_buttons_pass_without_cover_checks(self):
        for message in (WM_MOUSEMOVE, WM_RBUTTONDOWN, WM_MOUSEHWHEEL):
            self.assertFalse(self.filter.decide(MouseInput(message, 150, 150, 120)))
        self.assertEqual(self.covered_calls, 0)


class WheelLinesTests(unittest.TestCase):
    def test_wheel_lines_accumulates_partial_notches(self):
        self.assertEqual(wheel_lines(0, 120), (-1, 0))
        self.assertEqual(wheel_lines(0, -240), (2, 0))
        self.assertEqual(wheel_lines(0, 40), (0, 40))
        self.assertEqual(wheel_lines(80, 40), (-1, 0))
        self.assertEqual(wheel_lines(0, -60), (0, -60))
