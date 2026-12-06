import io
import json
import subprocess
import sys
import unittest
from time import monotonic, sleep

from azerlator.mouse_helper import (
    OVERLAY_SILENCE_SECONDS,
    Lease,
    event_from_line,
    event_line,
    layout_from_json,
    layout_to_json,
    write_lines,
)
from azerlator.mouse_process import helper_command
from azerlator.overlay_mouse import (
    ClickTarget,
    LinkClicked,
    LinkKind,
    MouseLayout,
    WheelTurned,
)
from azerlator.window_placement import WindowBounds

LAYOUT = MouseLayout(42, 43, WindowBounds(-100, 100, 400, 300),
                     (ClickTarget(WindowBounds(-90, 120, 40, 16), 7, LinkKind.CHANNEL),))


class LineFormatTests(unittest.TestCase):
    def test_layout_round_trips_through_json(self):
        for layout in (LAYOUT, None):
            with self.subTest(layout=layout):
                self.assertEqual(layout_from_json(json.loads(json.dumps(layout_to_json(layout)))), layout)

    def test_taken_events_round_trip_and_carry_no_coordinates(self):
        for event, sent in ((WheelTurned(-120), {"wheel": -120}), (LinkClicked(7, LinkKind.NAME), {"click": [7, "name"]})):
            with self.subTest(event=event):
                self.assertEqual(json.loads(event_line(event)), sent)
                self.assertEqual(event_from_line(json.loads(event_line(event))), event)

    def test_writer_stops_quietly_when_the_other_side_is_gone(self):
        class Gone(io.RawIOBase):
            def writable(self):
                return True

            def write(self, data):
                raise BrokenPipeError

        write_lines(iter(["{}", "{}"]), Gone())


class LeaseTests(unittest.TestCase):
    def test_lease_runs_out_when_the_overlay_stays_silent(self):
        now = [100.0]
        lease = Lease(lambda: now[0])
        self.assertFalse(lease.held())
        lease.renew()
        now[0] += OVERLAY_SILENCE_SECONDS - 0.1
        self.assertTrue(lease.held())
        now[0] += 0.2
        self.assertFalse(lease.held())


class HelperProcessTests(unittest.TestCase):
    def start(self):
        helper = subprocess.Popen(helper_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(helper.stdout.close)
        self.addCleanup(helper.stdin.close)
        self.addCleanup(helper.wait, 5)
        self.addCleanup(helper.kill)
        return helper

    def send(self, helper, **message):
        helper.stdin.write(json.dumps(message).encode() + b"\n")
        helper.stdin.flush()

    def answer(self, helper):
        return json.loads(helper.stdout.readline())

    def test_installs_answers_and_removes_the_hook_on_request(self):
        helper = self.start()
        self.send(helper, hook=True)
        self.assertEqual(self.answer(helper), {"installed": True})
        self.send(helper, ping=5)
        self.assertEqual(self.answer(helper), {"pong": 5})
        self.send(helper, hook=False)
        self.assertEqual(list(self.answer(helper)), ["timings"])
        self.send(helper, ping=6)
        self.assertEqual(self.answer(helper), {"pong": 6})

    def test_exits_when_its_input_closes(self):
        helper = self.start()
        self.send(helper, hook=True)
        self.answer(helper)
        helper.stdin.close()
        self.assertEqual(helper.wait(5), 0)

    def test_exits_when_a_line_cannot_be_read(self):
        helper = self.start()
        helper.stdin.write(b"not json\n")
        helper.stdin.flush()
        self.assertEqual(helper.wait(5), 1)

    def test_imports_neither_tk_nor_translation_nor_capture(self):
        program = "import sys, azerlator.mouse_helper; print('\\n'.join(sys.modules))"
        modules = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True, check=True,
                                 creationflags=subprocess.CREATE_NO_WINDOW).stdout.split()
        own = {name for name in modules if name.startswith("azerlator")}
        self.assertEqual(own, {"azerlator", "azerlator.mouse_helper", "azerlator.mouse_hook",
                               "azerlator.overlay_mouse", "azerlator.window_placement"})
        self.assertFalse({"tkinter", "httpx", "ssl", "socket"} & set(modules))


class OwnerProcessTests(unittest.TestCase):
    OWNER = (
        "import sys, time\n"
        "from azerlator.mouse_process import MouseProcess\n"
        "process = MouseProcess()\n"
        "process.start()\n"
        "while not process.installed:\n"
        "    process.check()\n"
        "    time.sleep(0.01)\n"
        "print(process.helper_id, flush=True)\n"
        "time.sleep(60)\n"
    )

    def test_helper_exits_when_the_overlay_process_is_killed(self):
        owner = subprocess.Popen([sys.executable, "-c", self.OWNER], stdout=subprocess.PIPE, text=True,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(owner.stdout.close)
        self.addCleanup(owner.wait, 5)
        self.addCleanup(owner.kill)
        helper_id = int(owner.stdout.readline())
        self.assertTrue(is_running(helper_id))
        owner.kill()
        deadline = monotonic() + 5
        while is_running(helper_id) and monotonic() < deadline:
            sleep(0.05)
        self.assertFalse(is_running(helper_id))


def is_running(process_id):
    listed = subprocess.run(["tasklist", "/FI", f"PID eq {process_id}", "/NH", "/FO", "CSV"], capture_output=True,
                            check=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout
    return f'"{process_id}"'.encode() in listed
