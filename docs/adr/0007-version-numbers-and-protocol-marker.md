# ADR 0007: Version numbering, where the version number comes from, and the color block protocol marker

**Status** Confirmed on 2026-11-27. Applies to version 3 and later.

## Context

Version 3 hands an installer to friends. The addon and the desktop program are installed separately, and it is possible that only one of them gets updated. The version 2 desktop program recognized only the old `AZL2` addon and gave no hint at all when the addon was newer than the desktop program. The color block did not carry the addon's version either, so the settings page could not show it.

## Decision

### Version numbering rules

Semantic versioning is used, written as `major.minor.patch`.

- Before the first open-source release the form is `0.x.y`, where `x` is the number of the requirements version. Version 3 starts at `0.3.0`. Version 1 and version 2 were both actually labeled `0.1.0`, and this is not changed after the fact.
- During version 3, the patch number goes up when a problem is fixed or the program is repackaged.
- Revision of 2026-11-29: the user decided that the release after translation history, token statistics and multiple languages were added is `0.4.0`. It still belongs to version 3, and from then on `x` no longer matches the number of the requirements version; before the first open-source release, `x` goes up when features are added, and the patch number goes up when a problem is fixed or the program is repackaged.
- Revision of 2026-11-30: the user decided that the version number is set by the user at each packaging. “`x` goes up when features are added, and the patch number goes up when a problem is fixed or the program is repackaged” in the previous item is no longer a rule. The version number is not raised automatically when a change is merged.
- Revision of 2026-11-30: the user decided that the first open-source release uses `0.5.0`, moving up to `1.0.0` once it is stable. “The first open-source release moves up to `1.0.0`” in the next item therefore becomes “the version moves up to `1.0.0` once it is stable”; the rest is unchanged.
- Revision of 2026-12-05: `0.5.0` was released on 2026-12-05 under the project's earlier name and withdrawn the same day ([ADR 0013](0013-rename-to-azerlator.md)). The user decided that the first release under the name AzerLator is `0.6.0`.
- Revision of 2026-12-07: the user agreed to `0.7.0` for the version with wheel scrolling, opening the game chat box from names and the larger text size. Released `0.6.0` color blocks do not have the command that opens the chat box, so a program that sends it needs a higher number ([ADR 0014](0014-overlay-mouse-hook-and-chat-opening.md)).
- The first open-source release moves up to `1.0.0`. After that, the major version goes up when the color block protocol changes and old and new addons and desktop programs cannot be mixed, the minor version goes up when features are added, and the patch number goes up when a problem is fixed.
- No pre-release suffixes are used. The major version does not exceed 15, and the minor version and the patch number do not exceed 63; the reason is given below under “The addon version in the color block”.

### Where the version number comes from

The version number is written by hand in two places, and the test `tests/test_version.py` makes sure the two agree:

| Place | Who reads it |
| --- | --- |
| `__version__` in `src/azerlator/__init__.py` | The settings page and the log of the desktop program; `pyproject.toml`, through setuptools' dynamic version; the packaging script and the installer |
| `## Version` in `addon/AzerLator/AzerLator.toc` | The game's AddOns list; the addon, which reads it at run time and writes it into the color block |

Both places are changed together when the version goes up. The packaging script reads the version number by running `python -c "import azerlator; print(azerlator.__version__)"`.

It is not read through `importlib.metadata`. After an editable install, if the version number is changed without reinstalling, that still returns the old version number; and a packaged program that does not carry the install metadata cannot read it at all.

### The addon version in the color block

Protocol `AZL4` adds 2 bytes after the color block size in the tab section: from high bits to low bits, 4 bits of major version, 6 bits of minor version and 6 bits of patch number.

Only 2 bytes are used because the frame with no messages has to stay within one row. One row of 96 cells holds 36 bytes, and the idle frame of `AZL3` already took 34 bytes.

The addon reads the version in its own `.toc` with `C_AddOns.GetAddOnMetadata("AzerLator", "Version")`, and on clients without that interface it uses the global `GetAddOnMetadata` instead. When the version cannot be read, has the wrong format or has a number out of range, `0.0.0` is written, and the overlay's settings page shows “unknown version”.

Revision of 2026-11-30: the tab section of protocol `AZL5` is the same as in `AZL4`, and the version number is still in the same place. The change is in the frame header; see “`AZL5`: the width is written in the frame header” below.

### The position of the protocol marker does not change

Every future protocol version puts `AZL` plus one numbering character in the first 4 bytes of the color block grid. The position of the color block (bottom left or bottom right corner), the cell size and the encoding of 3 bits per cell do not change. Numbers are compared by character value; after `9` come larger characters such as `:` and `;`, or letters are used instead.

When the desktop program cannot decode a complete frame of the current protocol, it reads these 4 bytes:

