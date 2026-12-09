# AzerLator user guide

**English** | [简体中文](user-guide.zh-Hans.md) | [繁體中文](user-guide.zh-Hant.md) | [日本語](user-guide.ja.md)

This guide supplements the [README](../README.md) and covers each feature in detail. The README explains what AzerLator is and how to download it and get started, so read the README first. The steps for verifying the checksum and the privacy details are in this guide.

## Install

Download the installer from the [Releases page](../../../releases) of this project. The file is named like `AzerLator-<version>-setup.exe`, for example `AzerLator-0.7.0-setup.exe`. To check that the installer is intact, verify the SHA256 checksum as described under “Download and verify the checksum” below before you run it.

### Download and verify the checksum

1. Open the [Releases page](../../../releases) of this project and download `AzerLator-<version>-setup.exe` and `SHA256SUMS.txt` of the latest version. The installers on the Releases page are built by GitHub Actions from the source code in this repository.
2. Open PowerShell and run this command, replacing `<file>` with the full path of the installer:

   ```powershell
   Get-FileHash <file> -Algorithm SHA256
   ```

3. The value in the `Hash` column must match the SHA256 checksum in `SHA256SUMS.txt` (upper and lower case do not matter). If it does not match, do not run the file. Delete it and open an issue.

The installer is not code signed. Windows SmartScreen may show "Windows protected your PC", and antivirus software may block it. Only if the checksum matches, click "More info → Run anyway", and allow this one file only. Do not turn off your antivirus software to run it.

### Run the installer

1. Double-click the installer. Windows SmartScreen may block it and show “Windows protected your PC”. Click “More info → Run anyway” only if the result in “Download and verify the checksum” matches. Do the same when antivirus software blocks it: allow it only if the checksum matches, and allow this one file only. Do not turn off your antivirus software to run it.
2. The installer first asks you to choose a language: English, 简体中文, 繁體中文 or 日本語. The one that matches the Windows display language is selected by default. The setup wizard and, later, the uninstaller use the language you choose here, and so does the interface the first time AzerLator starts after installation.
3. Installation needs no administrator rights and shows no elevation prompt. The program is always installed to `%LOCALAPPDATA%\Programs\AzerLator`, and the setup wizard has no page for choosing a location. The installer creates a shortcut in the Start menu. A desktop shortcut is optional and not checked by default.
4. The last page of the installer has an option that is checked by default, “Launch AzerLator and install the color block in the game”. If you leave it checked, AzerLator starts, looks for the World of Warcraft installation by itself and copies the color block into the game.
5. If the game is running, the color block takes effect only after you type `/reload` in the game chat box.

To upgrade, just run the new installer. Your settings and API key are kept.

### Game folder not found

If “Color block in the game” in the main window shows “Not found”, click “Choose game folder…” and select the World of Warcraft installation folder, which is usually named World of Warcraft. AzerLator supports only the game version installed in the `_forever_` folder, so the folder you choose must contain `_forever_\Wow.exe`. Folders on network locations are not accepted. If you left the option on the installer's last page checked and AzerLator still shows “Not found” after it starts, the color block is installed as soon as you have chosen the folder. At other times, after you choose a folder with “Choose game folder…” or “Change…”, AzerLator compares the files in the game folder: click “Install color block” if it is not installed yet, click “Update color block” if the version differs, and do nothing more if the files already match. To switch to another game folder later, click “Change…” next to the game folder.

### Game folder not writable

If the main window says there is no permission to write to the game folder, AzerLator does not ask for administrator rights. Copy the files by hand:

1. Click “Open color block folder” and “Open the game’s AddOns folder” in the main window to open the two folders.
2. Drag the AzerLator folder from the first folder into the AddOns folder.
3. When Windows asks for permission, click “Continue”.
4. Go back to the main window and click “Check again”.

If the game is running, type `/reload` after copying.

## Quit and uninstall

### Quit

Clicking the “×” in the top right corner of the main window only hides the main window in the notification area. AzerLator keeps running, and the overlay appears as usual when you enter the game. To quit, click “Quit AzerLator” in the tray icon's right-click menu or at the bottom of the main window.

After you quit, the overlay no longer appears, but the color block in the game is still shown. To turn the color block off, untick AzerLator in the game's AddOns list, then type `/reload`.

### Uninstall

