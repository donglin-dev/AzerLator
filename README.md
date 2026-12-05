# AzerLingo

<img src="assets/icon/azerlingo.svg" width="96" alt="AzerLingo icon: a snowy mountain and a mountain path">

**English** | [简体中文](README.zh-Hans.md) | [繁體中文](README.zh-Hant.md) | [日本語](README.ja.md)

AzerLingo is a chat translation tool for World of Warcraft on Windows (US realms). It translates what other players say into your language and shows it in a small overlay on top of the game. It can also turn a draft you write into English so you can reply. Translation is done by a language model API that you choose yourself. AzerLingo is free and open source and collects no data.

AzerLingo has two parts: the "color block" inside the game, and the overlay and main window on Windows. The color block is a small patch of colored squares in a bottom corner of the screen. The game uses it to pass chat to the overlay.

## Before you use it

Please read this section to the end before you decide to use AzerLingo.

- **This is an unofficial project.** AzerLingo is not affiliated with, endorsed by or authorized by Blizzard Entertainment. World of Warcraft and Blizzard are trademarks of Blizzard Entertainment.
- **You carry the risk to your account.** Blizzard's End User License Agreement forbids unauthorized software that reads information from the game, and it forbids automated control of the game. AzerLingo does not read game memory and does not change game files. It only reads the small screen area where the color block is drawn. Even so, by the wording of the agreement Blizzard may treat it as a violation, and your account can be suspended or banned, in the worst case permanently. We have no answer from Blizzard about this approach and cannot promise that your account is safe. "Paste into the game chat box after copying" sends one Enter and one Ctrl+V to the game, which is riskier than translation, so it is off by default.
- **You need your own API key.** AzerLingo does not provide a translation service. You get an API key from OpenAI or another provider, and the provider bills you for the translations.
- **Chat is sent to the translation API you choose.** See "Privacy and data" below.
- **Download only from the Releases page of this project.** An installer with the same name from anywhere else may contain malware.
- **Translations are for reference only.** Language models make mistakes, and other players can write messages on purpose that distort the translation. Do not open links, trade or give out account details because of a translation alone.

## Supported languages

- **Interface language**: 简体中文, 繁體中文, 日本語, English. Players who use another language should choose English.
- **Translation language**: 简体中文, 繁體中文, 日本語, 한국어, Español, Português (Brasil). Chat is translated into the language you choose, whatever language it was written in. Messages already in that language are shown unchanged.
- The interface text, the Simplified Chinese, Traditional Chinese and Japanese output, and the English written on the reply page are checked by the author. **Korean, Spanish and Portuguese output, including the abbreviation dictionary entries for these three languages, has not been checked by anyone who speaks them.** Please open an issue if you find something wrong.
- The color block's settings page inside the game uses the same four languages and follows the interface language you choose in the main window, not the language of the game client. If the game is running when you change it, type `/reload` in the game.

## Download and verify the checksum

1. Open the [Releases page](../../releases) of this project and download `AzerLingo-<version>-setup.exe` and `SHA256SUMS.txt` of the latest version. The installers on the Releases page are built by GitHub Actions from the source code in this repository.
2. Open PowerShell and run this command, replacing `<file>` with the full path of the installer:

   ```powershell
   Get-FileHash <file> -Algorithm SHA256
   ```

3. The value in the `Hash` column must match the SHA256 checksum in `SHA256SUMS.txt` (upper and lower case do not matter). If it does not match, do not run the file. Delete it and open an issue.

The installer is not code signed. Windows SmartScreen may show "Windows protected your PC", and antivirus software may block it. Only if the checksum matches, click "More info → Run anyway", and allow this one file only. Do not turn off your antivirus software to run it.

## Install

1. Double-click the installer and choose a language. No administrator rights are needed. The program is always installed to `%LOCALAPPDATA%\Programs\AzerLingo`.
2. On the last page, leave "Launch AzerLingo and install the color block in the game" checked. AzerLingo then looks for your World of Warcraft folder and copies the color block into the game. If it cannot find the folder, click "Choose game folder…" in the main window.
3. If the game is running, type `/reload` in the chat box. A small color block with a dark gold border appears in a bottom corner of the screen and the overlay shows up. That means the installation worked.