- The first three bytes are `AZL` and the 4th byte is smaller than its own number: the addon is old, and the overlay shows “The color block in the game is an old version. Update it in the AzerLator window”.
- The first three bytes are `AZL` and the 4th byte is larger than its own number: the addon is new, and the overlay shows “The color block in the game is newer than this program. Run the latest AzerLator installer”.
- Anything else: treated as no color block.

The hint is shown only after the same result is read twice in a row, to avoid a false report when a single cell is occasionally misread. When the two corners give different results at the same time, the one read first wins; when either corner yields a complete frame of the current protocol, that one wins.

The `AZL2` color block is in the top left corner of the screen and is encoded differently, and it is still detected separately in the old way.

### `AZL5`: the width is written in the frame header

Added on 2026-11-30. The user decided to make the width of the color block follow the width of the screen; see the revision in [ADR 0003](0003-color-blocks-and-auto-show.md). The width used to be a fixed value in the protocol (96 cells). Now the color block writes it in the frame header and the program decodes accordingly.

- The frame header is still 10 bytes: 4 bytes of marker, one 16-bit number and 4 bytes of checksum. The 16-bit number used to be the data length in full; now the high 4 bits are the width and the low 12 bits are the data length. The width in cells is (high 4 bits + 1) × 8. The data is at most 2138 bytes long, so 12 bits are enough.
- The width does not get a byte of its own. The frame with no messages at a width of 96 cells is 36 bytes, exactly one row, and one more byte would wrap to a second row.
- The program accepts only 16 to 96 cells. The marker and the width together are 6 bytes and take the first 16 cells of the bottom row, so the width cannot be less than 16 cells.
- For a color block in the bottom left corner, the position of the first cell does not depend on the width. A color block in the bottom right corner is right-aligned and the position of its first cell moves with the width; within the captured area, 192 pixels wide, the program tries each width in turn and accepts only frames whose header states the same width as the one being tried.

“The position of the protocol marker does not change” above therefore needs one condition: the marker is always at the very start of the color block grid, but when a color block in the bottom right corner is less than 96 cells wide, the start of the grid is not where old programs look for it. The results of mixing old and new:

| Combination | Result |
| --- | --- |
| An `AZL5` program reads an `AZL4` color block | Hint that the color block is an old version |
| An `AZL4` program (0.4.1 and earlier) reads an `AZL5` color block: bottom left, or bottom right and 96 cells wide | Hint that the color block is newer than this program |
| An `AZL4` program reads an `AZL5` color block: bottom right and less than 96 cells wide | The color block cannot be read, the overlay does not appear, and there is no hint |

The last combination occurs only when the screen is not wide enough, the color block is in the bottom right corner, and only the color block has been updated. The color block is updated from the main window, so in the normal flow the program is updated first. No second copy of the marker is drawn at the old position for this case, because at 1080p that position is the bag buttons.

### One bit of the channel byte marks the player's own messages

Added on 2026-12-07. The user did not want to look back and forth between the official chat box and the overlay to follow a conversation, so the color block now also passes on what the player says in the game, including outgoing whispers.

- Each message starts with a channel byte. The low 4 bits are the channel and `0x80` marks an official channel. `0x40` now marks a message sent by the player. For an outgoing whisper, the name in the record is the recipient.
- The protocol marker stays `AZL5`. The layout of the frame does not change. The 0.6.0 program treats a record with this bit as a channel it does not know and ignores that one record; it does not take the frame for a damaged one, and messages from other players are read as before. A new program with an old color block only lacks the player's own messages.
- The player's own messages are shown as the original text. They are not sent to the translation service, neither as the message to translate nor as earlier messages for context. The cost is that the translation of an answer no longer has the player's question to refer to.

### Compatibility depends on the protocol number only

When the protocol is the same, an addon and a desktop program with different version numbers still work together, and no hint is shown.

### Interface wording

This document uses “addon” and “desktop program” to explain what each of the two parts does. The interface text follows the revision of [ADR 0005](0005-one-azerlator-one-switch.md): the two lines on the settings page are “AzerLator 0.3.0” and “Color block in the game 0.3.0”, and the hints call the addon the “color block” and the desktop program “this program”. The startup record in the log reads “AzerLator 0.3.0 started”.

## Consequences

- Changing the content of a frame requires a new, larger protocol number; otherwise an old desktop program takes the new frame for a damaged one and shows no hint.
- Future protocols cannot move the marker and cannot change the cell size or the encoding. If that really has to change, old desktop programs cannot show a hint, and players have to be told in the release notes. `AZL5` moved the narrow color block in the bottom right corner away from the old position, and the 0.4.1 program shows no hint in that one case, so the release notes must say to update the program first.
- The numbers of the version have upper limits. Before the major version reaches 15 or the minor version or patch number reaches 63, the protocol has to be upgraded first to widen this field.
