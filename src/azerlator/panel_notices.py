from dataclasses import dataclass, replace
from enum import StrEnum

from azerlator.api_errors import BrowserEndpointChanged, BrowserRefused
from azerlator.channel_services import ChannelEntry
from azerlator.openai_client import provider_label
from azerlator.panel_jobs import TranslationJobs
from azerlator.panel_service import ServiceControl
from azerlator.panel_state import PanelState, View
from azerlator.panel_text import channel_label, text
from azerlator.translation_provider import (
    BROWSER_PROVIDERS,
    TranslationProvider,
    service_name,
)


class StopAction(StrEnum):
    RETRY = "retry"
    SETUP = "setup"
    USAGE = "usage"


@dataclass(frozen=True)
class StopNotice:
    provider: TranslationProvider | None
    text: str
    action: StopAction
    browser: bool = False
    dismissible: bool = False
    paused: bool = False
    alert: bool = True


def stop_notices(state: PanelState, jobs: TranslationJobs, service: ServiceControl) -> tuple[StopNotice, ...]:
    if state.provider is None:
        return (StopNotice(None, text.CHOOSE_SERVICE, StopAction.SETUP, alert=False),)
    translating = state.translating()
    concerned = (state.provider, *(provider for provider in TranslationProvider
                                   if provider in translating and provider is not state.provider))
    found = {provider: notice for provider in concerned
             if (notice := _whole_notice(provider, state, jobs, service, translates=provider in translating))}
    working = translating.keys() - found.keys()
    dismissed = state.dismissed - ({state.provider} if state.view is View.REPLY else set())
    if working:
        found = {provider: replace(notice, dismissible=True) if provider not in translating
                 else replace(notice, dismissible=True, text=_part_text(notice, state, jobs, translating[provider]))
                 for provider, notice in found.items() if provider not in dismissed}
    notices = sorted(found.values(), key=lambda notice: notice.action is StopAction.USAGE)
    if len(notices) < 2:
        return tuple(notices)
    return tuple(replace(notice, text=notice.text + text.NOTICE_COUNT.format(number, len(notices)))
                 for number, notice in enumerate(notices, 1))


def _whole_notice(
    provider: TranslationProvider, state: PanelState, jobs: TranslationJobs, service: ServiceControl, *,
    translates: bool,
) -> StopNotice | None:
    browser = provider in BROWSER_PROVIDERS
    action = StopAction.SETUP if service.needs_setup(provider) else StopAction.RETRY
    if provider in state.stops:
        reason = str(state.stops[provider])
        return StopNotice(provider, reason if browser else text.PAUSED_STATUS.format(reason), action, browser,
                          paused=True)
    if provider in jobs.unready():
        return StopNotice(provider, _unready_reason(jobs), action, alert=bool(jobs.model_error))
    if translates and state.live_enabled and provider in state.over_limit:
        return StopNotice(provider, text.LIMIT_REACHED_STATUS, StopAction.USAGE)
    return None


def _unready_reason(jobs: TranslationJobs) -> str:
    if not jobs.connected(TranslationProvider.OPENAI):
        return jobs.model_error or text.SERVICE_NOT_CONNECTED
    return text.TYPED_MODEL_NOTE if jobs.typed_model else text.CHOOSE_MODEL


def _part_text(
    notice: StopNotice, state: PanelState, jobs: TranslationJobs, channels: frozenset[ChannelEntry],
) -> str:
    paused = text.ITS_CHANNELS
    if len(channels) == 1 and notice.provider is not state.provider:
        (channel, name), = channels
        paused = text.ONE_CHANNEL.format(name or channel_label(channel))
    if notice.action is StopAction.USAGE:
        return text.PART_LIMIT.format(provider_label(state.settings.api_base_url), paused)
    error = state.stops.get(notice.provider)
    if isinstance(error, BrowserRefused):
        return text.PART_REFUSED.format(service_name(notice.provider), paused)
    if isinstance(error, BrowserEndpointChanged):
        return text.PART_CHANGED.format(service_name(notice.provider), paused)
    reason = _unready_reason(jobs) if error is None else str(error)
    end = "" if reason.endswith(text.SENTENCE_END) else text.SENTENCE_END
    return text.PART_OTHER.format(reason + end, paused)
