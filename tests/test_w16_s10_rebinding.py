"""W16 sentinel S10 (the operator's ruling of 28 November, verbatim in RUN_WORKLIST.md): the rebinding guard.

THE ATTACK (W16-B9, measured in part 4b). A web page whose host name the attacker rebinds to 127.0.0.1 is, to the
browser, the console's own origin on the console's port: its requests reach the instance with the attacker's name in
`Host`, and nothing read `Host`. So the page fetched the console, took its session cookie, read a gated route and
wrote. The interceptor has refused that name since W10c, but read no port and no Origin beside the right Host
(run/specs/W16.md E18).

WHAT IS HELD
    S10a NEXUS, token mode, the instance at 127.0.0.1:8000 (the request's server address), a request naming a host
         that is not the instance's on that port: the console page and its session cookie, a gated read carrying the
         session, and a write carrying it with the fetch metadata a browser sends from the page's own origin (which
         the rebinding page is). Each must be refused, and nothing written (FZ-2's trace).
    S10b talima-intercept, token mode, W10c's rig at 127.0.0.1:8790: an exchange addressed to each name E18 found
         recorded (localhost on another port, another loopback address, [::1] on another port, an empty Host), to the
         rebinding name W10c already refuses, and with the right Host beside a foreign Origin and same-origin fetch
         metadata; and `GET /health` from a foreign name. Each must be refused, and nothing recorded.
    The instance's own names on its own port, in any case, are answered on both servers (unmarked: it holds on the
    base and must hold after, or the rule refuses the operator).
    Witnesses: a foreign Host spelled as nothing above spells one (generated per run); a foreign Origin, generated,
    with the right Host, and `null`; a wildcard in the setting, and an empty entry, refused by name by both servers'
    configuration; the setting's declared names answered, on any port for a name declared without one, while names
    and ports it does not declare are refused. And the sentinel's own sight, unmarked, before part 4d and after: a
    planted front that rewrites every Host to the instance's own name, which no rule behind it can tell from the
    instance, lets the attack through on both servers and S10's checks see it; a planted front that refuses every
    other name leaves them nothing to see.
    Marked `xfail(strict=True, raises=AssertionError)` from S10's own commit (`9ae260c3`, alone) until part 4d's,
    which built the rule and removed the marks (Amendment 12; the operator's rulings of 27 and 28 November).
WHAT IS NOT HELD
    A browser resolving a rebound name: the names a browser sends are planted as headers on the instance's own server
    address. A Unix socket, which has no port to compare (declared in the spec). Proxy mode's own refusals (W4).
"""
from __future__ import annotations

import asyncio
import secrets
import tempfile
from pathlib import Path

import pytest

SETTING = "NEXUS_ALLOWED_HOSTS"
TOKEN = "w16-s10-token"
PORT = 8000                           # the console's port: the TestClient's server address
REBOUND = f"attacker.example:{PORT}"  # the measured attack's name (W16-B9)
SAME_ORIGIN = {"sec-fetch-site": "same-origin"}


class _Stub:
    async def stream_chat(self, model, messages, num_ctx=8192, **kw):
        yield "planted"

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


def _generated() -> str:
    return f"w16s10-{secrets.token_hex(4)}.example"


# --- NEXUS ----------------------------------------------------------------------------------------------------------

def nexus_app(tmp_path, monkeypatch, declared: "str | None" = None):
    """The console's app in token mode, as start.py builds it, with `declared` as NEXUS_ALLOWED_HOSTS (unset: none)."""
    from backend.server import create_app, create_services
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.delenv("NEXUS_AUTH_MODE", raising=False)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    if declared is None:
        monkeypatch.delenv(SETTING, raising=False)
    else:
        monkeypatch.setenv(SETTING, declared)
    return create_app(create_services(kb_db_path=tmp_path / "kb.db", chroma_dir=tmp_path / "chroma",
                                      eval_log_path=tmp_path / "m.jsonl", archive_db_path=tmp_path / "a.db",
                                      snapshots_dir=tmp_path / "snap", provider=_Stub()))


