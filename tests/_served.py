"""An ASGI application on a loopback port of its own, for a test that needs a real socket or a browser.

THE PORT IS BOUND ONCE, HERE, AND KEPT. Each of these tests asked the system for a free port, let go of it, and had uvicorn bind
the number again. In CM-1's closing run another process took one in between (Errno 98), and a test failed that had nothing to do
with it. uvicorn is handed the socket itself now (`tests/test_served_port.py`).
"""
from __future__ import annotations

import socket
import threading
import time


class Served:
    """The application, served by uvicorn in a thread until `stop`, or until the `with` block ends."""

    def __init__(self, app, **config):
        import uvicorn
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))
        self.port = self.socket.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.server = uvicorn.Server(uvicorn.Config(app, **{"log_level": "warning", **config}))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.socket]}, daemon=True)
        self.thread.start()
        deadline = time.monotonic() + 30
        while not self.server.started and time.monotonic() < deadline and self.thread.is_alive():
            time.sleep(0.025)
        assert self.server.started, "the test server never came up"

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=30)
        self.socket.close()

    def __enter__(self) -> "Served":
        return self

    def __exit__(self, *_exc) -> None:
        self.stop()
