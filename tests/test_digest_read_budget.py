"""The model digest is read on a budget that reaches the model server (the operator's question of 4 December:
`with_digest` 0 of 8 on a Windows instance whose model had answered every one of those turns).

W0b's digest read (`served_model_digest`) and version read (`inference_environment`) follow a completed answer, so
the server is there. Both connected on the probes' budget (`NEXUS_PROBE_CONNECT_TIMEOUT`, 0.25 s: R.2's, for a
server that may not be there). The HTTP client starts a name's second address one stagger after its first (anyio's
`happy_eyeballs_delay`, 0.25 s), so given to a name with two addresses that budget expired as the second attempt
began. Where `localhost` is `::1` first, the daemon listens on 127.0.0.1 alone and a closed port is not refused at
once (Windows: R.2 measured 2.45 s there), every read ended `/api/tags unavailable: ConnectTimeout`, and no record
carried a digest, though the model had just answered on the same URL.

WHAT IS HELD
    G1  Behaviour, on Linux (the stand-in below): a name whose first address does not answer and whose second is
        the model server. At the default settings the digest read returns the digest and the version read the
        version.
    G2  On every system: each HTTP client an after-answer read builds is given `after_answer_timeout()`, by name;
        and that budget gives the connect at least twice the client's stagger, which is read from anyio's own
        default and written nowhere here. The population is derived (every class of `backend/providers` that
        defines `served_model_digest` or `inference_environment`) and printed; no client at all fails.
    Witnesses: with the after-answer budget put back to the probes' (the read as it was), the same read under the
        stand-in carries no digest, by the reason the operator's records would carry; and planted readers G2's
        source does not write out: the probes' two budgets, a number, the client's own default, a budget built
        in place.
    P1  The probes themselves (DIGEST-B1, option (a), the operator's ruling of 5 December). At the default budget
        the startup probe and `health()` reach a server on a name's second address: the default is twice the
        client's stagger, read from anyio itself (it was the stagger, R.2's 0.25 s, and P1 was a strict xfail
        until the ruling). Witness: at the stagger itself both probes fail, as they did.
WHAT IS NOT HELD
    Windows itself. The stand-in is Linux's: a listener whose accept queue is full drops the handshake, which
    is how a connect is left pending here. If a system answers such a connect at once, the stand-in shows
    nothing and G1 says so by skipping, never by passing.
    A read that reaches the network without building an `httpx` client of its own.
"""
from __future__ import annotations

import ast
import asyncio
import inspect
import json
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import anyio
import httpx
import pytest

from tests._tracked import REPO, tracked

MODEL, DIGEST, VERSION = "qwen:7b", "d" * 64, "0.40.15"
NAME = "two-addresses.test"                       # resolves, below, to an address that stays silent and then the server
SILENT, SERVER = "127.0.0.2", "127.0.0.1"
AFTER_ANSWER = ("served_model_digest", "inference_environment")
THE_BUDGET = "after_answer_timeout()"
CLIENTS = ("httpx.AsyncClient", "httpx.Client", "AsyncClient", "Client")
# The delay after which the client starts a name's next address: anyio's, read from its signature.
STAGGER = inspect.signature(anyio.connect_tcp).parameters["happy_eyeballs_delay"].default
LINUX_ONLY = pytest.mark.skipif(sys.platform != "linux", reason="the stand-in leaves a connect pending by filling a "
                                "listener's accept queue, which is Linux's behaviour; G2 holds the budget everywhere")


