# ADR 0011: Every interface text written out in all four languages

**Status** Accepted on 2026-11-29; the section “The color block settings page in the game” was added on 2026-11-30. Applies to version 3 and later. Revises the “Interface text” section of [ADR 0009](0009-panel-modules.md).

## Context

The version 3 interface has to support Simplified Chinese, Traditional Chinese, Japanese and English. Until then the interface text consisted of string constants in the modules, spread over `panel_text.py`, `desktop_state.py`, the tab names, the tray menu, the channel names and a dozen or so error messages. The translation history and token statistics features would add more text, so adding a text had to be simple.

## Decision

### Storage

Each text is a `Text` that is written out in all four languages in one place, in the fixed order Simplified Chinese, Traditional Chinese, Japanese, English:

```python
RETRY = Text("重试", "重試", "再試行", "Retry")
PAUSED_STATUS = Text("翻译已暂停 · {}", "翻譯已暫停 · {}", "翻訳を一時停止中 · {}", "Translation paused · {}")
```

All four arguments of `Text` are required, and if a language is left out the module fails at import time. For multi-line text, each of the four arguments is a tuple.

The text is divided into three files, each ending with the line `text = catalog(globals())`:

| File | Contents |
| --- | --- |
| `panel_text.py` | All text of the overlay, including the tab names, the channel names and the paste results |
| `desktop_text.py` | The text of the main window and the tray menu. The constants that used to be in `desktop_state.py` moved here |
| `error_text.py` | Error messages for the API, parsing of translations and reading the key |

`Text`, `catalog` and the current interface language are in `interface_text.py`.

### Usage

A module that uses text imports `text` and reads an entry by name at the moment it has to be displayed; what it gets is the string in the current interface language. If the module already has a variable named `text`, the import uses another name, for example `from azerlator.error_text import text as errors`:

```python
from azerlator.panel_text import text

button.configure(text=text.RETRY)
status = text.PAUSED_STATUS.format(reason)
```

`text.X` must not be read and stored at module top level or in a class definition, because the interface language has not been determined at that point.

The current interface language is set once by `__main__` when the program starts and does not change afterwards. Changing the interface language requires restarting AzerLator. In tests, where it is not set, it is Simplified Chinese.

### How to add an interface text

1. Add a line `NAME = Text(simplified, traditional, japanese, english)` to the matching text file, before `text = catalog(globals())`.
2. Write `text.NAME` where it is used.
3. Run `tests/test_interface_text.py`.

### Checks

`tests/test_interface_text.py` guarantees that every upper-case name in the three text files is a `Text`; that none of the four languages is empty; that the placeholders of a text are the same in all four languages; that multi-line text has the same number of lines; and that no Chinese, Japanese or Korean characters appear in the other files of `src/azerlator`. The exceptions to the last rule are `abbreviations.py` (the translation dictionary), `languages.py` (language names), `message_language.py` (characters and words that identify a language), `typefaces.py` (font names), the glossary in `translation.py`, and the three text files themselves.

### The color block settings page in the game

Added on 2026-11-30. The text of the color block settings page is not in the Python text files. It is written in the `labels` table in `addon/AzerLator/AzerLator.lua`, keyed by the `UILanguage` identifiers `zh-Hans`, `zh-Hant`, `ja` and `en`, with one group per language and the same keys in every group. Which group is displayed is decided by the `Language.lua` that the program writes into the color block folder, and matches the interface language chosen in the main window; if this file is missing or its content is invalid, the group is chosen by the language of the game client. `tests/test_wow_addon.py` statically checks that the four groups have the same keys and no empty text, and that every key the settings page uses exists.

To add a text to the color block settings page, add one line to each of the four groups in `labels`, then run `tests/test_wow_addon.py`.

### Logs

Log text is not part of the interface. It is always in English and stays in the module that produces the log.

## Options considered

| Option | Trade-offs |
| --- | --- |
| Every text written out in all four languages (chosen) | Adding a text changes one place only, an omission fails at import time, and the four languages sit side by side for checking. The files get longer. |
| One file per language with the same keys | Each language reads coherently. Adding a text means changing four files, and an omission can only be caught by tests. |
| gettext | Ready-made tools exist. It adds a compile step and packaging configuration, which is too heavy for two hundred texts. |

## Consequences

- Code that uses text changed from `from azerlator.panel_text import RETRY` to `text.RETRY`.
- The tab names are no longer the enum values of `View`; the values of `View` became English identifiers.
- Korean, Spanish and Portuguese players use the English interface, and no text has to be written for those languages.
