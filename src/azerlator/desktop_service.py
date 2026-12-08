import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from azerlator.desktop_channels import ChannelsWindow
from azerlator.desktop_history import WidgetKit
from azerlator.desktop_text import text
from azerlator.openai_client import API_URL
from azerlator.panel_service import ServiceControl, ServiceView
from azerlator.panel_widgets import entry
from azerlator.theme import ALERT, FIELD, HEADING, INK, NOTE, PARCHMENT, UI_FONT
from azerlator.translation_provider import TranslationProvider

ROW_GAP = 6
LABEL_GAP = 8
BUTTON_GAP = 10
STATUS_GAP = 8
CHOICE_NOTE_GAP = 4
FIELDS_GAP = 10
INDICATOR_SPACE = 28
MASK = "•"


def service_status(view: ServiceView, *, refused: str, saved: bool, editing: bool) -> tuple[str, bool]:
    if refused:
        return refused, True
    if view.busy:
        return text.SERVICE_LOADING, False
    default = view.provider is TranslationProvider.OPENAI
    set_up = view.ready if default else view.openai_usable
    if editing and view.openai_error:
        return view.openai_error, True
    if editing and not set_up and (view.typed_model or view.models):
        return text.SERVICE_TYPE_MODEL if view.typed_model else text.SERVICE_CHOOSE_MODEL, False
    if editing and set_up and saved:
        return text.SERVICE_SAVED if default else text.SERVICE_SAVED_FOR_LATER, False
    return view.error, bool(view.error)


def choice_label(provider: TranslationProvider) -> str:
    return {
        TranslationProvider.MICROSOFT: text.CHOICE_MICROSOFT,
        TranslationProvider.GOOGLE: text.CHOICE_GOOGLE,
        TranslationProvider.OPENAI: text.CHOICE_OPENAI,
    }[provider]


def model_box_state(view: ServiceView) -> str:
    if view.busy or not (view.typed_model or view.models):
        return "disabled"
    return "normal" if view.typed_model else "readonly"