class _ModelServer(BaseHTTPRequestHandler):
    def do_GET(self):                                             # noqa: N802 (the base class's name)
        answers = {"/api/tags": {"models": [{"name": MODEL, "model": MODEL, "digest": DIGEST}]},
                   "/api/version": {"version": VERSION}}
        body = json.dumps(answers.get(self.path, {})).encode("utf-8")
        self.send_response(200 if self.path in answers else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def two_addresses(monkeypatch):
    """A model server on SERVER, and on the same port at SILENT a listener that accepts nothing and whose queue is
    full; NAME resolves to SILENT first and SERVER second, and `OLLAMA_URL` names NAME. Every setting at its
    default. Yields the port."""
    assert isinstance(STAGGER, float) and 0 < STAGGER < 5, STAGGER
    server = HTTPServer((SERVER, 0), _ModelServer)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    silent = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    held = [silent]
    try:
        silent.bind((SILENT, port))
        silent.listen(0)
        for _ in range(4):                                    # fill the queue: nothing is ever accepted
            waiting = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            waiting.setblocking(False)
            held.append(waiting)
            try:
                waiting.connect((SILENT, port))
            except BlockingIOError:
                pass
        # The stand-in's own premise, checked before anything rests on it: one more connect to the silent address
        # is still pending after twice the stagger.
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        held.append(probe)
        probe.settimeout(2 * STAGGER)
        try:
            probe.connect((SILENT, port))
            pending = False
        except (socket.timeout, TimeoutError):
            pending = True
        except OSError:
            pending = False
        if not pending:
            pytest.skip("this system answers a connect to a full accept queue at once: the stand-in shows nothing")
        real = socket.getaddrinfo

        def resolve(host, *args, **kwargs):
            if host in (NAME, NAME.encode("ascii")):
                return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (address, port))
                        for address in (SILENT, SERVER)]
            return real(host, *args, **kwargs)
        monkeypatch.setattr(socket, "getaddrinfo", resolve)
        monkeypatch.setenv("OLLAMA_URL", f"http://{NAME}:{port}")
        for setting in ("NEXUS_PROBE_CONNECT_TIMEOUT", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
            monkeypatch.delenv(setting, raising=False)
        yield port
    finally:
        for s in held:
            s.close()
        server.shutdown()
        server.server_close()


def _provider():
    from backend.providers.ollama import OllamaProvider
    return OllamaProvider()


# ---------------------------------------------------------------- G1: behaviour, under the stand-in

@LINUX_ONLY
def test_g1_the_digest_and_the_version_are_read_from_a_server_on_a_names_second_address(two_addresses):
    provider = _provider()
    digest = asyncio.run(provider.served_model_digest(MODEL))
    environment = asyncio.run(provider.inference_environment())
    print(f"\nG1: the client's stagger is {STAGGER} s; digest {digest}; environment {environment}")
    assert digest == (DIGEST, ""), f"the model answered on this URL, and its digest was not read: {digest}"
    assert environment == {"ollama_version": VERSION}, environment


@LINUX_ONLY
def test_g1_witness_on_the_probes_budget_the_same_read_carries_no_digest(two_addresses, monkeypatch):
    """The read as it was: the after-answer budget put back to the probes', and the probes' to what it was then
    (the client's stagger, R.2's default until DIGEST-B1). The stand-in bites, and the reason is the one a record
    seals for the absent digest."""
    import backend.providers.ollama as ollama_mod
    from backend.providers.base import list_models_timeout
    assert asyncio.run(_provider().served_model_digest(MODEL)) == (DIGEST, ""), "non-vacuity: the tracked read holds"
    monkeypatch.setenv("NEXUS_PROBE_CONNECT_TIMEOUT", str(STAGGER))
    monkeypatch.setattr(ollama_mod, "after_answer_timeout", list_models_timeout)
    provider = _provider()
    digest = asyncio.run(provider.served_model_digest(MODEL))
    environment = asyncio.run(provider.inference_environment())
    with pytest.raises(AssertionError):
        assert digest == (DIGEST, ""), digest
    assert digest == (None, "/api/tags unavailable: ConnectTimeout"), digest
    assert environment == {"ollama_version_absent": "/api/version unavailable: ConnectTimeout"}, environment


# ---------------------------------------------------------------- G2: the budget, on every system

def after_answer_reads(sources: dict) -> list:
    """(file, class, function, [the `timeout` each HTTP client built in it is given, as source text; "" for none])
    for every class in the given sources that defines an after-answer read."""
    found = []
    for rel, text in sorted(sources.items()):
        for cls in ast.walk(ast.parse(text)):
            if not isinstance(cls, ast.ClassDef):
                continue
            for fn in cls.body:
                if not isinstance(fn, (ast.AsyncFunctionDef, ast.FunctionDef)) or fn.name not in AFTER_ANSWER:
                    continue
                timeouts = []
                for call in ast.walk(fn):
                    if isinstance(call, ast.Call) and ast.unparse(call.func) in CLIENTS:
                        given = next((kw.value for kw in call.keywords if kw.arg == "timeout"), None)
                        timeouts.append(ast.unparse(given) if given is not None else "")
                found.append((rel, cls.name, fn.name, timeouts))
    return found


def budget_problems(reads: list) -> list:
    return [f"{rel}: {cls}.{fn} builds a client on {given or 'the client default'}, not {THE_BUDGET}"
            for rel, cls, fn, timeouts in reads for given in timeouts if given != THE_BUDGET]


def provider_sources() -> dict:
    return {path.relative_to(REPO).as_posix(): path.read_text(encoding="utf-8")
            for path in tracked("backend/providers/*.py")}


def test_g2_every_client_an_after_answer_read_builds_is_given_the_after_answer_budget():
    reads = after_answer_reads(provider_sources())
    clients = [(rel, cls, fn) for rel, cls, fn, timeouts in reads for _ in timeouts]
    print(f"\nG2 population: {len(reads)} after-answer read(s) in {len({r[1] for r in reads})} provider class(es); "
          f"{len(clients)} build an HTTP client: {clients}")
    assert ("backend/providers/ollama.py", "OllamaProvider", "served_model_digest") in clients, clients
    assert ("backend/providers/ollama.py", "OllamaProvider", "inference_environment") in clients, clients
    assert budget_problems(reads) == []


def test_g2_the_after_answer_budget_gives_a_names_second_address_its_turn(monkeypatch):
    from backend.providers.base import DEFAULT_LIST_MODELS_TIMEOUT, after_answer_timeout
    for setting in (None, "0.01", "0.25"):                      # the probes' setting does not reach this budget
        if setting is None:
            monkeypatch.delenv("NEXUS_PROBE_CONNECT_TIMEOUT", raising=False)
        else:
            monkeypatch.setenv("NEXUS_PROBE_CONNECT_TIMEOUT", setting)
        budget = after_answer_timeout()
        assert isinstance(budget, httpx.Timeout), budget
        assert budget.connect >= 2 * STAGGER, (f"the connect is given {budget.connect} s and the client starts a "
                                               f"name's second address after {STAGGER} s")
        assert budget.read == DEFAULT_LIST_MODELS_TIMEOUT, budget


PLANTED = '''
class Planted:
    async def served_model_digest(self, model):
        async with httpx.AsyncClient({given}) as client:
            return (await client.get(self.BASE_URL + "/api/tags")).json(), ""
'''
G2_PLANTS = [
    ("the model list's budget", "timeout=list_models_timeout()", "on list_models_timeout()"),
    ("the health check's budget", "timeout=health_timeout()", "on health_timeout()"),
    ("a number", "timeout=0.2", "on 0.2"),
    ("the client's own default", "", "on the client default"),
    ("a budget built in place", "timeout=httpx.Timeout(5.0, connect=probe_connect_timeout())", "on httpx.Timeout(5.0"),
]


@pytest.mark.parametrize("what, given, named", G2_PLANTS, ids=[p[0].replace(" ", "-") for p in G2_PLANTS])
def test_g2_witness_a_read_that_builds_its_client_on_another_budget_is_named(what, given, named):
    sources = provider_sources()
    assert budget_problems(after_answer_reads(sources)) == [], "non-vacuity: the tracked providers hold"
    sources["backend/providers/planted.py"] = "import httpx\n" + PLANTED.format(given=given)
    problems = budget_problems(after_answer_reads(sources))
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert "planted.py: Planted.served_model_digest" in str(refused.value) and named in str(refused.value), (what, problems)


# ---------------------------------------------------------------- P1: the probes, pinned (DIGEST-B1)

def _probes() -> tuple:
    provider = _provider()
    healthy = asyncio.run(provider.health())
    try:
        listed = asyncio.run(provider.list_models())
    except httpx.HTTPError as e:
        listed = type(e).__name__
    return healthy, listed


@LINUX_ONLY
def test_p1_at_the_default_budget_the_probes_reach_a_server_on_a_names_second_address(two_addresses, monkeypatch):
    monkeypatch.delenv("NEXUS_PROBE_CONNECT_TIMEOUT", raising=False)
    healthy, listed = _probes()
    assert healthy is True and listed == [MODEL], (healthy, listed)


@LINUX_ONLY
def test_p1_witness_at_the_stagger_itself_the_probes_do_not_reach_it(two_addresses, monkeypatch):
    """R.2's first default, which was the client's stagger: the budget ends as the second address is tried."""
    monkeypatch.setenv("NEXUS_PROBE_CONNECT_TIMEOUT", str(STAGGER))
    healthy, listed = _probes()
    assert healthy is False and listed != [MODEL], (healthy, listed)


def test_p1_the_default_budget_is_at_least_twice_the_clients_stagger(monkeypatch):
    """On every platform: the number, against the client's own (anyio's `happy_eyeballs_delay`), so a client whose
    stagger grows fails here before an instance's probe does."""
    from backend.providers import base
    monkeypatch.delenv("NEXUS_PROBE_CONNECT_TIMEOUT", raising=False)
    assert base.probe_connect_timeout() == base.DEFAULT_PROBE_CONNECT_TIMEOUT, "unset, the budget is the default"
    assert base.DEFAULT_PROBE_CONNECT_TIMEOUT >= 2 * STAGGER, (base.DEFAULT_PROBE_CONNECT_TIMEOUT, STAGGER)
