import ctypes
import unittest
from ctypes import wintypes
from queue import SimpleQueue

from tk_case import TkCase

from azerlator.mouse_hook import (
    MSLLHOOKSTRUCT,
    WM_LBUTTONDOWN,
    WM_MOUSEWHEEL,
    HookSummary,
    HookTimings,
    LowLevelMouseHook,
    MouseInput,
    reaches_overlay,
)
from azerlator.window_activation import let_clicks_through
from azerlator.window_placement import WindowBounds, screens, to_physical


class LowLevelMouseHookTests(unittest.TestCase):
    def test_callback_reads_wheel_and_swallows_when_told(self):
        seen = []
        hook = LowLevelMouseHook(lambda mouse: seen.append(mouse) or True)
        info = MSLLHOOKSTRUCT(wintypes.POINT(100, 200), 0xFF880000, 0, 0, 0)
        self.assertEqual(hook._callback(0, WM_MOUSEWHEEL, ctypes.addressof(info)), 1)
        self.assertEqual(seen, [MouseInput(WM_MOUSEWHEEL, 100, 200, -120)])

    def test_callback_passes_on_when_told(self):
        seen = []
        hook = LowLevelMouseHook(lambda mouse: seen.append(mouse) and False)
        info = MSLLHOOKSTRUCT(wintypes.POINT(-5, 7), 0, 0, 0, 0)
        self.assertEqual(hook._callback(0, WM_LBUTTONDOWN, ctypes.addressof(info)), 0)
        self.assertEqual(seen, [MouseInput(WM_LBUTTONDOWN, -5, 7, 0)])

    def test_negative_codes_are_not_decided(self):
        seen = []
        hook = LowLevelMouseHook(lambda mouse: seen.append(mouse) or True)
        info = MSLLHOOKSTRUCT(wintypes.POINT(1, 1), 0, 0, 0, 0)
        self.assertEqual(hook._callback(-1, WM_MOUSEWHEEL, ctypes.addressof(info)), 0)
        self.assertEqual(seen, [])

    def test_decide_errors_pass_the_event_on_and_are_logged_once(self):
        hook = LowLevelMouseHook(lambda mouse: 1 / 0)
        info = MSLLHOOKSTRUCT(wintypes.POINT(1, 1), 0, 0, 0, 0)
        with self.assertLogs("azerlator.mouse_hook", "ERROR") as logs:
            for _ in range(2):
                self.assertEqual(hook._callback(0, WM_LBUTTONDOWN, ctypes.addressof(info)), 0)
        self.assertEqual(len(logs.records), 1)

    def test_timings_report_count_p99_and_max(self):
        timings = HookTimings()
        for microseconds in range(1, 101):
            timings.record(microseconds * 1000)
        self.assertEqual(timings.summary(), HookSummary(100, 99, 100))

    def test_empty_timings_report_zeros(self):
        self.assertEqual(HookTimings().summary(), HookSummary(0, 0, 0))

    def test_hook_starts_and_stops_repeatedly(self):
        hook = LowLevelMouseHook(lambda mouse: False)
        self.addCleanup(hook.stop)
        for _ in range(2):
            self.assertTrue(hook.start())
            self.assertTrue(hook.running)
            hook.stop()
            self.assertFalse(hook.running)

    def test_questions_are_answered_by_the_running_hook_thread(self):
        answers = SimpleQueue()
        hook = LowLevelMouseHook(lambda mouse: False, on_asked=answers.put)
        self.addCleanup(hook.stop)
        self.assertFalse(hook.ask(1))
        self.assertTrue(hook.start())
        self.assertTrue(hook.ask(2))
        self.assertEqual(answers.get(timeout=5), 2)

    def test_hook_thread_runs_ahead_of_busy_programs(self):
        priorities = SimpleQueue()
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentThread.restype = wintypes.HANDLE
        kernel.GetThreadPriority.argtypes = [wintypes.HANDLE]
        hook = LowLevelMouseHook(
            lambda mouse: False,
            on_asked=lambda _number: priorities.put(kernel.GetThreadPriority(kernel.GetCurrentThread())))
        self.addCleanup(hook.stop)
        hook.start()
        hook.ask(1)
        self.assertEqual(priorities.get(timeout=5), 15)


class ReachesOverlayTests(TkCase):
    def setUp(self):
        self.root = self.make_root(withdrawn=False)
        for path in (".game", ".above"):
            self.root.tk.call("toplevel", path)
        self.root.tk.call(".", "configure", "-background", "#123456")
        self.root.tk.call("wm", "attributes", ".", "-transparentcolor", "#123456")
        self.show(".game", "600x500+50+50")
        self.show(".", "400x300+100+100")
        self.show(".above", "100x100+150+150")
        self.root.after(200, self.root.quit)
        self.root.mainloop()

    def show(self, path, geometry):
        call = self.root.tk.call
        call("wm", "overrideredirect", path, True)
        call("wm", "attributes", path, "-topmost", True)
        call("wm", "geometry", path, geometry)
        call("raise", path)
        self.root.update()

    def window(self, path):
        return int(self.root.tk.call("wm", "frame", path), 0)

    def reaches(self, x, y, game=".game"):
        point = to_physical(WindowBounds(x, y, 1, 1), screens())
        return reaches_overlay(self.window("."), self.window(game), point.x, point.y)

    def test_game_seen_through_the_overlay_counts(self):
        self.assertTrue(self.reaches(400, 300))

    def test_overlay_pixels_count(self):
        self.root.tk.call(".", "configure", "-background", "#654321")
        self.root.update()
        self.root.after(200, self.root.quit)
        self.root.mainloop()
        self.assertTrue(self.reaches(400, 300, game=".above"))

    def test_another_program_seen_through_the_overlay_does_not_count(self):
        self.assertFalse(self.reaches(400, 300, game=".above"))

    def test_a_window_above_the_overlay_does_not_count(self):
        self.assertFalse(self.reaches(170, 170))

    def test_click_through_and_hidden_windows_above_are_skipped(self):
        let_clicks_through(self.root, ".above")
        self.assertTrue(self.reaches(170, 170))
        self.root.tk.call("wm", "withdraw", ".above")
        self.root.update()
        self.assertTrue(self.reaches(170, 170))