class ServiceSection:
    def __init__(
        self, parent: tk.Misc, root: tk.Misc, service: ServiceControl, kit: WidgetKit, *,
        on_resize: Callable[[], None],
        on_wheel: Callable[[tk.Event], object],
    ) -> None:
        self._root = root
        self._service = service
        self._kit = kit
        self._on_resize = on_resize
        self._on_wheel = on_wheel
        self._shown: ServiceView | None = None
        self._refused = ""
        self._saving = False
        self._saved = False
        self._key_opened = False
        self.channels: ChannelsWindow | None = None
        px = kit.px
        frame = self.frame = tk.Frame(parent, bg=PARCHMENT)
        self.heading = kit.label(frame, text.SERVICE_HEADING, color=HEADING, face=(kit.kai, 13, "bold"))
        self.heading.pack(fill="x")
        kit.rule(frame).pack(fill="x", pady=(px(3), px(8)))
        self._choice = tk.StringVar(frame)
        ttk.Style(frame).configure("TRadiobutton", wraplength=kit.content_width - px(INDICATOR_SPACE))
        self.choices = {
            provider: ttk.Radiobutton(frame, text=choice_label(provider), value=provider.value,
                                      variable=self._choice, command=self._choose_service)
            for provider in TranslationProvider
        }
        for choice in self.choices.values():
            choice.pack(anchor="w")
        self._choice_note = kit.note(frame, text.CHOICE_NOTE)
        self._choice_note.pack(fill="x", pady=(px(CHOICE_NOTE_GAP), 0))
        buttons = self._buttons = tk.Frame(frame, bg=PARCHMENT)
        buttons.pack(fill="x", pady=(px(BUTTON_GAP), 0))
        self.channels_button = ttk.Button(buttons, text=text.SET_BY_CHANNEL, width=0,
                                          command=self._open_channels)
        self.channels_button.pack(side="left")
        self.key_button = ttk.Button(buttons, width=0, command=self._toggle_key_fields)
        fields = self.openai_fields = tk.Frame(frame, bg=PARCHMENT)
        fields.columnconfigure(1, weight=1)
        kit.note(fields, text.SERVICE_NOTE).grid(row=2, column=0, columnspan=2, sticky="ew")
        self._address = tk.StringVar(frame)
        self.base_url = self._field(3, text.BASE_URL_LABEL, self._address)
        self.base_url_hint = self._hint(self.base_url, self._address, API_URL)
        self._key_text = tk.StringVar(frame)
        self.key = self._field(4, text.KEY_LABEL, self._key_text, show=MASK)
        self.key_hint = self._hint(self.key, self._key_text, text.KEY_MISSING_HINT)
        self._caption(5, text.MODEL_LABEL)
        self.model = ttk.Combobox(fields, state="disabled", font=UI_FONT, width=1)
        self.model.grid(row=5, column=1, sticky="ew", pady=(px(ROW_GAP), 0))
        self.model.bind("<<ComboboxSelected>>", self._choose_model)
        self.model.bind("<Return>", self._type_model)
        self.model.bind("<FocusOut>", self._type_model)
        self.model.bind("<MouseWheel>", self._wheel_over_model)
        self.save_button = ttk.Button(fields, text=text.REFRESH_MODELS, width=0, command=self._save)
        self.save_button.grid(row=6, column=0, columnspan=2, sticky="w", pady=(px(BUTTON_GAP), 0))
        self.status = kit.label(frame, wrap=kit.content_width)
        self.refresh()

    def _caption(self, row: int, caption: str) -> None:
        px = self._kit.px
        self._kit.label(self.openai_fields, caption).grid(row=row, column=0, sticky="w", padx=(0, px(LABEL_GAP)),
                                                          pady=(px(ROW_GAP), 0))

    def _field(self, row: int, caption: str, value: tk.StringVar, *, show: str = "") -> tk.Entry:
        self._caption(row, caption)
        field = entry(self.openai_fields, show=show, textvariable=value)
        field.grid(row=row, column=1, sticky="ew", pady=(self._kit.px(ROW_GAP), 0))
        field.bind("<Return>", lambda _event: self._save())
        return field

    def _hint(self, field: tk.Entry, value: tk.StringVar, hint: str) -> tk.Label:
        label = tk.Label(field, text=hint, font=UI_FONT, bg=FIELD, fg=NOTE, anchor="w", padx=0, pady=0,
                         borderwidth=0)
        label.bind("<ButtonPress-1>", lambda _event: field.focus_set())

        def follow(*_trace: object) -> None:
            if value.get():
                label.place_forget()
            else:
                label.place(x=0, rely=0.5, anchor="w")

        value.trace_add("write", follow)
        follow()
        return label

    def refresh(self, *, redraw: bool = False) -> None:
        view = self._service.view()
        previous = self._shown
        if view == previous and not redraw:
            return
        self._shown = view
        if previous is None or view.base_url != previous.base_url:
            self._address.set(view.base_url)
        self._show_choice(view)
        if self._saving and not view.busy:
            self._saving = False
            self._saved = not view.openai_error
        elif previous is not None and view.error and view.error != previous.error:
            self._saved = False
        self.key_hint.configure(text=text.KEY_SAVED_HINT if view.key_saved else text.KEY_MISSING_HINT)
        box = self.model
        box.configure(values=view.models, state=model_box_state(view))
        box.set(view.model)
        self.save_button.state(["disabled" if view.busy else "!disabled"])
        self._show_status(view)

    def _show_choice(self, view: ServiceView) -> None:
        provider = view.provider
        default = provider is TranslationProvider.OPENAI
        self._choice.set(provider.value if provider is not None else "")
        self.choices[TranslationProvider.OPENAI].state(["!disabled" if default or view.openai_usable else "disabled"])
        self.channels_button.state(["disabled" if provider is None else "!disabled"])
        self.key_button.configure(text=text.CHANGE_KEY if view.openai_usable else text.ENTER_KEY)
        if default:
            self._key_opened = False
            self.key_button.pack_forget()
        else:
            self.key_button.pack(side="left", padx=(self._kit.px(LABEL_GAP), 0))
        fields = self.openai_fields
        wanted = self._editing(view)
        if wanted == bool(fields.winfo_manager()):
            return
        if wanted:
            fields.pack(fill="x", pady=(self._kit.px(FIELDS_GAP), 0), after=self._buttons)
        else:
            fields.pack_forget()
        self._on_resize()

    def _editing(self, view: ServiceView) -> bool:
        return self._key_opened or view.provider is TranslationProvider.OPENAI

    def _open_channels(self) -> None:
        if self.channels is None or not self.channels.alive():
            self.channels = ChannelsWindow(self._root, self._service, self._kit)
        self.channels.show()

    def _toggle_key_fields(self) -> None:
        self._key_opened = not self._key_opened
        self.refresh(redraw=True)
        if self._key_opened:
            self.key.focus_set()

    def _choose_service(self) -> None:
        self._saving = False
        self._saved = False
        accepted = self._service.choose_service(TranslationProvider(self._choice.get()))
        self._refused = "" if accepted else text.SETTING_UNSAVED
        self.refresh(redraw=True)

    def reset(self) -> None:
        self._key_text.set("")
        self._address.set(self._service.view().base_url)
        self._refused = ""
        self._saved = False
        self._key_opened = False
        self.refresh(redraw=True)

    def focus_setup(self) -> None:
        view = self._service.view()
        if view.provider is not None and self._service.openai_needs_setup() and not self._editing(view):
            self._toggle_key_fields()
        if not self._editing(view):
            self.choices[view.provider or TranslationProvider.MICROSOFT].focus_set()
        elif view.key_saved and model_box_state(view) != "disabled":
            self.model.focus_set()
        else:
            self.key.focus_set()

    def _show_status(self, view: ServiceView) -> None:
        shown, alert = service_status(view, refused=self._refused, saved=self._saved,
                                      editing=self._editing(view))
        status = self.status
        changed = shown != status.cget("text") or bool(shown) != bool(status.winfo_manager())
        status.configure(text=shown, fg=ALERT if alert else INK)
        if shown:
            status.pack(fill="x", pady=(self._kit.px(STATUS_GAP), 0))
        else:
            status.pack_forget()
        if changed:
            self._on_resize()

    def _save(self) -> None:
        if self._service.view().busy:
            return
        self._saved = False
        self._refused = self._service.save(self._address.get(), self._key_text.get())
        if not self._refused:
            self._key_text.set("")
            self._saving = True
        self.refresh(redraw=True)

    def _choose_model(self, _event: tk.Event) -> None:
        self.model.selection_clear()
        self._refused = ""
        self._saved = self._service.choose_model(self.model.get())
        self.refresh(redraw=True)

    def _type_model(self, _event: tk.Event) -> None:
        view = self._service.view()
        typed = self.model.get().strip()
        if not view.typed_model or view.busy or not typed or typed == view.model:
            return
        self._refused = ""
        self._saved = self._service.type_model(self.model.get())
        self.refresh(redraw=True)

    def _wheel_over_model(self, event: tk.Event) -> str:
        self._on_wheel(event)
        return "break"
