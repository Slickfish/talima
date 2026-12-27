"""tests/_served.py — the port a test's server gets is its own from the first moment, and the server answers on it."""
from __future__ import annotations

import socket

import httpx
import pytest

from tests._served import Served


async def _hello(scope, receive, send):
    if scope["type"] == "http":
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/plain")]})
        await send({"type": "http.response.body", "body": b"hello"})


def test_nobody_else_can_take_the_port_before_the_server_has_it(monkeypatch):
    """Another process tries at the worst moment, as the server starts. With a port that was let go of and bound again it had it."""
    import uvicorn
    real, tried = uvicorn.Server.run, []

    def meanwhile(server, *args, **kwargs):
        with socket.socket() as other:
            try:
                other.bind(("127.0.0.1", served_port()))
                other.listen()
                tried.append("taken")
                return real(server, *args, **kwargs)
            except OSError:
                tried.append("refused")
        return real(server, *args, **kwargs)
    ports = []
    bound = socket.socket.getsockname

    def noted(self):
        name = bound(self)
        ports.append(name[1])
        return name
    monkeypatch.setattr(socket.socket, "getsockname", noted, raising=False)
    monkeypatch.setattr(uvicorn.Server, "run", meanwhile)
    served_port = lambda: ports[0]                                                                       # noqa: E731
    with Served(_hello, lifespan="off") as served:
        assert tried == ["refused"] and httpx.get(served.url, timeout=10).text == "hello"


def test_two_at_once_each_answer_on_their_own():
    with Served(_hello, lifespan="off") as one, Served(_hello, lifespan="off") as two:
        assert one.port != two.port and [httpx.get(s.url, timeout=10).status_code for s in (one, two)] == [200, 200]
    with pytest.raises(httpx.HTTPError):
        httpx.get(one.url, timeout=2)
