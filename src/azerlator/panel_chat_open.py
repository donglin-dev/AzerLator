import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

from azerlator.game_chat_open import (
    CLICKABLE_CHANNELS,
    Clipboard,
    OpenOutcome,
    open_chat_in_game,
    open_command,
    supports_open,
)
from azerlator.game_paste import GameWindow
from azerlator.overlay_mouse import LinkClicked, LinkKind
from azerlator.panel_state import PanelState
from azerlator.panel_text import text

OPEN_NOTICE_SECONDS = 8.0

logger = logging.getLogger("azerlator.panel")


def open_message(outcome: OpenOutcome) -> str | None:
    return None if outcome is OpenOutcome.OPENED else getattr(text, "OPEN_" + outcome.name)


class ChatOpening:
    def __init__(
        self, state: PanelState, executor: ThreadPoolExecutor, *,
        game_window_factory: Callable[[], GameWindow] | None,
        clipboard_factory: Callable[[], Clipboard] | None,
        addon_version: Callable[[], tuple[int, int, int] | None],
        other_busy: Callable[[], bool],
        notify: Callable[[str, float], None],
    ) -> None:
        self._state = state
        self._executor = executor
        self._game_window_factory = game_window_factory
        self._clipboard_factory = clipboard_factory
        self._addon_version = addon_version
        self._other_busy = other_busy
        self._notify = notify
        self.job: Future[OpenOutcome] | None = None

    def request(self, click: LinkClicked) -> None:
        if self.job is not None or self._other_busy():
            return
        row = next((row for row in self._state.visible_translations() if row.order == click.order), None)
        if row is None or (click.kind is LinkKind.CHANNEL and row.channel not in CLICKABLE_CHANNELS):
            return
        if not self._state.settings.automate_game_chat:
            self._notify(text.OPEN_SWITCH_OFF, OPEN_NOTICE_SECONDS)
        elif row.origin is None:
            self._notify(text.OPEN_NO_ORIGIN, OPEN_NOTICE_SECONDS)
        elif not supports_open(self._addon_version()):
            self._notify(text.OPEN_ADDON_TOO_OLD, OPEN_NOTICE_SECONDS)
        elif self._game_window_factory is not None and self._clipboard_factory is not None:
            game, clipboard = self._game_window_factory, self._clipboard_factory
            command = open_command(row.origin, click.kind)
            self.job = self._executor.submit(lambda: open_chat_in_game(game(), clipboard(), command))

    def collect(self) -> None:
        job = self.job
        if job is None or not job.done():
            return
        self.job = None
        try:
            outcome = job.result()
        except Exception:
            logger.exception("Opening the game chat box failed")
            outcome = OpenOutcome.FOREGROUND_FAILED
        logger.info("Open game chat: %s", outcome.name)
        message = open_message(outcome)
        if message is not None:
            self._notify(message, OPEN_NOTICE_SECONDS)
