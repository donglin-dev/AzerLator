# Development guide

This guide is for people who want to run AzerLator from source, change it or build it. Players only need the [README](../README.md). The project rules are in `AGENTS.md` at the repository root: the design decisions and this guide are published in English, the README and the user guide come in four languages, code carries no comments, and a test is written before behavior changes.

## Layout

- `addon/AzerLator`: the Lua script that runs inside the game and draws chat as a color block in a corner of the screen.
- `src/azerlator`: the Python program (Tkinter) that runs on Windows. It reads the color block, calls the translation API, and shows the overlay and the main window.
- `packaging/`, `tools/build_installer.py`: build the installer with PyInstaller and Inno Setup.
- `docs/adr`: the design decisions made so far. `docs/user-guide.md`: the user guide for players, with Simplified Chinese, Traditional Chinese and Japanese editions next to it (`docs/user-guide.zh-Hans.md`, `docs/user-guide.zh-Hant.md`, `docs/user-guide.ja.md`).

## Environment

The project requires Python 3.14 or later, and `requires-python` in `pyproject.toml` states exactly this lower bound. The exact version used for packaging is in `packaging/python-version.txt`, and we recommend the same version for development. Python 3.14 ships with Tcl/Tk 9.0, and the window tests all run on that version.

The lower bound in `requires-python`, ruff's `target-version` and the major and minor version in `packaging/python-version.txt` must agree, and `tests/test_build_files.py` checks this. When you upgrade Python, change all three together.

In the repository directory, create a virtual environment with the 3.14 interpreter and activate it:

