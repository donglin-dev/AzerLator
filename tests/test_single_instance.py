import subprocess
import sys
import threading
import time
import unittest
import uuid
from unittest.mock import patch

from azerlator import single_instance
from azerlator.single_instance import (
    EVENT_NAME,
    MUTEX_NAME,
    QUIT_EVENT_NAME,
    acquire,
    instance_running,
    request_quit,
)


class NamedLockTestCase(unittest.TestCase):
    def setUp(self):
        suffix = uuid.uuid4().hex
        self.names = {"mutex_name": f"Local\\AzerLatorTest.Instance.{suffix}",
                      "event_name": f"Local\\AzerLatorTest.Show.{suffix}",
                      "quit_event_name": f"Local\\AzerLatorTest.Quit.{suffix}"}

    def acquire(self):
        lock = acquire(**self.names)
        if lock is not None:
            self.addCleanup(lock.close)
        return lock


class SingleInstanceTests(NamedLockTestCase):
    def test_product_names(self):
        self.assertEqual(
            (MUTEX_NAME, EVENT_NAME, QUIT_EVENT_NAME),
            ("Local\\AzerLator.Instance", "Local\\AzerLator.Show", "Local\\AzerLator.Quit"),
        )

    def test_second_acquire_returns_none_and_signals(self):
        first = self.acquire()
        self.assertIsNotNone(first)
        self.assertFalse(first.show_requested())
        self.assertIsNone(self.acquire())
        self.assertTrue(first.show_requested())

    def test_second_acquire_hands_over_foreground_rights_before_signalling(self):
        calls = []
        first = self.acquire()
        real_set_event = single_instance._set_event

        def recording_set_event(handle):
            calls.append("signal")
            return real_set_event(handle)

        with (
            patch.object(single_instance, "allow_foreground", lambda: calls.append("allow")),
            patch.object(single_instance, "_set_event", recording_set_event),
        ):
            self.assertIsNone(self.acquire())
        self.assertEqual(calls, ["allow", "signal"])
        self.assertTrue(first.show_requested())

    def test_first_acquire_keeps_foreground_rights(self):
        calls = []
        with patch.object(single_instance, "allow_foreground", lambda: calls.append("allow")):
            self.assertIsNotNone(self.acquire())
        self.assertEqual(calls, [])

    def test_allow_foreground_passes_any_process_and_ignores_failure(self):
        received = []

        def refusing(process):
            received.append(process)
            return 0

        with patch.object(single_instance, "_allow_set_foreground", refusing):
            single_instance.allow_foreground()
        self.assertEqual(received, [0xFFFFFFFF])

    def test_show_requested_once_per_signal(self):
        first = self.acquire()
        self.assertIsNone(self.acquire())
        self.assertTrue(first.show_requested())
        self.assertFalse(first.show_requested())
        self.assertIsNone(self.acquire())
        self.assertTrue(first.show_requested())

    def test_lock_released_after_close(self):
        first = acquire(**self.names)
        first.close()
        first.close()
        self.assertIsNotNone(self.acquire())

    def test_abandoned_mutex_does_not_block(self):
        script = ("import os, sys; from azerlator.single_instance import acquire; "
                  "lock = acquire(mutex_name=sys.argv[1], event_name=sys.argv[2], quit_event_name=sys.argv[3]); "
                  "print(lock is not None, flush=True); os._exit(0)")
        result = subprocess.run([sys.executable, "-c", script, *self.names.values()],
                                capture_output=True, text=True, timeout=30, check=True)
        self.assertEqual(result.stdout.strip(), "True")
        self.assertIsNotNone(self.acquire())

    def test_other_process_signals_running_instance(self):
        first = self.acquire()
        script = ("import sys; from azerlator.single_instance import acquire; "
                  "print(acquire(mutex_name=sys.argv[1], event_name=sys.argv[2], quit_event_name=sys.argv[3]) is None)")
        result = subprocess.run([sys.executable, "-c", script, *self.names.values()],
                                capture_output=True, text=True, timeout=30, check=True)
        self.assertEqual(result.stdout.strip(), "True")
        self.assertTrue(first.show_requested())

    def test_quit_not_requested_by_second_acquire(self):
        first = self.acquire()
        self.assertIsNone(self.acquire())
        self.assertFalse(first.quit_requested())


class RequestQuitTests(NamedLockTestCase):
    def request(self, timeout=10.0):
        return request_quit(
            mutex_name=self.names["mutex_name"],
            quit_event_name=self.names["quit_event_name"],
            timeout=timeout,
        )

    def test_returns_true_immediately_without_instance(self):
        started = time.monotonic()
        self.assertTrue(self.request())
        self.assertLess(time.monotonic() - started, 1.0)

    def test_request_without_instance_leaves_no_mutex_behind(self):
        self.assertTrue(self.request())
        self.assertFalse(instance_running(self.names["mutex_name"]))
        self.assertIsNotNone(self.acquire())

    def test_signals_running_instance_and_waits_for_close(self):
        lock = self.acquire()
        received = threading.Event()

        def serve():
            deadline = time.monotonic() + 6.0
            while time.monotonic() < deadline:
                if lock.quit_requested():
                    received.set()
                    lock.close()
                    return
                time.sleep(0.02)

        thread = threading.Thread(target=serve)
        thread.start()
        self.addCleanup(thread.join)
        self.assertTrue(self.request(timeout=5.0))
        self.assertTrue(received.is_set())

    def test_times_out_when_instance_stays(self):
        lock = self.acquire()
        started = time.monotonic()
        self.assertFalse(self.request(timeout=0.3))
        self.assertGreaterEqual(time.monotonic() - started, 0.3)
        self.assertTrue(lock.quit_requested())
        self.assertFalse(lock.quit_requested())
