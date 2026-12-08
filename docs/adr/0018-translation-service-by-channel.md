# ADR 0018: A translation service for each channel

**Status** Implemented on 2026-12-08. Not tried in the game yet. Adds to [ADR 0016](0016-browser-translation-services.md).

## Context

Trade chat is busy and much of it is not worth paying a language model for. With one service for everything, a player had to choose between cheap trade chat and good translations for the group.

## Options considered

| Option | Trade-off |
| --- | --- |
| A window that lists every channel, opened from the main window (chosen) | One more button in the main window, and every channel can be changed directly. |
| List only the changed channels in the main window | Differences are visible at a glance, but adding one takes an extra step. |
| List every channel in the main window | The main window becomes much longer. |
| Put it in the overlay's channel menu | It is rarely changed while playing, so it does not belong in the overlay. |

## Decision

1. **A default and exceptions.** The service chosen in the main window is the default. Each channel can be given another one. Only these exceptions are stored, so a player who never opens the window keeps the same service and the same requests as before.
2. **Chat goes only to the company chosen for its channel.** Every waiting message remembers its service, and a worker checks again right before sending. When a channel changes its service, messages that are waiting or not answered yet go to the new one without earlier messages, so old chat is not passed on as context. A message that was already sent reaches both companies. The same applies when a new key or address is saved, because the address can belong to another company. A test runs every order of up to five events and checks each request.
3. **One queue for each service.** Each holds up to 128 messages, so a flood in Trade cannot push out the group's messages. OpenAI gets up to three requests at once, Microsoft and Google one each, 1 second apart. The rules for busy channels, messages without letters and shorthand apply only to Microsoft and Google.
4. **A failure stops one service.** Refusals, a rejected key, a missing model, used-up credit and the daily limit stop only the channels of that service. Nothing is retried or moved to another service automatically. A stopped channel shows nothing instead of the original text, because untranslated trade chat would push the group's translations out of view.
5. **The reason can be dismissed.** The overlay shows one reason for each service, not for each channel, and only one at a time. It disappears when no ticked channel uses the service any more, or when the player closes it while another service still works.
6. **The switch stays on.** An error no longer turns live translation off. After the key, the model or the credit has been fixed, translation continues by itself. Refreshing the models makes only the OpenAI channels wait.
7. **OpenAI needs a working key first.** It can be chosen once a key and a model are saved. A key that is rejected while running does not change the choice. A new player who saves a key and chooses a model gets OpenAI as the default without another click.
8. **Numbered channels go by name.** The part before ` - ` counts and case does not, so `LocalDefense` keeps its service in every zone. Official channels and channels created by players are not told apart, because the older channel selection did not store which kind a name was. Names that were only heard are kept in memory and never written to disk.
9. **Replies use the default service.**

## Consequences

- AzerLator can be connected to three companies at the same time. The overlay's settings page lists each of them.
- At startup only services that are in use are connected.
- Refreshing the models loses the earlier messages that OpenAI gets as context, up to five for each channel.