```powershell
py -3.14 -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

Then install the project and the checking tools:

```powershell
python -m pip install -e '.[dev]'
```

`tests/test_artifact_check.py` needs PyInstaller, and this group of tests is skipped when it is not installed. To run it, also install the packaging dependencies at their pinned versions:

```powershell
python -m pip install --require-hashes -r packaging/requirements-build.txt
```

An existing virtual environment created with an earlier Python cannot be upgraded in place. Delete it and create a new one.

## Run from source

Run `python -m azerlator` on Windows. It behaves like the installed version, except that the start-with-Windows switch in the main window is unavailable, so that a path from the development environment is not written into the startup entries. The color block files for the game are in `addon/AzerLator`. Either copy `AzerLator.lua`, `AzerLator.toc`, `AzerLator.tga` and `Language.lua` by hand to `World of Warcraft\_forever_\Interface\AddOns\AzerLator\`, or click “Install color block” in the main window.

The environment variable `OPENAI_API_KEY` is read only when AzerLator runs from source and no endpoint URL has been entered. The installed version does not read it. If this variable is set on your computer, AzerLator running from source uses it and spends your quota.

## Checks

Before you commit, run:

```powershell
python -m unittest discover -s tests
```

```powershell
python -m ruff check .
```

Some of the tests create real windows on the screen. Do not touch the keyboard or the mouse while they run.

`.github/workflows/checks.yml` also runs these two commands on every push and every pull request. Several groups of tests are static checks written specifically to prevent mistakes:

- `tests/test_repository_privacy.py`: files tracked by git must not contain user directory paths, e-mail addresses, strings that look like keys, computer names, private links, or the user name and git identity of this machine. Images must not carry EXIF data, text chunks or comments.
- `tests/test_workflow.py`: Actions in the workflows must be pinned by commit id with the version noted at the end of the line, checkouts must not keep credentials, and the top-level permissions must be read-only.
- `tests/test_open_source_files.py`: the license, `SECURITY.md`, the issue templates and the README in four languages all exist and contain what they must contain. The four editions of the user guide link to each other, each README links to the guide in its own language, and the four guides have the same headings, lists, tables and code blocks. This guide and the ADRs must be in English: Chinese, Japanese and Korean characters are allowed only inside code spans and fenced code blocks, which is where quoted interface text and language names in their own script go.

- `tests/test_public_documents.py`: the repository contains none of the non-public paths listed in the “Where documents live” section below, and no other file mentions these paths. Relative links in the Markdown files tracked by git all point to files that exist.
- `tests/test_tk_case.py`: test files must not call `tk.Tk()` directly. Only `TkCase` in `tests/tk_case.py` may create a root window.

Tests that need a window inherit from `TkCase` (panel tests inherit from `PanelCase` in `tests/panel_case.py`), create the root window with `self.make_root()`, and call `self.close_root(root)` to close it partway through a test. At the end of each test, `TkCase` destroys on the main thread every root window the test created, deletes the attributes on the test object, and runs one garbage collection. If any object still refers to a root window or a Tcl interpreter after that, the test fails. The reason is that Tk does not allow another thread to free an interpreter: if a leftover object is freed while garbage collection runs on a background thread, the whole test process exits with `Tcl_AsyncDelete: async handler deleted by the wrong thread`.

What a screenshot shows cannot be checked automatically. Before you put a screenshot into the repository or paste it into an issue, make sure it shows no character names, guild names, realm names, other players' chat, desktop wallpaper or windows of other programs.

`tools/desktop_window_screenshots.py` and `tools/history_screenshots.py` take screenshots of the main window with fake data. `tools/settings_screenshots.py` uses a temporary data directory and a fake API to take screenshots of the “Translation style” and “Token usage” sections of the main window and of the overlay's settings page (`--language=<zh-Hans|zh-Hant|ja|en>` selects the interface language, `--work-height=<pixels>` simulates a shorter screen work area, `--service=<none|microsoft|google|openai>` selects the translation service, `--service=by-channel` shows the steps of saving a key, the window that sets a service for each channel and the overlay with one and two stopped services). They are there for checking the interface. All three scripts need `--output=<directory>` to say where the screenshots go. Point it to a directory outside the repository.

## Checks before pushing

CI runs only after a push, and by then the content is already public, so it has to be stopped once on your own machine first. Before a push, `.githooks/pre-push` checks the commits about to be pushed and the current files, so that personal information, working branches and non-public documents are not pushed. The logic is in `tools/pre_push_check.py` and the tests are in `tests/test_pre_push_check.py`. If a single item fails, the push is refused:

| Check | What it covers |
| --- | --- |
| Where the push goes | Only pushes to `main` and to tags of the form `v1.2.3` are allowed. Working branches stay on your machine, and pushing them is refused. Deleting remote branches is not restricted |
| Commit identity | For every commit about to be pushed, both the author e-mail and the committer e-mail must be a GitHub `noreply` address (`…@users.noreply.github.com`, or `noreply@github.com`, which GitHub uses for actions on its website) |
| Private content in commits | The names and e-mail addresses of the author and the committer and the commit message must not contain any string from the private terms file. The commit message must not contain text that looks like an API key, a GitHub token, a private key or a Windows user directory path |
| File contents in the history | The content changed by each commit about to be pushed (including binary files, and including content that was deleted again later) must not contain any string from the private terms file, ignoring case |
| Non-public paths | The commits about to be pushed must not add or modify files under the non-public paths listed in the “Where documents live” section. Paths are compared ignoring case. Commits that only delete these files can be pushed |
| Current files | Runs `tests/test_repository_privacy.py` and `tests/test_public_documents.py`, the same two groups of checks that CI runs |

The “Non-public paths” item looks at what each commit changed. If even one commit in the history about to be pushed added or modified these paths, the push is refused, and a later commit that deletes the files does not make it pass. Such a history has to be rewritten first, removing these paths from every commit, before it can be pushed.

**Private terms file.** The strings to block cannot themselves be written into the repository, so the hook reads them from outside it:

- By default the file is `.azerlator-private-terms.txt` in your user directory. The environment variable `AZERLATOR_PRIVATE_TERMS` can point it elsewhere. It is UTF-8 encoded, with one string per line. A string needs at least 4 characters, or at least 2 if it contains characters outside ASCII, such as a name written in Chinese. Blank lines are ignored.
- What belongs in it: every spelling of your real name (Chinese characters, pinyin, spellings with underscores or spaces), personal e-mail addresses, the part of each e-mail address before the @, and other user names you have used.
- The hook also adds the Windows user name of this machine and the name of the user directory by itself. They do not need to be in the file.
- When the file does not exist, the push is refused with a hint on how to create it. This way, on another computer or when you forget to create the file, the check does not turn into one that blocks nothing without anyone noticing. If you really have no strings to block, create an empty file.
- When the hook reports a problem, it names only the line of the private terms file and does not print the string itself.

**Enable it.** The hook does not take effect by itself after a clone. Run this once in every clone you push from:

```powershell
git config core.hooksPath .githooks
```

The hook runs with the `python` on `PATH` and uses only the standard library. To use another interpreter, set the environment variable `AZERLATOR_PYTHON`.

**Try it without pushing.** Run the command below in Git Bash. It is equivalent to pushing the current `main` to `origin` for the first time:

```sh
echo "refs/heads/main $(git rev-parse main) refs/heads/main 0000000000000000000000000000000000000000" | sh .githooks/pre-push origin test
```

**Bypassing it.** `git push --no-verify` skips the hook. Do not use it to push to the public repository.

## Build the installer

```powershell
python tools/build_installer.py --output <directory>
```

This is the official build. It needs the Python version given in `packaging/python-version.txt` and the Inno Setup given in `packaging/inno-setup.json`. `--skip-installer` skips the installer step. `--dev` is only for trial runs during development: a different Python version or uncommitted changes in the working directory produce a warning instead of stopping the build, and the output file names carry `-dev`.

The build script first exports the files tracked by git to the build directory given by `--work` (by default `build` under the repository), creates a new virtual environment there, installs the dependencies with the versions and hashes in `packaging/requirements-build.txt`, and then runs PyInstaller. After that it collects the license texts of the third-party components into the `licenses` folder of the build output, runs `tools/artifact_check.py` to check the output, and finally compiles the installer and writes the SHA256 checksums. The output check covers the following: every third-party library is on the allowlist, the DLLs under `_internal` match the inventory, every bundled library has a license text, and the output contains no user names, user directory paths or strings that look like keys.

`addon/**` is marked `-text` in `.gitattributes`, so git does not change its line endings and the color block files checked out on every computer and in CI are byte-for-byte identical.

## Release

The publicly released installer is built by `.github/workflows/release.yml`: after a tag of the form `v1.2.3` is pushed, the workflow first verifies that the tag matches `azerlator.__version__` (`tools/check_release_tag.py`), then tests, builds, and publishes the installer and `SHA256SUMS.txt` to Releases. The version number is written in two places, `src/azerlator/__init__.py` and `addon/AzerLator/AzerLator.toc`, and tests keep them in agreement. The rules are in [ADR 0007](adr/0007-version-numbers-and-protocol-marker.md).

The Python used in CI is installed by `actions/setup-python` and is not the same file as the installer downloaded from python.org, so the CI output is not byte-for-byte identical to a local build. The official release is the one built by CI.

After the installer is released, the jobs `curseforge` and `wago` upload the color block to the two addon sites with `tools/publish_color_block.py`. The reasons are in [ADR 0015](adr/0015-color-block-on-addon-sites.md).

- **Release notes**: every version needs a section in `docs/color-block-changelog.md`, written in English for players. Without it the tests fail and the tag is not built. When the color block did not change, write `No changes in the game part. The version number follows the program.`
- **Project IDs and tokens**: a site whose project ID (`X-Curse-Project-ID` or `X-Wago-ID`) is missing from `addon/AzerLator/AzerLator.toc` is skipped. The tokens are the repository secrets `CURSEFORGE_API_TOKEN` and `WAGO_API_TOKEN`.
- **When an upload fails**: the release on GitHub is not affected. First look on the site whether the file has arrived. Only if it has not, re-run the job of that site with the re-run button next to the job. “Re-run failed jobs” would repeat both uploads if both jobs failed. The `curseforge` job keeps the zip as the artifact `azerlator-color-block`, which can also be uploaded by hand.

To look at the zip locally:

```powershell
python tools/publish_color_block.py --pack dist/color-block
```

## License

AzerLator's own code is under the MIT License. See `LICENSE` at the repository root. The third-party components shipped in the installer and their licenses are in the [third-party license inventory](third-party-licenses.md). Before you add a dependency, confirm that its license allows distribution together with an MIT-licensed program, and add it to the inventory, to the allowlist in `tools/artifact_check.py` and to `LICENSED_PACKAGES` in `tools/build_installer.py`.

## Where documents live

This repository holds the code and the following documents:

- The README in four languages, `SECURITY.md` and `AGENTS.md`.
- The user guide in four languages ([English](user-guide.md), [Simplified Chinese](user-guide.zh-Hans.md), [Traditional Chinese](user-guide.zh-Hant.md), [Japanese](user-guide.ja.md)), this development guide and the [third-party license inventory](third-party-licenses.md), which is in Simplified Chinese.
- The design decisions (ADRs) under `docs/adr`, in English.

Material from the development process is kept separately by the maintainer and is not in this repository: the requirements for each version, implementation plans and design notes, verification records and evidence (screenshots, screen recordings, logs), security reviews, and problems observed in real-world testing. The Chinese originals of the ADRs and of this guide and the four-language glossary used for translation are kept there too. The design notes, implementation plans and verification records mentioned in the ADRs refer to this material, which is why they have no links.

The paths below hold this material in the maintainer's copy, most of them used to exist here, and none of them may appear in this repository. Both `tests/test_public_documents.py` and the pre-push hook check against this list, and the list itself is in `NON_PUBLIC_PATHS` in `tools/pre_push_check.py`:

- `docs/v1-requirements.md`, `docs/v2-requirements.md`, `docs/v3-requirements.md`
- `docs/superpowers/`
- `docs/verification/`
- `docs/security/`
- `docs/observed-issues.md`
- `docs/first-push-checklist.md`
- `docs/adr-zh-Hans/`, `docs/development.zh-Hans.md`, `docs/translation-glossary.md`

When you submit a change to this repository, put the commands you ran, their results and any necessary screenshots in the pull request description. You do not need to create verification records in the repository, and should not.
