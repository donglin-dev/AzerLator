# ADR 0015: Publishing the color block on CurseForge and Wago

**Status** The script and the release workflow were implemented on 2026-12-07. Nothing has been uploaded yet: the projects on the two sites do not exist, so both jobs skip their site.

## Context

Players look for addons on CurseForge and Wago. The color block is to be listed there so that more players find AzerLator and then get the program from GitHub. The installer is published only on GitHub. A release should need no more work than before: pushing a version tag.

## Options considered

| Upload | Trade-off |
| --- | --- |
| Our own script (chosen) | The uploaded files are byte for byte the ones in the installer. The tokens do not pass through other people's code. The two sites are independent, and one of them can be run again alone. When a site changes its interface, we have to change the script. |
| BigWigs packager | Used by many addons and maintained when a site changes. By default it converts line endings to the Windows format, and the program, which compares files, would then report a different version. When the CurseForge upload fails, it does not go on to Wago. It would also be the first third-party action in the release workflow, which so far uses only GitHub's own. |
| Uploading by hand | Nothing to develop, but every release means signing in to two sites. |

## Decision

1. **Two jobs after the release.** `curseforge` and `wago` in `.github/workflows/release.yml` need `release` and not each other, and run only when a version tag is pushed. A failed upload does not affect the release on GitHub.
2. **Tokens.** The jobs can only read the repository. Each one gets the token of its own site, and only in the step that uploads. They install no packages, because `tools/publish_color_block.py` uses only the standard library.
3. **Content.** The zip holds one folder, `AzerLator`, with the same four files as the installer. Any other file would stay behind after uninstalling. The `curseforge` job keeps the zip as a workflow artifact before it uploads, so that it can be uploaded by hand if the site refuses the automatic upload.
4. **Game version.** It is computed from `Interface` in the `.toc` file and looked up on the site. If the site does not list it, nothing is uploaded. A similar version is never used instead.
5. **Release notes.** They are written for players in `docs/color-block-changelog.md`, one section per version, and not generated from commits. A test fails when the current version has no section, so such a tag is not built.
6. **Not ready.** Without the project ID of a site in the `.toc` file, the job says so, skips the site and succeeds. With a project ID but without a token, it fails.
7. **Failures.** Redirects are not followed, so the token is not sent to another address. An answer that is not the expected upload result is a failure, even with status 200. After a failure the log shows at most 2000 characters of the answer, on one line and with the token replaced, also when the site returns it escaped. An upload is never repeated automatically, because the site may have received the file before the connection broke.

## Risks

- CurseForge may ask for changes or reject the project. Then the color block stays on Wago and GitHub.
- Wago forbids promoting third-party services on project pages and decides for itself whether a link to our own open source project counts.
- Similar addons are listed on these sites. That does not mean Blizzard approves of simulated key presses.
- More players means more requests to the translation services.

## Consequences

- Every version needs a section in the changelog, even when the color block did not change.
- Players who install the color block from a site may get its update before they update the program.
- The interfaces of the two sites can only be verified with the first real upload. The tests use stand-ins and never connect to the sites.
