"""Browser edition: run the unmodified Nanoveris Studio server inside the page, with no network and no threads.

The interface keeps sending the same requests. Instead of travelling to a server they are handed to `call`, which
passes them to the FastAPI application directly and returns status, headers and body. Images therefore stay in the
visitor's browser tab.
"""

import asyncio
import os
import sys

import anyio.to_thread


async def inline(func, *args, **kw):
    """A browser tab has no threads to lend, so blocking endpoints run in place."""
    return func(*args)


anyio.to_thread.run_sync = inline
app = None


def start(code="/app/backend", data="/data"):
    """Import the server once; returns what the loading screen reports."""
    global app
    os.makedirs(data, exist_ok=True)
    os.makedirs(os.path.join(os.path.dirname(code), "dist"), exist_ok=True)  # the server mounts its interface folder; here the page already has it
    os.environ["SEMLAB_DATA"] = data
    for name in ("SEMLAB_USERS", "SEMLAB_DESKTOP_KEY"):
        os.environ.pop(name, None)
    sys.dont_write_bytecode = True
    if code not in sys.path:
        sys.path.insert(0, code)
    import server

    app = server.app
    return {"version": app.version, "tools": len(server.registry), "python": sys.version.split()[0]}


async def call(method, path, query="", headers=None, body=b""):
    """One request through the application: (status, headers, body)."""
    body = bytes(body or b"")
    sent = {"host": "localhost"}
    sent.update({str(k).lower(): str(v) for k, v in dict(headers or {}).items()})
    sent.pop("origin", None)  # the page and the engine are one program; there is no other site to refuse
    if body:
        sent["content-length"] = str(len(body))
    scope = dict(
        type="http",
        asgi={"version": "3.0"},
        http_version="1.1",
        method=str(method).upper(),
        scheme="http",
        path=path,
        raw_path=path.encode(),
        query_string=str(query or "").encode(),
        root_path="",
        headers=[(k.encode("latin-1"), v.encode("latin-1")) for k, v in sent.items()],
        client=("127.0.0.1", 0),
        server=("localhost", 80),
        state={},
    )
    delivered = False
    connected = asyncio.Event()  # never set: the "client" stays connected until the answer is complete

    async def receive():
        nonlocal delivered
        if not delivered:
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}
        await connected.wait()

    status, answer, parts = 500, {}, []

    async def send(message):
        nonlocal status, answer
        if message["type"] == "http.response.start":
            status = message["status"]
            answer = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in message.get("headers", [])}
        elif message["type"] == "http.response.body":
            parts.append(bytes(message.get("body", b"")))

    await app(scope, receive, send)
    return status, answer, b"".join(parts)
