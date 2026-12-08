import json
import os
import sys
import time
import tkinter as tk
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from PIL import ImageGrab

from azerlator import __version__, desktop_window, interface_text
from azerlator.chat_source import (
    ChatMessage,
    ChatRecord,
    ChatSnapshot,
    ChatSource,
    ChatTab,
)
from azerlator.credentials import CredentialStore
from azerlator.desktop_history import HistoryAccess
from azerlator.desktop_state import BlockSection, BlockView, LanguageChoices
from azerlator.desktop_window import DesktopWindow
from azerlator.history import HistoryStore
from azerlator.languages import UILanguage
from azerlator.panel import Panel
from azerlator.panel_state import View
from azerlator.settings import Settings, SettingsStore
from azerlator.translation_provider import (
    BROWSER_PROVIDERS,
    TranslationProvider,
    provider_from,
)
from azerlator.usage import DayUsage, UsageLedger, UsageStore

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_FLAG = "--output="
LANGUAGE_FLAG = "--language="
WORK_HEIGHT_FLAG = "--work-height="
SERVICE_FLAG = "--service="
NO_SERVICE = "none"
BY_CHANNEL = "by-channel"
ICON = ROOT / "assets" / "icon" / "azerlator.ico"
GAME = Path(r"C:\Program Files (x86)\World of Warcraft")
EXECUTABLE = Path(r"C:\Users\Player\AppData\Local\Programs\AzerLator\AzerLator.exe")
MODEL = "gpt-6-luna"
DEMO_KEY = "demo-key-for-screenshots"
SETTLE_SECONDS = 0.5
BACKDROP_COLOR = "#2A2A2A"
PANEL_PLACE = "500x390+80+120"
NARROW_PANEL_PLACE = "320x200+80+120"
CHAT_TAB = ChatTab(11, 1, 1)
EMPTY_CHAT = ChatSnapshot(CHAT_TAB, 0, 0, ())
PAUSED_STATUSES = {"refused": 429, "changed": 404}
TRADE_CODE, GENERAL_CODE = 8, 7
CHANNEL_CHOICES = {
    ("trade", ""): TranslationProvider.MICROSOFT,
    ("channel", "World"): TranslationProvider.MICROSOFT,
    ("general", ""): TranslationProvider.GOOGLE,
}
STYLE_SAMPLES = {
    UILanguage.ZH_HANS: "用口语，短句。游戏术语保留英文缩写。",
    UILanguage.ZH_HANT: "用口語，短句。遊戲術語保留英文縮寫。",
    UILanguage.JA: "話し言葉で短く。ゲーム用語は英語の略語のままにする。",
    UILanguage.EN: "Casual and short. Keep game terms as their usual abbreviations.",
}
WEEK = (
    DayUsage(182, 61200, 7950, 0), DayUsage(240, 80400, 10120, 2), DayUsage(96, 30550, 4020, 0),
    DayUsage(0, 0, 0, 0), DayUsage(310, 104800, 13300, 0), DayUsage(57, 18900, 2410, 1),
    DayUsage(129, 43100, 5600, 0),
)


class StillController:
    def __init__(self) -> None:
        self.section = BlockSection(BlockView.SAME, GAME)
        self.auto_install = False

    def is_fixed_drive(self, _letter: str) -> bool:
        return True

    def refresh(self) -> BlockSection:
        return self.section

    install = recheck = refresh

    def choose(self, _chosen: Path) -> BlockSection:
        return self.section


