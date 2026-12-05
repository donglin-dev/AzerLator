from datetime import date
from enum import Enum

from azerlingo.panel_jobs import TranslationJobs
from azerlingo.panel_saved_settings import SavedSettings
from azerlingo.usage import DayUsage

USAGE_DAYS = 7


class LimitOutcome(Enum):
    SAVED = "saved"
    REMOVED = "removed"
    INVALID = "invalid"
    UNSAVED = "unsaved"


class UsageControl:
    def __init__(self, saved: SavedSettings, jobs: TranslationJobs) -> None:
        self._saved = saved
        self._jobs = jobs

    def recent(self) -> tuple[tuple[date, DayUsage], ...]:
        return self._jobs.usage.recent(USAGE_DAYS)

    def limit(self) -> int:
        return self._saved.state.settings.daily_token_limit

    def save_limit(self, typed: str) -> LimitOutcome:
        digits = typed.strip().replace(",", "")
        if digits and not (digits.isascii() and digits.isdigit()):
            return LimitOutcome.INVALID
        limit = int(digits or "0")
        if not self._saved.persist(daily_token_limit=limit):
            return LimitOutcome.UNSAVED
        self._jobs.follow_usage()
        return LimitOutcome.SAVED if limit else LimitOutcome.REMOVED
