import socket

import httpx

from azerlator.browser_translation import GOOGLE_URL, MICROSOFT_URL
from azerlator.reusing_transport import ReusingTransport

ANY_IPV4_ADDRESS = "0.0.0.0"
UNUSED_PUBLIC_ADDRESS = ("192.0.2.1", 443)
REQUEST_WAIT = 15.0


def has_ipv4_route() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(UNUSED_PUBLIC_ADDRESS)
        except OSError:
            return False
    return True


class IPv4FirstTransport(httpx.BaseTransport):
    def __init__(self) -> None:
        context = httpx.create_ssl_context(trust_env=False)
        self._ipv4 = httpx.HTTPTransport(verify=context, trust_env=False, local_address=ANY_IPV4_ADDRESS)
        self._any = httpx.HTTPTransport(verify=context, trust_env=False)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return (self._ipv4 if has_ipv4_route() else self._any).handle_request(request)

    def close(self) -> None:
        self._ipv4.close()
        self._any.close()


def create_client() -> httpx.Client:
    microsoft, google = (f"https://{httpx.URL(url).host}" for url in (MICROSOFT_URL, GOOGLE_URL))
    return httpx.Client(timeout=REQUEST_WAIT, trust_env=False, transport=ReusingTransport(), mounts={
        microsoft: IPv4FirstTransport(), google: httpx.HTTPTransport(trust_env=False),
    })
