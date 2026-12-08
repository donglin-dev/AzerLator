import unittest

from azerlator.channel_services import ROW_CHANNELS, ChannelServices, channel_entry
from azerlator.chat_source import CHANNEL_CODES
from azerlator.translation_provider import TranslationProvider

MICROSOFT, GOOGLE, OPENAI = TranslationProvider


class ChannelServicesTests(unittest.TestCase):
    def test_every_channel_follows_the_default(self):
        self.assertEqual(len(CHANNEL_CODES), 15)
        for default in (None, *TranslationProvider):
            services = ChannelServices(default)
            with self.subTest(default=default):
                self.assertEqual({services.service_for(channel, None) for channel in CHANNEL_CODES.values()}, {default})
                self.assertEqual(services.used(), frozenset({default} - {None}))

    def test_trade_and_general_are_separate(self):
        services = ChannelServices(OPENAI).with_choice(("trade", ""), MICROSOFT)
        self.assertIs(services.service_for("trade", "Trade - City"), MICROSOFT)
        self.assertIs(services.service_for("general", "General - Elwynn Forest"), OPENAI)
        self.assertEqual(services.used(), {OPENAI, MICROSOFT})

    def test_numbered_channels_are_matched_by_name(self):
        services = ChannelServices(OPENAI).with_choice(channel_entry("channel", "World"), MICROSOFT)
        self.assertIs(services.service_for("channel", "world"), MICROSOFT)
        self.assertIs(services.service_for("channel", "LookingForGroup"), OPENAI)
        self.assertIs(services.service_for("channel", None), OPENAI)
        self.assertEqual(channel_entry("channel", "LocalDefense - Elwynn Forest"), ("channel", "LocalDefense"))
        self.assertEqual(channel_entry("channel", "LocalDefense - Westfall"), ("channel", "LocalDefense"))
        replaced = services.with_choice(("channel", "WORLD"), GOOGLE)
        self.assertEqual(replaced.chosen, (("channel", "WORLD", GOOGLE),))

    def test_both_whispers_share_one_choice(self):
        services = ChannelServices(OPENAI).with_choice(("whisper", ""), GOOGLE)
        self.assertEqual([services.service_for(channel, None) for channel in ("whisper", "bnet_whisper", "say")],
                         [GOOGLE, GOOGLE, OPENAI])

    def test_a_choice_equal_to_the_default_is_kept(self):
        trade = ("trade", "")
        services = ChannelServices(MICROSOFT).with_choice(trade, MICROSOFT)
        self.assertIs(services.chosen_for(trade), MICROSOFT)
        changed = ChannelServices(OPENAI, services.chosen)
        self.assertIs(changed.service_for("trade", None), MICROSOFT)
        followed = changed.with_choice(trade, None)
        self.assertIsNone(followed.chosen_for(trade))
        self.assertIs(followed.service_for("trade", None), OPENAI)

    def test_services_in_use_are_listed_with_the_default_first(self):
        services = ChannelServices(OPENAI).with_choice(("general", ""), GOOGLE).with_choice(("trade", ""), MICROSOFT)
        self.assertEqual(services.in_order(), (OPENAI, MICROSOFT, GOOGLE))
        self.assertEqual(ChannelServices(None).in_order(), ())

    def test_rows_hold_every_fixed_channel_once(self):
        self.assertEqual(ROW_CHANNELS, (
            "say", "yell", "party", "raid", "instance", "general", "trade", "guild", "officer", "raid_warning",
            "emote", "community", "whisper",
        ))


if __name__ == "__main__":
    unittest.main()
