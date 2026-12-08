# AzerLator

<img src="assets/icon/azerlator.svg" width="96" alt="AzerLator icon: a snowy mountain and a mountain path">

**English** | [简体中文](README.zh-Hans.md) | [繁體中文](README.zh-Hant.md) | [日本語](README.ja.md)

**Playing on US realms and can't read what your party is typing? AzerLator translates World of Warcraft chat into your language and shows it in a small overlay right on top of the game.** To answer, write a line in your own language. It turns that into English and you paste it into the game. Free, open source, for Windows on US realms.

![The AzerLator overlay sits at the upper left of the game screen with five chat lines translated into Spanish above their English originals; the game's own chat frame at the lower left shows the same five lines in English](docs/images/hero.en.png)

## What it does

### Someone talks, the translation follows

![Animation: an English line appears in the game's chat frame, the overlay first shows "Translating…" and a second or two later the translation takes its place](docs/images/live-translation.en.gif)

Someone talks in say, party, guild or a channel. The overlay shows "Translating…", then swaps in the translation once the API answers, and keeps the original line underneath. Abbreviations like `brb` come from a built-in dictionary, so they show up at once with no request sent. With OpenAI as the translation service, game slang gets an extra line of explanation under the translation, like `LF1M` in the screenshot above.

### Answer in your own language

<img src="docs/images/reply.en.png" width="520" alt="The overlay's Reply page: a draft in Spanish in the upper box, the English it was turned into in the preview box below, and the Copy English button at the lower right">

Switch to the Reply page, write a draft and click "Preview English". If it reads right, click "Copy English" and paste it into the game. You press Enter yourself. AzerLator never sends a message for you.

### It reads chat from a tiny strip of colors

![Diagram: chat in the game is drawn into the color block, AzerLator reads the color block from the screen, sends the chat to the translation API you chose and shows the translation in the overlay](docs/images/how-it-works.en.svg)

AzerLator has two parts: the "color block" inside the game, and the overlay and main window on Windows. The game draws chat as a tiny strip of colored squares in a corner of the screen. The overlay grabs that patch of the screen, decodes the text, hands it to the translation API you chose and shows the result. It does not read the game's memory and does not touch any game files.

![The lower left corner of the game screen: a very small strip of colored squares under the chat frame, with an enlarged view of it below](docs/images/color-block.png)

That is the whole color block: under 200 pixels wide, and down to its bottom one to three rows when nothing new has been said.

The settings you rarely touch live in the main window: the translation service, the translation style, the daily usage limit and the translation history.

<img src="docs/images/main-window.en.png" width="360" alt="The AzerLator main window: from top to bottom the running status, the color block in the game, the translation service, the translation style and token usage">

## Pick one of three translation services

- **Microsoft Translator and Google Translate**: free, no account and no API key. One click and they work. They are not great with game terms. AzerLator uses them through non-public endpoints, which may stop working or be limited at any time.
- **OpenAI or a compatible endpoint**: knows game terms better, explains slang and follows the style you write. The API key is yours to bring: get one from OpenAI or another provider with an OpenAI-compatible API. The provider bills you for what you use. The main window shows how many tokens went out over the last 7 days, and you can set a daily limit that pauses live translation when it is reached.

You can also mix them: let the busy Trade channel use Microsoft and keep OpenAI for everything else. "Set by channel…" in the main window lists every channel.

Chat is sent to the company you choose, which may keep the text. Until you choose, nothing is sent.

## Download and install

1. Download the latest `AzerLator-<version>-setup.exe` from the [Releases page](../../releases). That is the only place the installer is published. A copy from anywhere else is not ours.
2. Double-click it and pick a language. It needs no administrator rights. Leave "Launch AzerLator and install the color block in the game" ticked on the last page. AzerLator finds the game by itself and installs the color block.
3. In the main window, choose one under "Translation service". For Microsoft or Google, one click is all it takes. For OpenAI, click "Enter API key…", enter your key, click "Save and refresh models" and pick a translation model.
4. Enter the game. If it was already running, type `/reload` in the chat box. The color block shows up in a bottom corner, the overlay pops up, and you are done.

<details>
<summary>To verify the installer's checksum</summary>

Download `SHA256SUMS.txt` from the Releases page as well, then run this in PowerShell:

```powershell
Get-FileHash <file> -Algorithm SHA256
```

If the `Hash` in the output matches the SHA256 in `SHA256SUMS.txt`, nobody has touched the file. The installer is not code signed, so expect Windows SmartScreen to stop it once. The [user guide](docs/user-guide.md) shows how to let it through.

</details>

AzerLator can't find the game folder, or can't write to it? The [user guide](docs/user-guide.md) has the fix.

## Use

1. Start AzerLator from the Start menu and enter the game. The overlay shows up as soon as it reads the color block.
2. Click "Paused" in the overlay's title bar to start live translation.
3. To reply, switch to the Reply page, write a draft, preview, copy, and paste it in the game.

Whispers are not translated unless you turn that on in the settings. How to change the size and position of the color block, the translation style, the daily usage limit and the translation history is all in the [user guide](docs/user-guide.md).

## Supported languages

- **Interface language**: 简体中文, 繁體中文, 日本語, English. If yours is not listed, pick English.
- **Translation language**: 简体中文, 繁體中文, 日本語, 한국어, Español, Português (Brasil). Whatever language the chat was written in, it comes out in the one you picked.
- The author checked the interface text, the Simplified Chinese, Traditional Chinese and Japanese output, and the English written on the Reply page. The exception is the dictionary of short phrases built into AzerLator: the Traditional Chinese and Japanese entries added in 0.7.0 have not been checked yet. **Korean, Spanish and Portuguese output has not been checked by anyone who speaks these languages.** If something reads wrong, open an issue.

## Privacy

- Only text is sent. With Microsoft or Google, that is the line being translated and your reply drafts. With OpenAI, it is also the last few lines from the same channel and your translation style. Who said it and what your character is called are not sent.
- Your settings and the encrypted API key stay on your computer. Translation history is off unless you turn it on.
- Nothing else leaves your computer. No statistics, no telemetry, no checking for updates behind your back.

The details are under "Privacy and data" in the [user guide](docs/user-guide.md).

## Update and uninstall

- **Update**: AzerLator does not update itself. New versions go up on the [Releases page](../../releases). Download and run the installer, and your settings and API key stay.
- **Quit**: the "×" on the main window only hides it in the notification area. To really quit, click "Quit AzerLator" in the tray icon's right-click menu or at the bottom of the main window.
- **Uninstall**: uninstall from "Settings → Apps". The uninstaller asks whether to delete your settings and API key as well, and removes the color block it installed in the game.

## Feedback

Something broke, or a translation came out badly wrong? Open an [issue](../../issues). Leave out your API key, and leave out screenshots and logs that show other players' chat. Security problems do not belong in public issues. Report them privately as described in [SECURITY.md](SECURITY.md).

## License and documentation

AzerLator is released under the [MIT License](LICENSE), and its icon and interface were drawn for this project. The third-party components in the installer, such as Python, Tcl/Tk, OpenSSL, httpx and Noto Sans SC, keep their own licenses. They are listed in the [third-party license inventory](docs/third-party-licenses.md) (Simplified Chinese) and in [THIRD-PARTY-NOTICES](packaging/THIRD-PARTY-NOTICES.txt).

- [User guide](docs/user-guide.md): details of every feature.
- [Development guide](docs/development.md): running from source, tests and building the installer.
