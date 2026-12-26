"""Lets the project's own test suite run inside the browser engine (see web/check.mjs).

The tests reach the server through Starlette's TestClient, which runs the application in a helper thread. The browser
Python has no threads, so this module puts a client with the same interface in its place: an httpx client whose
transport hands each request to the application directly, on a small event loop that runs it to completion.

Importing the module replaces `TestClient` in starlette.testclient and fastapi.testclient. Nothing in the published
page imports it.
"""

import asyncio
import time
from urllib.parse import unquote

import httpx


class _NoWaiting:
    """Stands in for the operating-system selector: there are no sockets here, only timers and ready callbacks."""

    idle = 0

    def select(self, timeout=None):
        if timeout is None:
            self.idle += 1
            if self.idle > 10000:
                raise RuntimeError("The request waits for something that can never arrive in a browser (a thread or a socket).")
        else:
            self.idle = 0
            if timeout > 0:
                time.sleep(min(timeout, 0.05))
        return []


class _Loop(asyncio.BaseEventLoop):
    def __init__(self):
        super().__init__()
        self._selector = _NoWaiting()

    def _process_events(self, events):
        pass

    def _write_to_self(self):
        pass


class _Transport(httpx.BaseTransport):
    """Same scope and behaviour as Starlette's test transport, without the helper thread."""

    def __init__(self, app, raise_server_exceptions=True, root_path="", client=("testclient", 50000)):
        self.app, self.raise_server_exceptions, self.root_path, self.client = app, raise_server_exceptions, root_path, client

    def handle_request(self, request):
        scheme, netloc = request.url.scheme, request.url.netloc.decode("ascii")
        default = {"http": 80, "https": 443}[scheme]
        host, _, port = netloc.partition(":")
        port = int(port) if port else default
        headers = [] if "host" in request.headers else [(b"host", (host if port == default else f"{host}:{port}").encode())]
        headers += [(k.lower().encode(), v.encode()) for k, v in request.headers.multi_items()]
        scope = {
            "type": "http",
            "http_version": "1.1",
            "method": request.method,
            "path": unquote(request.url.path),
            "raw_path": request.url.raw_path.split(b"?", 1)[0],
            "root_path": self.root_path,
            "scheme": scheme,
            "query_string": request.url.query,
            "headers": headers,
            "client": self.client,
            "server": [host, port],
            "extensions": {"http.response.debug": {}},
            "state": {},
        }
        body = request.read()
        sent = {"status": 500, "headers": [], "parts": [], "done": False, "delivered": False}

        async def run():
            finished = asyncio.Event()

            async def receive():
                if not sent["delivered"]:
                    sent["delivered"] = True
                    return {"type": "http.request", "body": body, "more_body": False}
                await finished.wait()
                return {"type": "http.disconnect"}

            async def send(message):
                if message["type"] == "http.response.start":
                    sent["status"], sent["headers"] = message["status"], list(message.get("headers", []))
                elif message["type"] == "http.response.body":
                    sent["parts"].append(bytes(message.get("body", b"")))
                    if not message.get("more_body", False):
                        sent["done"] = True
                        finished.set()

            await self.app(scope, receive, send)

        loop = _Loop()
        # The browser Python marks its own page-driven loop as running at all times; it is set aside for this one call.
        outer = asyncio.events._get_running_loop()
        asyncio.events._set_running_loop(None)
        try:
            loop.run_until_complete(run())
        except BaseException:
            if self.raise_server_exceptions:
                raise
            if not sent["done"]:
                sent.update(status=500, headers=[], parts=[])
        finally:
            loop.close()
            asyncio.events._set_running_loop(outer)
        return httpx.Response(sent["status"], headers=sent["headers"], stream=httpx.ByteStream(b"".join(sent["parts"])), request=request)


class TestClient(httpx.Client):
    __test__ = False

    def __init__(self, app, base_url="http://testserver", raise_server_exceptions=True, root_path="", backend="asyncio", backend_options=None, cookies=None, headers=None, follow_redirects=True, client=("testclient", 50000)):
        sent = {"user-agent": "testclient"}
        sent.update(headers or {})
        super().__init__(base_url=base_url, headers=sent, transport=_Transport(app, raise_server_exceptions, root_path, client), follow_redirects=follow_redirects, cookies=cookies)
        self.app = app


def install():
    import fastapi.testclient
    import starlette.testclient

    starlette.testclient.TestClient = TestClient
    fastapi.testclient.TestClient = TestClient


install()
