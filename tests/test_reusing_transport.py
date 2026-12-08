import json
import re
import socket
import threading
import unittest
import unittest.mock
from threading import Event, Thread
from time import monotonic, sleep

import httpx

from azerlator.openai_client import ENDING_THREAD, OpenAIClient, StreamInterrupted
from azerlator.reusing_transport import ReusingTransport

MODELS = json.dumps({"data": [{"id": "gpt-6-luna"}]}).encode()
COMPLETED = json.dumps({"type": "response.completed", "response": {"status": "completed", "output": [{
    "type": "message", "role": "assistant", "status": "completed",
    "content": [{"type": "output_text", "text": "收到"}],
}]}}).encode()
CHUNKS = [
    json.dumps({"choices": [{"delta": {"content": "收到"}, "finish_reason": "stop"}]}).encode(),
    json.dumps({"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 1}}).encode(),
    b"[DONE]",
]


class LocalService:
    def __init__(self):
        self.connections = 0
        self.received = []
        self.sockets = []
        self.unreachable = set()
        self.ending = Event()
        self.ending.set()
        self.break_after = None
        self.silent_after = None
        self.trickle = False
        self.garbled_after = None
        self.break_delay = 0
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self.listener.getsockname()[1]}"
        Thread(target=self._accept, daemon=True).start()

    def close(self):
        self.ending.set()
        self.listener.close()
        for connection in self.sockets:
            connection.close()

    def change_network(self):
        self.unreachable.update(self.sockets)

    def _accept(self):
        while True:
            try:
                connection, _address = self.listener.accept()
            except OSError:
                return
            self.connections += 1
            self.sockets.append(connection)
            Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection):
        try:
            with connection, connection.makefile("rb") as stream:
                while self._answer(connection, stream):
                    pass
        except OSError:
            return

    def _answer(self, connection, stream):
        request_line = stream.readline()
        if not request_line:
            return False
        length = 0
        while (line := stream.readline()) not in (b"\r\n", b""):
            if match := re.fullmatch(rb"content-length: (\d+)\r\n", line, re.IGNORECASE):
                length = int(match[1])
        stream.read(length)
        if connection in self.unreachable:
            return True
        path = request_line.split()[1].decode()
        self.received.append(path)
        if self.break_after is not None and len(self.received) > self.break_after:
            self.break_after = None
            sleep(self.break_delay)
            return False
        if self.garbled_after is not None and len(self.received) > self.garbled_after:
            connection.sendall(b"not http\r\n\r\n")
            return False
        if self.silent_after is not None and len(self.received) > self.silent_after:
            return True
        if path.endswith("/models"):
            connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(MODELS) + MODELS)
            return True
        events = [COMPLETED] if path.endswith("/responses") else CHUNKS
        body = b"".join(b"data: " + event + b"\n\n" for event in events)
        connection.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + self._chunk(body))
        while self.trickle:
            connection.sendall(self._chunk(b": more\n\n"))
            sleep(0.05)
        self.ending.wait()
        connection.sendall(b"0\r\n\r\n")
        return True

    @staticmethod
    def _chunk(data):
        return b"%x\r\n" % len(data) + data + b"\r\n"


