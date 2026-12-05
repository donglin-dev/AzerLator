import unittest

from azerlingo.window_placement import (
    Screen,
    WindowBounds,
    avoid_zones,
    overlaps_any,
    place_window,
    screens,
    to_logical,
    to_physical,
)

PRIMARY = WindowBounds(0, 0, 1920, 1040)
LEFT = WindowBounds(-1920, 0, 1920, 1040)
ABOVE = WindowBounds(0, -1080, 1920, 1040)
RIGHT = WindowBounds(1920, 0, 2560, 1400)
DEFAULT = WindowBounds(307, 460, 500, 390)
MINIMUM = (320, 200)


SCALED_LEFT_ABOVE = Screen(
    work=WindowBounds(-3840, -600, 2560, 1408), monitor=WindowBounds(-3840, -600, 2560, 1440),
    physical_work=WindowBounds(-3840, -600, 3840, 2112), physical_monitor=WindowBounds(-3840, -600, 3840, 2160),
)
PRIMARY_SCREEN = Screen(
    work=PRIMARY, monitor=WindowBounds(0, 0, 1920, 1080),
    physical_work=PRIMARY, physical_monitor=WindowBounds(0, 0, 1920, 1080),
)


def place(saved, *areas):
    return place_window(saved, [Screen.unscaled(area) for area in areas], default=DEFAULT, minimum=MINIMUM)


def place_on(saved, *screen_list):
    return place_window(saved, screen_list, default=DEFAULT, minimum=MINIMUM)


class PlaceWindowTests(unittest.TestCase):
    def test_first_start_uses_default(self):
        self.assertEqual(place(None, PRIMARY), DEFAULT)

    def test_keeps_saved_window_on_primary(self):
        saved = WindowBounds(900, 120, 640, 480)
        self.assertEqual(place(saved, PRIMARY), saved)

    def test_keeps_window_on_monitor_left_of_primary(self):
        saved = WindowBounds(-1500, 200, 500, 390)
        self.assertEqual(place(saved, PRIMARY, LEFT), saved)

    def test_keeps_window_on_monitor_above_primary(self):
        saved = WindowBounds(100, -900, 500, 390)
        self.assertEqual(place(saved, PRIMARY, ABOVE), saved)

    def test_keeps_window_spanning_two_monitors(self):
        saved = WindowBounds(1700, 100, 500, 390)
        self.assertEqual(place(saved, PRIMARY, RIGHT), saved)

    def test_unplugged_monitor_moves_window_to_primary_with_same_size(self):
        saved = WindowBounds(-1500, 200, 500, 390)
        self.assertEqual(place(saved, PRIMARY), WindowBounds(0, 200, 500, 390))

    def test_smaller_scaled_work_area_keeps_size_and_pulls_window_inside(self):
        saved = WindowBounds(1700, 700, 900, 600)
        scaled = WindowBounds(0, 0, 1280, 693)
        self.assertEqual(place(saved, scaled), WindowBounds(380, 93, 900, 600))

    def test_window_larger_than_work_area_shrinks_to_fit(self):
        saved = WindowBounds(0, 0, 1600, 1000)
        small = WindowBounds(0, 0, 1280, 693)
        self.assertEqual(place(saved, small), WindowBounds(0, 0, 1280, 693))

    def test_hidden_resize_grip_moves_window_back(self):
        saved = WindowBounds(400, 900, 500, 390)
        self.assertEqual(place(saved, PRIMARY), WindowBounds(400, 650, 500, 390))

    def test_header_above_screen_moves_window_down(self):
        saved = WindowBounds(400, -20, 500, 390)
        self.assertEqual(place(saved, PRIMARY), WindowBounds(400, 0, 500, 390))

    def test_moves_to_monitor_holding_most_of_the_window(self):
        self.assertEqual(place(WindowBounds(1500, 1100, 1000, 390), PRIMARY, RIGHT),
                         WindowBounds(1920, 1010, 1000, 390))

    def test_too_small_saved_size_grows_to_minimum(self):
        saved = WindowBounds(100, 100, 40, 20)
        self.assertEqual(place(saved, PRIMARY), WindowBounds(100, 100, 320, 200))

    def test_no_work_area_uses_default(self):
        self.assertEqual(place(WindowBounds(100, 100, 500, 390)), DEFAULT)


