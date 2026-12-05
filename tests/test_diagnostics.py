import io
import logging
import os
import sys
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from azerlingo import diagnostics
from azerlingo.credentials import CredentialStore
from azerlingo.openai_client import OpenAIClient

SECRET = "sk-proj-registeredSecret0123456789"
UNREGISTERED = "sk-unregisteredKeyABCDEFGHIJ0123"


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory())) / "logs"
        self.logger = logging.getLogger("azerlingo.tests")

    def configure(self, **options):
        result = diagnostics.configure_logging(self.directory, **options)
        self.addCleanup(diagnostics.finish_logging)
        return result

    def text(self):
        diagnostics.flush_logging()
        return "".join(path.read_text("utf-8") for path in sorted(self.directory.glob("azerlingo.log*")))

    def test_configure_returns_directory_and_writes_startup_record(self):
        self.assertEqual(self.configure(), self.directory)
        text = self.text()
        self.assertIn(f"AzerLingo {diagnostics._program_version()} started", text)
        self.assertIn("Python", text)
        self.assertIn("Windows", text)

    def test_default_directory_is_under_local_app_data(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.directory.parent)}):
            self.assertEqual(diagnostics.default_log_directory(), self.directory.parent / "AzerLingo" / "logs")

    def test_rotates_at_one_megabyte_and_keeps_three_files(self):
        self.configure()
        line = "x" * 1000
        for index in range(3500):
            self.logger.info("记录 %d %s", index, line)
        diagnostics.finish_logging()
        files = list(self.directory.iterdir())
        self.assertLessEqual(len(files), 3)
        self.assertEqual(len(files), 3)
        for path in files:
            self.assertLessEqual(path.stat().st_size, 1_000_000)

    def test_redacts_registered_secret_and_sk_keys(self):
        self.configure()
        diagnostics.register_secret(SECRET)
        self.logger.warning("密钥 %s 与 %s", SECRET, UNREGISTERED)
        try:
            raise RuntimeError(f"失败 {SECRET} {UNREGISTERED}")
        except RuntimeError:
            self.logger.exception("出错 %s", SECRET)
        text = self.text()
        self.assertNotIn(SECRET, text)
        self.assertNotIn(UNREGISTERED, text)
        self.assertNotIn("sk-proj", text)
        self.assertIn("密钥 [redacted] 与 [redacted]", text)
        self.assertIn("出错 [redacted]", text)
        self.assertIn("RuntimeError", text)

    def test_exception_messages_are_not_written(self):
        self.configure()
        marker = "PlayerName" + "Marker"
        try:
            raise KeyError(marker)
        except KeyError:
            self.logger.exception("出错")
        text = self.text()
        self.assertNotIn("PlayerNameMarker", text)
        self.assertIn("KeyError", text)
        self.assertIn("test_exception_messages_are_not_written", text)

    def test_replaces_user_profile_in_tracebacks(self):
        profile = str(Path(__file__).resolve().parents[1])
        self.enterContext(patch.dict(os.environ, {"USERPROFILE": profile}))
        self.configure()
        try:
            raise RuntimeError
        except RuntimeError:
            self.logger.exception("出错")
        self.logger.info("路径 %s", Path(profile) / "AppData")
        self.logger.info("路径 %s", profile.replace("\\", "/").upper())
        text = self.text()
        self.assertTrue(__file__.lower().startswith(profile.lower()))
        self.assertNotIn(profile.lower(), text.lower())
        self.assertNotIn(profile.replace("\\", "/").lower(), text.lower())
        self.assertIn("%USERPROFILE%", text)

    def raise_here(self):
        raise RuntimeError

    def raise_elsewhere(self):
        raise RuntimeError

    def test_throttle_writes_full_traceback_once(self):
        self.configure()
        for _ in range(100):
            try:
                self.raise_here()
            except RuntimeError:
                self.logger.exception("循环出错")
        try:
            self.raise_elsewhere()
        except RuntimeError:
            self.logger.exception("循环出错")
        before_exit = self.text()
        self.assertEqual(before_exit.count("Traceback"), 2)
        self.assertEqual(before_exit.count("in raise_here"), 1)
        self.assertEqual(before_exit.count("in raise_elsewhere"), 1)
        diagnostics.finish_logging()
        self.assertIn("repeated 99 times", self.text())

    def test_throttle_reports_repeats_every_sixty_seconds(self):
        now = [0.0]
        self.configure(clock=lambda: now[0])
        for second in (0, 10, 30, 61, 62, 70):
            now[0] = second
            try:
                self.raise_here()
            except RuntimeError:
                self.logger.exception("循环出错")
        text = self.text()
        self.assertEqual(text.count("Traceback"), 1)
        self.assertIn("repeated 3 times", text)
        diagnostics.finish_logging()
        self.assertIn("repeated 2 times", self.text())

    def test_thread_and_uncaught_exceptions_are_logged(self):
        self.configure()

        def fail_in_thread():
            raise LookupError

        worker = threading.Thread(target=fail_in_thread, name="worker")
        worker.start()
        worker.join()
        try:
            raise ArithmeticError
        except ArithmeticError:
            sys.excepthook(*sys.exc_info())
        text = self.text()
        self.assertIn("LookupError", text)
        self.assertIn("fail_in_thread", text)
        self.assertIn("ArithmeticError", text)

    def test_finish_restores_exception_hooks(self):
        original = sys.excepthook, threading.excepthook
        self.configure()
        self.assertNotEqual((sys.excepthook, threading.excepthook), original)
        diagnostics.finish_logging()
        self.assertEqual((sys.excepthook, threading.excepthook), original)

    def test_httpx_request_logs_are_not_written(self):
        self.configure()
        logging.getLogger("httpx").info("HTTP Request: POST https://api.openai.com/v1/responses")
        self.assertNotIn("api.openai.com", self.text())
        self.assertGreaterEqual(logging.getLogger("httpx").getEffectiveLevel(), logging.WARNING)
        self.assertGreaterEqual(logging.getLogger("httpcore").getEffectiveLevel(), logging.WARNING)

    def test_keys_used_by_client_and_credential_store_are_redacted(self):
        self.configure()
        client_key = "ClientKeyMarker" + "0123456789"
        stored_key = "StoredKeyMarker" + "0123456789"
        with httpx.Client() as http:
            OpenAIClient(http, api_key=client_key)
        CredentialStore(self.directory.parent / "store").save(stored_key)
        self.logger.warning("%s %s", client_key, stored_key)
        text = self.text()
        self.assertNotIn("KeyMarker", text)
        self.assertIn("[redacted] [redacted]", text)

    def test_exception_text_cached_by_another_handler_is_not_written(self):
        self.configure()
        child = logging.getLogger("azerlingo.tests.child")
        other = logging.StreamHandler(io.StringIO())
        child.addHandler(other)
        self.addCleanup(child.removeHandler, other)
        marker = "CachedPlayer" + "Marker"
        try:
            raise KeyError(marker)
        except KeyError:
            child.exception("出错")
        self.assertIn(marker, other.stream.getvalue())
        self.assertNotIn(marker, self.text())
        self.assertIn("KeyError", self.text())

    def test_unusable_log_directory_does_not_stop_startup(self):
        blocker = self.directory.parent / "blocked"
        blocker.write_text("", "utf-8")
        directory = blocker / "logs"
        self.assertEqual(diagnostics.configure_logging(directory), directory)
        self.addCleanup(diagnostics.finish_logging)
        self.logger.error("仍可调用")
        self.assertFalse(directory.exists())

    def test_failed_rotation_stops_writing_instead_of_growing(self):
        self.configure()
        with patch("logging.handlers.os.rename", side_effect=PermissionError):
            for index in range(1500):
                self.logger.info("记录 %d %s", index, "x" * 1000)
        diagnostics.finish_logging()
        self.assertLessEqual((self.directory / "azerlingo.log").stat().st_size, 1_000_000)

    def test_channel_label_hides_custom_channel_names(self):
        cases = [
            ("trade", "交易 - 英语 3", True, "交易 - 英语 3"),
            ("general", "综合 - 暴风城", True, "综合 - 暴风城"),
            ("channel", "本地防务 - 暴风城", True, "本地防务 - 暴风城"),
            ("channel", "LookingForGroup", True, "LookingForGroup"),
            ("channel", "LookingForGroup", False, "custom channel"),
            ("channel", "交易（本地） - 暴风城", True, "交易（本地） - 暴风城"),
            ("channel", "SecretGuildChannel", False, "custom channel"),
            ("channel", "交易私聊 - 暴风城", False, "custom channel"),
            ("channel", None, True, "custom channel"),
            ("channel", "", True, "custom channel"),
            ("community", "MyCommunity", False, "community channel"),
            ("whisper", None, False, "whisper"),
            ("bnet_whisper", None, False, "bnet_whisper"),
            ("guild", None, False, "guild"),
            ("party", None, False, "party"),
            ("trade", None, True, "trade"),
            ("mystery", "Anything", False, "unknown channel"),
        ]
        for channel, name, official, expected in cases:
            with self.subTest(channel=channel, name=name, official=official):
                self.assertEqual(diagnostics.channel_label(channel, name, official), expected)
        self.assertFalse(hasattr(diagnostics, "OFFICIAL_CHANNEL_NAMES"))

if __name__ == "__main__":
    unittest.main()
