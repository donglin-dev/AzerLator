import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import IntEnum
from math import ceil
from struct import Struct
from typing import Literal
from zlib import adler32

from azerlator.display_text import single_line
from azerlator.panel_text import sender_label
from azerlator.window_placement import WindowBounds

CHANNEL_CODES = {
    1: "say",
    2: "yell",
    3: "party",
    4: "raid",
    5: "instance",
    6: "whisper",
    7: "general",
    8: "trade",
    9: "guild",
    10: "officer",
    11: "raid_warning",
    12: "channel",
    13: "emote",
    14: "bnet_whisper",
    15: "community",
}
CHANNELS = frozenset(CHANNEL_CODES.values())
PUBLIC_CHANNELS = frozenset({"general", "trade"})
WHISPER_CHANNELS = frozenset({"whisper", "bnet_whisper"})
SELECTABLE_CHANNELS = tuple(channel for channel in CHANNEL_CODES.values() if channel not in WHISPER_CHANNELS)
SCOPED_CHANNELS = PUBLIC_CHANNELS | {"channel"}
WIDE_COLUMNS = 96
MIN_COLUMNS = 16
COLUMN_STEP = 8
NARROW_COLUMNS = {0: 32, 1: 48}
TILE_SIZE = 2
BITS_PER_TILE = 3
LENGTH_BITS = 12
SNAPSHOT_MAGIC = b"AZL5"
MAGIC_PREFIX = b"AZL"
LEGACY_MAGIC = b"AZL2"
HEADER = Struct(">4sHI")
TAB = Struct(">QIBIIBBH")
MAX_ADDON_VERSION = (15, 63, 63)
WINDOW = Struct(">HHHH")
RECORD = Struct(">BBH")
MAX_GAME_WINDOWS = 8
TOO_MANY_GAME_WINDOWS = 255
OFFICIAL_CHANNEL = 0x80
OWN_MESSAGE = 0x40
CHANNEL_MARKS = OFFICIAL_CHANNEL | OWN_MESSAGE
TIER_LIMITS: dict[int, tuple[float, int]] = {0: (3.0, 512), 1: (6.0, 1024), 2: (60.0, 2048)}
MAX_WINDOW_SECTION = 1 + MAX_GAME_WINDOWS * WINDOW.size
CHAT_LINK = re.compile(r"\|H[^|\r\n]+\|h([^\r\n]*?)\|h")
CHAT_DECORATION = re.compile(r"\|c[0-9a-fA-F]{8}|\|r|\|T[^|\r\n]*\|t|\|A[^|\r\n]*\|a")


class InputState(IntEnum):
    NONE = 0
    CHAT_EMPTY = 1
    CHAT_TEXT = 2
    OTHER = 3
    OPEN_COMMAND = 4


INPUT_STATES = {state.value: state for state in InputState}


@dataclass(frozen=True)
class MessageOrigin:
    session: int
    sequence: int
    sender_check: int


@dataclass(frozen=True)
class ChatMessage:
    channel: str
    sender: str
    text: str
    received_at: datetime
    channel_scope: str | None = None
    official: bool = False
    origin: MessageOrigin | None = None
    own: bool = False

    @property
    def outgoing_whisper(self) -> bool:
        return self.own and self.channel in WHISPER_CHANNELS

    @property
    def whisper_peer(self) -> str | None:
        return self.sender.casefold() if self.channel == "whisper" else None


@dataclass(frozen=True)
class ChatTab:
    session: int
    epoch: int
    tab_id: int


@dataclass(frozen=True)
class ChatRecord:
    sequence: int
    channel_code: int
    sender: str
    text: str
    channel_scope: str | None = None
    official: bool = False
    own: bool = False


@dataclass(frozen=True)
class ChatSnapshot:
    tab: ChatTab
    start_watermark: int
    watermark: int
    records: tuple[ChatRecord, ...]
    input_state: InputState | None = None
    tier: int = 1
    game_windows: tuple[WindowBounds, ...] | None = ()
    addon_version: tuple[int, int, int] = (0, 0, 0)
    columns: int = WIDE_COLUMNS


def tier_rows(tier: int, columns: int = WIDE_COLUMNS) -> int:
    frame_bytes = HEADER.size + TAB.size + MAX_WINDOW_SECTION + TIER_LIMITS[tier][1]
    return ceil(ceil(frame_bytes * 8 / BITS_PER_TILE) / columns)


SHAPES = tuple((tier, WIDE_COLUMNS) for tier in TIER_LIMITS) + tuple(NARROW_COLUMNS.items())
MAX_ROWS = max(tier_rows(tier, columns) for tier, columns in SHAPES)


def shape_rows(columns: int) -> int:
    return max((tier_rows(tier, width) for tier, width in SHAPES if width == columns), default=MAX_ROWS)


def frame_shape(field: int) -> tuple[int, int] | None:
    columns = ((field >> LENGTH_BITS) + 1) * COLUMN_STEP
    if not MIN_COLUMNS <= columns <= WIDE_COLUMNS:
        return None
    return columns, field & ((1 << LENGTH_BITS) - 1)


def frame_generation(magic: bytes) -> Literal["current", "older", "newer"] | None:
    if len(magic) != len(SNAPSHOT_MAGIC) or not magic.startswith(MAGIC_PREFIX):
        return None
    if magic == SNAPSHOT_MAGIC:
        return "current"
    return "older" if magic < SNAPSHOT_MAGIC else "newer"


