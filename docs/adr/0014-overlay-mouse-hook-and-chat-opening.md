# ADR 0014: The overlay's mouse hook and opening the game chat box

**Status** Implemented on 2026-12-07. Revises “Clicking the overlay does not activate it” in [ADR 0001](0001-windows-panel-and-chat-source.md) and decision 2 of [ADR 0006](0006-live-text-rendering-and-fonts.md).

## Context

The live translation page is transparent through Tk's color key. Pixels of the key color are also transparent to the mouse, and Windows hands the wheel turns and clicks that land on them to the game below. The dark backdrop behind the text lets the mouse through as well. Turning the wheel over the text therefore mostly zoomed the game camera, and the wheel only worked on the scrollbar and on the strokes of the glyphs.

Players want the overlay to behave like the game's own chat frame. That frame takes the wheel over its whole area and moves one line per notch. Ordinary clicks go through to the game world. A left click on a name or a channel tag calls `SendTell`, `SendBNetTell` or `OpenChat` and opens the matching input box.

## Options considered

| Mouse | Trade-off |
| --- | --- |
| A low-level mouse hook in a helper process (chosen) | Takes only the wheel over the text area and left clicks on names and channel tags. Everything else still reaches the game. Adds a process. |
| A low-level mouse hook on a thread of the main process | Tried and rejected. The Python callback has to wait for the interpreter lock; the measurements are below. |
| Let the whole text area take the mouse | Simple, but the game could no longer be clicked anywhere under the overlay. |

| Opening the input box | Trade-off |
| --- | --- |
| Paste and run a command of the color block (chosen) | The color block calls the game's own functions, so Battle.net whispers, numbered channels and text already in the box behave as in the game's chat frame, and the data format of the color block does not change. Simulates one more Enter, and the command stays in the input history. |
| Paste `/w name ` directly | Cannot do Battle.net whispers, needs a new data format for numbered channels, and the game only recognizes the whisper command when Space is pressed. |

## Decision

