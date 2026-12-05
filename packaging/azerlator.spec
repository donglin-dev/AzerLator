from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).parent
ICON = ROOT / "assets" / "icon" / "azerlator.ico"
C_RUNTIME_THAT_WINDOWS_HAS = ("api-ms-win-", "ucrtbase.")


def ships_with_azerlator(entry):
    return not Path(entry[0]).name.lower().startswith(C_RUNTIME_THAT_WINDOWS_HAS)


analysis = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[],
    datas=[*collect_data_files("azerlator"), (str(ICON), ".")],
    hiddenimports=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="AzerLator",
    icon=str(ICON),
    console=False,
    debug=False,
    strip=False,
    upx=False,
)
coll = COLLECT(
    exe,
    [entry for entry in analysis.binaries if ships_with_azerlator(entry)],
    analysis.datas,
    strip=False,
    upx=False,
    name="AzerLator",
)