1. Find AzerLator under “Settings → Apps” and uninstall it. The uninstaller first makes a running AzerLator quit.
2. The uninstaller asks whether to delete the settings, the API key, the log, the translation history and the usage statistics as well. Neither of the two options is selected in advance, and you must pick one to continue. If you choose to keep them, these files stay in `%LOCALAPPDATA%\AzerLator`.
3. Uninstalling removes the startup entry, deletes the color block files that AzerLator itself copied into the game folder, and then deletes the program files, the shortcuts and the uninstall registration. Files in the install directory that do not belong to AzerLator are not deleted.

The last page of the uninstaller lists several locations and says which have been deleted and which you need to deal with yourself:

- Deleted by the uninstaller: the color block files in `_forever_\Interface\AddOns\AzerLator` in the game folder.
- Not deleted, for you to deal with: the file named `AzerLator.lua` under the `WTF` folder in the game folder, which holds the size and position settings of the color block.
- If the game is running, type `/reload` in the chat box to make the color block disappear.
- When you no longer use AzerLator, delete this API key in the console of the translation API provider.

## Start with Windows

Starting with Windows is off by default, and the installer has no option for it. To turn it on, switch on “Start AzerLator when Windows starts” in the main window. When it is on, only the tray icon appears at startup and the main window is not opened. Switch it off to cancel.

You can also see this entry under “Startup apps” in Task Manager and disable it there.

## Language

“Language” in the main window has two settings:

- **Interface language**: 简体中文, 繁體中文, 日本語, English. A change takes effect after you restart AzerLator. Players who use another language should choose English.
- **Translation language**: 简体中文, 繁體中文, 日本語, 한국어, Español, Português (Brasil). Chat is translated into the language you choose here, whatever language it was written in. Messages already in that language are shown unchanged. AzerLator first checks on your computer: messages it is sure about are shown right away and are not sent for translation on their own, and the rest are sent as before. With OpenAI, a message shown this way may still be sent as an earlier message along with later ones from the same channel. You also write your drafts on the “Reply” page in this language, and term explanations are written in it too. A change applies from the next message on, and the font of the live translation text changes after a restart.

The first time AzerLator starts after being installed with the installer, the interface language is the language chosen during installation, and the translation language is the same one. If English was chosen during installation, the translation language is picked by the rule below. If language settings already exist, the language chosen during installation does not overwrite them. Both settings can be changed here afterwards.

Without the installer (when running from source), both settings are chosen from the Windows display language: on a Korean, Spanish or Portuguese Windows, AzerLator uses the English interface and the matching translation language, and for other languages not in the lists above it uses the English interface and Simplified Chinese translations. When upgrading from an older version, both stay Simplified Chinese.

Simplified Chinese and Traditional Chinese count as the same language for each other: when the translation language is Simplified Chinese, messages in Traditional Chinese are no longer translated, and the other way round.

The interface text, the Simplified Chinese, Traditional Chinese and Japanese translations, and the English written on the reply page are checked by the author. **The Korean, Spanish and Portuguese translations, including the local abbreviation dictionary's entries for these three languages, have not been checked by anyone who speaks them.** If you find something wrong, you are welcome to report it.

The color block's settings page inside the game also comes in four languages, Simplified Chinese, Traditional Chinese, Japanese and English. It follows the interface language chosen in the main window, not the language of the WoW client. AzerLator writes the chosen language to `Language.lua` in the color block folder inside the game folder. If the game is running when you change the interface language, the settings page switches language only after you type `/reload` in the game. A color block dragged in with the manual steps above comes with a `Language.lua` that names no language, and the settings page is then shown in the client's language.

When you dictate a draft with Win + H, the language recognized is the current Windows input language. Switch the input language to the one you are going to speak first.

## Start live translation

1. Start AzerLator from the Start menu. If you left the option on the installer's last page checked, it is already running. The main window shows the running status and the installation state of the color block. After you close the main window, AzerLator keeps running in the notification area. The overlay is not shown while you are not in the game, and it does not take the keyboard away from the current window.
2. In the game, make sure AzerLator is ticked in the AddOns list. After you enter the game, a color block with a dark gold border appears in the bottom left corner of the screen. It is the channel through which the game passes chat to the overlay. Once the overlay detects the color block, it shows up by itself at its last position without taking the game out of the foreground. When there are no new messages the color block is only its bottom row, and it grows upward when messages arrive.
3. On first use, choose one under “Translation service” in the main window. For OpenAI, click “Enter API key…” there, save your API key and choose a model. OpenAI is then selected by itself. See “Translation service” below. Each time you start AzerLator, click “Paused” in the overlay's title bar to turn on live translation, or click the gear in the top right corner and tick “On” in the settings. After that, when the overlay hides and reappears, the live translation switch, the channel selection and the translations all stay as they were.

