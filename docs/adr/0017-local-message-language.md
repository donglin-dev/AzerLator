# ADR 0017: Recognizing the player's language on the computer

**Status** Implemented on 2026-12-07.

## Context

Messages already written in the player's language used to be sent like all others, and the model was told to return them unchanged. That costs tokens and time for nothing. Deciding on the computer avoids both.

The result that must not happen is a foreign message taken for the player's language, because the player then never sees a translation. A needless request does much less harm. So a message is sent whenever there is doubt.

## Options considered

The numbers are for 1927 made-up sentences, with 90% confidence required from the libraries. “Found” is a message in the player's language that was recognized, “wrong” is a foreign one that was taken for it.

| Language | Own rules | Rules and fastText | fastText only |
| --- | --- | --- | --- |
| Chinese, 479 sentences | found 370, wrong 0 | found 396, wrong 13 | found 243, wrong 14 |
| Japanese, 337 sentences | found 196, wrong 0 | found 215, wrong 7 | found 161, wrong 9 |
| Korean, 147 sentences | found 139, wrong 1 | found 141, wrong 4 | found 86, wrong 4 |
| Spanish, 244 sentences | found 56, wrong 1 | found 124, wrong 4 | found 107, wrong 3 |
| Portuguese, 240 sentences | found 78, wrong 2 | found 117, wrong 3 | found 84, wrong 2 |

For Chinese, CLD3 found 392 with 131 wrong, and langid found 26 with none wrong. Our own rules were chosen: no extra component, and a mistake can be traced and corrected. The rules were tightened after this comparison.

## Decision

1. `message_language.py` gives a message 0, 50 or 100 points for the player's language. Only 100 points keep it on the computer.
2. **Chinese** needs a character that no Japanese encoding has, or two weaker hints. **Japanese** needs two kana, or a character that the Chinese encodings lack. **Korean** needs Hangul only. Latin words other than game terms give 0 points.
3. **Spanish and Portuguese** are compared with word lists, without accents, because players often leave them out. A word that only this language has gives 50 points, and so does a letter or sign such as `ñ` or `ã`. A word that only English or the other of the two languages has gives 0 points, and so does a message with fewer than six in ten known words.
4. A message without letters is shown as written, unless it has two digits in a row. `39` and `666` are slang in some languages. Microsoft and Google cannot translate such slang, so for them [ADR 0016](0016-browser-translation-services.md) applies.
5. Simplified and Traditional Chinese count as one language.
6. The order is: own messages, earlier messages, abbreviation dictionary, language check, queue. A message shown this way is still kept as an earlier message for later ones in the same channel, as dictionary entries are.
7. The instruction to return messages in the target language unchanged stays, because uncertain messages are still sent.
8. There is no switch for it. Neither the message nor its points are logged.

## Adding characters and words

- Before a character or word is added for Chinese, check that Japanese does not use it. `不要` and `給` are used in both and must stay out.
- The list of game terms takes only names and terms, never ordinary English words or chat abbreviations.
- Add a test for every mistake that a player reports.

## Consequences

- With the final rules, four sets with 3583 sentences gave one mistake: a Galician sentence was taken for Portuguese. 62% of the Chinese messages were recognized, 52% of the Japanese, 94% of the Korean, 41% of the Spanish and 49% of the Portuguese. The rest is sent as before. All sentences were made up, so real chat will differ.
- The word lists were written by an AI and have not been checked by native speakers. They include swear words, because players use them.
- When a message is recognized wrongly, the player sees the original and has no way to ask for a translation.