class ReusingTransportTests(unittest.TestCase):
    def setUp(self):
        self.service = LocalService()
        self.addCleanup(self.service.close)
        self.http = self.enterContext(httpx.Client(transport=ReusingTransport(), trust_env=False, timeout=5))

    def client(self, *, official=True):
        base_url = self.service.url + "/v1"
        client = OpenAIClient(self.http, api_key="first-demo-key", base_url=base_url)
        if official:
            client.base_url = ""
            self.enterContext(unittest.mock.patch("azerlator.openai_client.API_URL", base_url))
        return client

    def translate(self, client, before_submit=None):
        return client.respond("gpt-6-luna", instructions="Translate.", input_text="hi", output_format={},
                              before_submit=before_submit)

    def finish_reading(self):
        for thread in threading.enumerate():
            if thread.name == ENDING_THREAD:
                thread.join(5)
                self.assertFalse(thread.is_alive())

    def test_every_request_opens_a_new_connection(self):
        for official in (True, False):
            with self.subTest(official=official):
                client = self.client(official=official)
                before = self.service.connections
                for _ in range(3):
                    client.list_models()
                    self.assertEqual(self.translate(client), "收到")
                    self.finish_reading()
                self.assertEqual(self.service.connections, before + 6)

    def test_no_idle_connection_is_left(self):
        for official in (True, False):
            with self.subTest(official=official):
                client = self.client(official=official)
                client.list_models()
                self.assertEqual(self.http._transport._kept._pool.connections, [])
                self.translate(client)
                self.finish_reading()
                self.assertEqual(self.http._transport._kept._pool.connections, [])

    def test_a_network_change_neither_loses_nor_delays_the_next_request(self):
        self.http.timeout = httpx.Timeout(5, read=1)
        for official in (True, False):
            client = self.client(official=official)
            requests = (("models", client.list_models), ("translation", lambda client=client: self.translate(client)))
            for name, send in requests:
                with self.subTest(official=official, request=name):
                    client.list_models()
                    self.translate(client)
                    self.finish_reading()
                    self.service.change_network()
                    asked = monotonic()
                    self.assertTrue(send())
                    self.assertLess(monotonic() - asked, 0.5)

    def test_a_slow_ending_does_not_delay_the_text(self):
        for official in (True, False):
            with self.subTest(official=official):
                self.service.ending.clear()
                client = self.client(official=official)
                client.list_models()
                asked = monotonic()
                self.assertEqual(self.translate(client), "收到")
                self.assertLess(monotonic() - asked, 0.5)
                self.service.ending.set()
                self.finish_reading()

    def test_an_endless_ending_is_given_up(self):
        self.service.trickle = True
        self.addCleanup(setattr, self.service, "trickle", False)
        client = self.client()
        self.translate(client)
        started = monotonic()
        self.finish_reading()
        self.assertLess(monotonic() - started, 4)
        self.assertEqual(self.http._transport._kept._pool.connections, [])

    def test_closing_does_not_wait_for_a_slow_ending(self):
        self.service.ending.clear()
        self.translate(self.client())
        started = monotonic()
        self.http.close()
        self.finish_reading()
        self.assertLess(monotonic() - started, 1)

    def test_a_break_after_an_earlier_answer_is_not_sent_again(self):
        client = self.client()
        client.list_models()
        self.service.break_after = 1
        checks = []
        with self.assertRaises(StreamInterrupted):
            self.translate(client, lambda: checks.append(1))
        self.assertEqual(self.service.received, ["/v1/models", "/v1/responses"])
        self.assertEqual(len(checks), 1)

    def test_a_new_connection_that_breaks_is_not_tried_again(self):
        client = self.client(official=False)
        client._typed_model = True
        self.service.break_after = 0
        with self.assertRaises(StreamInterrupted):
            self.translate(client)
        self.assertEqual(len(self.service.received), 1)

    def test_a_timeout_is_not_sent_again(self):
        self.http.timeout = httpx.Timeout(5, read=0.2)
        client = self.client()
        client.list_models()
        self.service.silent_after = 1
        with self.assertRaises(StreamInterrupted):
            self.translate(client)
        sleep(0.2)
        self.assertEqual(self.service.received, ["/v1/models", "/v1/responses"])

    def test_a_late_break_is_not_sent_again(self):
        self.enterContext(unittest.mock.patch("azerlator.reusing_transport.STALE_CONNECTION_BREAKS_WITHIN", 0.2))
        client = self.client()
        client.list_models()
        self.service.break_after = 1
        self.service.break_delay = 0.5
        with self.assertRaises(StreamInterrupted):
            self.translate(client)
        self.assertEqual(self.service.received, ["/v1/models", "/v1/responses"])

    def test_an_unreadable_answer_is_not_asked_for_again(self):
        client = self.client()
        client.list_models()
        self.service.garbled_after = 1
        with self.assertRaises(StreamInterrupted):
            self.translate(client)
        self.assertEqual(self.service.received, ["/v1/models", "/v1/responses"])

    def test_closing_during_the_check_does_not_send_again(self):
        client = self.client()
        client.list_models()
        self.service.break_after = 1
        checks = []

        def close_at_the_second():
            checks.append(1)
            if len(checks) == 2:
                self.http.close()

        with self.assertRaises(StreamInterrupted):
            self.translate(client, close_at_the_second)
        self.assertEqual(self.service.received, ["/v1/models", "/v1/responses"])

    def test_closing_the_program_does_not_send_again(self):
        client = self.client()
        client.list_models()
        self.service.silent_after = 1
        failures = []

        def translate():
            try:
                self.translate(client)
            except StreamInterrupted as error:
                failures.append(error)

        worker = Thread(target=translate, daemon=True)
        worker.start()
        while len(self.service.received) < 2:
            sleep(0.01)
        sleep(0.1)
        self.http.close()
        worker.join(2)
        self.assertEqual(len(failures), 1)
        sleep(0.2)
        self.assertEqual(self.service.received, ["/v1/models", "/v1/responses"])


if __name__ == "__main__":
    unittest.main()