## When the overlay shows and hides

- The AddOns list in the game is the only switch: tick AzerLator and the color block appears, and the overlay shows up with it. Untick AzerLator in the AddOns list and reload the UI, and the color block disappears and the overlay hides about 1 second later.
- When WoW is in the foreground and the color block cannot be read for 1 second in a row, the overlay hides. Loading screens, cutscenes, hiding the interface with `Alt+Z`, minimizing the game and quitting it all count. The overlay shows again when the color block is back.
- When WoW is not in the foreground, the overlay stays as it is, for example while you write a draft in the overlay or switch to another program. While you work in the overlay or the main window, AzerLator reads the color block and translates as usual as long as the color block on the game screen is not covered. When you switch to another program it stops reading, and after you return to the game it translates the messages the color block still holds.
- Dragging the overlay across the color block does not hide it. The overlay and the channel menu keep clear of the color block areas in the two bottom corners by themselves. If the overlay covers the color block when you release the mouse, it moves to just above the color block.
- When a game window such as a vendor, the bank, the bags, the character window or the map overlaps the overlay, the whole overlay hides and comes back after you close that window. Meanwhile the color block is read as usual and live translation is not interrupted. If you do not want this, untick “Hide the overlay when a game window covers it” in the “Color block in the game” group of the settings. Tooltips do not count as game windows. The tab buttons at the bottom of windows such as the auction house, the character window and a vendor count as part of the window.
- When the color block in the game is an old version, the overlay shows and says “The color block in the game is an old version. Update it in the AzerLator window” at the bottom, and does not translate. Go to the main window and click “Update color block”. See “Updating the color block” below. When the color block is newer than this program, the message is “The color block in the game is newer than this program. Run the latest AzerLator installer”, and again nothing is translated.
- The “Version” group at the very bottom of the settings page has two lines: “AzerLator 0.7.0” is the version of this program, and “Color block in the game 0.7.0” is the version of the color block the game has actually loaded. Until the color block has been read, the color block line shows “not detected”.
- Only one AzerLator runs at a time. If you start it from the Start menu again, the AzerLator that is already running shows its main window and the newly started one quits by itself.
- For quitting AzerLator, see “Quit and uninstall” above. The overlay offers no way to close just the overlay.

Move the overlay with the drag area at the top, and drag the bottom right corner to resize it. All three pages can be scrolled with the mouse wheel or the scrollbar on the right. On the live translation page the wheel works anywhere over the text area, one line per notch, and other clicks still go through to the game. “Reply” offers preview, editing and copying. See the next section. The overlay remembers its last position and size and opens in the same place next time. After a monitor is unplugged or the scaling changes, the overlay moves back onto the screen.

If the text is too small for you, choose “Large” under “Text size”, below “Text backdrop” on the settings page. It takes effect right away. “Large” enlarges only the channel, name and translation. The original text and term explanations keep their size.

Left-click a name in the live translation and the game opens the input box for a whisper to that player. Click the channel tag of Party, Raid, Instance, Guild, Officer, General, Trade, custom channel or Community messages and the input box for that channel opens. For guild messages that come from Discord, clicking the name opens no whisper. For this, first turn on the switch described in the next section.

While the overlay shows the live translation, AzerLator uses a helper process to receive wheel turns and clicks, so Task Manager lists two AzerLator processes. The helper does not record the position of the mouse and does not read the keyboard.

Live translation follows the chat tab currently selected in the game. With the General tab open, it can translate the player chat shown in that tab: Say, Yell, Party, Raid, Instance, Guild, Community and the numbered channels. NPC lines, system messages and the fixed emote text generated by the game are shown by the client. Character and Battle.net whispers are off by default and can be turned on in “Settings”. Messages you send in the game are shown too, as the original text only, without translation. Whispers you send are shown as “To” and the recipient's name, and also need whispers to be turned on first. Battle.net friends are shown with the name from their BattleTag, without the number. If the game does not give out that name, “Battle.net friend” is shown. Once live translation is on, the text of chat messages that qualify is submitted to the translation service chosen for that channel. With OpenAI, any available earlier messages from the same channel are submitted too, except for Battle.net whispers and Community chat.

