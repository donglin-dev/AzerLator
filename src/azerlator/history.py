import base64
import binascii
import csv
import json
import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

from azerlator.chat_source import (
    CHANNELS,
    SCOPED_CHANNELS,
    WHISPER_CHANNELS,
    ChatMessage,
)
from azerlator.credentials import protect, unprotect
from azerlator.panel_text import channel_label, sender_label, text
from azerlator.settings import Settings

logger = logging.getLogger(__name__)

HISTORY_DIRECTORY = "history"
FILE_SUFFIX = ".dpapi"
FILE_NAME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.dpapi", re.ASCII)
CHAT = "chat"
REPLY = "reply"
KINDS = (CHAT, REPLY)
TEXT_FIELDS = ("kind", "channel", "channel_name", "sender", "original", "translation")
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass(frozen=True)
class HistoryRecord:
    time: datetime
    kind: str
    channel: str
    channel_name: str
    sender: str
    original: str
    translation: str


@dataclass(frozen=True)
class DayHistory:
    records: tuple[HistoryRecord, ...] = ()
    unreadable: int = 0


def day_of_file(name: str) -> date | None:
    if FILE_NAME.fullmatch(name) is None:
        return None
    try:
        return date.fromisoformat(name.removesuffix(FILE_SUFFIX))
    except ValueError:
        return None


def encode(record: HistoryRecord) -> bytes:
    fields = {"time": record.time.astimezone().isoformat(timespec="microseconds")}
    fields.update((name, getattr(record, name)) for name in TEXT_FIELDS)
    return base64.b64encode(protect(json.dumps(fields, ensure_ascii=False).encode("utf-8")))


def decode(line: bytes) -> HistoryRecord | None:
    try:
        fields = json.loads(unprotect(base64.b64decode(line, validate=True)).decode("utf-8"))
        if not isinstance(fields, dict):
            return None
        time = datetime.fromisoformat(fields["time"])
        texts = [fields[name] for name in TEXT_FIELDS]
    except (binascii.Error, OSError, ValueError, KeyError, TypeError):
        return None
    if time.tzinfo is None or fields["kind"] not in KINDS or not all(isinstance(text, str) for text in texts):
        return None
    record = HistoryRecord(time, *texts)
    return replace(record, sender=sender_label(record.sender))


class HistoryStore:
    def __init__(self, directory: Path | None = None):
        directory = directory if directory is not None else Path(os.environ["LOCALAPPDATA"]) / "AzerLator"
        self.directory = directory / HISTORY_DIRECTORY

    def path(self, day: date) -> Path:
        return self.directory / f"{day.isoformat()}{FILE_SUFFIX}"

    def append(self, record: HistoryRecord) -> None:
        line = encode(record) + b"\n"
        self.directory.mkdir(parents=True, exist_ok=True)
        with self.path(record.time.astimezone().date()).open("a+b") as handle:
            if handle.seek(0, os.SEEK_END):
                handle.seek(-1, os.SEEK_END)
                if handle.read(1) != b"\n":
                    line = b"\n" + line
            handle.write(line)

    def days(self) -> list[date]:
        try:
            entries = [entry for entry in self.directory.iterdir() if entry.is_file()]
        except OSError:
            return []
        return sorted(day for day in (day_of_file(entry.name) for entry in entries) if day is not None)

    def read(self, day: date) -> DayHistory:
        try:
            lines = [line for line in self.path(day).read_bytes().split(b"\n") if line]
        except FileNotFoundError:
            return DayHistory()
        records = [record for record in map(decode, lines) if record is not None]
        records.sort(key=lambda record: record.time)
        return DayHistory(tuple(records), len(lines) - len(records))

    def prune(self, keep_days: int, *, today: date | None = None) -> bool:
        today = today if today is not None else date.today()
        oldest = today - timedelta(days=keep_days - 1)
        return self._remove([day for day in self.days() if day < oldest])

    def clear(self) -> bool:
        removed = self._remove(self.days())
        try:
            if self.directory.is_dir() and not any(self.directory.iterdir()):
                self.directory.rmdir()
        except OSError:
            return False
        return removed

    def _remove(self, days: list[date]) -> bool:
        succeeded = True
        for day in days:
            try:
                self.path(day).unlink(missing_ok=True)
            except OSError:
                succeeded = False
        return succeeded


class HistoryRecorder:
    def __init__(self, store: HistoryStore, settings: Callable[[], Settings],
                 clock: Callable[[], datetime] = lambda: datetime.now().astimezone()):
        self._store = store
        self._settings = settings
        self._clock = clock
        self._pruned_on: date | None = None
        self._failure_logged = False

    def record_chat(self, message: ChatMessage, translation: str) -> None:
        settings = self._settings()
        if not settings.save_history or (message.channel in WHISPER_CHANNELS and not settings.history_whispers):
            return
        scope = message.channel_scope if message.channel in SCOPED_CHANNELS else None
        sender = text.WHISPER_TO.format(message.sender) if message.outgoing_whisper else message.sender
        self._save(HistoryRecord(message.received_at, CHAT, message.channel, scope or "", sender,
                                 message.text, translation))

    def record_reply(self, draft: str, english: str) -> None:
        if self._settings().save_history:
            self._save(HistoryRecord(self._clock(), REPLY, "", "", "", draft, english))

    def prune(self) -> None:
        self._pruned_on = self._clock().date()
        if not self._store.prune(self._settings().history_days, today=self._pruned_on):
            logger.info("Translation history: some expired files could not be removed")

    def _save(self, record: HistoryRecord) -> None:
        try:
            self._store.append(record)
        except OSError as error:
            if not self._failure_logged:
                self._failure_logged = True
                logger.warning("Translation history: write failed, type %s. This problem is not logged again in this run", type(error).__name__)
            return
        if self._clock().date() != self._pruned_on:
            self.prune()


def channel_text(record: HistoryRecord, reply_label: str) -> str:
    if record.kind == REPLY:
        return reply_label
    if record.channel_name:
        return record.channel_name
    return channel_label(record.channel) if record.channel in CHANNELS else record.channel


def plain_cell(text: str) -> str:
    return f"'{text}" if text.startswith(FORMULA_STARTS) else text


def export_csv(store: HistoryStore, target: Path, *, header: tuple[str, ...], reply_label: str) -> int:
    count = 0
    finished = False
    try:
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            for day in store.days():
                for record in store.read(day).records:
                    writer.writerow([
                        record.time.astimezone().strftime(TIME_FORMAT),
                        *(plain_cell(text) for text in (
                            channel_text(record, reply_label), record.sender, record.original, record.translation,
                        )),
                    ])
                    count += 1
        finished = True
    finally:
        if not finished:
            target.unlink(missing_ok=True)
    return count
