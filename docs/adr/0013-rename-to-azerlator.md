# ADR 0013: The project is renamed from AzerLingo to AzerLator

**Status** Accepted on 2026-12-05. Applies from the first release after 0.5.0. Changes the names used in every earlier ADR.

## Context

This project was first published on 2026-12-05 under the name AzerLingo, and version 0.5.0 was released the same day.

On that day the user found an addon for World of Warcraft that is also named AzerLingo. It is published on CurseForge, it was released before this project, and it targets the same game version. A game addon is identified by the name of its folder: both projects would use the folder `Interface\AddOns\AzerLingo` and the file `AzerLingo.toc` in the game folder. Installing or updating the color block of this project would overwrite the files of the other addon, and an update of the other addon would overwrite the color block.

## Decision

1. **New name.** The project is named AzerLator, from “Azer” and the end of “translator”. The icon keeps its letters A and L and is not redrawn.
2. **Every identifier changes with it.** Nothing that the program, the color block or the installer creates on a computer keeps the old name:

   | Kind | New value |
   | --- | --- |
   | Color block folder and files in the game folder | `Interface\AddOns\AzerLator` with `AzerLator.toc`, `AzerLator.lua`, `AzerLator.tga` and `Language.lua` |
   | Saved variables of the color block | `AzerLatorSettings`, which the game keeps in a file named `AzerLator.lua` under `WTF` |
   | Chat command | `/azerlator` |
   | Python package and distribution | `azerlator`, started from source with `python -m azerlator` |
   | Executable, install location | `AzerLator.exe` in `%LOCALAPPDATA%\Programs\AzerLator` |
   | Data folder, log file | `%LOCALAPPDATA%\AzerLator`, `logs\azerlator.log` |
   | Start-with-Windows entry | The value named `AzerLator` under the `Run` key of the current user |
   | Single-instance mutex and events | `Local\AzerLator.Instance`, `Local\AzerLator.Show`, `Local\AzerLator.Quit` |
   | Installer | `AzerLator-<version>-setup.exe`, with a new `AppId`, so that Windows lists it as a program of its own and it does not upgrade or replace an installed AzerLingo |
   | Environment variables and word list of the pre-push check | `AZERLATOR_PRIVATE_TERMS`, `AZERLATOR_PYTHON`, `.azerlator-private-terms.txt` |
   | Repository | `donglin-dev/AzerLator` |

3. **The protocol marker stays `AZL5`.** The marker is the first 4 bytes drawn in the color block and only this program reads it, so it cannot collide with anything another addon registers in the game. AZL also abbreviates AzerLator. The rule in [ADR 0007](0007-version-numbers-and-protocol-marker.md) that every protocol version starts with `AZL` is unchanged, and the protocol number does not go up because the content of a frame did not change.
4. **The folder `AddOns\AzerLingo` is never touched.** Installing, updating, checking and removing the color block, and the cleanup on uninstall, work only inside `AddOns\AzerLator`. A folder named `AzerLingo` in the game folder may belong to the other addon, so the program does not create it, write to it, read it to decide anything, or delete it. `tests/test_other_addon_folder.py` puts such a folder in a game folder, runs every one of these operations, and checks that the folder is the same byte for byte afterwards.
5. **No migration.** The program does not look for the data folder, the startup entry, the installed files or the color block of AzerLingo, and does not copy or remove any of them. When the name changed the project had no users other than its author, so code that would have to open `AddOns\AzerLingo` to recognize an old color block is not worth the risk in item 4.
6. **The old name stays out of the repository.** `tests/test_old_name.py` fails when the old name appears in the path or the content of a tracked file, apart from the files it lists: this document and the two tests named here.
7. **Wording.** The rule in [ADR 0005](0005-one-azerlator-one-switch.md) now reads with the new name: “AzerLator” means the whole, the color block and the overlay are not called AzerLator on their own, and the quit entries read “Quit AzerLator”.
8. **Earlier ADRs.** The name was replaced throughout ADR 0001 to 0012, including where they quote interface text, commands and paths, and ADR 0005 was renamed to match. Those documents therefore show names that were not in use on the dates they were written; this document is the record of what the name was before.
9. **The version number does not change with the name.** It is still set by the user at each packaging, as [ADR 0007](0007-version-numbers-and-protocol-marker.md) says.

## Options not chosen

- **Keeping the project name and renaming only the folder in the game.** The name shown in the game's AddOns list, the chat command and the project name would differ, and players searching for the name would still find two unrelated projects.
- **Changing the protocol marker to new letters.** A program of the new name would then not read a color block left behind by 0.5.0. That only matters on a computer that had 0.5.0 installed, and it would break the rule that lets a program tell an older or newer color block from no color block.
- **Recognizing and removing the old color block automatically.** The program would have to decide from the content of `AddOns\AzerLingo` whether the files are its own. A wrong decision deletes someone else's addon.

## Consequences

- A computer that had AzerLingo 0.5.0 installed keeps everything that version created until it is removed by hand or by the uninstaller of 0.5.0: the install folder, the data folder with the settings and the saved API key, the startup entry, the shortcuts, the color block in `AddOns\AzerLingo` and its saved variables file. Settings and the API key have to be entered again in AzerLator.
- If the color block of 0.5.0 and the color block of AzerLator are both enabled in the game, two color blocks are drawn in the same corner. The old one has to be removed or unticked first.
- AzerLingo 0.5.0 and AzerLator do not detect each other and can run at the same time.
- Links to the old repository address keep working as long as the hosting service redirects them.
