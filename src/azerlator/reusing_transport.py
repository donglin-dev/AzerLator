import httpx

BEFORE_SUBMIT_EXTENSION = "azerlator.before_submit"
IDLE_CONNECTION = 60.0
MAX_CONNECTIONS = 100
MAX_IDLE_CONNECTIONS = 20
NEW_CONNECTION_EVENT = "connection.connect_tcp.started"
BROKEN_CONNECTION = (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError)


class ReusingTransport(httpx.BaseTransport):
    def __init__(self) -> None:
        context = httpx.create_ssl_context(trust_env=False)
        self._kept = httpx.HTTPTransport(verify=context, trust_env=False, limits=httpx.Limits(
            max_connections=MAX_CONNECTIONS, max_keepalive_connections=MAX_IDLE_CONNECTIONS,
            keepalive_expiry=IDLE_CONNECTION,
        ))
        self._fresh = httpx.HTTPTransport(verify=context, trust_env=False, limits=httpx.Limits(
            max_connections=MAX_CONNECTIONS, max_keepalive_connections=0,
        ))
        self._closed = False

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        events = []
        request.extensions["trace"] = lambda event, _details: events.append(event)
        try:
            return self._kept.handle_request(request)
        except BROKEN_CONNECTION:
            if self._closed or NEW_CONNECTION_EVENT in events:
                raise
        before_submit = request.extensions.get(BEFORE_SUBMIT_EXTENSION)
        if before_submit is not None:
            before_submit()
        return self._fresh.handle_request(request)

    def close(self) -> None:
        self._closed = True
        self._kept.close()
        self._fresh.close()
