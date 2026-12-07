# ADR 0009: Overlay code split into modules by responsibility

**Status** Accepted on 2026-11-28. Applies to version 3 and later. Revised on 2026-11-30: the translation service settings moved to the main window and `panel_service.py` was added, see the end of this document. Revised on 2026-12-01: token usage, the daily limit and the translation style also moved to the main window, and `panel_usage.py` and `panel_style.py` were added, see [ADR 0012](0012-settings-placement-and-main-window-height.md).

## Context

`src/azerlator/panel.py` had 1714 lines, and the single class `Panel` had about 130 methods that all read and wrote the same set of attributes. Version 3 still had to add multiple languages, translation history and token statistics, and all three required changes to the overlay. With the code concentrated in one file, the three features could not each change their own files.

## Decision

`Panel` is split into several classes, one file per class. This change only rearranges the structure and does not change behavior.

| File | Contents |
|---|---|
| `panel.py` | `Panel`: assembles the parts, switches pages, main loop, bottom status line, closing |
| `panel_text.py` | All interface text of the overlay |
| `panel_widgets.py` | Stateless widgets: labels, notes, headings, entry boxes, scrollable form, popup menu frame, `OutsidePressWatch` |
| `panel_saved_settings.py` | `SavedSettings`: reads the settings, saves the settings and the window position |
| `panel_jobs.py` | `TranslationJobs`: thread pool, model lookup, sending and collecting live translation and reply requests, rate limiting, failure logging. Does not depend on Tkinter |
| `panel_placement.py` | `Placement`: dragging and resizing, saving the position, showing or hiding along with the color block, keeping clear of the color block, hiding when a game window covers the overlay |
| `panel_header.py` | `Header`: the tab bar window, tabs, channel button, live translation switch, settings button |
| `panel_live_page.py` | `LivePage`: drawing the list of translations, reading position, scrollbar, text window and text backdrop window |
| `panel_reply_page.py` | `ReplyPage`: Chinese draft, English preview, copying and pasting |
| `panel_settings_page.py` | `SettingsPage`: the settings page, text backdrop menu, the “Open main window” button, version lines |
| `panel_service.py` | `ServiceControl`: saves the endpoint URL and the key, looks up models, selects or accepts a typed model, called by the main window; `ServiceView` is a read-only state for the main window to display. Does not depend on Tkinter |
| `panel_usage.py` | `UsageControl`: usage for the last 7 days, reading and saving the daily limit, called by the main window. Does not depend on Tkinter |
| `panel_style.py` | `StyleControl`: reads, saves and resets the translation style, called by the main window. Does not depend on Tkinter |
| `panel_channel_menu.py` | `ChannelMenu`: the channel menu |

### Dependency direction

- The parts may depend on `panel_state`, `panel_text`, `panel_widgets`, `panel_saved_settings` and `theme`. The two pages also depend on `panel_jobs`.
- The parts do not import each other. Where they have to work together, `Panel` passes in a callback at construction. For example, the list of translations has to be redrawn after the settings page clears the records, so `Panel` passes `LivePage.render` to `SettingsPage`.
- The only public entry point is `from azerlator.panel import Panel`.

### Interface text

All text the overlay shows to the player is in `panel_text.py`, and sentences with variables are written as `str.format` templates. The main window's text is already in `desktop_state.py`. The following text was not moved this time and is left for the multi-language task:

- The tab names. They are the enum values of `View` in `panel_state.py`.
- The text of the tray menu, in `tray.py`.
- The error messages in modules such as `api_errors`, `openai_client`, `game_paste` and `translation`.

Log text is not part of the interface and stays in the module that produces the log.

### Tests

`tests/test_panel.py` is split into `test_panel_*.py` along the same lines. The common `setUp`, the fake API and the helper methods shared by several files are in `PanelCase` in `tests/panel_case.py`. A helper method used by only one file is in that file's test class.

### Files that were not split

`desktop_window.py` and `tray.py` are not split this time. The main window's text and state logic are already in `desktop_state.py`, and half of `tray.py` is Win32 interface declarations. The remaining features of version 3 add nothing to what these two places display.

## Consequences

- Multiple languages only require changes to `panel_text.py` and `desktop_state.py`, plus the three places listed above.
- Saving the translation history hooks in where `panel_jobs.py` collects results, and displaying it means changing `panel_live_page.py` or adding a page.
- Reading the token statistics means changing `panel_jobs.py` and can be tested without creating a window; displaying them means changing `panel_settings_page.py`.
- The logs of `panel_jobs.py` and `panel_reply_page.py` are still recorded under the name `azerlator.panel`, so neither the names nor the contents in the log file change.

## Revision of 2026-11-30: translation service settings moved to the main window

The inputs for the endpoint URL, the API key and the translation model moved from the overlay's settings page to the main window. The reasons and the interface decisions are written in the design note for the translation service settings. Effects on the module split:

- The rules that used to be in `SettingsPage` (validating the endpoint URL, requiring the key to be entered again when the URL changes, resuming paused translation after a model is saved) moved to `ServiceControl` in `panel_service.py`. It depends only on `panel_jobs`, `panel_saved_settings`, `credentials` and `openai_client`, and can be tested without creating a window.
- `Panel` creates `ServiceControl` at construction and keeps it in `panel.service`. `__main__` hands it to the main window. The main window and the overlay are in the same process and the same thread and use the same `TranslationJobs`, so the overlay uses the new service and model as soon as the main window saves them.
- There are therefore two public entry points: `from azerlator.panel import Panel`, and `azerlator.panel_service`, which the main window's `desktop_service.py` imports.
- This section of the main window is `ServiceSection` in `desktop_service.py`, written the same way as `HistorySection` in `desktop_history.py`. It takes no callbacks; while the window is shown it reads `ServiceControl.view()` every 200 milliseconds and redraws only when the content has changed.
- Of the three former callbacks of `TranslationJobs` (model list accepted, model list changed, current model removed), only one remains, `on_service_changed`, which the overlay's settings page uses to update the service name in the privacy note.
- When the overlay needs the player to go to the main window, it calls `on_service_request`, passed in at construction, and `__main__` connects it to `DesktopWindow.show_service`.
- While the main window is shown, two things happen every 200 milliseconds: the “Translation service” section is kept in step with `ServiceControl.view()`; and when the overlay is showing and the keyboard focus is in the main window, the main window is temporarily kept on top, otherwise that is turned off.
- Tests: `tests/test_panel_service.py` tests the rules, and `tests/test_desktop_service.py` tests this section of the main window.

## Revision of 2026-12-01: usage, the daily limit and the translation style moved to the main window

The decision and the reasons are in [ADR 0012](0012-settings-placement-and-main-window-height.md). Effects on this document:

- The statement under “Consequences” above, “Reading the token statistics ... displaying them means changing `panel_settings_page.py`”, no longer holds. Usage is displayed by `desktop_usage.py` in the main window, and on the overlay side only `UsageControl` in `panel_usage.py` remains.
- The public entry points grow to four: `from azerlator.panel import Panel`, and `azerlator.panel_service`, `azerlator.panel_usage` and `azerlator.panel_style`, which the main window imports.
- When the overlay needs the player to go to the main window, there are three callbacks: `on_show_request` only opens the main window, `on_service_request` opens “Translation service” in the main window, and `on_usage_request` opens the daily limit in the main window.
- The statement in the previous section, “which the overlay's settings page uses to update the service name in the privacy note”, is unchanged.

