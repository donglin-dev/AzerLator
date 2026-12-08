import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from azerlator import __version__
from azerlator.block_presence import Presence
from azerlator.openai_client import provider_label
from azerlator.panel_jobs import TranslationJobs
from azerlator.panel_saved_settings import SavedSettings
from azerlator.panel_state import PanelState
from azerlator.panel_text import text
from azerlator.panel_widgets import (
    ChoiceMenu,
    heading,
    label,
    note,
)
from azerlator.settings import BACKDROP_LEVELS, DEFAULT_BACKDROP_ALPHA, LIVE_TEXT_SIZES
from azerlator.theme import PARCHMENT
from azerlator.translation_provider import (
    BROWSER_PROVIDERS,
    TranslationProvider,
    company_name,
)
from azerlator.wow_capture import BlockReading

NOTICE_SECONDS = 3


class SettingsPage:
    def __init__(
        self, root: tk.Tk, saved: SavedSettings, jobs: TranslationJobs, kai: str, whispers: tk.BooleanVar, *,
        toggle_live: Callable[[], None],
        toggle_whispers: Callable[[], None],
        open_main_window: Callable[[], None],
        render_transcript: Callable[..., None],
        set_backdrop_alpha: Callable[[float], None],
        set_text_size: Callable[[str], None],
        notify: Callable[[str, float], None],
        update_controls: Callable[[], None],
    ) -> None:
        self._root = root
        self._saved = saved
        self._state = saved.state
        self._jobs = jobs
        self._kai = kai
        self._whispers = whispers
        self._toggle_live = toggle_live
        self._toggle_whispers = toggle_whispers
        self._open_main_window = open_main_window
        self._render_transcript = render_transcript
        self._set_backdrop_alpha = set_backdrop_alpha
        self._set_text_size = set_text_size
        self._notify = notify
        self._update_controls = update_controls
        self._addon_version_seen: tuple[int, int, int] | None = None
        self.original = tk.BooleanVar(root, value=self._state.settings.show_original)
        self._explanation = tk.BooleanVar(root, value=self._state.settings.show_term_explanation)
        self.live_on = tk.BooleanVar(root)
        self._yield = tk.BooleanVar(root, value=self._state.settings.yield_to_game_windows)

    def build(self, page: tk.Frame) -> None:
        heading(page, text.LIVE_HEADING, self._kai).pack(fill="x", pady=(0, 4))
        live = tk.Frame(page, bg=PARCHMENT)
        live.pack(fill="x")
        live.columnconfigure(1, weight=1)
        self.live_button = ttk.Checkbutton(live, style="Switch.TCheckbutton", text=text.LIVE_SWITCH, variable=self.live_on,
                                           command=self._toggle_live)
        self.live_button.grid(row=0, column=0, sticky="w")
        self.privacy_note = note(live, privacy_text(self._state))
        self.privacy_note.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Checkbutton(page, text=text.SHOW_ORIGINAL, variable=self.original,
                        command=self.toggle_original).pack(anchor="w", pady=(4, 0))
        self.explanation_switch = ttk.Checkbutton(page, text=text.SHOW_EXPLANATION, variable=self._explanation,
                                                  command=self._toggle_explanation)
        self.explanation_switch.pack(anchor="w")
        self._explanation_note = note(page, text.EXPLANATION_UNSUPPORTED)
        ttk.Checkbutton(page, text=text.TRANSLATE_WHISPERS, variable=self._whispers,
                        command=self._toggle_whispers).pack(anchor="w")
        note(page, text.CHANNEL_NOTE).pack(fill="x", pady=(2, 0))
        backdrop_row = tk.Frame(page, bg=PARCHMENT)
        backdrop_row.pack(fill="x", pady=(6, 0))
        label(backdrop_row, text.BACKDROP_LABEL).pack(side="left", padx=(0, 8))
        backdrop = self._backdrop = ChoiceMenu(self._root, backdrop_row, text.BACKDROP_MENU_TITLE,
                                               [backdrop_label(level) for level in BACKDROP_LEVELS],
                                               self._choose_backdrop)
        self.backdrop_button, self.backdrop_menu, self.backdrop_items = backdrop.button, backdrop.menu, backdrop.items
        self.backdrop_button.pack(side="left")
        self._show_backdrop_level()
        note(page, text.BACKDROP_NOTE).pack(fill="x", pady=(2, 0))
        size_row = tk.Frame(page, bg=PARCHMENT)
        size_row.pack(fill="x", pady=(6, 0))
        label(size_row, text.TEXT_SIZE_LABEL).pack(side="left", padx=(0, 8))
        size = self._text_size = ChoiceMenu(self._root, size_row, text.TEXT_SIZE_MENU_TITLE,
                                            [text_size_label(name) for name in LIVE_TEXT_SIZES],
                                            self._choose_text_size)
        self.text_size_button, self.text_size_menu, self.text_size_items = size.button, size.menu, size.items
        self.text_size_button.pack(side="left")
        self._show_text_size()
        note(page, text.TEXT_SIZE_NOTE).pack(fill="x", pady=(2, 0))
        clear_row = tk.Frame(page, bg=PARCHMENT)
        clear_row.pack(fill="x", pady=(6, 0))
        ttk.Button(clear_row, text=text.CLEAR_BUTTON, command=self.clear_live).pack(side="right")
        note(clear_row, text.CLEAR_NOTE).pack(side="right", fill="x", expand=True, padx=(0, 8))

        heading(page, text.BLOCK_HEADING, self._kai).pack(fill="x", pady=(12, 4))
        for line in text.BLOCK_NOTES:
            note(page, line).pack(fill="x", pady=(0, 2))
        ttk.Checkbutton(page, text=text.YIELD_LABEL, variable=self._yield,
                        command=self._toggle_yield).pack(anchor="w", pady=(4, 0))
        note(page, text.YIELD_NOTE).pack(fill="x", pady=(2, 0))

        heading(page, text.MORE_HEADING, self._kai).pack(fill="x", pady=(12, 4))
        more_row = tk.Frame(page, bg=PARCHMENT)
        more_row.pack(fill="x")
        ttk.Button(more_row, text=text.OPEN_MAIN_WINDOW, command=self._open_main_window).pack(side="right")
        more = label(more_row, text.MORE_LABEL)
        more.pack(side="left", fill="x", expand=True, padx=(0, 8))
        more.bind("<Configure>", lambda event: more.configure(wraplength=max(1, event.width)))

        heading(page, text.VERSION_HEADING, self._kai).pack(fill="x", pady=(12, 4))
        self.program_version_label = label(page, text.PROGRAM_VERSION_LINE.format(__version__))
        self.program_version_label.pack(fill="x")
        self.addon_version_text = tk.StringVar(self._root, value=text.ADDON_VERSION_LINE.format(text.ADDON_NOT_SEEN))
        addon_version = label(page, "")
        addon_version.configure(textvariable=self.addon_version_text)
        addon_version.pack(fill="x")

    @property
    def addon_version_seen(self) -> tuple[int, int, int] | None:
        return self._addon_version_seen

    def show_addon_version(self, reading: BlockReading, state: Presence) -> None:
        if reading.snapshot is not None:
            self._addon_version_seen = reading.snapshot.addon_version
        version = self._addon_version_seen
        if state is Presence.LEGACY:
            described = text.ADDON_LEGACY
        elif state is Presence.NEWER:
            described = text.ADDON_NEWER
        elif version is None:
            described = text.ADDON_NOT_SEEN
        else:
            described = ".".join(map(str, version)) if any(version) else text.ADDON_UNKNOWN
        self.addon_version_text.set(text.ADDON_VERSION_LINE.format(described))

    def close_popups(self) -> None:
        self._backdrop.close()
        self._text_size.close()

    def _show_backdrop_level(self) -> None:
        self._backdrop.show(BACKDROP_LEVELS.index(self._state.settings.backdrop_alpha))

    def _choose_backdrop(self, index: int) -> None:
        level = BACKDROP_LEVELS[index]
        saved = self._saved.persist(backdrop_alpha=level)
        self._show_backdrop_level()
        if saved:
            self._set_backdrop_alpha(level)
        else:
            self._update_controls()

    def _show_text_size(self) -> None:
        self._text_size.show(LIVE_TEXT_SIZES.index(self._state.settings.live_text_size))

    def _choose_text_size(self, index: int) -> None:
        size = LIVE_TEXT_SIZES[index]
        saved = self._saved.persist(live_text_size=size)
        self._show_text_size()
        if saved:
            self._set_text_size(size)
        else:
            self._update_controls()

    def toggle_original(self) -> None:
        if not self._saved.persist(show_original=self.original.get()):
            self.original.set(self._state.settings.show_original)
        self._render_transcript()

    def _toggle_yield(self) -> None:
        if not self._saved.persist(yield_to_game_windows=self._yield.get()):
            self._yield.set(self._state.settings.yield_to_game_windows)

    def _toggle_explanation(self) -> None:
        if not self._saved.persist(show_term_explanation=self._explanation.get()):
            self._explanation.set(self._state.settings.show_term_explanation)
        self._render_transcript()

    def clear_live(self) -> None:
        self._jobs.clear_live()
        self._state.clear_live()
        self._render_transcript(follow_latest=True)
        self._notify(text.CLEARED_NOTICE, NOTICE_SECONDS)
        self._update_controls()

    def update_controls(self) -> None:
        self.live_on.set(self._state.live_enabled and bool(self._jobs.unstopped()))
        self.live_button.state(["!disabled" if self._jobs.can_start_live() else "disabled"])
        privacy = privacy_text(self._state)
        if self.privacy_note.cget("text") != privacy:
            self.privacy_note.configure(text=privacy)
        used = self._state.services.used()
        self.explanation_switch.state(["disabled" if used and TranslationProvider.OPENAI not in used else "!disabled"])
        unsupported = bool(used & BROWSER_PROVIDERS)
        if unsupported == bool(self._explanation_note.winfo_manager()):
            return
        if unsupported:
            self._explanation_note.pack(fill="x", pady=(0, 2), after=self.explanation_switch)
        else:
            self._explanation_note.pack_forget()


def privacy_text(state: PanelState) -> str:
    if state.provider is None:
        return text.CHOOSE_SERVICE
    used = state.services.used()
    notes = [_company_privacy(provider, state)
             for provider in sorted(used, key=lambda provider: (provider is not state.provider, provider))]
    return notes[0] if len(notes) == 1 else "\n".join((text.PRIVACY_BY_CHANNEL, *notes))


def _company_privacy(provider: TranslationProvider, state: PanelState) -> str:
    if provider in BROWSER_PROVIDERS:
        return text.BROWSER_PRIVACY_NOTE.format(company_name(provider))
    return text.PRIVACY_NOTE.format(provider_label(state.settings.api_base_url))


def text_size_label(size: str) -> str:
    return getattr(text, "TEXT_SIZE_" + size.upper())


def backdrop_label(level: float) -> str:
    if level == 0:
        return text.BACKDROP_OFF
    return text.BACKDROP_DEFAULT_LEVEL.format(level) if level == DEFAULT_BACKDROP_ALPHA else f"{level:.2f}"