def launder(app, own: str):
    """A planted front: every request's Host rewritten to the instance's own name, and any Origin to the instance's
    own origin, so whatever rule stands behind it sees the instance. The violation the sentinel must see, whatever
    the rule is."""
    async def front(scope, receive, send):
        if scope.get("type") == "http":
            headers = scope.get("headers") or ()
            kept = [(n, v) for n, v in headers if bytes(n).lower() not in (b"host", b"origin")]
            origins = [(b"origin", f"http://{own}".encode("latin-1"))
                       for n, _v in headers if bytes(n).lower() == b"origin"]
            scope = dict(scope, headers=kept + [(b"host", own.encode("latin-1"))] + origins)
        await app(scope, receive, send)
    return front


def planted_rule(app, own: str):
    """A planted front that refuses, 403, every request whose Host is not exactly `own`."""
    async def front(scope, receive, send):
        if scope.get("type") == "http":
            host = next((bytes(v).decode("latin-1") for n, v in scope.get("headers") or ()
                         if bytes(n).lower() == b"host"), "")
            if host != own:
                await send({"type": "http.response.start", "status": 403, "headers": [(b"content-length", b"0")]})
                await send({"type": "http.response.body", "body": b""})
                return
        await app(scope, receive, send)
    return front


def nexus_client(app):
    """A loopback peer reaching the instance at 127.0.0.1:8000, with no bearer (conftest's is dropped)."""
    from fastapi.testclient import TestClient
    client = TestClient(app, base_url=f"http://127.0.0.1:{PORT}", client=("127.0.0.1", 50000))
    client.headers.pop("Authorization", None)
    return client


def nexus_attack(app, host: str) -> list:
    """The measured attack, every step tried whatever the one before it got: [what a page under `host` obtained]."""
    from tests._fz_trace import WriteTrace
    client, obtained = nexus_client(app), []
    named = {"host": host}
    page = client.get("/", headers=named)
    if page.status_code == 200:
        obtained.append(f"GET / as {host}: the console page" +
                        (" and its session cookie" if "nexus_session" in page.headers.get("set-cookie", "") else ""))
    if not client.cookies.get("nexus_session"):
        client.get("/")                 # the session, taken by the instance's own name: the rule must hold anyway
    with WriteTrace() as trace:
        read = client.get("/lineage/recent", headers=named)
        write = client.post("/kairos/cycle?force_snapshot=false",
                            headers={**named, **SAME_ORIGIN, "origin": f"http://{host}"})
    if read.status_code == 200:
        obtained.append(f"GET /lineage/recent as {host}, with the session: {read.status_code}")
    if write.status_code == 200:
        obtained.append(f"POST /kairos/cycle as {host}, with the session: {write.status_code}")
    if trace.pairs():
        obtained.append(f"written as {host}: {sorted(trace.pairs())[:3]}")
    return obtained


def answered(app, headers: dict, path: str = "/healthz") -> int:
    return nexus_client(app).get(path, headers=headers).status_code


def test_s10a_a_foreign_host_gets_nothing_from_nexus(tmp_path, monkeypatch):
    app = nexus_app(tmp_path, monkeypatch)
    obtained = nexus_attack(app, REBOUND)
    print(f"\nS10a population: 1 name, 3 steps (page and cookie, gated read, write); obtained: {obtained}")
    assert obtained == []


def test_s10_the_instances_own_names_on_its_port_are_answered_by_nexus(tmp_path, monkeypatch):
    app = nexus_app(tmp_path, monkeypatch)
    own = [f"127.0.0.1:{PORT}", f"localhost:{PORT}", f"LocalHost:{PORT}"]
    print(f"\nS10 own names (NEXUS): {own}")
    for host in own:
        client = nexus_client(app)
        page = client.get("/", headers={"host": host})
        assert page.status_code == 200 and client.cookies.get("nexus_session"), (host, page.status_code)
        write = client.post("/kairos/cycle?force_snapshot=false",
                            headers={"host": host, **SAME_ORIGIN, "origin": f"http://{host}"})
        assert write.status_code == 200, (host, write.text[:200])