def respond(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": MODEL}]})
    for message, status in PAUSED_STATUSES.items():
        if message in request.url.params.values() or message.encode() in request.content:
            return httpx.Response(status)
    return httpx.Response(503, json={"error": {"message": "screenshots send no translations"}})


class Shooter:
    def __init__(
        self, output: Path, data: Path, http: httpx.Client, work_height: int | None,
        provider: TranslationProvider | None, *, saved_key: bool = True,
    ) -> None:
        self.output = output
        self.provider = provider
        self.snapshot = EMPTY_CHAT
        store = SettingsStore(data)
        if provider is None or not saved_key:
            os.environ.pop("OPENAI_API_KEY", None)
            store.save(Settings(translation_service=provider.value if provider is not None else ""))
        else:
            os.environ["OPENAI_API_KEY"] = DEMO_KEY
            store.save(Settings(model_id=MODEL, translation_service=provider.value))
        today = date.today()
        UsageStore(data).save({today - timedelta(days=back): usage for back, usage in enumerate(WEEK)})
        root = self.root = tk.Tk()
        self.physical_ratio = ImageGrab.grab().width / root.winfo_screenwidth()
        backdrop = self.backdrop = tk.Toplevel(root, bg=BACKDROP_COLOR)
        backdrop.overrideredirect(True)
        backdrop.geometry(f"{root.winfo_screenwidth()}x{root.winfo_screenheight()}+0+0")
        backdrop.attributes("-topmost", True)
        backdrop.update()
        history = HistoryStore(data)
        panel = self.panel = Panel(
            root, http, CredentialStore(data), store, ChatSource(lambda: self.snapshot),
            usage=UsageLedger(UsageStore(data)), history_store=history,
        )
        if provider is not None:
            self.wait(panel.jobs.ready)
        root.withdraw()
        self.settle()
        if work_height is not None:
            self.limit_work_area(work_height)
        self.window = DesktopWindow(
            root, version=__version__, controller=StillController(), presence=panel.presence, run_key=None,
            executable=EXECUTABLE, open_folder=lambda _path: False, quit=lambda: None, icon=ICON,
            ask_directory=lambda **_options: "", run_in_background=lambda work: work(),
            languages=LanguageChoices(
                ui=panel.ui_language, target=panel.target_language,
                choose_ui=panel.choose_ui_language, choose_target=panel.choose_target_language,
            ),
            history=HistoryAccess(history, lambda: panel.state.settings, panel.change_history),
            service=panel.service, usage=panel.usage, style=panel.style,
        )

    def limit_work_area(self, height: int) -> None:
        whole = desktop_window.work_area
        primary = desktop_window.primary_work_area

        def shortened(area: tuple[int, int, int, int] | None) -> tuple[int, int, int, int] | None:
            return None if area is None else (area[0], area[1], area[2], area[1] + height)

        desktop_window.work_area = lambda handle: shortened(whole(handle))
        desktop_window.primary_work_area = lambda: shortened(primary())

    def wait(self, condition) -> None:
        deadline = time.monotonic() + 5
        while not condition() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.02)

    def settle(self, seconds: float = SETTLE_SECONDS) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.02)

    def grab(self, box: tuple[int, int, int, int], name: str) -> None:
        physical = tuple(round(value * self.physical_ratio) for value in box)
        ImageGrab.grab(bbox=physical, include_layered_windows=True).save(self.output / f"{name}.png")

    def shoot_main(self, name: str) -> None:
        self.shoot(self.window._top, name)

    def shoot_panel(self, name: str) -> None:
        self.shoot(self.root, name)

    def shoot(self, window: tk.Misc, name: str) -> None:
        self.settle()
        left, upper = window.winfo_rootx(), window.winfo_rooty()
        self.grab((left, upper, left + window.winfo_width(), upper + window.winfo_height()), name)

    def services_by_channel(self) -> None:
        window = self.window
        section = window.service_section
        service = self.panel.service
        window.show()
        window._top.attributes("-topmost", True)
        self.shoot_main("service-1-no-key")
        self.channels_window("channels-no-key")
        section.key_button.invoke()
        section.key.insert(0, DEMO_KEY)
        self.shoot_main("service-2-key-fields")
        section.save_button.invoke()
        self.wait(lambda: not service.view().busy)
        service.choose_model(service.view().models[0])
        section.reset()
        self.shoot_main("service-3-usable-key")
        service.choose_service(TranslationProvider.OPENAI)
        self.panel.state.hear([
            ChatMessage("channel", "Thrall", "lfm", datetime.now(UTC), channel_scope=name)
            for name in ("World", "LookingForGroup")
        ])
        for entry, provider in CHANNEL_CHOICES.items():
            service.choose_channel_service(entry, provider)
        self.channels_window("channels")
        window._top.attributes("-topmost", False)
        window.hide()
        self.stopped_services()

    def channels_window(self, name: str) -> None:
        section = self.window.service_section
        section.channels_button.invoke()
        channels = section.channels.window
        channels.attributes("-topmost", True)
        channels.lift()
        self.shoot(channels, name)
        channels.destroy()

    def stopped_services(self) -> None:
        panel = self.panel
        self.root.geometry(PANEL_PLACE)
        self.root.deiconify()
        self.root.lift()
        panel.header.window.lift()
        panel._show_view(View.SETTINGS)
        self.shoot_panel("overlay-privacy")
        panel._show_view(View.LIVE)
        panel.state.switch_live(True)
        panel.jobs.apply_policy()
        self.settle()
        for number, (code, name) in enumerate(
                ((TRADE_CODE, "overlay-one-stopped"), (GENERAL_CODE, "overlay-two-stopped")), 1):
            self.snapshot = ChatSnapshot(CHAT_TAB, number - 1, number, (ChatRecord(number, code, "Thrall", "refused"),))
            self.wait(lambda number=number: len(panel.state.stops) == number)
            self.root.geometry(PANEL_PLACE)
            self.shoot_panel(name)
            self.root.geometry(NARROW_PANEL_PLACE)
            self.shoot_panel(f"{name}-narrow")

    def main_window(self) -> dict[str, object]:
        window = self.window
        window.show()
        top = window._top
        top.attributes("-topmost", True)
        top.lift()
        viewport = window._viewport
        self.shoot_main("main-1-top")
        section = window.style_section
        if self.provider is TranslationProvider.OPENAI:
            section.box.insert("1.0", STYLE_SAMPLES[interface_text.current()])
            section.save_button.invoke()
        usage = window.usage_section
        usage.limit.insert(0, "200000")
        usage.limit_save.invoke()
        self.settle()
        viewport.yview_moveto((section.frame.winfo_rooty() - window._pad.winfo_rooty()) / window._pad.winfo_reqheight())
        self.shoot_main("main-2-style-and-usage")
        viewport.yview_moveto(1)
        self.shoot_main("main-3-bottom")
        measured = {
            "window_height": top.winfo_height(), "content_height": window._frame.winfo_reqheight(),
            "scale": round(window._scale, 3), "scrollbar": bool(window._scrollbar.winfo_ismapped()),
        }
        usage.limit.delete(0, "end")
        usage.limit.insert(0, "abc")
        usage.limit_save.invoke()
        self.settle()
        viewport.yview_moveto((usage.frame.winfo_rooty() - window._pad.winfo_rooty()) / window._pad.winfo_reqheight())
        self.shoot_main("main-4-limit-refused")
        top.attributes("-topmost", False)
        window.hide()
        return measured

    def panel_pages(self) -> None:
        root = self.root
        panel = self.panel
        root.geometry(PANEL_PLACE)
        root.deiconify()
        root.lift()
        panel.header.window.lift()
        panel._show_view(View.SETTINGS)
        viewport = panel._viewports[panel._pages[View.SETTINGS]]
        self.shoot_panel("panel-settings-1-top")
        viewport.yview_moveto(1)
        self.shoot_panel("panel-settings-2-bottom")
        if self.provider is TranslationProvider.OPENAI:
            self.limit_reached()
            return
        panel._show_view(View.LIVE)
        if self.provider is None:
            self.shoot_panel("panel-no-service")
            return
        for number, reason in enumerate(PAUSED_STATUSES, 1):
            self.pause(number, reason)

    def pause(self, number: int, reason: str) -> None:
        panel = self.panel
        self.root.geometry(PANEL_PLACE)
        panel.state.resume(self.provider)
        panel.state.live_enabled = True
        panel.jobs.apply_policy()
        self.settle()
        self.snapshot = ChatSnapshot(CHAT_TAB, number - 1, number, (ChatRecord(number, 1, "Thrall", reason),))
        self.wait(lambda: bool(panel.state.pause_reason))
        self.shoot_panel(f"panel-{reason}")
        self.root.geometry(NARROW_PANEL_PLACE)
        self.shoot_panel(f"panel-{reason}-narrow")

    def limit_reached(self) -> None:
        panel = self.panel
        panel.usage.save_limit("1000")
        panel.state.live_enabled = True
        panel.jobs.apply_policy()
        panel._show_view(View.LIVE)
        self.wait(lambda: bool(panel._resume_button.winfo_manager()))
        self.shoot_panel("panel-limit-reached")

    def close(self) -> None:
        self.panel.shutdown()


