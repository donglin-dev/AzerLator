import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from mouse_hook_probe import PROBE_LAYOUT, added_delay, within_limits

from azerlator.mouse_helper import layout_from_json, layout_to_json
from azerlator.mouse_hook import HookSummary


class MouseHookProbeTests(unittest.TestCase):
    def test_added_delay_leaves_out_what_the_system_takes_without_the_hook(self):
        self.assertEqual(added_delay(HookSummary(50, 1300, 3600), HookSummary(90, 2000, 3000)),
                         HookSummary(90, 700, 0))

    def test_limits_accept_the_boundary_and_refuse_more_or_no_events(self):
        self.assertTrue(within_limits(HookSummary(1, 1000, 15000)))
        for summary in (HookSummary(1, 1001, 15000), HookSummary(1, 1000, 15001), HookSummary(0, 0, 0)):
            with self.subTest(summary):
                self.assertFalse(within_limits(summary))

    def test_published_layout_matches_the_helper_format(self):
        self.assertEqual(layout_from_json(layout_to_json(PROBE_LAYOUT)), PROBE_LAYOUT)
