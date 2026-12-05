import winreg
from pathlib import Path
from typing import Protocol

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "AzerLingo"


class RunKey(Protocol):
    def read(self) -> str | None: ...

    def write(self, value: str) -> None: ...

    def delete(self) -> None: ...


class WindowsRunKey:
    def read(self) -> str | None:
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE
            ) as handle:
                value, _ = winreg.QueryValueEx(handle, VALUE_NAME)
        except FileNotFoundError:
            return None
        return value if isinstance(value, str) else None

    def write(self, value: str) -> None:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as handle:
            winreg.SetValueEx(handle, VALUE_NAME, 0, winreg.REG_SZ, value)

    def delete(self) -> None:
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
            ) as handle:
                winreg.DeleteValue(handle, VALUE_NAME)
        except FileNotFoundError:
            return


def command_line(executable: Path) -> str:
    return f'"{executable}" --background'


def is_enabled(key: RunKey, executable: Path) -> bool:
    value = key.read()
    return value is not None and value.lower() == command_line(executable).lower()


def set_enabled(key: RunKey, executable: Path, enabled: bool) -> None:
    if enabled:
        key.write(command_line(executable))
    else:
        key.delete()
