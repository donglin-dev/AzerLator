# ADR 0016: Microsoft and Google translation without an API key

**Status** Implemented on 2026-12-07. The user played with Microsoft for one or two hours and with Google for a while and noticed no refusal. Adds to [ADR 0002](0002-chatgpt-authorization-and-translation.md). [ADR 0019](0019-live-translation-speed-and-game-terms.md) spells out far more shorthand.

## Context

Until now a player had to get an API key before anything was translated. Players should be able to translate right after installing, without an account and without a key.

## Options considered

| Option | Trade-off |
| --- | --- |
| Call the endpoints that browsers use, for both Microsoft and Google (chosen) | Nothing to sign up for. It goes against the terms of both companies, can stop working at any time, and Microsoft keeps the text. |
| Microsoft only | One option less that often fails, the same drawbacks otherwise. |
| The official Azure Translator | Within the terms, the text is not kept, and there is a free monthly allowance. Every player would need an Azure account with a payment card. |

## Decision

1. **The player chooses.** The main window offers Microsoft, Google, and OpenAI or a compatible endpoint. None is selected in advance, so chat never goes to a company the player did not choose. Until then AzerLator connects to no translation service. A player who already has a saved key or model, or runs from source with `OPENAI_API_KEY`, keeps OpenAI. This guess is written to the settings file only when the file could be read completely.
2. **Endpoints.** Microsoft is `edge.microsoft.com/translate/translatetext`, Google is `translate.googleapis.com/translate_a/single` with `client=gtx`. Neither is documented for other programs.
3. **No way around a refusal.** Requests carry `AzerLator/<version>` as the user agent. AzerLator does not pose as a browser or as a Google extension, does not borrow keys, sends no cookies, does not follow redirects and does not solve captchas. After 401, 403, 429 or a redirect, translation pauses until the player retries. Another 4xx status or an unreadable answer means that the endpoint has changed and pauses too. After a server error, a timeout or a lost connection, that one message is shown as written and the next one is sent. Nothing is repeated and no other service is used automatically.
4. **What is sent.** The text of the current message or the reply draft, without earlier messages and without the translation style. Whispers still need the whisper switch. Google receives the text in the address of the request, so addresses are never logged.
5. **Pace.** One request at a time, with at least 1 second between two starts. Neither company publishes a limit, so the 1 second is an estimate. The wait for an answer is 5 seconds instead of 15, because a slow answer holds up every message behind it.
6. **Microsoft over IPv4.** Connections to Microsoft use IPv4 when the computer has it, and IPv6 otherwise. On the test computer, 9 of 13 connections over IPv6 were reset before any request was sent, and all 5 over IPv4 worked. Other sites worked over IPv6. Whether the route or Microsoft causes this is not known. If Microsoft were limiting that IPv6 range, using IPv4 would get around the limit. The user accepted that. A failed connection is not tried again, and Google and OpenAI are not affected.
7. **Busy channels wait.** General, Trade and the other numbered channels are translated after everything else. A message from them that has waited 15 seconds is shown as written, because by then the conversation has moved on.
8. **Game shorthand is spelled out.** These services do not know the game: they turned `omw` into an exclamation and `Deadmines` into land mines. `game_shorthand.py` replaces shorthand with a clear meaning before a live message is sent. Words with two meanings are replaced only where the rest of the message settles it, or not at all: `pst` is a time zone unless the message is about trading or a group, and `5 dps` can be a weapon. Item names in brackets, web addresses and messages with Chinese, Japanese or Korean characters are left alone.
9. **Messages without letters are not sent.** Google turned `666` into “Chapter 666”.
10. **Usage.** These requests have no tokens. They are not counted, and the daily limit does not stop them.

11. **Switching keeps translating.** If live translation was on, also when the old service had paused because of a refusal, it continues with the new service. If it was off, it stays off. Answers of the old service are no longer shown. Messages that were waiting or not answered yet go to the new service, so a few are sent to both. While the OpenAI models load, new messages wait. If the new service cannot be used, those messages are dropped, the overlay shows the reason, and translation continues once the service is ready. At first switching turned live translation off, and during the trial the user took that for a failure. [ADR 0018](0018-translation-service-by-channel.md) lets each channel use its own service, and changes what happens when the models are refreshed or no key is saved.

## Terms and privacy

- The Microsoft Services Agreement (effective 2026-09-30) forbids using a service in an unauthorized way and getting around access restrictions.
- The Google Terms of Service (effective 2026-07-30) forbid automated access that goes against `robots.txt`, and the `robots.txt` of `translate.googleapis.com` disallows `/translate_a/`.
- No report was found of a player losing an account over this. The known consequence is that a network address is limited for a while.
- Microsoft states that text from page translation in Edge is kept, without identifying information, to improve the service. No such statement was found for Google, so the interface says that either company may keep the text.

The main window always shows this risk below the three choices, also before anything is chosen.

## Trial on 2026-12-07

Made-up sentences were sent to the real services, one per second. All 38 to Google succeeded. Of 40 to Microsoft, 37 succeeded. The other 3 were connections that were reset before anything was sent, which led to item 6. With that change, two more sentences over two new connections succeeded. Neither company answered with a refusal. “Looking for 1 more tank” became a vehicle at both, and “tank player” did not, so that phrase is spelled out too.

## Consequences

- Either service can fail on any day, and then needs a new version or another choice.
- Translations of game talk are worse than with a language model. Styles and term explanations are not available.
- Tests use stand-ins and never connect to Microsoft or Google.
