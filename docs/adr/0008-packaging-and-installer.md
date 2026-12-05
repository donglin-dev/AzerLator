# ADR 0008: Packaging tool, delivery form and install location

**Status** Accepted on 2026-11-27. Applies to the packaging of version 3.

## Context

Version 3 has to let players who do not have Python installed use AzerLator. The first users are the user's friends. AzerLator stays running in the background, captures the screen and simulates key presses, so before handing the installer to friends, the user asked to find out whether it could bring unknown risks to a friend's computer. The risk assessment done before the friends' trial set the conditions for installing, uninstalling and building.

## Decision

### Packaging tool: PyInstaller in one-folder mode

The same self-check program was used for trial packaging on the development machine. The self-check program imports every module, registers the fonts, creates a Tk window and an httpx client, and then exits.

| | PyInstaller one-folder | PyInstaller one-file | Nuitka standalone folder |
| --- | --- | --- | --- |
| Build time | 31 seconds | 23 seconds | 335 seconds |
| Output size | 46 MB (17 MB of it fonts) | 24 MB | 59 MB |
| Start to exit | 1.4 seconds | 3.3 to 3.6 seconds | 2.8 seconds (measured once) |
| Build environment | Python only | Python only | Needs a C compiler |

- One-folder mode was chosen. The files do not change once installed, startup is the fastest, and antivirus false positives are comparatively rare.
- One-file mode was rejected: on every start it unpacks all files into a temporary directory, which is what a trojan dropper does, so it draws the most false positives, and it also starts slowly.
- Nuitka was rejected: its strength is that the code is hard to recover, and this project is going to be open source, so that is of no use. It builds slowly, needs a compiler, and its machine-code output is harder to compare against the source.
- The official embeddable Python distribution was rejected: it does not include Tkinter.
- UPX compression is not used, for the same reason as one-file mode.
- Revision of 2026-12-05: the Universal C Runtime files (`ucrtbase.dll` and the `api-ms-win-*` files) are left out of the package. Windows 10 and later already have them. Whether PyInstaller picks them up depends on the build machine: the development machine did not, the GitHub runner added 44 of them. Leaving them out keeps the package the same wherever it is built, and the artifact check keeps rejecting any DLL outside its list.

### Delivery form: an installer made with Inno Setup

- An installer was chosen. The install location is fixed inside the user's own profile, there is an uninstall entry, and the startup entry and leftover files have one place where they are cleaned up.
- An unzip-and-run package was rejected: a friend might unzip it into a directory that anyone can write to, there is no uninstall step, and the startup entry would be left behind.
- Inno Setup is used: its script is a text file that can be committed and reviewed; it natively supports per-user installation without elevation; it comes with an uninstaller. NSIS was not used because its scripts are harder to read. WiX was not used because its MSI support for per-user installation and custom steps is more cumbersome.

### Version 3 is not signed and has no package identity

- There is no code signing. Applying for free signing from the SignPath Foundation will be evaluated after the open-source release.
- No self-signed certificate is used and friends are not asked to install any certificate, because that would widen what a friend's computer trusts.
- Package identity can only be registered through a signed package, so it is postponed together with signing. The microphone button stays on hold, see [ADR 0004](0004-voice-input.md).
- Without a signature, a checksum ensures that the file a friend receives is the one the developer built: the developer sends the SHA256 through a separate channel, and the README requires checking that it matches before letting the file past the SmartScreen block. The trial package is built on the developer's computer from a clean checkout, and the README states that it was not built by GitHub Actions.

### Finding the game folder, copying the color block and cleanup live in the desktop program

- Finding the game folder, copying and comparing the addon files, starting with Windows, and the cleanup on uninstall are all written in the desktop program (Python). This logic can be developed test-first, and when the program is updated after installation, the game is reinstalled or the addon version does not match, the addon can be installed again from the main window.
- The final page of the installer starts the desktop program with `--install-addon`, and the desktop program copies the addon once.
- The uninstaller only asks whether to also delete the settings, the API key, logs, translation history and usage statistics, then calls `AzerLator.exe --uninstall-cleanup` (with `--delete-data` added when the player chooses to delete the data), and finally deletes the program directory. The uninstall script deletes the startup entry once more itself, and uninstalling continues as usual if the cleanup command fails.
- This logic was not written into the Inno Setup script: the script is hard to test automatically, deleting directories directly in an uninstall script easily deletes the wrong thing, and copying again after installation would only be possible by rerunning the installer.

### Fixed install location, no elevation

- The installer does not request administrator rights and does not allow switching to an elevated installation on the command line or in a dialog.
- It always installs to `%LOCALAPPDATA%\Programs\AzerLator`. Only the user, the system and administrators can write to this directory. The setup wizard does not show the page for choosing an install location, and the command line does not accept a parameter that changes the location.
- Rationale: the program loads libraries from the install directory, and the startup entry points to a file in it. Installing to a location other users can write to would give someone else the chance to plant a library with the same name or replace the file that gets started.
- When the game folder is not writable, AzerLator does not elevate and shows the steps for copying by hand instead.
- The install directory and the data directory `%LOCALAPPDATA%\AzerLator` are two separate locations, so neither an upgrade nor the uninstall step that deletes the program directory touches the data directory. The data is deleted only when the player chooses to delete it, by `--uninstall-cleanup --delete-data`. Installing and uninstalling never delete the install directory recursively and only clean up the subdirectories `_internal` and `addon`, which belong entirely to the program.

## Consequences

- What friends receive is an unsigned installer whose checksum they have to check by hand. Antivirus software and SmartScreen may block it, and this cannot be avoided completely.
- There is no automatic update. When there is a new version or a security fix, the user tells the friends to run the new installer.
- Build dependencies are pinned to exact versions and hashes, and the Python version used for the build is fixed by `packaging/python-version.txt`. The build environment is a freshly created virtual environment, and the build script checks that the output contains only third-party libraries on the allow list and does not contain the build computer's user name or secrets.
- Publicly released installers are built by GitHub Actions. The workflow was committed with version 3 but had never run before the repository had a remote.
- When signing is added later, a signing step goes at the end of the build script, and both the installer and `AzerLator.exe` must be signed. Adding package identity will require re-evaluating the installation method.