def decode_snapshot(data: bytes) -> ChatSnapshot | None:
    if len(data) < HEADER.size:
        return None
    magic, field, checksum = HEADER.unpack_from(data)
    shape = frame_shape(field)
    if magic != SNAPSHOT_MAGIC or shape is None:
        return None
    columns, length = shape
    if length < TAB.size + 1:
        return None
    payload = data[HEADER.size:HEADER.size + length]
    if len(payload) != length or adler32(payload) != checksum:
        return None
    session, epoch, tab_id, start_watermark, watermark, input_state, tier, addon_version = TAB.unpack_from(payload)
    if start_watermark > watermark or tier not in TIER_LIMITS:
        return None
    window_count = payload[TAB.size]
    offset = TAB.size + 1
    game_windows: tuple[WindowBounds, ...] | None = None
    if window_count != TOO_MANY_GAME_WINDOWS:
        if window_count > MAX_GAME_WINDOWS or offset + window_count * WINDOW.size > length:
            return None
        game_windows = tuple(WindowBounds(*WINDOW.unpack_from(payload, offset + index * WINDOW.size))
                             for index in range(window_count))
        offset += window_count * WINDOW.size
    if length - offset > TIER_LIMITS[tier][1]:
        return None
    entries = []
    while offset < length:
        if offset + RECORD.size > length:
            return None
        code, sender_length, body_length = RECORD.unpack_from(payload, offset)
        sender_start = offset + RECORD.size
        body_start = sender_start + sender_length
        offset = body_start + body_length
        if offset > length:
            return None
        if not sender_length and not body_length and not code:
            entries.append(None)
            continue
        if not sender_length or not body_length or not code & ~CHANNEL_MARKS:
            return None
        try:
            sender = payload[sender_start:body_start].decode("utf-8")
            body = payload[body_start:offset].decode("utf-8")
        except UnicodeDecodeError:
            return None
        sender, _, channel_scope = sender.partition("\0")
        entries.append((code, sender, body, channel_scope or None))
    first = watermark - len(entries) + 1
    if first <= start_watermark and entries:
        return None
    if entries and not tab_id:
        return None
    records = []
    for sequence, entry in enumerate(entries, first):
        if entry is not None:
            code, sender, body, scope = entry
            records.append(ChatRecord(sequence, code & ~CHANNEL_MARKS, sender, body, scope,
                                      bool(code & OFFICIAL_CHANNEL), bool(code & OWN_MESSAGE)))
    return ChatSnapshot(ChatTab(session, epoch, tab_id), start_watermark, watermark, tuple(records),
                        INPUT_STATES.get(input_state), tier, game_windows,
                        (addon_version >> 12, addon_version >> 6 & 63, addon_version & 63), columns)


def tile_digit(red: int, green: int, blue: int) -> int | None:
    if any(45 < channel < 210 for channel in (red, green, blue)):
        return None
    return (red >= 210) * 4 + (green >= 210) * 2 + (blue >= 210)


def encode_tiles(data: bytes) -> list[int]:
    count = ceil(len(data) * 8 / BITS_PER_TILE)
    value = int.from_bytes(data) << (count * BITS_PER_TILE - len(data) * 8)
    return [value >> (BITS_PER_TILE * (count - 1 - index)) & 7 for index in range(count)]


def decode_tiles(digits: Iterable[int | None], byte_count: int) -> bytes | None:
    count = ceil(byte_count * 8 / BITS_PER_TILE)
    value = 0
    taken = 0
    for digit in digits:
        if taken == count:
            break
        if digit is None:
            return None
        value = value << BITS_PER_TILE | digit
        taken += 1
    if taken < count:
        return None
    return (value >> (count * BITS_PER_TILE - byte_count * 8)).to_bytes(byte_count)


class ChatSource:
    def __init__(self, capture: Callable[[], ChatSnapshot | None]):
        self._capture = capture
        self._previous: ChatSnapshot | None = None
        self.active_tab: ChatTab | None = None
        self.missed_messages = 0

    def read_available(self) -> list[ChatMessage]:
        snapshot = self._capture()
        self.active_tab = None
        if snapshot is None:
            return []
        previous = self._previous
        if previous and previous.tab.session == snapshot.tab.session and (
            snapshot.tab.epoch < previous.tab.epoch or snapshot.watermark < previous.watermark
        ):
            return []
        self._previous = snapshot
        if not snapshot.tab.tab_id:
            return []
        self.active_tab = snapshot.tab
        if previous is None or previous.tab.session != snapshot.tab.session:
            return []
        last_seen = max(previous.watermark, snapshot.start_watermark)
        records = [record for record in snapshot.records if record.sequence > last_seen]
        self.missed_messages += snapshot.watermark - last_seen - len(records)
        received_at = datetime.now(UTC)
        messages = []
        for index, record in enumerate(records):
            channel = CHANNEL_CODES.get(record.channel_code)
            if channel is None:
                continue
            text = single_line(CHAT_DECORATION.sub("", CHAT_LINK.sub(r"\1", record.text)))
            if text:
                scope = single_line(record.channel_scope or "") or None
                origin = MessageOrigin(snapshot.tab.session, record.sequence, adler32(record.sender.encode("utf-8")))
                messages.append(ChatMessage(channel, sender_label(single_line(record.sender)), text,
                                            received_at + timedelta(microseconds=index), scope, record.official,
                                            origin, record.own))
        return messages
