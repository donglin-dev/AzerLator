# ADR 0010: Storage format and encryption of the translation history

**Status** Accepted on 2026-11-29. Applies to version 3 and later.

## Context

Version 3 has to save translations on the local computer. The history contains other players' chat and possibly whispers. The requirements say that history files are not stored in plain text and are not written to the log. Chat can arrive at any moment, so writes are frequent, and AzerLingo may be terminated in the middle of a write. The security review found that saving data through temporary files with random names leaves behind files that the uninstaller cannot delete when a write is interrupted halfway.

## Decision

- The history is stored in `%LOCALAPPDATA%\AzerLingo\history\`, one file per local date, named `YYYY-MM-DD.dpapi`.
- Each record is written as JSON, encrypted with Windows DPAPI as the current user, Base64-encoded into one line, and appended to the end of that day's file. The DPAPI call is the same function that is used for the API key.
- Writing uses no temporary files and never rewrites existing content. Reading skips lines that cannot be decrypted. Before appending, if the file does not end with a newline, one is added first, so that the incomplete line is invalidated on its own.
- Expiry deletes by file: a file whose date is older than the retention period is deleted as a whole.
- Viewing, exporting, the settings and clearing are all in the main window, not in the overlay. This is the principle the user set on 2026-11-29: features that are hardly ever needed in the game go into the main window. It replaces the statement in [ADR 0009](0009-panel-modules.md) that the remaining features of version 3 add nothing to what the main window displays.
- Saving is off by default; whispers are not saved by default; the retention period can be 7, 30 or 90 days, with 30 days as the default.

The complete behavior is written in the design note for the translation history.

## Rationale

- When a write is interrupted, an append-only file loses at most its last line; earlier records are not lost and no temporary file is left behind.
- With one file per day, expiry and clearing only need to delete files, reading can go one day at a time, and file size is bounded.
- DPAPI needs no key management, adds no dependency, and matches how the API key is protected. The player only has to understand one rule: only the same Windows account can read it.
- Using DPAPI to protect an AES key was rejected: the Python standard library has no AES, so the `cryptography` dependency would have to be added and bundled into the installer.
- Encrypting the whole file and rewriting it was rejected: every chat message would require rewriting all of the content, and that has to go through a temporary file.

## Consequences

- An encrypted record is a little more than twice the size of the original text, plus a fixed overhead of about 300 bytes. Measured, encrypting one record takes about 0.4 milliseconds and decrypting about 0.3 milliseconds. Reading the file for a day with ten thousand chat messages takes about 3 seconds, so reading and exporting both run on a background thread.
- After moving to another computer, reinstalling Windows or switching to another Windows account, the old history cannot be read. This is the intended behavior.
- Other programs running under the same Windows account can call DPAPI to decrypt the history. This is the same risk the API key faces.
- The file names contain dates, so they reveal on which days the game was played with saving turned on.
- The uninstall cleanup only deletes files in the `history` directory that match the naming rule.
- An exported CSV is plain text and is placed where the player chooses; AzerLingo does not manage it afterwards, and neither clearing the history nor uninstalling deletes it.
