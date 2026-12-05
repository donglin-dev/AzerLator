import logging
import os
import platform
import re
import sys
import threading
import tkinter as tk
import traceback
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path
from time import monotonic
from types import TracebackType

from azerlingo import __version__
from azerlingo.chat_source import CHANNELS

LOGGER_NAME = "azerlingo"
LOG_FILE = "azerlingo.log"
MAX_BYTES = 1_000_000
BACKUP_COUNT = 2
REPEAT_INTERVAL = 60.0
REDACTED = "[redacted]"
PROFILE_PLACEHOLDER = "%USERPROFILE%"
CUSTOM_CHANNEL = "custom channel"
COMMUNITY_CHANNEL = "community channel"
UNKNOWN_CHANNEL = "unknown channel"
SK_KEY = re.compile(r"sk-[A-Za-z0-9_\-]{8,}")
QUIET_LIBRARIES = ("httpx", "httpcore")

logger = logging.getLogger(LOGGER_NAME)
logger.addHandler(logging.NullHandler())
_secrets: set[str] = set()
_installed: dict[str, object] = {}

type ExceptionInfo = tuple[type[BaseException], BaseException, TracebackType | None]


def default_log_directory() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / "AzerLingo" / "logs"


def register_secret(value: str) -> None:
    value = value.strip()
    if len(value) >= 8:
        _secrets.add(value)


def channel_label(channel: str, name: str | None, official: bool) -> str:
    if channel in {"general", "trade"}:
        return name or channel
    if channel == "channel":
        return name if official and name else CUSTOM_CHANNEL
    if channel == "community":
        return COMMUNITY_CHANNEL
    return channel if channel in CHANNELS else UNKNOWN_CHANNEL


def describe_exception(error: BaseException) -> str:
    chain: list[BaseException] = []
    current: BaseException | None = error
    while current is not None and all(current is not seen for seen in chain):
        chain.append(current)
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    parts = []
    for link in reversed(chain):
        parts.append("Traceback (most recent call last):\n")
        parts.extend(traceback.format_tb(link.__traceback__))
        parts.append(f"{type(link).__module__}.{type(link).__qualname__}\n")
    return "".join(parts).rstrip("\n")


def redact(text: str) -> str:
    for secret in sorted(_secrets, key=len, reverse=True):
        text = text.replace(secret, REDACTED)
    text = SK_KEY.sub(REDACTED, text)
    profile = os.environ.get("USERPROFILE", "")
    if len(profile) > 3:
        for form in {profile, profile.replace("\\", "/")}:
            text = re.sub(re.escape(form), PROFILE_PLACEHOLDER, text, flags=re.IGNORECASE)
    user = os.environ.get("USERNAME", "")
    if len(user) >= 3:
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(user)}(?![A-Za-z0-9])", "%USERNAME%", text, flags=re.IGNORECASE)
    return text


class RedactingFormatter(logging.Formatter):
    def formatException(self, ei: ExceptionInfo) -> str:
        return describe_exception(ei[1])

    def format(self, record: logging.LogRecord) -> str:
        cached, record.exc_text = record.exc_text, None
        try:
            return redact(super().format(record))
        finally:
            record.exc_text = cached


class ErrorThrottle(logging.Filter):
    def __init__(self, clock: Callable[[], float] = monotonic, interval: float = REPEAT_INTERVAL):
        super().__init__()
        self._clock = clock
        self._interval = interval
        self._repeats: dict[tuple[str, str, str], tuple[int, float]] = {}

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno < logging.ERROR or not record.exc_info or record.exc_info[1] is None:
            return True
        error = record.exc_info[1]
        frames = traceback.extract_tb(error.__traceback__)
        place = f"{Path(frames[-1].filename).name}:{frames[-1].lineno}" if frames else ""
        key = (str(record.msg), type(error).__qualname__, place)
        now = self._clock()
        if key not in self._repeats:
            self._repeats[key] = (0, now)
            return True
        count, written_at = self._repeats[key]
        count += 1
        if now - written_at < self._interval:
            self._repeats[key] = (count, written_at)
            return False
        self._repeats[key] = (0, now)
        record.msg = f"{_repeat_text(key, count)}"
        record.args = ()
        record.exc_info = None
        record.exc_text = None
        record.levelno, record.levelname = logging.WARNING, logging.getLevelName(logging.WARNING)
        return True

    def drain(self) -> list[str]:
        lines = [_repeat_text(key, count) for key, (count, _written_at) in self._repeats.items() if count]
        self._repeats = {key: (0, written_at) for key, (_count, written_at) in self._repeats.items()}
        return lines


def _repeat_text(key: tuple[str, str, str], count: int) -> str:
    where, name, place = key
    return f"{where} ({name}, {place}) repeated {count} times"


def configure_logging(directory: Path | None = None, *, clock: Callable[[], float] = monotonic) -> Path:
    finish_logging()
    directory = directory if directory is not None else default_log_directory()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(directory / LOG_FILE, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT,
                                      encoding="utf-8")
    except OSError:
        return directory
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(threadName)s %(message)s"))
    throttle = ErrorThrottle(clock)
    handler.addFilter(throttle)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for library in QUIET_LIBRARIES:
        logging.getLogger(library).setLevel(logging.WARNING)
    _installed.update(handler=handler, throttle=throttle, excepthook=sys.excepthook,
                      threading_excepthook=threading.excepthook)
    sys.excepthook = _log_uncaught
    threading.excepthook = _log_thread_exception
    logger.info("AzerLingo %s started, Python %s, Windows %s", _program_version(), platform.python_version(),
                platform.version())
    return directory


def flush_logging() -> None:
    handler = _installed.get("handler")
    if isinstance(handler, logging.Handler):
        handler.flush()


def finish_logging() -> None:
    handler = _installed.pop("handler", None)
    throttle = _installed.pop("throttle", None)
    if not isinstance(handler, logging.Handler):
        return
    if isinstance(throttle, ErrorThrottle):
        for line in throttle.drain():
            logger.warning("%s", line)
    logger.info("AzerLingo exited")
    sys.excepthook = _installed.pop("excepthook")
    threading.excepthook = _installed.pop("threading_excepthook")
    logger.removeHandler(handler)
    handler.close()
    logger.propagate = True


def watch_tk(root: tk.Misc) -> None:
    root.report_callback_exception = _log_tk_callback


def _log_tk_callback(kind: type[BaseException], error: BaseException, trace: TracebackType | None) -> None:
    logger.error("An interface callback failed", exc_info=(kind, error, trace))


def _log_uncaught(kind: type[BaseException], error: BaseException, trace: TracebackType | None) -> None:
    logger.error("Uncaught exception", exc_info=(kind, error, trace))


def _log_thread_exception(args: threading.ExceptHookArgs) -> None:
    if args.exc_value is not None:
        logger.error("Uncaught exception in thread %s", args.thread.name if args.thread else "unknown",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))


def _program_version() -> str:
    return __version__