OpenAI gets at most three requests at the same time, live translation and the English reply preview together. Microsoft and Google each get one at a time, at least 1 second apart. When channels use different services, the services do not wait for each other. See “Translation service” below. When a later message finishes translating first, its translation is filled in at the position of its original message. While you are reading history, your reading position stays where it is, and when you are at the bottom, the newest messages keep being shown. When the translation API answers with a rate limit, the overlay holds back new requests and retries them later in their original order.

## Write a reply in English and paste it into the game

1. On the “Reply” page, type a draft in the translation language and click “Preview English”. The English box contains only English and shows no term explanations. If you are not satisfied, you can edit the text right in the English box. Previewing again overwrites your edits.
2. Click “Copy English”. The overlay puts the English text (with line breaks merged into spaces) on the clipboard. If the switch described below is on, it also switches back to WoW, opens the chat box and pastes.
3. Check the text, then press Enter yourself to send it. The program never sends for you.

The rules in detail:

- When the chat box is not open, the program presses Enter once to open it, waits until the color block reports that the chat box is open and empty, and then presses Ctrl+V once.
- When the chat box is already open and empty (for example because you typed `/2 ` first to select the Trade channel), it does not press Enter and pastes directly.
- When the chat box already contains text, or another input box (such as the auction house search box) is being typed in, it presses no key and only tells you that the English text has been copied.
- When the English text is longer than 255 characters, it only copies and does not switch back to the game. It also only copies, and tells you which keys to press next, when the game window cannot be found, the game cannot be brought to the foreground, the color block in the game is not compatible with this program, or the input state cannot be read.
- Each click on “Copy English” presses Enter at most once and Ctrl+V at most once. The English text on the clipboard stays unchanged afterwards, so you can switch channels and paste it once more.
- Below the “Copy English” button is the switch “Operate the game chat box automatically”, which is off by default. It covers two things: pasting after “Copy English”, and opening the game chat box by clicking a name or channel in the live translation. When it is off, “Copy English” only copies and shows a hint, and you press Enter and Ctrl+V yourself after returning to the game. The automatic opening of the chat box and pasting in steps 2 to 3 above happen only after you turn this switch on. After an upgrade this switch always starts off, and the earlier setting is not carried over.
- When you click a name or channel, the program pastes and runs a color block command, and the color block opens the chat box. Each click presses Esc, Enter, Ctrl+V and Enter at most once each and sends no message. Half-written text in the chat box is cleared, just as when you click a name in the game's chat. After clicking, wait for the input box to open before you type. One `/azerlator open …` entry stays in the input history of the game. Text that was on the clipboard is put back without formatting; an image or files are not. If the command does not appear in the chat box within 1 second, for example because the game is frozen, nothing is put back and the command stays on the clipboard. This way a frozen game cannot paste your old text into the chat box later. Do not copy anything private until the game responds again, because the game would paste that.
- Risk: Blizzard's terms of use forbid automated control of the game. Both features run once, only after you click. They send no message and do not repeat. But there is no official statement on whether simulated key presses are treated as a violation. If you are worried, turn the switch above off.
- This feature depends on the color block reporting the state of the input box, so the color block and AzerLator must be updated together. See “Updating the color block”.

## The color block in the game

By default the color block sits in the bottom left corner of the screen, 8 pixels from the edges. The dark gold border grows and shrinks with the color block: when there are no new messages it encloses only the bottom one to three rows, it grows upward when messages arrive, and it shrinks back when the messages expire. The width of the color block is determined by the width of the screen. See “The width of the color block” below. You can adjust the color block in the game under Options → AddOns → AzerLator, or type `/azerlator` in the chat box to open this settings page directly:

- “Color block size”: Small, Medium or Large, Medium by default. The color block keeps only the messages of the most recent period. The smaller it is, the less noticeable, but the easier it is to miss messages when the overlay cannot read them in time.

  | Size | Kept for | Limit of the message part | Frame on a wide enough screen (width × maximum height when full) | Frame on a screen that is not wide enough |
  | --- | ---: | ---: | ---: | ---: |
  | Small | 10 seconds | 512 bytes | 198 × 40 pixels | 70 × 108 pixels |
  | Medium | 30 seconds | 1024 bytes | 198 × 70 pixels | 102 × 132 pixels |
  | Large | 60 seconds | 2048 bytes | 198 × 126 pixels | Not available, shown as Medium |

  When you switch to another program, AzerLator stops reading the color block, and messages from that time can be translated afterwards only while they are still kept. While you write a reply in the overlay, reading continues as usual and the time messages are kept does not matter.
