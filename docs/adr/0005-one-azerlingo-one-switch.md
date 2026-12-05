# ADR 0005: AzerLingo is one whole, and the game's AddOns list is its only switch

**Status** Confirmed on 2026-11-26. Applies to the interface text of version 2, the full-window redesign in step 5 and the automatic showing of the overlay in step 8. Supplements [ADR 0003](0003-color-blocks-and-auto-show.md). On 2026-11-27 the user changed the wording item and the related part of the “no way to close or quit” item; see “Revision of 2026-11-27” at the end of this document.

## Context

AzerLingo consists of two separate programs: the Lua addon in the game draws the color block, and the desktop program reads the color block and shows translations in the overlay. [ADR 0003](0003-color-blocks-and-auto-show.md) already decided that the desktop program detects the color block and shows the overlay automatically.

Several problems came up while discussing the full-window redesign:

- The documents and the interface mixed `插件` (“addon”), “AzerLingo” and `小窗` (“overlay”). Sometimes “AzerLingo” meant only the part in the game, sometimes the whole. The user pointed out that most players treat the color block and the overlay as the same thing and do not realize they are two programs.
- “Copy the addon enable command” on the settings page copied `/azerlingo pixels on`. That command came from the version 1 prototype that hid the color block, and the prototype was never merged into main. Once the addon on main is enabled, it starts drawing the color block at login and needs no command to turn it on.
- Once the overlay shows automatically with the color block, “Close the overlay” on the settings page loses its meaning: while the color block is still there, a closed overlay either reappears at once or no longer matches the state of the color block.
- Information can travel only from the game to the desktop program, and the desktop program cannot make the color block disappear. Even with a “Quit” button, only the overlay would quit and the color block would stay on the game screen, which is not what players expect.

## Options considered

| Option | Trade-off |
| --- | --- |
| Keep “Close the overlay” and distinguish hiding to the background from quitting the program (what the version 2 plan originally said) | Many entry points. A separate rule would be needed for when a hidden overlay reappears while the color block is still there. |
| Keep only “Quit AzerLingo” | “AzerLingo” in the button name would mean only the overlay while the color block stays, so the name would not match what it does. (Revised on 2026-11-27: the quit entries in the notification area and in the desktop main window read “Quit AzerLingo”; see the end of this document.) |
| Offer no way to close or quit, and make the game's AddOns list the only switch (chosen) | Players have only one switch to remember. Quitting the desktop program in the background has to wait for the tray icon of the packaging stage. |

## Decision

1. **Wording**: “AzerLingo” means the whole, including the color block in the game and the overlay on the desktop. The interface calls the part in the game the “color block” (`色块`) and the part on the desktop the “overlay” (`小窗`), not the “addon” (`插件`). The only exception is quoting a game menu name as it is, for example `选项 → 插件` (“Options → AddOns”). (Revised on 2026-11-27; see the end of this document.)
2. **The only switch**: AzerLingo in the game's AddOns list is the switch for all of AzerLingo. After it is ticked and the player enters the game, the color block appears and the overlay shows with it. After it is unticked and the UI is reloaded, the color block disappears and the overlay hides with it.
3. **No way to close or quit**: the overlay has no “Close the overlay” or “Quit” button. A player who does not want to see translations for a while pauses with the live translation switch in the title bar. (Added on 2026-11-27: the overlay still has no such buttons; the notification area and the desktop main window offer “Quit AzerLingo”; see the end of this document.)
4. **Transition**: until step 8 is finished, the overlay does not hide with the color block, so the existing “Close the overlay” stays for now and is deleted when step 8 implements automatic showing and hiding. The way to quit the desktop program in the background is left to the tray icon of the packaging stage; until then, closing the terminal that started `python -m azerlingo` quits it.
5. **Delete obsolete features**: delete the “Copy the addon enable command” button, the `Ctrl+Shift+P` shortcut and `CAPTURE_COMMAND`. The settings page instead explains in a few sentences what the color block is, how to turn it on and off, and why its size can be adjusted.

## Consequences

- Step 8 of the version 2 implementation plan was changed to delete “Close the overlay” and offer no replacement.
- The exact interface text is written in the design note for the WoW-style overlay interface.
- When step 7 writes the descriptions for the settings page in the game, it follows the same wording.

## Revision of 2026-11-27

While the tray icon and the desktop main window were being designed for version 3, the user saw the design drafts and changed the wording set in this document.

**New rules**

1. “AzerLingo” means the whole, including the main window on the desktop, the color block in the game and the overlay in the game. It can also mean the program running on the desktop, as in “Quit AzerLingo”, “Start AzerLingo when Windows starts” and “AzerLingo 0.3.0”.
2. The part in the game is called the “color block”, and the translation window on the game screen is called the “overlay”. Neither the color block nor the overlay may be called AzerLingo on its own.
3. “Desktop program” (`桌面程序`) does not appear in the interface. Where a contrast with the color block is needed, the interface says “this program” (`这个程序`).
4. “Addon” (`插件`) does not appear in the interface. Quoting game names as they are is the exception, for example the menu `选项 → 插件` and the game's AddOns list.
5. Explanatory documents may still use “addon” and “desktop program” for the two programs, to tell them apart.

**Quit entries**

The quit entries in the tray menu and in the desktop main window read “Quit AzerLingo”. It quits only the program running on the desktop, and the color block stays in the game. Next to the quit button in the main window it says: after quitting, the overlay no longer appears and the color block in the game is still shown; to turn the color block off, untick AzerLingo in the game's AddOns list and then reload the UI.

**The user's reasons**

- AzerLingo is one whole. “Desktop program” looks odd in the interface, and players do not know what it refers to.
- After quitting, translation as a whole stops working and the overlay no longer appears; only the color block is still drawn in the game. Saying so next to the quit entry keeps players from thinking that the color block disappears too. That misunderstanding is exactly what the earlier rejection of “Quit AzerLingo” was worried about.

**What does not change**

- AzerLingo in the game's AddOns list is still the switch for all of AzerLingo: the overlay shows and hides only with the color block, and the quit entries do not change that.
- The overlay still has no “Close the overlay” or “Quit” button.
- Neither the color block nor the overlay is called AzerLingo on its own.
