# ADR 0012: Settings rarely used in the game go in the main window; the main window has a height limit and scrolls

**Status** Accepted on 2026-12-01. Applies to version 3 and later. Revises the module table of [ADR 0009](0009-panel-modules.md).

## Context

The overlay sits on top of the game screen and is only 500 × 390 pixels by default. Its settings page used to have six groups, three of which are rarely needed in the game: the “Translation service” note pointing to the main window, token usage and the daily limit, and the translation style. The player had to scroll through several screens to reach “Color block in the game” and the version further down. The translation style and the daily limit also required typing in the overlay, and the game goes to the background while the player types.

The main window already held the endpoint URL, the API key and the translation model. After that change the main window was 1053 to 1280 pixels high at 100% scaling, depending on the interface language and the state of the color block section; 1278 to 1606 pixels at 125% scaling and 1475 to 1904 pixels at 150% scaling. At the time, a rule was added: the height does not exceed the work area of the screen, and the window scrolls when the content is taller. In practice this had four problems:

- On a 1920 × 1080 screen the window reached from the top of the screen all the way to the taskbar and looked cut off.
- The mouse wheel scrolled only 20 pixels per notch, so it took many notches to reach the bottom.
- The scrollbar had a fixed width of 10 pixels and did not get wider with scaling. Apart from the scrollbar, nothing told the player that there was more content below.
- With the pointer over the scrollbar, each notch scrolled 80 pixels, which was inconsistent with everywhere else.

## Decision

### Which settings go in which window

The criterion is whether the player needs the setting while the game is being played.

| In the overlay's settings page | In the main window |
| --- | --- |
| Live translation switch, show original text, show term explanations, translate whispers, text backdrop, clear the records | Installing and updating the color block in the game |
| “Hide the overlay when a game window covers it” and the notes on turning the color block on and off | Translation service: endpoint URL, API key, translation model |
| “More settings”: one line listing the names of the three sections in the main window, plus the “Open main window” button | Translation style |
| Version | Token usage and the daily limit |
| | Translation history, language, start with Windows, log, quit |

- The overlay's settings page no longer has any input box. The note “The game is muted while you type in the overlay” used to be attached to the translation style group; it is now removed from the settings page and its content is kept in the user guide. The only place left in the overlay where the player can type is the “Reply” page.
- The “More settings” group has no paragraph of explanation. The button only opens the main window and does not put the keyboard focus into any section.
- The button in the overlay's bottom status line points to different places in the main window depending on the situation: when there is no key or no model has been chosen it is “Set up in main window”, which opens the main window and puts the keyboard focus into “Translation service”; when the daily limit has been reached it is “Adjust in main window”, which opens the main window and puts the keyboard focus into the daily limit input box. When both situations occur together, the translation service is handled first.

### Order in the main window

Running state, color block in the game, translation service, translation style, token usage, translation history, language, start with Windows, log and quit. The translation style comes right after the translation service because it is part of what is sent to the translation service. Token usage comes after them, with the table and the daily limit in the same section.

### How the overlay keeps up after a change in the main window

The main window and the overlay are in the same process and the same thread. The main window does not read or write the settings directly; it calls three objects on the overlay side: `ServiceControl`, `StyleControl` and `UsageControl`. They save through `SavedSettings.persist`, so the overlay's next request reads the new translation style. After the daily limit is saved, `UsageControl` immediately compares the day's usage with the limit again, and the overlay's switch and status line update on their next refresh.

While the main window is shown it reads the usage of the last 7 days every 200 milliseconds and redraws the table only when something has changed. It does not read while the main window is hidden.

When saving fails, `persist` writes “Could not save the settings.” in the overlay's status line as before, and the main window additionally writes “Could not save the setting.” in red below that section. When the daily limit entered is not a whole number, the hint appears only in the main window and is not written to the overlay's status line.

An unsaved translation style and daily limit stay in their input boxes, and hiding the main window does not clear them. The API key input box is still cleared when the main window is hidden.

### Height of the main window