- “Color block position”: Bottom right or Bottom left, Bottom left by default. For players who had an older version of the color block installed, the color block stays in its former corner and can be changed here.

Changes are applied to the color block at once, and the settings are kept after the UI is reloaded.

### The width of the color block

The color block picks its shape from the width of the screen. Players do not set it:

- On a wide enough screen (for example 2560×1440 or 3840×2160), the color block is 96 squares wide, its frame is 198 pixels wide, and all three sizes, Small, Medium and Large, can be used.
- On a screen that is not wide enough (for example 1920×1080), the action bar reaches all the way to the bottom left corner. The color block becomes narrower and fits into the free space to the left of the action bar: the frame is 70 pixels wide for Small and 102 pixels wide for Medium. Large does not fit, and the “Large” option on the settings page is shown as “Large (as Medium)”. Players who chose “Large” actually get Medium. The setting still remembers “Large” and is restored by itself after a switch to a wide enough screen.
- Whether the screen is wide enough depends on how many interface units wide it is, which both the resolution and the UI scale affect. After you switch the resolution or adjust the UI scale, the shape of the color block changes with it.

At 1080p, Medium when full sits right against the border of the first action bar button (4.8 pixels from the button itself, with the artwork of the button's border reaching exactly to the side of the color block's frame), is at least 16 pixels from the chat input box, and covers the page arrows at the left of the action bar. Small covers none of the game's own interface. In the bottom right corner the color block uses the same narrow shape and does not cover the bag bar. On a wide enough screen, the color block in the bottom left corner lies below the chat input box: the bottom edge of the input box is 166 pixels (1440p) to 200 pixels (4K) from the bottom edge of the screen, and the top edge of the color block reaches at most 134 pixels when Large is full. In the bottom right corner, Large when full covers the lower edge of the tooltip. The color block is drawn on top of the tooltip so that the overlay can always read it.

These positions are calculated from measurements taken with the client's built-in “Modern” interface layout and with UI scaling not turned on. If you have moved the action bar or the chat box in Edit Mode, or replaced the action bar with another interface addon, the color block does not adjust to that. If it covers something, please switch to the other corner. The narrow shape has been looked at in practice in windowed mode at 1920×1080.

The color block also reports the positions of open game windows such as a vendor, the bags and the map, so that later versions can tell whether these windows cover the overlay. Whether a channel is an official channel is marked by the color block as well, and the log uses this to decide whether to write the channel's full name or “custom channel”.

### Updating the color block

In versions that change the color block format, the color block and AzerLator must be upgraded together. The color block format of version 3 (`0.3.0`) is `AZL4`, which is not compatible with version 2. The version in which the width of the color block follows the screen (`0.5.0`) changed the format to `AZL5`, which is not compatible with `0.4.1` and earlier versions:

1. Run the new installer. The version 2 program cannot read the new color block and shows no message at all, so upgrade AzerLator first. The `0.4.1` program, on meeting an `AZL5` color block, tells you to run the new installer, with one exception: when the screen is not wide enough and the color block is in the bottom right corner, it cannot read the color block, the overlay does not appear, and there is no message either.
2. If you leave the option on the installer's last page checked, AzerLator installs the new color block by itself after installation. If that does not happen, click “Update color block” in the main window. If the game folder is not writable, copy the files by hand as described in “Game folder not writable” above.
3. Type `/reload` in the game. If the color block appears in a bottom corner of the screen, it worked.

When AzerLator reads a color block in an old format, it concludes that an old version is installed in the game, shows the overlay with a message telling you to update the color block, and does not translate the messages in it. When it reads a color block format newer than its own, it tells you to run the new installer. The rules for version numbers are in [ADR 0007](adr/0007-version-numbers-and-protocol-marker.md).

## Translation service

Choose one under “Translation service” in the main window. One click applies and saves the choice. This is the default service: every channel uses it unless you set another one for that channel. If live translation is on, it continues with the new service. OpenAI can be chosen only after an API key has been saved and a model chosen. If the new service cannot be used, the overlay shows the reason, and translation continues once the service is ready. Until you choose, AzerLator connects to no translation service. If you upgraded from an earlier version and had saved an API key, AzerLator keeps using OpenAI.

### A service for each channel

Trade chat is busy and often not worth paying for. You can keep OpenAI as the default and let only Trade use Microsoft, for example. Click “Set by channel…” under “Translation service”. A window lists all channels, each with a drop-down list. A change applies and is saved at once.

