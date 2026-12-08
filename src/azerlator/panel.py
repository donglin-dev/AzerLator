import logging
import tkinter as tk
from collections.abc import Callable
from time import monotonic
from tkinter import ttk

import httpx

from azerlator import interface_text
from azerlator.block_presence import Presence
from azerlator.chat_source import ChatSource
from azerlator.credentials import CredentialStore
from azerlator.game_chat_open import Clipboard
from azerlator.game_paste import GameWindow
from azerlator.history import HistoryRecorder, HistoryStore
from azerlator.languages import TargetLanguage, UILanguage, ui_language_from
from azerlator.mouse_process import MouseProcess
from azerlator.panel_channel_menu import ChannelMenu
from azerlator.panel_chat_open import ChatOpening
from azerlator.panel_grip import GripArea
from azerlator.panel_header import Header
from azerlator.panel_jobs import TranslationJobs
from azerlator.panel_live_page import LiveFont, LivePage
from azerlator.panel_mouse import OverlayMouse
from azerlator.panel_notices import StopAction, StopNotice, stop_notices
from azerlator.panel_placement import (
    MIN_HEIGHT,
    MIN_WIDTH,
    Placement,
    incompatible_note,
)
from azerlator.panel_reply_page import ReplyPage
from azerlator.panel_saved_settings import SavedSettings
from azerlator.panel_service import ServiceControl
from azerlator.panel_settings_page import SettingsPage
from azerlator.panel_state import View
from azerlator.panel_style import StyleControl
from azerlator.panel_text import text
from azerlator.panel_usage import UsageControl
from azerlator.panel_widgets import corner, ignore_close_request, scrolling_form
from azerlator.settings import LIVE_TEXT_SIZES, SettingsStore
from azerlator.single_instance import InstanceLock
from azerlator.theme import (
    ALERT,
    CLEAR,
    FRAME_DARK,
    FRAME_LIGHT,
    ICON,
    NOTE,
    PARCHMENT,
    RULE,
    UI_FONT,
    ensure_styles,
)
from azerlator.typefaces import (
    FONT_FILE,
    LIVE_TEXT_POINTS,
    kai_family,
    live_font,
    register_private_font,
)
from azerlator.usage import UsageLedger, UsageStore
from azerlator.window_activation import (
    foreground_window,
    keep_inactive_on_click,
    restore_foreground,
)
from azerlator.window_placement import WindowBounds, place_window, screens
from azerlator.wow_capture import BlockReading, Corner

TICK_MS = 140
COLLECT_MS = 20
COLLECT_AFTER_ERROR_MS = TICK_MS
STATUS_GAP = 38
BUTTON_GAP = 6
STATUS_PAD = 8
NARROW_STATUS = 240

logger = logging.getLogger(__name__)