class MixedScaleTests(unittest.TestCase):
    def test_keeps_window_on_scaled_monitor_left_and_above(self):
        saved = WindowBounds(-3000, -300, 640, 510)
        self.assertEqual(place_on(saved, PRIMARY_SCREEN, SCALED_LEFT_ABOVE), saved)

    def test_keeps_window_hanging_from_primary_onto_scaled_monitor(self):
        saved = WindowBounds(-252, 387, 640, 510)
        self.assertEqual(place_on(saved, PRIMARY_SCREEN, SCALED_LEFT_ABOVE), saved)

    def test_window_hanging_below_scaled_monitor_moves_inside(self):
        saved = WindowBounds(-252, 900, 640, 510)
        self.assertEqual(place_on(saved, PRIMARY_SCREEN, SCALED_LEFT_ABOVE), WindowBounds(0, 530, 640, 510))

    def test_window_only_in_scaled_gap_moves_to_primary(self):
        saved = WindowBounds(-1000, 300, 500, 390)
        self.assertEqual(place_on(saved, PRIMARY_SCREEN, SCALED_LEFT_ABOVE), WindowBounds(0, 300, 500, 390))

    def test_maps_logical_point_through_monitor_scale(self):
        self.assertEqual(SCALED_LEFT_ABOVE.to_physical(-3000, -300), (-2580, -150))
        self.assertEqual(PRIMARY_SCREEN.to_physical(-252, 387), (-252, 387))


class ScreenTests(unittest.TestCase):
    def test_lists_primary_screen_first_in_both_coordinate_systems(self):
        found = screens()
        self.assertTrue(found)
        for screen in found:
            for area in (screen.work, screen.monitor, screen.physical_work, screen.physical_monitor):
                self.assertGreater(area.width, 0)
                self.assertGreater(area.height, 0)
        primary = found[0]
        self.assertEqual((primary.monitor.x, primary.monitor.y), (0, 0))
        self.assertEqual((primary.physical_monitor.x, primary.physical_monitor.y), (0, 0))


BLOCK_RIGHT = WindowBounds(1706, 930, 214, 142)
BLOCK_LEFT = WindowBounds(0, 930, 214, 142)
ZONES = (BLOCK_RIGHT, BLOCK_LEFT)


class AvoidZonesTests(unittest.TestCase):
    def test_avoid_moves_above_zone(self):
        window = WindowBounds(1500, 900, 400, 300)
        self.assertEqual(avoid_zones(window, ZONES, PRIMARY), WindowBounds(1500, 630, 400, 300))

    def test_avoid_moves_above_left_zone(self):
        window = WindowBounds(100, 800, 400, 200)
        self.assertEqual(avoid_zones(window, ZONES, PRIMARY), WindowBounds(100, 730, 400, 200))

    def test_avoid_moves_sideways_when_no_room_above(self):
        window = WindowBounds(1500, 20, 400, 1000)
        self.assertEqual(avoid_zones(window, ZONES, PRIMARY), WindowBounds(1306, 20, 400, 1000))
        window = WindowBounds(50, 20, 400, 1000)
        self.assertEqual(avoid_zones(window, ZONES, PRIMARY), WindowBounds(214, 20, 400, 1000))

    def test_avoid_keeps_window_inside_area(self):
        window = WindowBounds(1800, 950, 300, 200)
        moved = avoid_zones(window, ZONES, PRIMARY)
        self.assertEqual(moved, WindowBounds(1620, 730, 300, 200))
        self.assertFalse(overlaps_any([moved], ZONES))

    def test_window_larger_than_area_stays_at_area_origin(self):
        window = WindowBounds(1500, 900, 2000, 1200)
        moved = avoid_zones(window, ZONES, PRIMARY)
        self.assertEqual((moved.x, moved.y), (PRIMARY.x, PRIMARY.y))

    def test_no_overlap_unchanged(self):
        window = WindowBounds(500, 500, 400, 300)
        self.assertIs(avoid_zones(window, ZONES, PRIMARY), window)
        self.assertIs(avoid_zones(window, (), PRIMARY), window)

    def test_overlaps_any(self):
        self.assertTrue(overlaps_any([WindowBounds(0, 0, 10, 10), WindowBounds(1700, 1000, 10, 10)], ZONES))
        self.assertFalse(overlaps_any([WindowBounds(214, 930, 10, 10)], ZONES))
        self.assertFalse(overlaps_any([], ZONES))


class ScaleConversionTests(unittest.TestCase):
    def test_round_trip_on_scaled_monitor(self):
        screens_list = [PRIMARY_SCREEN, SCALED_LEFT_ABOVE]
        logical = WindowBounds(-3000, -500, 400, 300)
        physical = to_physical(logical, screens_list)
        self.assertEqual(physical, WindowBounds(-2580, -450, 600, 450))
        self.assertEqual(to_logical(physical, screens_list), logical)

    def test_primary_is_unchanged(self):
        window = WindowBounds(100, 200, 300, 400)
        self.assertEqual(to_physical(window, [PRIMARY_SCREEN]), window)
        self.assertEqual(to_logical(window, [PRIMARY_SCREEN]), window)
        self.assertEqual(to_physical(window, []), window)