- The window is at most 760 pixels high (calculated at 100% scaling and enlarged with scaling) and at least 32 pixels shorter than the work area of the screen. When the content is shorter than that, the window is as high as the content.
- Where the number 760 comes from: a window 480 wide with this height fits completely on 1920 × 1080 screens (100% and 125% scaling) and 2560 × 1440 screens (150% scaling); on 1920 × 1080 with 150% scaling the “32 pixels shorter than the work area” rule is what limits it.
- The window width is still 480 pixels, and the window cannot be resized with the mouse.

### Scrolling

- When the content is taller than the window, a scrollbar appears on the right, 12 pixels wide and wider with scaling.
- When there is more content below, the bottom edge of the window shows a hint strip with a `▼` on it. Clicking it scrolls down one page, and the hint disappears once the window is scrolled to the very bottom. The hint has no text and needs no translation.
- The mouse wheel scrolls the whole window from anywhere inside it, 60 pixels per notch. Wheel movement is accumulated proportionally, so the fractional values sent by a precision touchpad do not each scroll a whole step.
- With the pointer over a drop-down box or the scrollbar, the wheel only scrolls the window. The selected item of the drop-down box does not change.
- The translation style input box is the only widget in the window that can scroll by itself. When the keyboard focus is not in it, the wheel scrolls the window, so scrolling from top to bottom does not get stuck on this input box. When the keyboard focus is in it, the wheel first scrolls the text in the box and scrolls the window once the text has reached its end.
- When the keyboard focus moves to a widget that is out of view, the window scrolls automatically to where it can be seen.

### Modules

| File | Contents |
| --- | --- |
| `panel_usage.py` | `UsageControl`: usage for the last 7 days, reading and saving the daily limit. The result of saving is expressed as `LimitOutcome`, which carries no interface text. Does not depend on Tkinter |
| `panel_style.py` | `StyleControl`: reads, saves and resets the translation style. Does not depend on Tkinter |
| `desktop_usage.py` | `UsageSection`: the “Token usage” section of the main window |
| `desktop_style.py` | `StyleSection`: the “Translation style” section of the main window |

- `Panel` creates `UsageControl` and `StyleControl` at construction and keeps them in `panel.usage` and `panel.style`, and `__main__` hands them to the main window together with `panel.service`.
- `SettingsPage` no longer displays usage, the daily limit or the translation style, and the corresponding interface text moved from `panel_text.py` to `desktop_text.py`.
- `Panel` gains one callback, `on_usage_request`, which `__main__` connects to `DesktopWindow.show_usage`. The “Open main window” button on the settings page uses the existing `on_show_request`.
- Tests: `tests/test_panel_usage.py` and `tests/test_panel_style.py` test the rules, `tests/test_desktop_usage.py` and `tests/test_desktop_style.py` test the two sections of the main window, `tests/test_desktop_scroll.py` tests the height and scrolling, and `tests/test_main_window_settings.py` tests the interplay of both sides with a real overlay and main window.

## Options not chosen

- **Giving the main window tabs or collapsible sections.** The window could then be shorter and would not need to scroll. It would mean rearranging every section and deciding which page the button in the overlay's status line opens, a bigger change than this one. It can be reconsidered when the main window's content grows further.
- **Letting the player drag an edge of the main window to change its height.** The main window has no system title bar or border, so a drag handle would have to be drawn and the height remembered. A height limit plus scrolling already works on all kinds of screens, so this is not done for now.
- **Making the font smaller to reduce the height.** The text would become hard to read.
- **Moving the “The game is muted” note to the “Reply” page.** This page is one of the most used pages in the game and its height is limited, so a note that is only useful the first time is not worth the space.

## Consequences

- The overlay's settings page went from six groups to four and no longer has input boxes.
- The first time the player looks for the translation style or the daily limit, they have to click “Open main window” in the overlay, and the game goes to the background. Changing these two settings in the overlay also required typing, and the game went to the background then as well.
- Even on a large screen the main window is only 760 pixels high and has to be scrolled to see everything.
- Settings added in the future are assigned to a window by the criterion above. If a setting placed in the main window has to take effect in the overlay immediately, an object that does not depend on Tkinter is added on the overlay side and called by the main window.