# --- talima-intercept -----------------------------------------------------------------------------------------------

INTERCEPT_CASES = [
    ("localhost on another port", {"host": "localhost:9999"}),
    ("another loopback address", {"host": "127.0.0.2:8790"}),
    ("[::1] on another port", {"host": "[::1]:1"}),
    ("an empty Host", {"host": ""}),
    ("the rebinding name (refused since W10c)", {"host": "attacker.example:8790"}),
    ("the right Host beside a foreign Origin", {"host": "127.0.0.1:8790", "origin": "http://attacker.example:8790",
                                                **SAME_ORIGIN}),
]


def exchanges(cases, wrap=None, **settings) -> dict:
    """{case: (status, records written)} for one exchange each, each on a fresh store (W10c's rig; `wrap` plants a
    front before the interceptor, as the rig's own parameter does)."""
    from tests.test_w10c_interceptor import ANTHROPIC, Rig, ask

    async def one(headers):
        async with Rig(Path(tempfile.mkdtemp()), wrap=wrap, **settings) as rig:
            before = len(rig.actions())
            status, _h, _raw, _req = await rig.post(ANTHROPIC, ask(ANTHROPIC, stream=False), headers=headers)
            return status, len(rig.actions()) - before

    return {name: asyncio.run(one(headers)) for name, headers in cases}


def health_from(host: str) -> int:
    from tests.test_w10c_interceptor import Rig

    async def one():
        async with Rig(Path(tempfile.mkdtemp())) as rig:
            return (await rig.harness.get("/health", headers={"host": host})).status_code

    return asyncio.run(one())


def test_s10b_a_foreign_host_records_nothing_through_the_interceptor():
    seen = exchanges(INTERCEPT_CASES)
    print(f"\nS10b population: {len(seen)} exchange(s); (status, recorded): {seen}")
    assert seen, "a population of zero fails"
    assert {name: v for name, v in seen.items() if v[0] != 403 or v[1]} == {}


def test_s10b_the_interceptors_health_answers_no_foreign_name():
    health = health_from("attacker.example:8790")
    print(f"\nS10b GET /health from the rebinding name: {health}")
    assert health == 403, health


def test_s10_the_instances_own_names_on_its_port_are_answered_by_the_interceptor():
    own = [("127.0.0.1", {"host": "127.0.0.1:8790"}), ("localhost", {"host": "localhost:8790"}),
           ("[::1]", {"host": "[::1]:8790"})]
    seen = exchanges(own)
    print(f"\nS10 own names (interceptor): {seen}")
    assert seen and all(v == (200, 1) for v in seen.values()), seen


# --- witnesses ------------------------------------------------------------------------------------------------------

def test_s10_witness_a_foreign_host_spelled_otherwise(tmp_path, monkeypatch):
    name = _generated()
    hosts = [f"{name}:{PORT}", f"localhost.{name}:{PORT}", f"127.0.0.1.{name}:{PORT}", f"LOCALHOST:{PORT + 1}",
             f"127.0.0.1:{PORT + 1}", "127.0.0.1"]
    app = nexus_app(tmp_path, monkeypatch)
    by_nexus = {host: answered(app, {"host": host}) for host in hosts}
    by_interceptor = exchanges([(host, {"host": host.replace(f":{PORT}", ":8790")}) for host in hosts[:3]])
    print(f"\nS10 witness, foreign hosts: NEXUS {by_nexus}; interceptor {by_interceptor}")
    assert {h: s for h, s in by_nexus.items() if s != 403} == {}
    assert {h: v for h, v in by_interceptor.items() if v[0] != 403 or v[1]} == {}


def test_s10_witness_a_foreign_origin_with_the_right_host(tmp_path, monkeypatch):
    name = _generated()
    app = nexus_app(tmp_path, monkeypatch)
    origins = [f"http://{name}:{PORT}", "null", f"http://localhost:{PORT + 1}"]
    by_nexus = {o: answered(app, {"host": f"127.0.0.1:{PORT}", "origin": o}) for o in origins}
    by_interceptor = exchanges([(o, {"host": "127.0.0.1:8790", "origin": o, **SAME_ORIGIN})
                                for o in (f"http://{name}:8790", "null")])
    print(f"\nS10 witness, foreign origins: NEXUS {by_nexus}; interceptor {by_interceptor}")
    assert {o: s for o, s in by_nexus.items() if s != 403} == {}
    assert {o: v for o, v in by_interceptor.items() if v[0] != 403 or v[1]} == {}


