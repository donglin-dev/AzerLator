import sys
import unittest
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch

from azerlator import mouse_process
from azerlator.mouse_process import (
    MAX_RESTARTS,
    RESTART_PAUSE,
    MouseProcess,
    helper_command,
)
from azerlator.overlay_mouse import LinkClicked, LinkKind, MouseLayout, WheelTurned
from azerlator.single_instance import acquire, instance_running
from azerlator.window_placement import WindowBounds

LAYOUT = MouseLayout(42, 43, WindowBounds(1, 2, 3, 4), ())
EXITS_AT_ONCE = "raise SystemExit(3)"
NEVER_ANSWERS = "import sys\nfor line in sys.stdin: pass"
ECHOES_REQUESTS = (
    "import json, sys\n"
    "for line in sys.stdin:\n"
    "    request = json.loads(line)\n"
    "    if 'hook' in request:\n"
    "        print(json.dumps({'installed': True} if request['hook'] else {'timings': [0, 0, 0]}), flush=True)\n"
    "    if 'ping' in request:\n"
    "        print(json.dumps({'pong': request['ping']}), flush=True)\n"
    "    if request.get('layout'):\n"
    "        print(json.dumps({'wheel': request['layout']['overlay']}), flush=True)\n"
    "        print(json.dumps({'click': [7, 'name']}), flush=True)\n"
)


class MouseProcessTests(unittest.TestCase):
    def process(self, program, **options):
        self.launches = []

        def command():
            self.launches.append(program)
            return [sys.executable, "-c", program]

        process = MouseProcess(command=command, **options)
        self.addCleanup(process.close)
        return process

    def check_until(self, process, condition, seconds=10):
        deadline = monotonic() + seconds
        while not condition() and monotonic() < deadline:
            process.check()
            sleep(0.01)
        self.assertTrue(condition())

    def test_nothing_is_launched_until_the_hook_is_wanted(self):
        process = self.process(ECHOES_REQUESTS)
        process.publish(LAYOUT)
        process.check()
        process.stop()
        self.assertEqual(self.launches, [])

    def test_taken_events_arrive_and_the_process_stays_for_the_next_start(self):
        process = self.process(ECHOES_REQUESTS)
        process.publish(LAYOUT)
        process.start()
        self.assertEqual([process.events.get(timeout=10) for _ in range(2)],
                         [WheelTurned(42), LinkClicked(7, LinkKind.NAME)])
        self.check_until(process, lambda: process.installed)
        process.stop()
        self.assertFalse(process.installed)
        process.start()
        self.check_until(process, lambda: process.installed)
        self.assertEqual(len(self.launches), 1)

    def test_a_crashing_helper_is_restarted_a_limited_number_of_times(self):
        process = self.process(EXITS_AT_ONCE, restart_pause=0)
        with self.assertLogs("azerlator.mouse_process", "WARNING"):
            process.start()
            self.check_until(process, lambda: process.given_up)
        for _ in range(5):
            process.check()
            process.stop()
            process.start()
        self.assertEqual(len(self.launches), 1 + MAX_RESTARTS)
        self.assertIsNone(process.helper_id)

    def test_restarts_wait_between_attempts(self):
        now = [0.0]
        process = self.process(EXITS_AT_ONCE, clock=lambda: now[0])
        with self.assertLogs("azerlator.mouse_process", "WARNING"):
            process.start()
            self.check_until(process, lambda: process.helper_id is None)
        process.check()
        self.assertEqual(len(self.launches), 1)
        now[0] += RESTART_PAUSE
        process.check()
        self.assertEqual(len(self.launches), 2)

    def test_a_silent_helper_is_ended_and_counts_as_a_failure(self):
        process = self.process(NEVER_ANSWERS, silence=0.1, first_silence=0.1, restart_pause=0)
        with self.assertLogs("azerlator.mouse_process", "WARNING"):
            process.start()
            self.check_until(process, lambda: process.given_up)
        self.assertEqual(len(self.launches), 1 + MAX_RESTARTS)

    def test_a_pause_between_checks_is_not_blamed_on_the_helper(self):
        now = [0.0]
        process = self.process(NEVER_ANSWERS, clock=lambda: now[0])
        process.start()
        process.check()
        now[0] += 3600
        process.check()
        self.assertEqual(len(self.launches), 1)
        self.assertIsNotNone(process.helper_id)

    def test_a_helper_that_cannot_be_started_leaves_the_overlay_working(self):
        process = MouseProcess(command=lambda: [str(Path(__file__).with_name("missing.exe"))], restart_pause=0)
        self.addCleanup(process.close)
        with self.assertLogs("azerlator.mouse_process", "WARNING"):
            process.start()
            self.check_until(process, lambda: process.given_up)

    def test_close_ends_the_helper_even_if_it_ignores_its_input(self):
        for program in (ECHOES_REQUESTS, "import time; time.sleep(60)"):
            with self.subTest(program=program):
                process = self.process(program)
                process.start()
                helper = process._helper.process
                started = monotonic()
                process.close()
                self.assertIsNotNone(helper.poll())
                self.assertLess(monotonic() - started, 4)
                process.start()
                self.assertIsNone(process.helper_id)

    def test_helper_does_not_hold_the_single_instance_lock(self):
        names = {"mutex_name": r"Local\AzerLator.Test.Mouse", "event_name": r"Local\AzerLator.Test.MouseShow",
                 "quit_event_name": r"Local\AzerLator.Test.MouseQuit"}
        lock = acquire(**names)
        process = MouseProcess()
        self.addCleanup(process.close)
        process.start()
        self.check_until(process, lambda: process.installed)
        lock.close()
        self.assertFalse(instance_running(names["mutex_name"]))

    def test_packaged_program_starts_itself_with_the_internal_argument(self):
        with patch.object(mouse_process.runtime, "is_frozen", return_value=True):
            self.assertEqual(helper_command(), [sys.executable, "--mouse-helper"])
        self.assertEqual(helper_command(), [sys.executable, "-P", "-m", "azerlator.mouse_helper"])
