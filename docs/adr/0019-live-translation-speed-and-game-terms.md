# ADR 0019: Faster live translation and more game terms

**Status** Implemented on 2026-12-08. Not tried in the game yet. Adds to [ADR 0002](0002-chatgpt-authorization-and-translation.md) and [ADR 0016](0016-browser-translation-services.md).

## Context

The user wanted live translation with a language model to be faster, and common game shorthand to be translated correctly. Microsoft and Google often turned shorthand into nonsense or left it alone.

## Options considered

The times were measured on 2026-12-08 with `gpt-6-luna` and made-up chat. Each is the median difference between two requests for the same sentence.

| Option | Result | Decision |
| --- | --- | --- |
| Turn reasoning off | 0.13 seconds faster. Loot rules full of shorthand were wrong three times out of three, and right with `low`. | No, `low` stays |
| Plain text instead of JSON | 0.06 seconds faster. One Spanish sentence got stray symbols both times. | No |
| Leave out term explanations | 0.03 seconds faster. | No |
| Fast mode | 0.03 seconds faster at twice the price. | No |
| Show text while it arrives | The first word appears 0.07 seconds earlier, or 0.24 seconds with an explanation. Lines would be redrawn and move more often. | No |
| Collect an answer as soon as it arrives | About 0.07 seconds, calculated. | Yes |
| Keep the connection open | Opening one takes about 0.03 seconds. | Yes |

## Decision

1. **Answers do not wait for the next screen reading.** While a request is running, the overlay checks every 20 milliseconds whether one has finished. Only then does it collect results, redraw and send the next message. Without a request nothing is checked. The color block is still read every 140 milliseconds. After an unexpected error the next check waits 140 milliseconds, so a lasting error does not flood the log.
2. **OpenAI and compatible endpoints keep their connection.** An idle connection is kept for 60 seconds instead of 5. It can be used again only if the response was read to its end, so a background thread does that after the translation has been handed over. It gives up when data still arrives after 2 seconds. Microsoft and Google connect as before.
3. **One resend when an old connection breaks.** The other side may close an idle connection at the moment it is used. If a reused connection breaks within 2 seconds of sending and before a response arrives, the request is sent once more over a new one. Permission is checked again first: a message whose channel was turned off or moved to another service is not sent again, and neither is a reply after the player chose another service or saved another key or address. Timeouts, later breaks, unreadable answers, errors on a new connection and quitting never cause a resend. A break after more than 2 seconds usually means that the service was already working on the request. In rare cases the service received the first request too, and one message is billed twice. It is shown once.
4. **Game terms in three places.**
   - `abbreviations.py` translates whole messages without a request. It knows more than 400 forms in all six languages and joins up to three of them, such as `gg ty`. Closing emoticons and words like `guys` are ignored. Forms that mean something else next to other words are never joined, and a word like `all` is not dropped after a request: `inv all` is not “invite me”. Channel, whisper and live switches apply as before.
   - `game_shorthand.py` and `game_words.py` spell shorthand out for Microsoft and Google. Words with several meanings are replaced only where the message settles it. `to IF` is Ironforge and `what IF` stays. A message with two words of Spanish, Portuguese, German or French is left alone.
   - `game_glossary.py` explains terms to the language model. Only terms that occur in the message are sent, at most 12.
5. **When in doubt, ask the service.** `wc` alone is no longer in the dictionary, because it also means Wailing Caverns.
6. **Chat cannot stall a pattern.** Strangers write the text that these patterns read. An early version froze on a long run of exclamation marks. A test now rejects any chat pattern with an endless repeat inside another one.

## Results on 2026-12-08

- Four difficult sentences were translated six times each with the old and the new glossary. `SS the healer` went from four wrong to none, `last pull` from six wrong to none. The sentence with `HR` was right both times, and its median time fell from 2.1 to 1.0 seconds. `x40 2s each` was right both times.
- 85 requests in a row opened no new connection. In 37 pairs the reused connection was 0.007 seconds faster at the median, which is within the noise.
- Microsoft and Google each received 62 made-up sentences, and neither refused. `damage dealers` became “dealers” in the sense of merchants at Google, so `DPS players` is used.

## Consequences

- If the network changes without closing connections, the first message after that can wait 15 seconds and fail.
- Microsoft still does not know many place names.
- The Korean, Spanish and Portuguese entries have not been checked by a speaker.
