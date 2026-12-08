import json
from unittest.mock import patch

import httpx
from panel_case import PanelCase

from azerlator.auth import APIKeyRejected, APIKeyRequired
from azerlator.credentials import CredentialStore
from azerlator.openai_client import ModelUnavailable, QuotaExceeded
from azerlator.panel_state import View
from azerlator.settings import SettingsStore
from azerlator.translation_provider import TranslationProvider

OPENAI = TranslationProvider.OPENAI


class PanelServiceTests(PanelCase):
    def save(self, address, key):
        error = self.panel.service.save(address, key)
        self.wait_until(lambda: self.panel.jobs.model_job is None)
        return error

    def view(self):
        return self.panel.service.view()

    def test_view_describes_the_service_in_use_after_start(self):
        view = self.view()
        self.assertEqual((view.base_url, view.models, view.model), ("", ("GPT-6 Luna  (gpt-6-luna)",), "GPT-6 Luna  (gpt-6-luna)"))
        self.assertEqual((view.typed_model, view.busy, view.ready, view.error), (False, False, True, ""))

    def test_saving_base_url_and_key_lists_compatible_models(self):
        self.assertEqual(self.save("  https://api.deepseek.com/v1/ ", "compatible-demo-key"), "")
        self.assertEqual([str(request.url) for request in self.compatible_requests],
                         ["https://api.deepseek.com/v1/models"])
        self.assertEqual(self.compatible_requests[0].headers["Authorization"], "Bearer compatible-demo-key")
        self.assertEqual(self.view().models, ("deepseek-chat", "deepseek-reasoner"))
        self.assertEqual(self.stored_settings().api_base_url, "https://api.deepseek.com/v1")
        self.assertEqual(self.view().base_url, "https://api.deepseek.com/v1")
        self.assertEqual(CredentialStore(self.profile).load(), "compatible-demo-key")
        self.assertFalse(self.view().ready)
        self.assertTrue(self.panel.service.choose_model("deepseek-chat"))
        self.assertEqual(self.stored_settings().model_id, "deepseek-chat")
        self.assertEqual(self.view().model, "deepseek-chat")
        self.assertTrue(self.view().ready)

    def test_view_tells_whether_a_key_is_saved_without_holding_it(self):
        self.assertFalse(self.view().key_saved)
        self.save("https://api.deepseek.com/v1", "compatible-demo-key")
        view = self.view()
        self.assertTrue(view.key_saved)
        self.assertNotIn("compatible-demo-key", repr(view))

    def test_view_is_busy_while_models_are_loading(self):
        self.panel.service.save("https://api.deepseek.com/v1", "compatible-demo-key")
        self.assertTrue(self.view().busy)
        self.assertEqual(self.panel.service.save("https://example.com/v1", "another-demo-key"), "")
        self.wait_until(lambda: self.panel.jobs.model_job is None)
        self.assertFalse(self.view().busy)
        self.assertEqual(self.stored_settings().api_base_url, "https://api.deepseek.com/v1")

    def test_typed_model_when_list_unavailable(self):
        self.compatible_models = httpx.Response(404, json={"error": {"message": "not found"}})
        self.save("https://api.deepseek.com", "compatible-demo-key")
        self.assertTrue(self.view().typed_model)
        self.assertFalse(self.panel.jobs.ready())
        self.assertIn("填写模型名", self.panel._status.get())
        self.assertTrue(self.panel.service.type_model(" typed-model "))
        self.assertEqual(self.stored_settings().model_id, "typed-model")
        self.assertEqual(self.view().model, "typed-model")
        self.assertTrue(self.panel.jobs.ready())
        self.panel.header.tabs.select(1)
        self.wait_until(lambda: self.panel.state.view == View.REPLY)
        self.panel.reply_page.draft.insert("1.0", "等我一下。")
        self.wait_until(lambda: self.panel.state.reply_draft == "等我一下。")
        self.panel.reply_page.preview.invoke()
        self.wait_until(lambda: self.panel.state.copy_text == "兼容接口译文")
        request = self.compatible_requests[-1]
        self.assertEqual(str(request.url), "https://api.deepseek.com/chat/completions")
        self.assertEqual(json.loads(request.content)["model"], "typed-model")

    def test_empty_typed_model_is_not_saved(self):
        self.compatible_models = httpx.Response(404, json={"error": {"message": "not found"}})
        self.save("https://api.deepseek.com", "compatible-demo-key")
        self.assertFalse(self.panel.service.type_model("   "))
        self.assertEqual(self.stored_settings().model_id, "")

    def test_typed_model_survives_restart(self):
        self.compatible_models = httpx.Response(404, json={"error": {"message": "not found"}})
        self.save("https://api.deepseek.com", "compatible-demo-key")
        self.panel.service.type_model("typed-model")
        self.reopen()
        self.wait_until(lambda: self.panel.jobs.model_job is None)
        self.assertEqual(self.view().model, "typed-model")
        self.assertEqual(self.view().base_url, "https://api.deepseek.com")
        self.assertTrue(self.panel.jobs.ready())

    def test_invalid_base_url_is_rejected_before_request(self):
        self.assertEqual(self.save("http://192.168.1.5/v1", "compatible-demo-key"), "接口地址须以 https:// 开头")
        self.assertEqual(self.compatible_requests, [])
        self.assertEqual(self.stored_settings().api_base_url, "")
        self.assertIsNone(CredentialStore(self.profile).load())
        self.assertTrue(self.panel.jobs.ready())
        self.assertEqual(self.panel._status.get(), "")

    def test_changing_base_url_requires_its_key(self):
        self.assertEqual(self.save("https://api.deepseek.com/v1", "  "),
                         "更换接口地址时，请同时填入该接口的 API Key。")
        self.assertEqual(self.compatible_requests, [])
        self.assertEqual(self.stored_settings().api_base_url, "")

    def test_rejected_key_keeps_saved_base_url(self):
        self.save("https://api.deepseek.com/v1", "compatible-demo-key")
        self.compatible_models = httpx.Response(401, json={"error": {"message": "Authentication Fails"}})
        self.save("https://api.deepseek.com/v1", "wrong-demo-key")
        self.assertIn("api.deepseek.com 的 API Key", self.panel._status.get())
        self.assertIn("api.deepseek.com 的 API Key", self.view().error)
        self.assertEqual(self.stored_settings().api_base_url, "https://api.deepseek.com/v1")
        self.assertEqual(self.view().base_url, "https://api.deepseek.com/v1")
        self.assertEqual(CredentialStore(self.profile).load(), "compatible-demo-key")

    def test_error_of_a_failed_request_goes_away_after_the_next_success(self):
        self.compatible_models = httpx.Response(401, json={"error": {"message": "Authentication Fails"}})
        self.save("https://api.deepseek.com/v1", "wrong-demo-key")
        self.assertTrue(self.view().error)
        self.compatible_models = httpx.Response(200, json={"data": [{"id": "deepseek-chat"}]})
        self.save("https://api.deepseek.com/v1", "compatible-demo-key")
        self.assertEqual(self.view().error, "")

    def test_failed_settings_save_keeps_previous_address_and_key(self):
        with patch.object(SettingsStore, "save", side_effect=OSError):
            self.save("https://api.deepseek.com/v1", "compatible-demo-key")
        self.assertIsNone(CredentialStore(self.profile).load())
        self.assertEqual(self.stored_settings().api_base_url, "")
        self.assertEqual(self.panel.jobs.services[OPENAI]._client.provider, "OpenAI")
        self.assertEqual(self.panel._status.get(), "无法保存本地设置。")
        self.assertEqual(self.view().error, "无法保存本地设置。")

    def test_failed_key_save_restores_previous_address(self):
        with patch.object(CredentialStore, "save", side_effect=OSError):
            self.save("https://api.deepseek.com/v1", "compatible-demo-key")
        self.assertIsNone(CredentialStore(self.profile).load())
        self.assertEqual(self.stored_settings().api_base_url, "")
        self.assertEqual(self.stored_settings().model_id, "gpt-6-luna")
        self.assertEqual(self.panel.jobs.services[OPENAI]._client.provider, "OpenAI")
        self.assertEqual(self.view().error, "无法保存本地 API Key。")

    def test_saved_model_missing_from_the_list_is_reported_and_cleared_by_choosing(self):
        self.compatible_models = httpx.Response(200, json={"data": [{"id": "deepseek-chat"}]})
        self.save("https://api.deepseek.com/v1", "compatible-demo-key")
        self.panel.service.choose_model("deepseek-chat")
        self.compatible_models = httpx.Response(200, json={"data": [{"id": "deepseek-reasoner"}]})
        self.panel.service.reload()
        self.wait_until(lambda: self.panel.jobs.model_job is None)
        self.assertEqual(self.view().model, "")
        self.assertEqual(self.view().error, "已保存的模型对当前密钥不可用，请重新选择。")
        self.assertTrue(self.panel.service.choose_model("deepseek-reasoner"))
        self.assertEqual(self.view().error, "")
        self.assertTrue(self.view().ready)

    def test_unknown_model_label_changes_nothing(self):
        self.assertFalse(self.panel.service.choose_model("no such model"))
        self.assertEqual(self.stored_settings().model_id, "gpt-6-luna")

    def test_model_chosen_while_translating_is_used_by_the_next_message(self):
        self.save("https://api.deepseek.com/v1", "compatible-demo-key")
        self.panel.service.choose_model("deepseek-chat")
        self.wait_until(lambda: self.panel.settings_page.live_button.instate(["!disabled"]))
        self.start_live()
        self.add_messages(("A", "Line 1"))
        self.wait_until(lambda: self.sent == ["Line 1"] and not self.panel.jobs.live_jobs)
        self.panel.service.choose_model("deepseek-reasoner")
        self.assertTrue(self.panel.state.live_enabled)
        self.add_messages(("A", "Line 1"), ("B", "Line 2"))
        self.wait_until(lambda: self.sent == ["Line 1", "Line 2"])
        models = [json.loads(request.content)["model"] for request in self.compatible_requests
                  if request.url.path.endswith("/chat/completions")]
        self.assertEqual(models, ["deepseek-chat", "deepseek-reasoner"])

    def test_setup_is_needed_for_key_and_model_problems_only(self):
        service = self.panel.service
        self.assertFalse(service.needs_setup())
        for error, expected in ((APIKeyRequired("x"), True), (APIKeyRejected("x"), True),
                                (ModelUnavailable("x"), True), (QuotaExceeded("x"), False)):
            with self.subTest(error=type(error).__name__):
                self.panel.state.resume(OPENAI)
                self.panel.state.record_error(error)
                self.assertIs(service.needs_setup(), expected)
        self.panel.state.resume(OPENAI)
        self.panel.jobs.models = {}
        self.assertTrue(service.needs_setup())
        self.panel.jobs.connect(None)
        self.assertFalse(service.needs_setup())