def output_folder(arguments: list[str]) -> Path:
    chosen = [argument.removeprefix(OUTPUT_FLAG) for argument in arguments if argument.startswith(OUTPUT_FLAG)]
    if len(chosen) != 1 or not chosen[0]:
        raise SystemExit(f"用 {OUTPUT_FLAG}<目录> 指定截图存到哪里，请指到仓库之外的目录")
    return Path(chosen[0]).resolve()


def flag(arguments: list[str], name: str) -> str | None:
    chosen = [argument.removeprefix(name) for argument in arguments if argument.startswith(name)]
    return chosen[0] if chosen else None


def main() -> None:
    arguments = sys.argv[1:]
    folder = output_folder(arguments)
    language = UILanguage(flag(arguments, LANGUAGE_FLAG) or UILanguage.ZH_HANS.value)
    height = flag(arguments, WORK_HEIGHT_FLAG)
    service = flag(arguments, SERVICE_FLAG) or TranslationProvider.OPENAI.value
    provider = provider_from(service)
    if provider is None and service not in {NO_SERVICE, BY_CHANNEL}:
        raise SystemExit(f"{SERVICE_FLAG} 只接受 {NO_SERVICE}、{BY_CHANNEL}、{'、'.join(TranslationProvider)}")
    interface_text.use(language)
    output = folder / language.value
    if provider in BROWSER_PROVIDERS or provider is None:
        output /= service
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory, httpx.Client(transport=httpx.MockTransport(respond)) as http:
        by_channel = service == BY_CHANNEL
        shooter = Shooter(output, Path(directory), http, int(height) if height else None,
                          TranslationProvider.MICROSOFT if by_channel else provider, saved_key=not by_channel)
        try:
            if by_channel:
                shooter.services_by_channel()
                return
            measured = shooter.main_window()
            shooter.panel_pages()
        finally:
            shooter.close()
    measured["language"] = language.value
    (output / "measured.json").write_text(json.dumps(measured, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
