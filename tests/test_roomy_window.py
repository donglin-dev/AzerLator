import unittest
from contextlib import ExitStack

from roomy_window import COMPACT_SCALE, ROOMY_HEIGHT, give_room
from tk_case import TkCase

from azerlingo import desktop_window

BASE_DPI = 96


class Borrower:
    def __init__(self, stack):
        self.enterContext = stack.enter_context
        self.addCleanup = stack.callback


class RoomyWindowTests(TkCase):
    def test_room_is_given_during_the_test_and_everything_is_put_back_after_it(self):
        root = self.make_root()
        usual = root.tk.call("tk", "scaling")
        height = desktop_window.MAX_HEIGHT
        work = desktop_window.work_area
        primary = desktop_window.primary_work_area
        with ExitStack() as stack:
            give_room(Borrower(stack), root)
            self.assertAlmostEqual(root.winfo_fpixels("1i") / BASE_DPI, COMPACT_SCALE, places=2)
            self.assertEqual(desktop_window.MAX_HEIGHT, ROOMY_HEIGHT)
            area = desktop_window.primary_work_area()
            self.assertEqual(area[3] - area[1], ROOMY_HEIGHT)
            self.assertEqual(area[:3], primary()[:3])
        self.assertAlmostEqual(root.tk.call("tk", "scaling"), usual, places=6)
        self.assertEqual(desktop_window.MAX_HEIGHT, height)
        self.assertIs(desktop_window.work_area, work)
        self.assertIs(desktop_window.primary_work_area, primary)

    def test_a_window_made_afterwards_has_the_usual_scale(self):
        first = self.make_root()
        usual = first.tk.call("tk", "scaling")
        with ExitStack() as stack:
            give_room(Borrower(stack), first)
        self.close_root(first)
        second = self.make_root()
        self.assertAlmostEqual(second.tk.call("tk", "scaling"), usual, places=6)


if __name__ == "__main__":
    unittest.main()