1. **Helper process.** The packaged program starts itself as `AzerLator.exe --mouse-helper`, and `packaging/launch.py` takes this path before it imports the main program. From source it is `python -m azerlator.mouse_helper`. The helper imports only the hook, the decision logic and the coordinate types. It does not import Tk, translation or capture code, does not hold the single-instance mutex and writes no files.
2. **When the hook is installed.** Only while the overlay is shown and on the live translation page. The process starts the first time it is needed; after that only the hook is installed and removed. When the program quits, it closes the helper first.
3. **Which events are taken.** Wheel turns over the text area, and a left press on a name or a clickable channel tag together with the release that follows. An event is taken only when the window under the mouse is the overlay or the game. `WindowFromPoint` decides this and skips the transparent parts of windows. The overlay's menus, programs on top of it and a browser seen through it after switching away from the game therefore get the mouse as usual, and an invisible topmost window does not get in the way. Events also pass when there are no messages, and a left press passes while the right button is held, because the game uses both buttons together for running.
4. **Channel.** The two processes use only inherited standard input and output pipes. The main process sends the text area, the clickable areas, and requests to install or remove the hook and to answer a check. The helper sends back only the wheel amounts it took, the row and kind that was clicked, its answers, and event counts with timings. Coordinates are neither sent back nor recorded. The log contains only counts and timings.
5. **The mouse keeps working when something fails.** However the main process ends, the pipe breaks, the helper exits and Windows removes its hook. After 3 seconds without a check from the main process, the helper lets new wheel turns and clicks pass. After 3 seconds without an answer, the main process ends the helper. Crashes and missing answers together allow at most 3 restarts, at least 2 seconds apart. After that the helper is not started again in this run, and the rest of the overlay is unaffected.
6. **Command.** `/azerlator open <session> <sequence> <check> <name|channel>`. The color block remembers the sender and channel of the last 512 messages of each kind of channel. When the session, sequence or check does not match, it only prints a line in the chat frame. The check is the Adler-32 of the sender's name as the color block reports it. The name itself is not used because the name of a Battle.net friend is an escape sequence of the form `|K…|k`, whose bars change when pasted. The input box closes after a command runs, so the color block opens the new one on the next frame. For guild messages that come from Discord, clicking the name opens no whisper, because a character with the same name in the game is someone else.
7. **Keys.** If the chat box contains text, Esc clears it. If it is closed, Enter opens it. Then Ctrl+V is pressed, the program waits until the color block reports that the chat box contains exactly this command, and Enter runs it. For this the color block reports one more value of the input state; the data format is unchanged. If the player happens to be typing and the text mixes with the command, Enter is not pressed. Before it starts, the program waits up to 1 second for the player to release the keyboard, so that movement keys do not type into the chat box. Before every key it checks that the game is in the foreground and no modifier key is held. Nothing is pressed while another input box is active or the state cannot be read. The result is an open input box; no message is sent.
8. **Clipboard.** Text on the clipboard is saved before pasting and put back once the color block reports the command in the chat box. Anything copied in the meantime is left alone. If the command is not reported within 1 second, nothing is put back and the command stays on the clipboard. A frozen game handles Ctrl+V only when it recovers, however late that is, and then pastes whatever the clipboard holds; the old text, perhaps a password, must not be it. Other text in the chat box does not prove that Ctrl+V was handled, because the player may have typed it before. The command is kept out of the Windows clipboard history. Only text is saved: if the clipboard held an image or files, it is empty after a click on a name.
9. **One shared switch.** Clicking names and pasting after “Copy English” both simulate key presses, so they share “Operate the game chat box automatically” on the reply page, which is off by default. The setting is now `automate_game_chat` and the old field is not read, so the switch is off after an upgrade. While it is off, clicking a name presses no key and only says where the switch is.
10. **Version.** The command is sent only when the color block reports a version at least as high as the program's. Otherwise the overlay asks the player to update the color block.
11. **Text can no longer be selected.** Dragging only worked on the strokes before, and because the overlay has no keyboard focus, selected text could not be copied.
12. **The text has a window of its own.** The strokes are not the key color, so in the overlay's main window they stopped the mouse: Windows asked Tk for the cursor, which answered with the I-beam of a text field, and presses on a stroke never reached the game. The text is therefore drawn in a separate color-key window with `WS_EX_TRANSPARENT`, directly below the overlay's main window, whose text area is empty. The whole text area now belongs to the window below, so the game chooses its own cursor and gets every press that the hook does not take. The scrollbar, the status line and its buttons stay in the main window. To keep the order of the windows, only the text window and the backdrop are moved. Moving the main window would report a change that asks for the order again, and a hidden input method window in between would turn that into an endless loop. Without the helper process the text scrolls only with the scrollbar. Where another program lies below the text, that program chooses the cursor. Showing a copy of the game's cursor was not needed, and no Blizzard image is used.
13. **Names of Battle.net friends.** The chat event only holds the code `|K…|k`. The color block looks up the account with `C_BattleNet.GetAccountInfoByID` and reports the part of the BattleTag before `#`, never the number. The code stays inside the color block and is what opens the whisper, so two friends with the same name are told apart by the sequence number. When the tag cannot be read, the code is reported as before and the program shows “Battle.net friend” instead, also for older color blocks and older history records. The data format is unchanged. The name is neither logged nor sent to a translation service.
14. **The resize corner has a window of its own.** On the live translation page only the three thin lines of the resize grip are not the key color, so only they could be grabbed. A black window of 26 by 26 pixels with an opacity of 1/255, the lowest that still gets the mouse, now lies in the bottom right corner below the overlay's other windows. It darkens the game picture by at most one step out of 255. Because it lies below the main window, the scrollbar, the status line and its buttons stay reachable, and messages never extend over it. It takes drags and shows the resize cursor, and it scrolls the messages itself because the helper does not take wheel turns over it. It does not activate on a click, and it is hidden on the other pages and together with the overlay. It is placed only when the overlay moves, changes size, appears, hides or changes pages. The cost is that this corner can no longer be clicked through to the game.

## Measurements

The load runs in the main process: one thread parses JSON without pause, one thread checks for the color block every 20 milliseconds, and Tk redraws 80 lines every 140 milliseconds. Another process moves the mouse with `SendInput` and times each call. The table shows the time added by the hook compared with no hook. The limits are 1 millisecond at p99 and 15 milliseconds at most.

| Place of the hook | p99 | Longest |
| --- | --- | --- |
| Thread of the main process, 60 seconds | 394 ms | 1049 ms |
| Thread of the main process, repeated for 15 seconds | 78 ms | 128 ms |
| Helper process, 60 seconds | 0.08 ms | 0 |
| Helper process, another 60 seconds | 0 | 0.2 ms |

`tools/mouse_hook_probe.py` repeats the measurement.

## Security

- A low-level mouse hook sees the mouse events of the whole computer, and security software may warn about it. The helper does not read the keyboard, does not use the network, writes no files and does not pass events it did not take to the main process.
- The helper runs with the normal rights of the current user and injects no code into the game or any other process.
- The pipes have no name, so other programs cannot connect to them.
- The risk of simulated key presses is the same as for automatic pasting: Blizzard may treat it as automation.

## Consequences

- Once the overlay has been shown, Task Manager lists two AzerLator processes.
- Every click on a name leaves a command in the input history of the game.
- When the command is not seen in the chat box, the text that was on the clipboard is lost, and the overlay says so. If the Windows clipboard history is on, it can usually still be picked there.
- If the player copies something while the game is frozen, the game pastes that when it recovers. Preventing this would mean overwriting what the player just copied. The overlay therefore asks the player to wait until the game responds before copying again.
- If the player types at the moment of pasting, the typed characters and the command stay in the chat box and the player has to clear them.
- When only the program has been updated and not the color block, clicking a name first asks for the color block to be updated.