- “Default” follows the default service, also when you change it later. A channel with its own service keeps it.
- The other numbered channels, such as LookingForGroup, World and channels created by players, are set by name. A name appears in the list after someone has spoken in that channel. New channels use the default service. `LocalDefense - Westfall` and `LocalDefense - Elwynn Forest` count as one channel.
- Character and Battle.net whispers share one line. Whether whispers are translated is still set in the overlay.
- OpenAI is missing from the lists until an API key has been saved and a model chosen.
- English replies always use the default service.
- When one service stops, only its channels stop. The others go on, and the title bar still says “On”. The bottom of the overlay shows the reason, one service at a time: “(1/2)” means that two have stopped. “Retry” and the other buttons act on the service shown. “×” hides the notice without starting the service again. It comes back when you turn live translation off and on again or tick another channel that uses this service. It also goes away when you untick all channels that use the service.
- Messages of a stopped channel are not shown. After the service starts again, translation continues with new messages.

### Microsoft Translator and Google Translate

- Free, with no account and no API key. AzerLator uses them through non-public endpoints, which may stop working or be limited at any time.
- Each request holds only the current chat message or your reply draft. The company may keep the text.
- Before sending, game shorthand with a clear meaning, such as `LF1M` or `oom`, is spelled out in English, which makes the translation easier to understand. The original shown in the overlay stays the same.
- Requests go out one at a time, at least 1 second apart. When chat is busy, whispers, party, guild and similar channels are translated first. A message from General, Trade or another numbered channel that has waited 15 seconds is shown as the original text only.
- Messages made up only of numbers and symbols are not sent and are shown as they are. When the connection breaks, a request times out or the company's server fails, that message is also shown as the original text only.
- Translation styles and term explanations are not supported. Explanations from the built-in abbreviation dictionary are still shown. A reply draft can have up to 1000 characters.
- When the company refuses a request or the endpoint has changed, the channels that use it pause and the overlay shows “Retry” and “Open main window”. AzerLator does not retry or switch services on its own. Click “Retry” after a while, or choose another translation service.

### OpenAI or compatible endpoint

The endpoint URL, the API key and the translation model are set under “Translation service” in the main window. When the default is Microsoft or Google, or nothing has been chosen yet, click “Enter API key…” to open these fields. Once the key and the model are saved, the button says “Change API key or model…”. Once filled in, these three are rarely changed in the game, so they are not in the overlay. When the endpoint URL is left empty, OpenAI's official address `https://api.openai.com/v1` is used. After filling them in, click “Save and refresh models”. AzerLator queries the model list at the current address, and the “Translation model” drop-down list shows all the models the API returns. A model takes effect as soon as you select it, and an overlay that is being shown does not need a restart. While the models are being loaded, only the channels that use OpenAI wait. After a problem such as a rejected key, translation continues by itself once it is fixed.

- The “API key” field does not show the saved key. The gray text in the field says whether a key has been saved. To replace the key, type the new one. Leaving the field empty means the saved key stays in use. The field is cleared after you click “Save and refresh models”, and also when the main window is closed.
- When there is no key or no model has been chosen, the overlay explains the reason in one line at the bottom and shows the “Set up in main window” button. Clicking this button opens the main window, which sends the game to the background. When the translation service cannot be reached, the button is “Retry”. The “More settings” group on the overlay's settings page has only the “Open main window” button.
- The main window is at most 760 pixels high (measured at 100% scaling) and somewhat shorter than the work area of the screen. When the content is taller than the window, scroll with the mouse wheel or the scrollbar on the right. While there is more content below, a hint with “▼” runs along the bottom edge of the window. Click it to go down one page. The hint disappears once you have scrolled to the very bottom. Turning the mouse wheel while the pointer rests on a drop-down list only scrolls the window and does not change the selected item.
- The overlay always stays on top of other windows. When you click or type in the main window while the overlay is being shown, the main window temporarily moves above the overlay, and the original order is restored after you return to the game.

To use another provider, enter the OpenAI-compatible address the provider gives you and that provider's API key, for example DeepSeek's `https://api.deepseek.com/v1`. AzerLator appends `/models` and `/chat/completions` to the address as entered and does not add `/v1` by itself. Enter the address as the provider's documentation says. A trailing `/` is removed automatically. Only `https://` addresses are accepted. For an API running on this computer you can use `http://localhost`, `http://127.0.0.1` or `http://[::1]`.

