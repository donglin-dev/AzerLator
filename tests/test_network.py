import socket
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from unittest.mock import patch

import httpx

from azerlator import network
from azerlator.network import IPv4FirstTransport, create_client
from azerlator.reusing_transport import ReusingTransport


class NamedAnswer(BaseHTTPRequestHandler):
    def do_GET(self):
        answer = self.server.name.encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

    def log_message(self, *_arguments):
        return


class IPv6Server(HTTPServer):
    address_family = socket.AF_INET6


class IPv4FirstTests(unittest.TestCase):
    def serve(self, kind, address, port, name):
        server = kind((address, port), NamedAnswer)
        server.name = name
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def setUp(self):
        try:
            self.port = self.serve(IPv6Server, "::1", 0, "IPv6")
            self.serve(HTTPServer, "127.0.0.1", self.port, "IPv4")
        except OSError as error:
            self.skipTest(f"no local IPv6 and IPv4 pair: {error}")
        addresses = [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", self.port, 0, 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", self.port)),
        ]
        real = socket.getaddrinfo
        self.enterContext(patch("socket.getaddrinfo", side_effect=lambda host, *rest, **options: (
            addresses if host == "both.test" else real(host, *rest, **options))))

    def answer(self, transport):
        with httpx.Client(transport=transport, trust_env=False) as http:
            return http.get(f"http://both.test:{self.port}/").text

    def test_a_plain_transport_takes_the_first_address(self):
        self.assertEqual(self.answer(httpx.HTTPTransport(trust_env=False)), "IPv6")

    def test_ipv4_is_used_when_the_computer_has_it(self):
        with patch.object(network, "has_ipv4_route", return_value=True):
            self.assertEqual(self.answer(IPv4FirstTransport()), "IPv4")

    def test_a_network_without_ipv4_uses_ipv6(self):
        with patch.object(network, "has_ipv4_route", return_value=False):
            self.assertEqual(self.answer(IPv4FirstTransport()), "IPv6")

    def test_a_failed_connection_is_not_tried_again(self):
        attempts = []

        def refuse(request):
            attempts.append(request)
            raise httpx.ConnectError("reset")

        with (patch.object(network.httpx, "HTTPTransport", side_effect=lambda **_options: httpx.MockTransport(refuse)),
              patch.object(network, "has_ipv4_route", return_value=True), self.assertRaises(httpx.ConnectError)):
            self.answer(IPv4FirstTransport())
        self.assertEqual(len(attempts), 1)


class ClientTests(unittest.TestCase):
    def test_each_company_has_its_own_way_to_connect(self):
        with create_client() as http:
            for address, expected in (
                ("https://edge.microsoft.com/translate/translatetext", IPv4FirstTransport),
                ("https://translate.googleapis.com/translate_a/single", httpx.HTTPTransport),
                ("https://api.openai.com/v1/models", ReusingTransport),
                ("https://example.com/v1/models", ReusingTransport),
                ("http://localhost:1234/v1/models", ReusingTransport),
            ):
                with self.subTest(address=address):
                    transport = http._transport_for_url(httpx.URL(address))
                    self.assertIs(type(transport), expected)
            self.assertEqual(http.timeout, httpx.Timeout(15.0))
            self.assertFalse(http.trust_env)


class RouteTests(unittest.TestCase):
    def test_no_route_means_no_ipv4(self):
        with patch("socket.socket.connect", side_effect=OSError(10051, "unreachable")):
            self.assertFalse(network.has_ipv4_route())
        with patch("socket.socket.connect"):
            self.assertTrue(network.has_ipv4_route())


if __name__ == "__main__":
    unittest.main()