What to do when the game folder is not found or not writable, and how to update the color block, is described in the [user guide](docs/user-guide.md).

## Get an API key

1. Get an API key on the official website of a translation API provider. OpenAI is the default. Other providers with an OpenAI-compatible API work too.
2. In the main window under "Translation service", enter the API key and, for another provider, the endpoint. Click "Save and refresh models" and pick a translation model.
3. The API key is encrypted with Windows data protection (DPAPI) and stored on this computer. It is never written to the log and never sent anywhere except the endpoint.

**Use only the official endpoint of a provider you trust.** A third-party API relay can see your API key and every chat message. Do not use one. The endpoint must start with `https://`.

We recommend setting a spending limit for this API key in the provider's console. The main window shows token usage for the last 7 days and lets you set a daily limit. The actual cost is what the provider bills.

## Use

1. Start AzerLingo from the Start menu and enter the game. The overlay appears on its own once it detects the color block.
2. Click "Paused" in the overlay's title bar to turn on live translation. Translated chat appears in the overlay.
3. On the "Reply" page, write a draft in your language, click "Preview English", then "Copy English". Go back to the game, paste, and press Enter yourself. AzerLingo never sends a message for you.

Whispers are not translated by default. You can turn them on in the settings. Details about the settings, the size and position of the color block, the translation history and the log are in the [user guide](docs/user-guide.md).

## Privacy and data

- **What is sent to the translation API**: the text of the chat message being translated, the text of the last few messages in the same channel, the translation style you wrote, and your reply drafts. The speaker's name, your character name and your Windows user name are not sent. Names mentioned inside a chat message are sent as part of the message.
- **What the provider does with this is up to the provider.** Some providers may use what their API receives to train models, or keep it for some time. Read the data policy of the provider you choose before you start. What you send is other players' chat, so please respect their privacy.
- **What is stored on this computer**: settings, the encrypted API key, the log and the token usage statistics, all in `%LOCALAPPDATA%\AzerLingo`. Translation history is not saved by default. When you turn it on, it is stored encrypted on this computer. Exported files are not encrypted and contain other players' chat, so do not publish them.
- **The log** does not record chat, translations, player names or the API key.
- **Clipboard**: after you click "Copy English", the English reply stays on the clipboard. If Windows clipboard history (Win + V) is turned on, it also stays in the clipboard history.
- AzerLingo uploads nothing, has no analytics or telemetry, and does not check for updates on its own. It only connects to the translation API you entered.

## Update, quit and uninstall

- **Update**: AzerLingo does not update itself. New versions are published on the [Releases page](../../releases), and security fixes are marked in the release notes. To be notified, click **Watch → Custom → Releases** on the repository page. To upgrade, verify the checksum and run the new installer. Your settings and API key are kept.
- **Quit**: closing the main window only hides it in the notification area. To quit, click "Quit AzerLingo" in the tray icon's right-click menu or at the bottom of the main window.
- **Uninstall**: uninstall from "Settings → Apps". The uninstaller asks whether to delete the settings, the API key, the log, the translation history and the usage statistics as well, and removes the color block files it copied into the game. When you stop using AzerLingo, delete the API key in the provider's console.

## Feedback and security problems

- For problems while using AzerLingo and for wrong translations or interface text, open an [issue](../../issues). **Do not paste your API key. Do not paste logs or screenshots that show other players' chat or names.** The color block in a game screenshot encodes recent chat, so turn the color block off or crop the two bottom corners before you take a screenshot.
- Do not report security problems in public. Report them through GitHub's private vulnerability reporting as described in [SECURITY.md](SECURITY.md).

## License

AzerLingo is released under the [MIT License](LICENSE). The installer contains third-party components such as Python, Tcl/Tk, OpenSSL, httpx and Noto Sans SC. Their licenses are listed in the [third-party license inventory](docs/third-party-licenses.md) (Simplified Chinese) and in [THIRD-PARTY-NOTICES](packaging/THIRD-PARTY-NOTICES.txt). The full license texts ship with the installer and end up in the `licenses` folder of the install directory.

The icon and the interface were drawn for this project and use no Blizzard assets.

## Documentation and development

- [User guide](docs/user-guide.md): details of every feature.
- [Development guide](docs/development.md): running from source, tests and building the installer.