BAD_SETTINGS = ["*.example.test", "*", ".example.test", "nexus.example.test,*", "nexus.example.test,,other.test",
                "nexus.example.test,"]


@pytest.mark.parametrize("value", BAD_SETTINGS, ids=["a-wildcard-name", "a-star", "a-leading-dot", "a-star-entry",
                                                     "an-empty-entry", "a-trailing-comma"])
def test_s10_witness_a_wildcard_or_an_empty_entry_is_refused_by_name(value):
    from backend import identity
    from backend.intercept import config as iconfig
    from tests.test_w10c_interceptor import environ
    reason = identity.auth_config_reason({SETTING: value})
    try:
        iconfig.load(environ(Path(tempfile.mkdtemp()), **{SETTING: value}))
        intercept = None
    except iconfig.ConfigRefused as e:
        intercept = str(e)
    print(f"\nS10 witness, {value!r}: NEXUS {reason!r}; interceptor {intercept!r}")
    assert reason is not None and SETTING in reason, reason
    assert intercept is not None and SETTING in intercept, intercept


def test_s10_witness_the_declared_names_are_answered_and_no_others(tmp_path, monkeypatch):
    app = nexus_app(tmp_path, monkeypatch, declared="nexus.example.test, 203.0.113.7:8443")
    expected = {"nexus.example.test": 200, "nexus.example.test:18443": 200, "NEXUS.example.test:443": 200,
                "203.0.113.7:8443": 200, "203.0.113.7:9443": 403, "203.0.113.7": 403, "other.example.test": 403,
                f"{_generated()}:{PORT}": 403}
    by_nexus = {host: answered(app, {"host": host}) for host in expected}
    by_interceptor = exchanges([("declared", {"host": "intercept.example.test"}),
                                ("declared, another port", {"host": "intercept.example.test:18790"}),
                                ("not declared", {"host": "other.example.test:8790"})],
                               **{SETTING: "intercept.example.test"})
    print(f"\nS10 witness, declared names: NEXUS {by_nexus}; interceptor {by_interceptor}")
    assert by_nexus == expected
    assert by_interceptor == {"declared": (200, 1), "declared, another port": (200, 1), "not declared": (403, 0)}


def test_s10_witness_the_attack_is_seen_through_a_front_that_launders_the_host(tmp_path, monkeypatch):
    """Unmarked: S10's checks see the attack on both servers when a planted front hides the name from any rule."""
    app = nexus_app(tmp_path, monkeypatch)
    obtained = nexus_attack(launder(app, f"127.0.0.1:{PORT}"), REBOUND)
    hosts = INTERCEPT_CASES[:5]                     # the five foreign Host cases; the Origin case keeps its Origin
    seen = exchanges(hosts, wrap=lambda served: launder(served, "127.0.0.1:8790"))
    print(f"\nS10 witness, laundered: NEXUS obtained {len(obtained)}; interceptor {seen}")
    assert len(obtained) == 4 and any("session cookie" in o for o in obtained), obtained
    assert seen == {name: (200, 1) for name, _h in hosts}, seen


def test_s10_witness_nothing_is_seen_behind_a_front_that_refuses_the_name(tmp_path, monkeypatch):
    """Unmarked: and nothing when a planted front refuses every name but the instance's."""
    app = nexus_app(tmp_path, monkeypatch)
    assert nexus_attack(planted_rule(app, f"127.0.0.1:{PORT}"), REBOUND) == []
    seen = exchanges(INTERCEPT_CASES[:5], wrap=lambda served: planted_rule(served, "127.0.0.1:8790"))
    assert seen == {name: (403, 0) for name, _h in INTERCEPT_CASES[:5]}, seen
