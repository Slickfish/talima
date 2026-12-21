"""One exchange through the interceptor over the stub upstream, in this process (tests/test_oj_orjson.py OJ1, OJ3).

Imports the interceptor and httpx and nothing else of NEXUS, so a fresh process that runs it loads only what the
interceptor loads (OJ3 asks which of orjson's modules that is)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx

NESTED = [["dose", ["600mg", ["11.4ms", "qtc"]]], [1, "two", [3.0, ["four"]]]]


def interceptor_exchange(root: Path, *, inject: bool) -> int:
    """POST one Anthropic Messages request (strings in nested arrays, a tool schema of nested arrays) through the
    interceptor, injection on or off; the status the harness receives."""
    from backend.intercept import app as iapp, config as iconfig
    from backend.intercept.forward import Forwarder
    from backend.intercept.recorder import Recorder
    from backend.intercept.stub_upstream import StubUpstream
    env = {"NEXUS_INTERCEPT_UPSTREAM": "http://127.0.0.1:9", "NEXUS_INTERCEPT_DATA_ROOT": str(root),
           "NEXUS_INTERCEPT_OWNER": "tester@example.test", **({"NEXUS_INTERCEPT_INJECT": "on"} if inject else {})}
    config = iconfig.load(env)
    recorder = Recorder.open_at(config.data_root)
    app = iapp.build(config, recorder, Forwarder(transport=httpx.ASGITransport(app=StubUpstream())))
    inner = app.app if config.proxy_mode else app
    body = {"model": "claude-test", "max_tokens": 64, "stream": False,
            "messages": [{"role": "user", "content": f"what was the QTc change? {json.dumps(NESTED)}"}],
            "tools": [{"name": "dose", "description": "doses", "input_schema": {"type": "object", "properties": {
                "series": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}}}}}]}

    async def go():
        await inner.startup()
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8790") as c:
                r = await c.post("/v1/messages", json=body, headers={"x-api-key": "sk-not-a-real-key-oj"})
                return r.status_code
        finally:
            await inner.shutdown()
    try:
        return asyncio.run(go())
    finally:
        recorder.close()
