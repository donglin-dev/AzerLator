import json
import logging
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from datetime import date, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

logger = logging.getLogger(__name__)

USAGE_FILE = "usage.json"
KEPT_DAYS = 30


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class DayUsage:
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    uncounted: int = 0

    @property
    def tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def add(self, usage: Usage | None) -> DayUsage:
        if usage is None:
            return DayUsage(self.requests + 1, self.input_tokens, self.output_tokens, self.uncounted + 1)
        return DayUsage(self.requests + 1, self.input_tokens + usage.input_tokens,
                        self.output_tokens + usage.output_tokens, self.uncounted)


def token_count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def usage_from(input_tokens: object, output_tokens: object) -> Usage | None:
    counts = token_count(input_tokens), token_count(output_tokens)
    return None if None in counts else Usage(*counts)


def day_from_json(value: object) -> DayUsage | None:
    if not isinstance(value, dict):
        return None
    counts = [token_count(value.get(field.name)) for field in fields(DayUsage)]
    if None in counts:
        return None
    day = DayUsage(*counts)
    return day if day.uncounted <= day.requests else None


class UsageStore:
    def __init__(self, directory: Path | None = None):
        directory = directory if directory is not None else Path(os.environ["LOCALAPPDATA"]) / "AzerLator"
        self.path = directory / USAGE_FILE

    def load(self) -> dict[date, DayUsage]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            logger.warning("The usage file could not be read; starting from empty counts")
            return {}
        stored = data.get("days") if isinstance(data, dict) else None
        if not isinstance(stored, dict):
            logger.warning("The usage file has an invalid format; starting from empty counts")
            return {}
        days = {}
        for name, value in stored.items():
            try:
                day = date.fromisoformat(name)
            except ValueError:
                continue
            usage = day_from_json(value)
            if usage is not None:
                days[day] = usage
        return days

    def save(self, days: dict[date, DayUsage]) -> None:
        content = {"days": {day.isoformat(): asdict(days[day]) for day in sorted(days)}}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.path.parent, delete=False) as file:
            temporary = Path(file.name)
            try:
                file.write(json.dumps(content).encode("utf-8"))
                file.close()
                temporary.replace(self.path)
            finally:
                file.close()
                temporary.unlink(missing_ok=True)


class UsageLedger:
    def __init__(self, store: UsageStore, *, today: Callable[[], date] = date.today):
        self._store = store
        self._today = today
        self._lock = Lock()
        self._days = store.load()
        self._unsaved = False
        self._save_failed = False

    def record(self, usage: Usage | None) -> None:
        today = self._today()
        with self._lock:
            self._days[today] = self._days.get(today, DayUsage()).add(usage)
            self._unsaved = True

    def tokens_today(self) -> int:
        today = self._today()
        with self._lock:
            return self._days.get(today, DayUsage()).tokens

    def limit_reached(self, limit: int) -> bool:
        return limit > 0 and self.tokens_today() >= limit

    def recent(self, count: int) -> tuple[tuple[date, DayUsage], ...]:
        today = self._today()
        earliest = today - timedelta(days=count - 1)
        with self._lock:
            days = {day: usage for day, usage in self._days.items() if earliest <= day <= today}
        days.setdefault(today, DayUsage())
        return tuple((day, days[day]) for day in sorted(days, reverse=True))

    def flush(self) -> bool:
        with self._lock:
            if not self._unsaved:
                return True
            for day in sorted(self._days)[:-KEPT_DAYS]:
                del self._days[day]
            days = dict(self._days)
            self._unsaved = False
        try:
            self._store.save(days)
        except OSError:
            with self._lock:
                self._unsaved = True
            if not self._save_failed:
                logger.warning("The usage counts could not be saved; retrying later")
            self._save_failed = True
            return False
        self._save_failed = False
        return True
