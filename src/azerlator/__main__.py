import logging
import queue
import sys
import tkinter as tk
from collections.abc import Callable, Sequence
from pathlib import Path

from azerlator import __version__, cleanup, game_directory, interface_text, runtime
from azerlator.addon_install import InstallRecordStore
from azerlator.autostart import WindowsRunKey
from azerlator.block_presence import BlockReader
from azerlator.chat_source import ChatSource
from azerlator.cli import Arguments, parse
from azerlator.credentials import CredentialStore
from azerlator.desktop_history import HistoryAccess
from azerlator.desktop_state import (
    BlockController,
    LanguageChoices,
    writing_block_language,
)
from azerlator.desktop_window import DesktopWindow, start_thread
from azerlator.diagnostics import configure_logging, finish_logging, watch_tk
from azerlator.game_chat_open import WindowsClipboard
from azerlator.game_paste import WindowsGameWindow
from azerlator.history import HistoryStore
from azerlator.mouse_process import MouseProcess
from azerlator.network import create_client
from azerlator.panel import Panel
from azerlator.settings import SettingsStore, settle_languages
from azerlator.single_instance import InstanceLock, acquire, request_quit
from azerlator.tray import TrayIcon, menu_items, tooltip
from azerlator.wow_capture import WindowsCapture, running_game_executable

logger = logging.getLogger("azerlator.main")

POST_POLL_MS = 50


class Application:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.panel: Panel | None = None
        self.desktop: DesktopWindow | None = None
        self.tray: TrayIcon | None = None
        self._quitting = False
        self._tray_stopped = False
        self._posted: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()

    def show_window(self) -> None:
        if self.desktop is not None:
            self.desktop.show()

    def show_service(self) -> None:
        if self.desktop is not None:
            self.desktop.show_service()

    def show_usage(self) -> None:
        if self.desktop is not None:
            self.desktop.show_usage()

    def open_logs(self) -> None:
        runtime.open_log_folder(runtime.open_folder)

    def quit_later(self) -> None:
        self.root.after(0, self.quit)

    def quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self.stop_tray()
        if self.panel is None:
            return
        try:
            self.panel.shutdown()
        except Exception:
            logger.exception("The overlay did not close cleanly; ending AzerLator directly")
            self.destroy_root()

    def destroy_root(self) -> None:
        try:
            self.root.destroy()
        except tk.TclError:
            logger.info("The root window is already destroyed")

    def post(self, action: Callable[[], None]) -> None:
        if not self._quitting:
            self._posted.put(action)

    def schedule_posted(self) -> None:
        try:
            self.root.after(POST_POLL_MS, self.run_posted)
        except (RuntimeError, tk.TclError):
            logger.info("The root window is unavailable; tray callbacks no longer run")

    def run_posted(self) -> None:
        while not self._quitting:
            try:
                action = self._posted.get_nowait()
            except queue.Empty:
                break
            try:
                action()
            except Exception:
                logger.exception("A tray callback failed")
        if not self._quitting:
            self.schedule_posted()

    def stop_tray(self) -> None:
        if self._tray_stopped or self.tray is None:
            return
        self._tray_stopped = True
        self.tray.stop()


def find_game() -> Path | None:
    return game_directory.find(running_game=running_game_executable)


def game_running() -> bool:
    return running_game_executable() is not None


def start_tray(tray: TrayIcon) -> bool:
    try:
        tray.start()
    except RuntimeError:
        logger.warning("The tray icon did not start; the main window still works", exc_info=True)
        return False
    return True


def run_windows(lock: InstanceLock, arguments: Arguments) -> None:
    store = SettingsStore()
    interface_language, _target = settle_languages(store)
    interface_text.use(interface_language)
    root = tk.Tk()
    watch_tk(root)
    capture = WindowsCapture()
    reader = BlockReader(capture.read_block)
    app = Application(root)
    history = HistoryStore()
    with create_client() as http:
        panel = app.panel = Panel(
            root, http, CredentialStore(), store, ChatSource(reader.snapshot),
            block_reader=reader, instance=lock, game_window_factory=WindowsGameWindow,
            clipboard_factory=WindowsClipboard, mouse=MouseProcess(), game_handle=lambda: capture.game_window,
            on_show_request=app.show_window, on_quit_request=app.quit_later,
            on_service_request=app.show_service,
            on_usage_request=app.show_usage,
            history_store=history,
        )
        controller = BlockController(
            find=find_game,
            records=InstallRecordStore(),
            source=runtime.bundled_addon_directory(),
            game_running=game_running,
            language=app.panel.ui_language,
        )
        start_thread(lambda: controller.write_language(interface_language))
        app.desktop = DesktopWindow(
            root,
            version=__version__,
            controller=controller,
            presence=app.panel.presence,
            run_key=WindowsRunKey() if runtime.is_frozen() else None,
            executable=Path(sys.executable),
            open_folder=runtime.open_folder,
            quit=app.quit,
            icon=runtime.icon_path(),
            languages=LanguageChoices(
                ui=app.panel.ui_language,
                target=app.panel.target_language,
                choose_ui=writing_block_language(app.panel.choose_ui_language, controller.write_language, start_thread),
                choose_target=app.panel.choose_target_language,
            ),
            history=HistoryAccess(history, lambda: panel.state.settings, panel.change_history),
            service=panel.service,
            usage=panel.usage,
            style=panel.style,
        )
        app.tray = TrayIcon(
            runtime.icon_path(),
            tooltip(__version__),
            menu_items(__version__, open_window=app.show_window, open_logs=app.open_logs, quit=app.quit),
            on_activate=app.show_window,
            post=app.post,
        )
        app.schedule_posted()
        try:
            tray_started = start_tray(app.tray)
            if arguments.install_addon:
                controller.auto_install = True
            if not arguments.background or not tray_started:
                app.desktop.show()
            root.mainloop()
        finally:
            app.stop_tray()


def run_app(arguments: Arguments) -> int:
    lock = acquire()
    if lock is None:
        return 0
    configure_logging()
    try:
        run_windows(lock, arguments)
    except Exception:
        logger.exception("AzerLator exited with an error")
        raise
    finally:
        finish_logging()
    return 0


def run_quit() -> int:
    try:
        return 0 if request_quit() else 1
    except Exception:
        logger.exception("Could not ask the running AzerLator to quit")
        return 1


def run_cleanup(delete_data: bool) -> int:
    try:
        succeeded = cleanup.run(
            delete_data=delete_data,
            run_key=WindowsRunKey(),
            records=InstallRecordStore(),
            data=runtime.data_directory(),
        )
    except Exception:
        logger.exception("Uninstall cleanup stopped unexpectedly")
        return 1
    return 0 if succeeded else 1


def main(argv: Sequence[str] | None = None) -> int:
    try:
        arguments = parse(sys.argv[1:] if argv is None else argv)
    except ValueError:
        return 2
    if arguments.quit:
        return run_quit()
    if arguments.uninstall_cleanup:
        return run_cleanup(arguments.delete_data)
    return run_app(arguments)


if __name__ == "__main__":
    sys.exit(main())