class Panel:
    def __init__(
        self, root: tk.Tk, http: httpx.Client, credentials: CredentialStore,
        settings_store: SettingsStore, source: ChatSource, *,
        block_reader: Callable[[Corner | None], BlockReading] | None = None,
        instance: InstanceLock | None = None,
        game_window_factory: Callable[[], GameWindow] | None = None,
        clipboard_factory: Callable[[], Clipboard] | None = None,
        mouse: MouseProcess | None = None,
        game_handle: Callable[[], int | None] = lambda: None,
        on_show_request: Callable[[], None] | None = None,
        on_quit_request: Callable[[], None] | None = None,
        on_service_request: Callable[[], None] | None = None,
        on_usage_request: Callable[[], None] | None = None,
        usage: UsageLedger | None = None,
        history_store: HistoryStore | None = None,
    ):
        self.root = root
        self._on_show_request = on_show_request
        self._on_quit_request = on_quit_request
        self._on_service_request = on_service_request
        self._on_usage_request = on_usage_request
        previous_foreground = foreground_window() if block_reader is not None else 0
        self._block_reader = block_reader
        self._instance = instance
        self._source = source
        self._notice: tuple[str, float] = ("", 0)
        self._click_hint: tuple[str, float] = ("", 0)
        self._capture_available = False
        self._collect_job: str | None = None
        self._viewports: dict[tk.Frame, tk.Canvas] = {}
        self._saved = SavedSettings(settings_store, self._apply_policy)
        self.state = self._saved.state
        self._history = (HistoryRecorder(history_store, lambda: self.state.settings)
                         if history_store is not None else None)
        if self._history is not None:
            self._history.prune()
        self.jobs = TranslationJobs(
            http, credentials, self.state, self._saved.persist,
            on_reply_completed=lambda: self.reply_page.show_completed_reply(),
            usage=usage if usage is not None else UsageLedger(UsageStore(settings_store.path.parent)),
            history=self._history,
        )
        self.service = ServiceControl(self._saved, self.jobs, credentials)
        self.usage = UsageControl(self._saved, self.jobs)
        self.style = StyleControl(self._saved)
        self.placement = Placement(
            root, self._saved,
            show_addon_version=lambda reading, state: self.settings_page.show_addon_version(reading, state),
            close_menus=self._close_menus,
            hide_companions=self._hide_companions,
            menu_bounds=lambda: self.channel_menu.bounds(),
        )
        self._font_target = self.state.target_language
        self._status = tk.StringVar(root)
        self._whispers = tk.BooleanVar(root)
        self._font_registered = register_private_font(FONT_FILE)
        self._configure_window()
        self._build(game_window_factory)
        self.chat_opening = ChatOpening(
            self.state, self.reply_page.paste_executor,
            game_window_factory=game_window_factory,
            clipboard_factory=clipboard_factory,
            addon_version=lambda: self.settings_page.addon_version_seen,
            other_busy=lambda: self.reply_page.paste_job is not None,
            notify=self._answer_click,
        )
        self.overlay_mouse = OverlayMouse(root, self.live_page, self.state, mouse,
                                          on_click=lambda click: self.chat_opening.request(click),
                                          game_handle=game_handle)
        root.update_idletasks()
        for window in (root, *(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))):
            keep_inactive_on_click(window, str(window))
        if block_reader is not None:
            root.update()
            restore_foreground(previous_foreground)
        self._show_view(View.LIVE)
        self.service.reload()
        self._tick()

    def ui_language(self) -> UILanguage:
        return ui_language_from(self.state.settings.ui_language) or interface_text.current()

    def target_language(self) -> TargetLanguage:
        return self.state.target_language

    def choose_ui_language(self, language: UILanguage) -> bool:
        return self._saved.persist(ui_language=language.value)

    def choose_target_language(self, language: TargetLanguage) -> bool:
        return self._saved.persist(target_language=language.value)

    def _live_font(self, size: str) -> LiveFont:
        return live_font(self.root, registered=self._font_registered, target=self._font_target,
                         points=LIVE_TEXT_POINTS[size])

    def _configure_window(self) -> None:
        root = self.root
        if self._block_reader is not None:
            root.withdraw()
        root.title(text.WINDOW_TITLE)
        root.configure(bg=CLEAR)
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-transparentcolor", CLEAR)
        root.minsize(MIN_WIDTH, MIN_HEIGHT)
        default = WindowBounds(round(root.winfo_screenwidth() * 0.16), max(0, root.winfo_screenheight() - 620), 500, 390)
        bounds = place_window(self.state.settings.window, screens(), default=default,
                              minimum=(MIN_WIDTH, MIN_HEIGHT))
        root.geometry(f"{bounds.width}x{bounds.height}+{bounds.x}+{bounds.y}")
        root.protocol("WM_DELETE_WINDOW", ignore_close_request)
        self._kai = kai_family(root)
        self._images = ensure_styles(root, kai=self._kai)

    def _build(self, game_window_factory: Callable[[], GameWindow] | None) -> None:
        root = self.root
        self.live_page = LivePage(root, self.state, self._live_font(self.state.settings.live_text_size),
                                  self._live_font(LIVE_TEXT_SIZES[0]))
        self.header = Header(root, self.state, bind_drag=self.placement.bind_drag, show_view=self._show_view,
                             toggle_live=self._toggle_live_from_header, running=self.jobs.running)
        root.bind("<Map>", self._sync_header)
        root.bind("<Configure>", self._sync_header)
        root.bind("<Unmap>", self._sync_header)
        outer = self._frame_outer = tk.Frame(root, bg=CLEAR)
        outer.pack(fill="both", expand=True, padx=1, pady=(0, 1))
        shell = self._frame_inner = tk.Frame(outer, bg=CLEAR)
        shell.pack(fill="both", expand=True, padx=2, pady=(0, 2))
        footer = self._footer = tk.Frame(shell, bg=CLEAR)
        footer.pack(side="bottom", fill="x")
        grip = self._grip = tk.Canvas(footer, width=18, height=18, bg=CLEAR, borderwidth=0,
                                      highlightthickness=0, cursor="size_nw_se")
        grip.pack(side="right", anchor="s")
        self.placement.bind_drag(grip, resize=True)
        self.grip_area = GripArea(root, self.state, self.live_page,
                                  bind_resize=lambda window: self.placement.bind_drag(window, resize=True))
        self._status_label = tk.Label(footer, textvariable=self._status, font=UI_FONT, bg=PARCHMENT,
                                      fg=ALERT, justify="left", anchor="w", padx=5)
        footer.bind("<Configure>", lambda _event: self._wrap_status())
        self._resume_button = ttk.Button(footer, text=text.RETRY, command=self._resume, width=-6)
        self._main_window_button = ttk.Button(footer, text=text.OPEN_MAIN_WINDOW, command=self._open_service, width=-6)
        self._dismiss_button = ttk.Button(footer, text=text.DISMISS, command=self._dismiss_notice, width=2)

        body = tk.Frame(shell, bg=CLEAR)
        body.pack(fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)
        self._pages = {view: tk.Frame(body, bg=PARCHMENT) for view in View}
        self.live_page.build(self._pages[View.LIVE])
        self.reply_page = ReplyPage(root, self._saved, self.jobs, self._kai, game_window_factory=game_window_factory,
                                    notify=self._notify, update_controls=self._update_controls,
                                    other_busy=lambda: self.chat_opening.job is not None)
        self._viewports[self._pages[View.REPLY]] = scrolling_form(self._pages[View.REPLY], self.reply_page.build)
        self.settings_page = SettingsPage(
            root, self._saved, self.jobs, self._kai, self._whispers,
            toggle_live=self._toggle_live,
            toggle_whispers=self._toggle_whispers,
            open_main_window=self._open_main_window,
            render_transcript=self.live_page.render,
            set_backdrop_alpha=self.live_page.set_backdrop_alpha,
            set_text_size=lambda size: self.live_page.set_message_font(self._live_font(size)),
            notify=self._notify,
            update_controls=self._update_controls,
        )
        self._viewports[self._pages[View.SETTINGS]] = scrolling_form(self._pages[View.SETTINGS],
                                                                     self.settings_page.build)
        self._corners = [corner(outer) for _ in range(4)]
        self.channel_menu = ChannelMenu(
            root, self._saved, self._kai, self._whispers,
            button=self.header.channel_button,
            header=self.header.window,
            block_zones=lambda: self.placement.block_zones,
            toggle_whispers=self._toggle_whispers,
        )

    def _paint_frame(self, parchment: bool) -> None:
        self._frame_outer.configure(bg=FRAME_LIGHT if parchment else CLEAR)
        self._frame_inner.configure(bg=FRAME_DARK if parchment else CLEAR)
        for mark, (relx, rely, anchor) in zip(self._corners, (
                (0, 0, "nw"), (1, 0, "ne"), (0, 1, "sw"), (1, 1, "se")), strict=True):
            if parchment:
                mark.place(relx=relx, rely=rely, anchor=anchor)
                tk.Misc.lift(mark)
            else:
                mark.place_forget()

    def _paint_footer(self, parchment: bool) -> None:
        background = PARCHMENT if parchment else CLEAR
        if self._footer.cget("bg") == background:
            return
        self._footer.configure(bg=background)
        grip = self._grip
        grip.configure(bg=background)
        grip.delete("all")
        for offset in (4, 8, 12):
            grip.create_line(16 - offset, 16, 16, 16 - offset, fill=RULE if parchment else ICON)

    def _sync_header(self, event: tk.Event) -> None:
        root = self.root
        if event.widget != root:
            return
        if not root.winfo_ismapped():
            self.header.window.withdraw()
            self.settings_page.close_popups()
            self.live_page.sync_windows()
            self.grip_area.sync()
            self.overlay_mouse.sync()
            return
        keep_inactive_on_click(root, str(root))
        self.placement.remember_bounds()
        self.header.follow_root()
        self.live_page.sync_windows()
        self.grip_area.sync()
        self.overlay_mouse.sync()
        self.overlay_mouse.layout_changed()

    def _close_menus(self) -> None:
        self.channel_menu.close()
        self.settings_page.close_popups()

    def _hide_companions(self) -> None:
        self.header.window.withdraw()
        self.live_page.hide()
        self.grip_area.window.withdraw()

    def _show_view(self, view: View) -> None:
        self.settings_page.close_popups()
        self._pages[self.state.view].grid_remove()
        self.state.change_view(view)
        parchment = view != View.LIVE
        self._paint_frame(parchment)
        self._pages[view].grid(row=0, column=0, sticky="nsew")
        self.header.mark_view(view)
        self.live_page.stop_scrollbar_drag()
        if view == View.REPLY:
            self.reply_page.draft.focus_set()
        self._update_controls()
        self.live_page.sync_windows()
        self.grip_area.sync()
        self.overlay_mouse.sync()

    def _notify(self, text: str, seconds: float) -> None:
        self._notice = (text, monotonic() + seconds)

    def _answer_click(self, text: str, seconds: float) -> None:
        self._click_hint = (text, monotonic() + seconds)

    def _apply_policy(self) -> None:
        self.jobs.apply_policy()

    def _toggle_whispers(self) -> None:
        self.state.whispers_enabled = self._whispers.get()
        self.state.error = ""
        self.jobs.apply_policy()

    def _toggle_live_from_header(self) -> None:
        notices = self._notices()
        only_limited = all(notice.action is StopAction.USAGE for notice in notices)
        if self.jobs.running() or (self.jobs.can_start_live() and (only_limited or not self.state.live_enabled)):
            self._toggle_live()
            return
        for notice in notices:
            self._act_on(notice)
        self._update_controls()

    def _notices(self) -> tuple[StopNotice, ...]:
        return stop_notices(self.state, self.jobs, self.service)

    def _open_service(self) -> None:
        if self._on_service_request is not None:
            self._on_service_request()

    def _open_usage(self) -> None:
        if self._on_usage_request is not None:
            self._on_usage_request()

    def _open_main_window(self) -> None:
        if self._on_show_request is not None:
            self._on_show_request()

    def _toggle_live(self) -> None:
        if self.state.live_enabled:
            self.state.switch_live(False)
            self.state.error = ""
        elif self.jobs.can_start_live():
            self.state.switch_live(True)
            self.state.error = ""
        self.jobs.apply_policy()
        self._update_controls()

    def _resume(self) -> None:
        for notice in self._notices()[:1]:
            self._act_on(notice)
        self._update_controls()

    def _act_on(self, notice: StopNotice) -> None:
        if notice.action is StopAction.USAGE:
            self._open_usage()
        elif notice.action is StopAction.SETUP:
            self._open_service()
        else:
            self.service.retry(notice.provider)

    def _dismiss_notice(self) -> None:
        self.state.dismissed |= {notice.provider for notice in self._notices()[:1] if notice.dismissible}
        self._update_controls()

    def _tick(self) -> None:
        try:
            self._report_failure(self._tick_once)
        finally:
            self.root.after(self.placement.presence.interval_ms() if self._block_reader is not None else TICK_MS,
                            self._tick)
            self._watch_jobs_after(COLLECT_MS)

    def _report_failure(self, step: Callable[[], None]) -> bool:
        try:
            step()
        except Exception:
            logger.exception("The live translation loop failed")
            self.state.error = text.UNEXPECTED_ERROR
            self._update_controls()
            return True
        return False

    def _watch_jobs_after(self, delay_ms: int) -> None:
        if self._collect_job is None and self.jobs.waiting():
            self._collect_job = self.root.after(delay_ms, self._watch_jobs)

    def _watch_jobs(self) -> None:
        self._collect_job = None
        failed = False
        try:
            if self.jobs.finished():
                failed = self._report_failure(self._deliver)
        finally:
            self._watch_jobs_after(COLLECT_AFTER_ERROR_MS if failed else COLLECT_MS)

    def _watch_block(self, read_block: Callable[[Corner | None], BlockReading]) -> None:
        if self._instance is not None:
            if self._instance.show_requested() and self._on_show_request is not None:
                self._on_show_request()
            if self._instance.quit_requested() and self._on_quit_request is not None:
                self._on_quit_request()
        self.placement.follow_block(read_block)

    def _tick_once(self) -> None:
        self._deliver(tab_changed=self._read_chat())

    def _read_chat(self) -> bool:
        jobs = self.jobs
        tab_changed = False
        was_available = self._capture_available
        reading_chat = True
        if self._block_reader is not None:
            self._watch_block(self._block_reader)
            reading_chat = self.placement.presence.state is Presence.SHOWN
        if reading_chat and (
                self.state.live_enabled or self.state.has_live_results or jobs.live_jobs):
            messages = self._source.read_available()
            self.channel_menu.discover_names(messages)
            self.state.hear(messages)
            tab = self._source.active_tab
            self._capture_available = tab is not None
            jobs.live.receive(tab, messages)
            tab_changed = self.state.observe_tab(tab)
        else:
            self._capture_available = False
        if self._capture_available != was_available:
            logger.info("Capture %s", "available" if self._capture_available else "interrupted")
        return tab_changed

    def _deliver(self, *, tab_changed: bool = False) -> None:
        jobs = self.jobs
        result_changed = jobs.collect_results()
        self.reply_page.collect_paste()
        self.chat_opening.collect()
        jobs.start_pending_reply()
        jobs.start_live_translations(self._capture_available)
        if self.state.set_pending_messages(jobs.live.pending_items()) or tab_changed or result_changed:
            self.live_page.render(follow_latest=tab_changed)
        self._update_controls()
        self.live_page.update_scrollbar()
        self.channel_menu.watch()
        self.live_page.sync_windows()

    def _shown_buttons(self) -> list[ttk.Button]:
        return [button for button in (self._dismiss_button, self._main_window_button, self._resume_button)
                if button.winfo_manager()]

    def _show_buttons(self, *buttons: ttk.Button) -> None:
        if self._shown_buttons() == list(buttons):
            return
        for button in self._shown_buttons():
            button.pack_forget()
        for button in buttons:
            button.pack(side="right", padx=(BUTTON_GAP, 0))

    def _buttons_width(self) -> int:
        return sum(button.winfo_reqwidth() + BUTTON_GAP for button in self._shown_buttons())

    def _wrap_status(self) -> None:
        reserved = 3 * STATUS_PAD if self._status_above_buttons() else self._buttons_width() + STATUS_GAP
        self._status_label.configure(wraplength=max(1, self._footer.winfo_width() - reserved))

    def _status_above_buttons(self) -> bool:
        return (len(self._shown_buttons()) > 1
                and self._footer.winfo_width() - self._buttons_width() - STATUS_GAP < NARROW_STATUS)

    def _place_status(self) -> None:
        label = self._status_label
        side = "top" if self._status_above_buttons() else "left"
        if label.winfo_manager() and label.pack_info()["side"] == side:
            return
        label.pack_forget()
        if side == "top":
            label.pack(side=side, anchor="w", padx=(STATUS_PAD, 0), pady=2, before=self._grip)
        else:
            label.pack(side=side, padx=(STATUS_PAD, 0), pady=2)

    def _update_controls(self) -> None:
        jobs = self.jobs
        notice = next(iter(self._notices()), None)
        replying = jobs.replying()
        loading = jobs.loading(self.state.provider)
        self.header.fit()
        self.settings_page.update_controls()
        self.reply_page.update_controls(ready=jobs.ready(), busy=loading or replying)
        self._show_notice_buttons(notice)
        self._wrap_status()

        paused = notice is not None and notice.paused
        incompatible = incompatible_note(self.placement.presence.state)
        hinted = self._click_hint[1] > monotonic()
        if hinted:
            status = self._click_hint[0]
        elif paused:
            status = notice.text
        elif incompatible:
            status = incompatible
        elif notice is not None:
            status = notice.text
        elif self.state.error:
            status = self.state.error
        elif loading and self.state.view != View.LIVE:
            status = text.LOADING_MODELS
        elif replying and self.state.view != View.LIVE:
            status = text.TRANSLATING_DRAFT
        elif self._notice[1] > monotonic():
            status = self._notice[0]
        else:
            status = ""
        alert = incompatible or (self.state.error if notice is None else notice.alert)
        self._status.set(status)
        self._status_label.configure(fg=NOTE if hinted or not alert else ALERT)
        self._paint_footer(self.state.view != View.LIVE or bool(status) or paused)
        if status:
            self._place_status()
        else:
            self._status_label.pack_forget()

    def _show_notice_buttons(self, notice: StopNotice | None) -> None:
        if notice is None:
            self._show_buttons()
            return
        self._resume_button.configure(text={
            StopAction.RETRY: text.RETRY, StopAction.SETUP: text.OPEN_SERVICE, StopAction.USAGE: text.OPEN_USAGE,
        }[notice.action])
        busy = notice.action is not StopAction.USAGE and (
            self.jobs.loading(notice.provider) or (self.jobs.replying() and notice.provider is self.state.provider))
        self._resume_button.state(["disabled" if busy else "!disabled"])
        self._show_buttons(*([self._dismiss_button] if notice.dismissible else []),
                           *([self._main_window_button] if notice.browser else []), self._resume_button)

    def change_history(self, **changes) -> bool:
        if not self._saved.persist(**changes):
            return False
        if self._history is not None:
            self._history.prune()
        return True

    def presence(self) -> Presence:
        return self.placement.presence.state

    def shutdown(self) -> None:
        if self._collect_job is not None:
            self.root.after_cancel(self._collect_job)
            self._collect_job = None
        self.settings_page.close_popups()
        self.overlay_mouse.shutdown()
        self.placement.save_window()
        self.state.live_enabled = False
        self.jobs.apply_policy()
        self.jobs.shutdown()
        self.reply_page.shutdown()
        self.root.destroy()
