import unittest
from datetime import UTC, datetime

from azerlator.channel_services import ChannelServices
from azerlator.chat_source import ChatMessage, ChatTab
from azerlator.live_translation import LiveTranslation, LiveTranslationPolicy
from azerlator.translation import TranslationResult
from azerlator.translation_provider import TranslationProvider

MICROSOFT, GOOGLE, OPENAI = TranslationProvider
TAB = ChatTab(8, 1, 1)
TRADE = ("trade", "")
MESSAGES = {channel: ChatMessage(channel, "Tank", "Hello there", datetime(2026, 12, 8, tzinfo=UTC))
            for channel in ("trade", "party")}
LENGTH = 5


class Violation(Exception):
    pass


class Recorder:
    def __init__(self, world, provider):
        self.world = world
        self.provider = provider

    def translate(self, _request, *, before_submit=None):
        before_submit()
        self.world.check_request(self.provider)
        return TranslationResult("译文")


class World:
    def __init__(self):
        self.services = ChannelServices(OPENAI)
        self.stopped = frozenset()
        self.tasks = []
        self.results = []
        self.running = None
        self.live = LiveTranslation({provider: Recorder(self, provider) for provider in (MICROSOFT, OPENAI)})
        self.configure(self.services, self.stopped)
        self.live.receive(TAB, [])

    def configure(self, services, stopped):
        unchanged = (services, stopped) == (self.services, self.stopped)
        self.services, self.stopped = services, stopped
        self.live.configure(LiveTranslationPolicy(enabled=True, model_id="m", services=self.services,
                                                  stopped=self.stopped))
        return not unchanged

    def receive(self, channel):
        self.live.receive(TAB, [MESSAGES[channel]])
        return True

    def set_trade(self, provider):
        if self.services.chosen_for(TRADE) is provider:
            return False
        return self.configure(self.services.with_choice(TRADE, provider), self.stopped)

    def set_default(self, provider):
        return self.configure(ChannelServices(provider, self.services.chosen), self.stopped)

    def stop(self, *providers):
        return self.configure(self.services, frozenset(providers))

    def take(self):
        taken = [task for provider in (MICROSOFT, OPENAI) if (task := self.live.take(provider)) is not None]
        self.tasks += taken
        return bool(taken)

    def run(self, index):
        if len(self.tasks) <= abs(index):
            return False
        task = self.running = self.tasks.pop(index)
        if self.live.translate(task) is not None:
            self.results.append(task)
            self.check_results()
        self.live.finish(task)
        return True

    def check_request(self, provider):
        wanted = self.services.service_for(self.running.message.channel, None)
        if provider is not wanted or provider in self.stopped:
            raise Violation(f"{self.running.message.channel} went to {provider}, not {wanted}; stopped {self.stopped}")

    def check_results(self):
        shown = [task.item.order for task in self.results if self.live.is_current(task)]
        if len(shown) != len(set(shown)):
            raise Violation("one message has two current results")


ACTIONS = {
    "trade message": lambda world: world.receive("trade"),
    "party message": lambda world: world.receive("party"),
    "trade to Microsoft": lambda world: world.set_trade(MICROSOFT),
    "trade to OpenAI": lambda world: world.set_trade(OPENAI),
    "trade to default": lambda world: world.set_trade(None),
    "default Microsoft": lambda world: world.set_default(MICROSOFT),
    "default OpenAI": lambda world: world.set_default(OPENAI),
    "stop Microsoft": lambda world: world.stop(MICROSOFT),
    "resume Microsoft": lambda world: world.stop(),
    "take": World.take,
    "run the earliest": lambda world: world.run(0),
    "run the latest": lambda world: world.run(-1),
}

CHECKED_ACTIONS = ("run the earliest", "run the latest")


class ChannelServiceOrderTests(unittest.TestCase):
    def test_every_order_of_events_sends_chat_only_to_the_chosen_service(self):
        unexplored = [()]
        complete = 0
        while unexplored:
            names = unexplored.pop()
            changed = True
            world = World()
            try:
                for name in names:
                    changed = ACTIONS[name](world)
            except Violation as violation:
                self.fail(f"{violation} after {' / '.join(names)}")
            if changed and len(names) < LENGTH:
                last = len(names) == LENGTH - 1
                unexplored += [(*names, name) for name in (CHECKED_ACTIONS if last else ACTIONS)]
            elif changed:
                complete += 1
        self.assertGreater(complete, 300)


if __name__ == "__main__":
    unittest.main()
