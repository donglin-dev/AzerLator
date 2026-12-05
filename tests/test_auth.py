import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from azerlator.auth import APIKeyRequired
from azerlator.credentials import CredentialStore
from azerlator.openai_client import OpenAIClient


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.http = self.enterContext(httpx.Client(transport=httpx.MockTransport(self.serve)))

    def serve(self, request):
        self.requests.append(request)
        return httpx.Response(200, json={"object": "list", "data": []})

    def test_missing_api_key_prevents_network_requests(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}), self.assertRaises(APIKeyRequired):
            OpenAIClient(self.http)
        self.assertEqual(self.requests, [])

    def test_missing_api_key_message_does_not_name_a_provider(self):
        with self.assertRaises(APIKeyRequired) as failure:
            OpenAIClient(self.http, api_key="")
        self.assertEqual(str(failure.exception), "请配置有效的 API Key。")

    def test_uses_api_key_from_environment(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": " demo-environment-key "}):
            OpenAIClient(self.http).list_models()
        self.assertEqual(self.requests[0].headers["Authorization"], "Bearer demo-environment-key")

    def test_explicit_key_overrides_environment(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "demo-environment-key"}):
            OpenAIClient(self.http, api_key="demo-explicit-key").list_models()
        self.assertEqual(self.requests[0].headers["Authorization"], "Bearer demo-explicit-key")

    def test_rejects_invalid_key_before_sending_request(self):
        for value in ["", " ", "demo\nkey", "demo key", "示例密钥", "demo\x00key"]:
            with self.subTest(value=value), self.assertRaises(APIKeyRequired):
                OpenAIClient(self.http, api_key=value)
        self.assertEqual(self.requests, [])

    @unittest.skipUnless(sys.platform == "win32", "Windows DPAPI")
    def test_stored_key_is_encrypted_and_usable_from_a_new_instance(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        store = CredentialStore(directory)
        self.assertIsNone(store.load())
        store.save("first-demo-secret")
        store.save("replacement-demo-secret")
        reopened = CredentialStore(directory)
        self.assertEqual(reopened.load(), "replacement-demo-secret")
        parts = [path.read_bytes() for path in directory.iterdir() if path.is_file()]
        self.assertTrue(parts)
        self.assertTrue(all(b"demo-secret" not in part for part in parts))
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            OpenAIClient(self.http, credential_store=reopened).list_models()
        self.assertEqual(self.requests[0].headers["Authorization"], "Bearer replacement-demo-secret")