- Only one API key is stored. When you change the endpoint URL you must enter the key for the new address at the same time. Otherwise AzerLator sends no request, so that the old key is not sent to the new address. The new address and key are saved only after the query succeeds, and the key is still stored encrypted with Windows DPAPI.
- The official address uses the Responses API with strict structured output. Other addresses use Chat Completions and require the API to return a JSON object. What comes back is shown only after it passes local validation, and it is also recognized when the model wraps the JSON in a Markdown code fence. Term explanations may be empty.
- When the API offers no model list, you can type directly into “Translation model”. Type the model name, then press Enter or click elsewhere to save it.
- The privacy note and error messages name the current API, for example “Chat messages and earlier messages from the same channel are sent to api.deepseek.com.” Once live translation is on, chat messages and earlier messages from the same channel are sent to this service.
- AzerLator is not adapted to any provider in particular and does not guarantee the translation quality or the latency of individual providers.

## Translation style and token usage

These two are in the main window as well, below “Translation service”. They are rarely changed in the game, so the overlay's settings page no longer shows them. The “More settings” group on the overlay's settings page has the “Open main window” button. After you save in the main window, an overlay that is being shown uses the new settings at once and does not need a restart.

- “Translation style” is an input box that holds a few lines of text. Describe the tone and the way of writing you want in your own words and click “Save style”. It takes effect from the next request. Both live translation and writing replies in English include it. Click “Reset to default” to clear it. Text you have not saved stays in the box after the main window is closed and is lost when you quit AzerLator. While the keyboard is in this input box, the mouse wheel first scrolls the text in the box and scrolls the window once the text has reached its end.
- “Token usage” shows, for each of the last 7 days, the number of requests, the input and output token counts, and the number of requests for which the API returned no usage. Microsoft and Google do not count toward usage or the daily limit. It counts only the translation requests sent from this computer and shows no cost. While the main window is open, the table is updated as new requests are made.
- For “Daily limit (tokens)”, enter a whole number and click “Save limit”. Once input and output together reach the limit for the day, live translation pauses and resumes by itself the next day. Writing replies in English is not limited. Leaving the field empty means no limit. Requests for which the API returns no usage cannot be counted toward the limit.
- When the limit is reached, the switch in the overlay's title bar shows “Paused”, the reason is given at the bottom, and the “Adjust in main window” button is shown. Clicking this button opens the main window and puts the keyboard into the daily limit field. After you raise or remove the limit, live translation resumes at once.
- When the settings cannot be saved, the main window shows “Could not save the setting.” in red below this section, and at the same time the overlay shows “Could not save the settings.” at the bottom.

## Game sound while you type in the overlay

When you click tabs, the gear, checkboxes and drop-down lists, the game stays in the foreground, and neither the sound nor live translation is interrupted. When you type in the draft box, the overlay has to take the keyboard and the game goes to the background. The same happens when you open the main window, for example to change the translation style or the daily limit:

- The game decides by its own settings whether to mute. If you want to keep the sound while typing, turn on the option for playing sound in the background under System → Audio in the game. In the English client this option is called `Sound in Background`, and the corresponding CVar is `Sound_EnableSoundWhenGameIsInBG`. Its name in the Simplified Chinese client has not been checked yet. You can also turn it on by typing `/console Sound_EnableSoundWhenGameIsInBG 1` in the game chat box.
- While you type, AzerLator reads the color block as usual and new messages are translated as usual. The game may lower its frame rate in the background, so translations appear a little later. While you type, the overlay does not hide even if a game window overlaps it.
- Neither the overlay nor the color block in the game changes this game setting for the player.

## Translation history

AzerLator can save translations on this computer so that you can still look at them when you open it again after quitting. This feature is off by default. Saving starts only after you turn on “Save translation history” under “Translation history” in the main window.

- What is saved is the time, the channel, the player name, the original text and the translation, as well as the drafts and the English translations from “Reply”. Messages you send yourself are saved too. Whispers are not saved by default, only after you turn on “Include whispers in the history”.
- The history is stored in `%LOCALAPPDATA%\AzerLator\history`, one file per day, encrypted with Windows data protection (DPAPI), and only the current Windows account can read it. After you move to another computer or reinstall Windows, the old history cannot be read. The history is never uploaded and never written to the log.
- You can keep it for 7 days, 30 days or 90 days. Records past that time are deleted automatically.
- “View history” opens the history window, where you browse day by day.
- “Export…” saves all the history within the time it is kept as a CSV spreadsheet file that can be opened with Excel or WPS. The exported file is not encrypted and contains other players' chat, so please do not publish or forward it carelessly. Neither clearing the history nor uninstalling deletes files you have already exported.
- “Clear history” deletes all the history saved on this computer. It cannot be recovered. After you click, you are asked first, and the default button of the question is “Cancel”, so pressing Enter straight away clears nothing. If you choose to delete the data when uninstalling, the history is deleted along with it.

