from dataclasses import dataclass

from azerlingo.auth import APIKeyRejected, APIKeyRequired
from azerlingo.credentials import CredentialStore
from azerlingo.openai_client import (
    InvalidBaseURL,
    ModelUnavailable,
    normalize_base_url,
)
from azerlingo.panel_jobs import TranslationJobs
from azerlingo.panel_saved_settings import SavedSettings
from azerlingo.panel_text import text

SETUP_ERRORS = (APIKeyRequired, APIKeyRejected, ModelUnavailable)


@dataclass(frozen=True)
class ServiceView:
    base_url: str
    key_saved: bool
    models: tuple[str, ...]
    model: str
    typed_model: bool
    busy: bool
    ready: bool
    error: str


class ServiceControl:
    def __init__(self, saved: SavedSettings, jobs: TranslationJobs, credentials: CredentialStore) -> None:
        self._saved = saved
        self._state = saved.state
        self._jobs = jobs
        self._credentials = credentials

    def view(self) -> ServiceView:
        jobs = self._jobs
        settings = self._state.settings
        listed = next((label for label, option in jobs.models.items() if option.id == settings.model_id), "")
        return ServiceView(
            base_url=settings.api_base_url,
            key_saved=self._credentials.saved(),
            models=tuple(jobs.models),
            model=settings.model_id if jobs.typed_model else listed,
            typed_model=jobs.typed_model,
            busy=jobs.model_job is not None,
            ready=jobs.ready(),
            error=jobs.model_error or self._state.pause_reason,
        )

    def save(self, base_url: str, new_key: str) -> str:
        if self._jobs.model_job is not None:
            return ""
        new_key = new_key.strip()
        try:
            address = normalize_base_url(base_url)
        except InvalidBaseURL as error:
            return str(error)
        if address != self._state.settings.api_base_url and not new_key:
            return text.BASE_URL_NEEDS_KEY
        self._jobs.request_models(address, new_key)
        return ""

    def reload(self) -> None:
        error = self.save(self._state.settings.api_base_url, "")
        if error:
            self._state.error = error

    def needs_setup(self) -> bool:
        if self._state.pause_error is not None:
            return isinstance(self._state.pause_error, SETUP_ERRORS)
        return self._jobs.service is not None and not self._jobs.ready()

    def choose_model(self, label: str) -> bool:
        option = self._jobs.models.get(label)
        return option is not None and self._use_model(option.id)

    def type_model(self, model_id: str) -> bool:
        model_id = model_id.strip()
        if not self._jobs.typed_model or not model_id:
            return False
        return self._use_model(model_id)

    def _use_model(self, model_id: str) -> bool:
        if not self._saved.persist(model_id=model_id):
            return False
        self._jobs.model_error = ""
        if isinstance(self._state.pause_error, ModelUnavailable):
            self._state.resume()
        self._jobs.apply_policy()
        return True
