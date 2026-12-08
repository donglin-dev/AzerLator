from dataclasses import dataclass, replace

from azerlator.chat_source import SELECTABLE_CHANNELS, WHISPER_CHANNELS
from azerlator.translation_provider import TranslationProvider, provider_from

NAMED_CHANNEL = "channel"
WHISPER_ROW_CHANNEL = "whisper"
ROW_CHANNELS = (*(channel for channel in SELECTABLE_CHANNELS if channel != NAMED_CHANNEL), WHISPER_ROW_CHANNEL)
INTERFACE_ORDER = tuple(TranslationProvider)

type ChannelEntry = tuple[str, str]


def channel_entry(channel: str, scope: str | None) -> ChannelEntry:
    if channel in WHISPER_CHANNELS:
        return WHISPER_ROW_CHANNEL, ""
    return channel, (scope or "").partition(" - ")[0] if channel == NAMED_CHANNEL else ""


def _same(first: ChannelEntry, second: ChannelEntry) -> bool:
    return first[0] == second[0] and first[1].casefold() == second[1].casefold()


@dataclass(frozen=True)
class ChannelServices:
    default: TranslationProvider | None
    chosen: tuple[tuple[str, str, TranslationProvider], ...] = ()

    def chosen_for(self, entry: ChannelEntry) -> TranslationProvider | None:
        return next((provider for channel, name, provider in self.chosen if _same((channel, name), entry)), None)

    def service_for(self, channel: str, scope: str | None) -> TranslationProvider | None:
        return self.chosen_for(channel_entry(channel, scope)) or self.default

    def used(self) -> frozenset[TranslationProvider]:
        chosen = frozenset(provider for _channel, _name, provider in self.chosen)
        return chosen if self.default is None else chosen | {self.default}

    def in_order(self) -> tuple[TranslationProvider, ...]:
        return tuple(sorted(self.used(), key=lambda provider: (provider is not self.default, INTERFACE_ORDER.index(provider))))

    def with_choice(self, entry: ChannelEntry, provider: TranslationProvider | None) -> ChannelServices:
        others = tuple(choice for choice in self.chosen if not _same((choice[0], choice[1]), entry))
        return replace(self, chosen=others if provider is None else (*others, (*entry, provider)))


def choices_from(saved: tuple[tuple[str, str, str], ...]) -> tuple[tuple[str, str, TranslationProvider], ...]:
    return tuple((channel, name, TranslationProvider(service)) for channel, name, service in saved)


def choices_from_json(value: object) -> tuple[tuple[str, str, str], ...]:
    services = ChannelServices(None)
    for item in value if isinstance(value, list | tuple) else ():
        if not isinstance(item, list | tuple) or len(item) != 3 or not all(isinstance(part, str) for part in item):
            continue
        channel, name, service = item
        entry, provider = channel_entry(channel, name), provider_from(service)
        if provider is not None and (channel in ROW_CHANNELS or (channel == NAMED_CHANNEL and entry[1])):
            services = services.with_choice(entry, provider)
    return tuple((channel, name, provider.value) for channel, name, provider in services.chosen)