## Log and troubleshooting

AzerLator writes how it is running and any errors to `%LOCALAPPDATA%\AzerLator\logs\azerlator.log` on this computer. A single file is at most 1 MB. When it is full, a new file is started, at most 3 are kept, and older ones are deleted automatically. The log is stored only on this computer, and the program does not upload it.

The log records program start and exit, the program version, the Python and Windows versions, the location and call stack of unexpected errors, the error type, status code, error code and request ID returned by the translation API, how long requests took, how long it waited because of rate limits, and when capture was interrupted and resumed. It also records the result of each “Copy English” and of each click on a name or channel, and how many mouse events the helper process handled and how long that took, but no positions. When the API reports an error, the channel of the message is noted: for an official channel the full name is written, for example “Trade - City”; for a channel created by players only `custom channel` is written, for a community `community channel`, and for party, guild, whispers and the like only the type, for example `party`. The log text is in English, so that players of different languages can hand the log to the developer.

The log does not record original chat text, translations, player and character names, the names of player-created channels and communities, reply drafts and English previews, the API key, the original text of error descriptions returned by the API, or the Windows user name. For unexpected errors only the exception type and the call stack are recorded, not the message text attached to the exception. The user folder in paths is written as `%USERPROFILE%`, and keys of the form `sk-` are always written as `[redacted]`.

When an unexpected error occurs, the overlay shows “Something went wrong. Details are in the log”, and messages received afterwards are translated as usual. When the same error keeps occurring, the log writes the full content only once and then only counts. If it occurs again 60 seconds or more after the last write, one line with the number of repetitions is written, and the remaining count is written at exit. If the log folder cannot be created or written to, the overlay runs as usual and simply writes no log.

When something goes wrong, click “Open log folder” in the tray icon's right-click menu or in the main window, and attach the `azerlator.log` in it to an issue. Please read it through yourself before attaching it. Issues are public.

## Privacy and data

- **What is sent to the translation service**: each channel's chat goes only to the service chosen for that channel. When you change the service, messages that are not translated yet go to the new one, so a few may reach both. With Microsoft or Google, the text of the chat message being translated and your reply drafts. With OpenAI or a compatible endpoint, also the text of the last few messages in the same channel and the translation style you wrote. The speaker's name, your character name and your Windows user name are not sent. Names mentioned inside a chat message are sent as part of the message. Your own messages in the game are not sent.
- **What the provider does with this is up to the provider.** Some providers may use what their API receives to train models, or keep it for some time. Read the data policy of the provider you choose before you start. What you send is other players' chat, so please respect their privacy.
- **What is stored on this computer**: settings, the encrypted API key, the log and the token usage statistics, all in `%LOCALAPPDATA%\AzerLator`. Translation history is not saved by default. When you turn it on, it is stored encrypted on this computer. Exported files are not encrypted and contain other players' chat, so do not publish them.
- **The log** does not record chat, translations, player names or the API key.
- **Clipboard**: after you click "Copy English", the English reply stays on the clipboard. If Windows clipboard history (Win + V) is turned on, it also stays in the clipboard history.
- AzerLator uploads nothing, has no analytics or telemetry, and does not check for updates on its own. It only connects to the translation services you chose: Microsoft (`edge.microsoft.com`), Google (`translate.googleapis.com`) and the translation API you entered.
- **Use only the official endpoint of a provider you trust.** A third-party API relay can see your API key and every chat message. Do not use one. The endpoint must start with `https://`.
- We recommend setting a spending limit for this API key in the provider's console. The main window shows token usage for the last 7 days and lets you set a daily limit. The actual cost is what the provider bills.
- **Translations are for reference only.** Language models make mistakes, and other players can write messages on purpose that distort the translation. Do not open links, trade or give out account details because of a translation alone.
- For problems while using AzerLator and for wrong translations or interface text, open an [issue](../../../issues). **Do not paste your API key. Do not paste logs or screenshots that show other players' chat or names.** The color block in a game screenshot encodes recent chat, so turn the color block off or crop the two bottom corners before you take a screenshot. This includes your own messages, whispers you send and receive, and the names of Battle.net friends, even when whispers are turned off in the overlay. The same applies to recordings and streams.
