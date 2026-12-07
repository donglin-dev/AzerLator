# ADR 0006: Live translation text keeps color-key transparency, and Noto Sans SC ships with the program

**Status** Confirmed on 2026-11-26. Applies to step 5 of version 2 and to the full-window redesign. The “leave it as it is” in decision 1 was changed by the user the same day to adding a faint dark backdrop; see the additions under decision 1.

## Context

Version 2 requires the live translation text to show only its bright strokes: the game picture shows through between characters, between lines and in the blank areas inside the glyphs, with no dark bar behind the text and no shadow. The user also wanted the overlay redesigned after the Chinese WoW interface, and found that the current live translation text in Microsoft YaHei did not fit the interface.

The overlay gets its transparency from Tkinter's `-transparentcolor`. The color key is `#010203`, and only pixels whose color equals the key exactly are transparent. When Tk draws text, it blends the glyph edges with the color key for anti-aliasing, and the dark pixels that result do not equal the key, so a slight dark fringe remains around the glyph edges. The design drafts were drawn in a browser, where this problem does not show.

## Options considered

### Dark fringe at glyph edges

| Option | Trade-off |
| --- | --- |
| Keep the color key and accept a slight dark fringe (chosen) | Smallest change. On bright scenes the fringe also works a little like a shadow. |
| Turn off anti-aliasing for the live translation text | No dark fringe, but the glyph edges become visibly jagged, which looks especially bad in a medium-weight font. Tk cannot turn off anti-aliasing for a single font, so the text would have to be rendered to a bitmap by our own code. |
| Switch to a layered window with per-pixel transparency | Glyph edges blend naturally with the game picture. Display, wrapping, scrolling and the reading position of the live translation page would all have to be rewritten, which is the most work. |

### Live translation font

| Font | Trade-off |
| --- | --- |
| Microsoft YaHei UI (current) | Ships with the system. Thin strokes, a little faint on bright scenes without a shadow. |
| SimHei | Ships with the system. Close to the chat font of the Chinese client; its Latin letters are rather wide. |
| Noto Sans SC Medium (chosen) | Slightly heavier strokes, with well-balanced Chinese and Latin proportions. Not a font that ships with Windows. |
| Noto Serif SC SemiBold | Strong fantasy feel, but its horizontal strokes are thin at small sizes and easily blur on bright scenes. |

## Decision

1. The live translation page keeps `-transparentcolor` color-key transparency and accepts the slight dark fringe at glyph edges. For acceptance, pixels not covered by a glyph (between characters, between lines, and the blank areas inside glyphs) must be exactly identical to the original picture; only pixels partly covered at glyph edges may be darker. After implementation, screenshots are shown to the user, and if the fringe is strong enough to affect reading, switching to a layered window is discussed again.
   - After step 5 of version 2 was implemented, the dark fringe on bright scenes was more visible than expected, and heavier on a screen at 150% scaling. On 2026-11-26, after seeing the screenshots, the user decided to leave it as it is: when the text is hard to read from one angle, turning the camera usually makes it readable, so the switch to a layered window was put off.
   - On 2026-11-26 the user changed the “leave it as it is” decision above: on light backgrounds the live translation text was hard to make out, and turning the camera did not always help. Following WoW's native chat frame, a faint dark backdrop is put behind the body area of the live translation. The backdrop is a separate `Toplevel`, pure black, with an overall `-alpha` of 0.25; its size and position always follow the body area, and it sits directly below the text window in the window order. It carries `WS_EX_TRANSPARENT`, `WS_EX_LAYERED` and `WS_EX_NOACTIVATE`, so clicks go through to the game below and it never takes the foreground. The text window still uses color-key transparency and lies on top of the backdrop. The backdrop is hidden when there are no messages, after the record is cleared, on the “Reply” page or the settings page, and when the overlay is hidden. The opacity is fixed at 0.25 for now with no setting, to be decided after real measurements.
   - On 2026-11-26, after seeing a comparison of seven levels from 0.10 to 0.40, the user decided to leave the opacity to the player: the “Live translation” group on the settings page gets a “Text backdrop” dropdown with the levels Off, 0.10, 0.20, 0.25, 0.30, 0.40, 0.60, 0.80 and 1.00, default 0.25. The levels are denser between 0.10 and 0.40 because that range makes the most visible difference on bright scenes. From 0.60 up the body area is close to a blackboard, and only a few levels are kept for players who want a dark chat background, in line with WoW's chat background, which can be set all the way to black. With “Off” the backdrop is not shown and the body area is fully transparent again. The choice is saved and takes effect immediately.
   - On 2026-11-26 the user noticed that the backdrop was narrower than the title bar: it had covered only the body area, so it was short by the 3 pixels of the border on the left and by the border and the scrollbar column on the right. It was changed to line up with the title bar on both sides and to run from the lower edge of the title bar to the bottom of the overlay, forming one complete rectangle.
   - On 2026-11-27 the user noticed that the game sound cut out when the “Text backdrop” dropdown was opened: the list of a ttk dropdown makes the overlay take the foreground, and WoW, once in the background, mutes itself according to its own settings. It was changed to work like the channel menu: a button showing the current level plus a list of levels that does not take the foreground and closes when the mouse is pressed anywhere outside it. At the same time the item was moved below “Translate character and Battle.net whispers” and its note, with one line of explanation added underneath.
   - The reason for this change: the backdrop darkens bright scenes as a whole, the contrast between the bright text and the background increases, and the dark fringe at the glyph edges no longer stands out. It does not change how the text is rendered and is far simpler than switching to a layered window with per-pixel transparency. The cost is that the space between characters and lines is no longer identical to the game picture but uniformly darker by about a quarter. The acceptance requirement above that uncovered pixels must be exactly identical to the original picture holds only for the area outside the backdrop.
2. Live translation text uses Noto Sans SC Medium at 10.5pt, in the channel colors of WoW's native chat. The font file ships with the program and is registered for this process only with `AddFontResourceExW` and `FR_PRIVATE`; it is not installed into the system. Noto Sans SC is under the SIL Open Font License, and the license text is committed together with the font file. If loading fails, the text falls back to Microsoft YaHei UI without reporting an error.
   - Revision of 2026-12-07: the settings page offers two text sizes, because some players found the text too small. “Standard” is the 10.5pt above and stays the default. “Large” is 13pt, confirmed by the user the same day after a comparison in the game, and enlarges only the first line of each message: channel, name and translation. The original text and term explanations keep their size, because they matter less in a hurry. System fonts used for other translation languages scale the same way.
3. Tabs and group headings use KaiTi, falling back to STKaiti and then Microsoft YaHei UI when it is missing.
4. The borders, buttons, corner ornaments and icons of the interface are all drawn by the project itself. They only follow the color scheme and shapes of the WoW interface and use none of Blizzard's textures, icons or font files.

## Consequences

- One font file is added, so the repository and the future installer grow.
- While the live translation has messages, there is one more window below the body area. The backdrop covers only the body area and does not extend beyond the overlay, so it covers no more of the color block in the game picture than the overlay itself does.
- The exact colors, font sizes and acceptance method are written in the design note for the WoW-style overlay interface.
