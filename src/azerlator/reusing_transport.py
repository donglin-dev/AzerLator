from time import monotonic

import httpx

BEFORE_SUBMIT_EXTENSION = "azerlator.before_submit"
IDLE_CONNECTION = 60.0
STALE_CONNECTION_BREAKS_WITHIN = 2.0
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
        sent_at = monotonic()
        request.extensions["trace"] = lambda event, _details: events.append(event)
        try:
            return self._kept.handle_request(request)
        except BROKEN_CONNECTION as error:
            if (NEW_CONNECTION_EVENT in events or _was_answered(error)
                    or monotonic() - sent_at > STALE_CONNECTION_BREAKS_WITHIN):
                raise
            before_submit = request.extensions.get(BEFORE_SUBMIT_EXTENSION)
            if before_submit is not None and not self._closed:
                before_submit()
            if self._closed:
                raise
        return self._fresh.handle_request(request)

    def close(self) -> None:
        self._closed = True
        self._kept.close()
        self._fresh.close()


def _was_answered(error: httpx.TransportError) -> bool:
    unreadable_answer = error.__cause__ is not None and error.__cause__.__context__ is not None
    return isinstance(error, httpx.RemoteProtocolError) and unreadable_answer
