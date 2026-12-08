from queue import SimpleQueue
from unittest.mock import patch

from panel_case import PanelCase

from azerlator.chat_source import ChatSource
from azerlator.credentials import CredentialStore
from azerlator.overlay_mouse import LinkClicked, LinkKind, WheelTurned
from azerlator.panel import Panel
from azerlator.panel_state import TranslationRow, View
from azerlator.settings import SettingsStore
from azerlator.window_placement import Screen, WindowBounds, to_physical
from azerlator.window_placement import screens as real_screens


class FakeMouse:
    def __init__(self):
        self.events = SimpleQueue()
        self.running = False
        self.closed = False
        self.layout = None
        self.checks = 0

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def publish(self, layout):
        self.layout = layout

    def check(self):
        self.checks += 1

    def close(self):
        self.closed = True


class MousePanelCase(PanelCase):
    def open_with_mouse(self, *rows, **options):
        self.close_root(self.root)
        self.root = self.make_root()
        self.mouse = FakeMouse()
        self.game_handle = 43
        self.panel = Panel(self.root, self.client, CredentialStore(self.profile), SettingsStore(self.profile),
                           ChatSource(lambda: self.snapshot), mouse=self.mouse, game_handle=lambda: self.game_handle,
                           **options)
        self.addCleanup(self.panel.jobs.executor.shutdown)
        self.show_live_rows(list(rows))
        self.wait_until(lambda: self.panel.jobs.ready())


class OverlayMouseTests(MousePanelCase):
    def setUp(self):
        super().setUp()
        self.open_with_mouse(*(TranslationRow(order, "party", "Alpha", "收到。", None, None) for order in range(1, 61)))
        self.wait_until(lambda: self.mouse.layout is not None and self.mouse.layout.targets)

    def test_hook_is_wanted_only_while_the_live_page_is_shown(self):
        self.assertTrue(self.mouse.running)
        for view in (View.SETTINGS, View.REPLY):
            self.panel._show_view(view)
            self.assertFalse(self.mouse.running)
            self.assertIsNone(self.mouse.layout)
            self.panel._show_view(View.LIVE)
            self.assertTrue(self.mouse.running)
            self.wait_until(lambda: self.mouse.layout is not None)
        self.root.withdraw()
        self.wait_until(lambda: not self.mouse.running)
        self.root.deiconify()
        self.wait_until(lambda: self.mouse.running)

    def test_closing_the_panel_closes_the_helper_before_the_window(self):
        with patch.object(self.root, "destroy", side_effect=lambda: self.assertTrue(self.mouse.closed)) as destroy:
            self.panel.shutdown()
        destroy.assert_called_once()

    def test_wheel_events_scroll_the_transcript_one_line_per_notch(self):
        transcript = self.panel.live_page.transcript
        transcript.yview("20.0")
        self.root.update()
        self.mouse.events.put(WheelTurned(-120))
        self.wait_until(lambda: transcript.index("@0,0") == "21.0")
        self.mouse.events.put(WheelTurned(60))
        self.mouse.events.put(WheelTurned(60))
        self.wait_until(lambda: transcript.index("@0,0") == "20.0")

    def test_published_layout_follows_the_window_when_moved(self):
        before = self.mouse.layout
        self.root.geometry("+340+320")
        self.wait_until(lambda: self.mouse.layout.area != before.area)
        self.wait_until(lambda: self.mouse.layout.area == to_physical(self.panel.live_page.text_area(), real_screens()))
        moved = self.mouse.layout
        self.assertEqual({target.bounds.x - moved.area.x for target in moved.targets},
                         {target.bounds.x - before.area.x for target in before.targets})

    def test_layout_names_the_overlay_window(self):
        self.assertEqual(self.mouse.layout.overlay, int(self.root.tk.call("wm", "frame", str(self.root)), 0))

    def test_layout_names_the_game_window_and_follows_a_restart(self):
        self.assertEqual(self.mouse.layout.game, 43)
        self.game_handle = None
        self.wait_until(lambda: self.mouse.layout is None)
        self.game_handle = 44
        self.wait_until(lambda: self.mouse.layout is not None and self.mouse.layout.game == 44)

    def test_layout_uses_physical_coordinates(self):
        logical, physical = WindowBounds(0, 0, 2560, 1440), WindowBounds(0, 0, 3840, 2160)
        self.panel.overlay_mouse.screens = lambda: [Screen(logical, logical, physical, physical)]
        self.panel.live_page.render()
        area = self.panel.live_page.text_area()
        expected = to_physical(area, self.panel.overlay_mouse.screens())
        self.assertNotEqual(expected, area)
        self.wait_until(lambda: self.mouse.layout.area == expected)

    def test_without_messages_everything_goes_to_the_game(self):
        self.enterContext(patch.object(self.panel.state, "visible_translations", return_value=()))
        self.panel.live_page.render()
        self.wait_until(lambda: self.mouse.layout is None)

    def test_events_left_over_from_before_hiding_are_dropped(self):
        transcript = self.panel.live_page.transcript
        transcript.yview("20.0")
        self.panel._show_view(View.SETTINGS)
        self.mouse.events.put(WheelTurned(-120))
        self.panel._show_view(View.LIVE)
        self.settle(0.2)
        self.assertEqual(transcript.index("@0,0"), "20.0")

    def test_clicks_reach_the_chat_opening(self):
        with patch.object(self.panel.chat_opening, "request") as request:
            self.mouse.events.put(LinkClicked(7, LinkKind.NAME))
            self.wait_until(lambda: request.called)
        request.assert_called_once_with(LinkClicked(7, LinkKind.NAME))


class NoMouseTests(PanelCase):
    def test_panel_works_without_a_helper(self):
        self.show_live_rows(list(self.sample_rows()))
        for view in (View.SETTINGS, View.LIVE):
            self.panel._show_view(view)
        self.settle(0.1)
        self.assertEqual(self.panel.state.error, "")
