# AzerLingo

<img src="assets/icon/azerlingo.svg" width="96" alt="AzerLingo icon: a snowy mountain and a mountain path">

**English** | [简体中文](README.zh-Hans.md) | [繁體中文](README.zh-Hant.md) | [日本語](README.ja.md)

**Can't follow what your party is saying? AzerLingo translates World of Warcraft chat into your language as it comes in and shows it in a small overlay on top of the game.** Write a line in your own language and it turns that into English for your reply. Free and open source, for Windows on US realms.

![The AzerLingo overlay sits at the upper left of the game screen with five chat lines translated into Chinese above their English originals; the game's own chat frame at the lower left shows the same five lines in English. The screenshots on this page use the Simplified Chinese interface](docs/images/hero.png)

## What it does

### Chat comes in, the translation follows

![Animation: an English line appears in the game's chat frame, the overlay first shows "Translating…" and a second or two later the translation takes its place](docs/images/live-translation.gif)

When someone talks in say, party, guild or a channel, the overlay first shows "Translating…" and then the translation, with the original line kept underneath. Common abbreviations such as `brb` are explained on the spot without going online. When a line uses game slang, an extra line under the translation explains it.

### Write replies in your own language

<img src="docs/images/reply.png" width="520" alt="The overlay's Reply page: a draft in Chinese in the upper box, the English it was turned into in the preview box below, and the Copy English button at the lower right">

On the Reply page, write a draft, click "Preview English", then "Copy English", go back to the game, paste and press Enter. Whether to send it, and what to send, is always up to you.

### How it works

![Diagram: chat in the game is drawn into the color block, AzerLingo reads the color block from the screen, sends the chat to the translation API you chose and shows the translation in the overlay](docs/images/how-it-works.en.svg)

AzerLingo has two parts: the "color block" inside the game, and the overlay and main window on Windows. The color block is a tiny strip of colored squares in a bottom corner of the screen, and the game draws chat into it. The overlay reads that small patch of the screen, hands the chat to the translation API you chose, and shows the result. It does not read the game's memory or change any game files.

![The lower left corner of the game screen: a very small strip of colored squares under the chat frame, with an enlarged view of it below](docs/images/color-block.png)

The settings you rarely change, such as the endpoint, the translation style, usage and history, live in the main window:

<img src="docs/images/main-window.en.png" width="360" alt="The AzerLingo main window: from top to bottom the running status, the color block in the game, the translation service, the translation style and token usage">

## Get an API key first

Translation is done by a language model API, and for now you bring your own API key: get one from OpenAI or another provider with an OpenAI-compatible API. The provider bills you for the translations. A free translation option is planned for a later version.

## Download and install

1. Download the latest `AzerLingo-<version>-setup.exe` from this project's [Releases page](../../releases). The installer is published only there.
2. Double-click it and pick a language. No administrator rights are needed. Leave "Launch AzerLingo and install the color block in the game" ticked on the last page, and AzerLingo finds the game and installs the color block.
3. In the main window, enter your API key under "Translation service", click "Save and refresh models" and pick a translation model.
4. Enter the game. If the game was already running, type `/reload` in the chat box. Once the color block shows in a bottom corner and the overlay appears, you are set.

<details>
<summary>To verify the installer's checksum</summary>

Download `SHA256SUMS.txt` from the Releases page as well, then run this in PowerShell:

```powershell
Get-FileHash <file> -Algorithm SHA256
```

If the `Hash` in the output matches the SHA256 in `SHA256SUMS.txt`, the file is intact. The installer is not code signed, so Windows SmartScreen may stop it once. The [user guide](docs/user-guide.md) says what to do.

</details>

If the game folder cannot be found or cannot be written to, the [user guide](docs/user-guide.md) has the fix.

## Use

1. Start AzerLingo from the Start menu and enter the game. The overlay appears by itself once it reads the color block.
2. Click "Paused" in the overlay's title bar to start live translation.
3. To reply, switch to the Reply page, write a draft, preview, copy, and paste it in the game.

Whispers are not translated by default. You can turn that on in the settings. The size and position of the color block, the translation style, the daily usage limit and the translation history are all covered in the [user guide](docs/user-guide.md).

## Supported languages

- **Interface language**: 简体中文, 繁體中文, 日本語, English. Players who use another language can choose English.
- **Translation language**: 简体中文, 繁體中文, 日本語, 한국어, Español, Português (Brasil). Chat is translated into the language you choose, whatever language it was written in.
- The interface text, the Simplified Chinese, Traditional Chinese and Japanese output, and the English written on the Reply page are checked by the author. **Korean, Spanish and Portuguese output has not been checked by anyone who speaks these languages.** Open an issue if something reads wrong.

## Privacy

- Only chat text goes to the translation API: the line being translated, the last few lines from the same channel, your translation style and your reply drafts. The speaker's name and your character's name are not sent.
- Your settings and the encrypted API key stay on your computer. Translation history is off by default.
- Nothing else is uploaded. There are no statistics or telemetry, and AzerLingo does not go online by itself to check for updates.

The details are under "Privacy and data" in the [user guide](docs/user-guide.md).

## Update and uninstall

- **Update**: new versions are published on the [Releases page](../../releases). Download and run the installer, and your settings and API key are kept. AzerLingo does not update itself.
- **Quit**: closing the main window only hides it in the notification area. Click "Quit AzerLingo" in the tray icon's right-click menu or at the bottom of the main window to quit.
- **Uninstall**: uninstall from "Settings → Apps". The uninstaller asks whether to delete your settings and API key as well, and removes the color block it installed in the game.

## Feedback

Ran into a problem, or a translation reads wrong? Open an [issue](../../issues). Leave out your API key, and leave out screenshots and logs that show other players' chat. Report security problems privately as described in [SECURITY.md](SECURITY.md).

## License and documentation

AzerLingo is released under the [MIT License](LICENSE), and its icon and interface were drawn for this project. The third-party components in the installer, such as Python, Tcl/Tk, OpenSSL, httpx and Noto Sans SC, keep their own licenses. They are listed in the [third-party license inventory](docs/third-party-licenses.md) (Simplified Chinese) and in [THIRD-PARTY-NOTICES](packaging/THIRD-PARTY-NOTICES.txt).

- [User guide](docs/user-guide.md): details of every feature.
- [Development guide](docs/development.md): running from source, tests and building the installer.
