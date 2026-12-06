"""W16 part 4c: the optional read-only token, `NEXUS_READ_TOKEN`.

WHAT IS HELD
    R1   With a read-only token set, every GET route of the app's own (each mount by a file it serves, each path
         parameter S4's way, on the advice-recall fixture) answers a request bearing it exactly as it answers the API
         token, and driving them all writes nothing (FZ-2's trace, which hears every statement the store interface
         runs, on either backend).
    R2   Every other route (every method but GET, HEAD and OPTIONS, derived from `app.routes`; the confirm routes sent
         FZ-2's confirmed payloads) refuses it with 403 and the refusal by name, and nothing is written: no statement
         through the store interface, and no file under the fixture's folder changed. The token's exchange (W16-B31)
         takes no bearer: it is driven with the read-only token in its form, where it is refused 403 by name and
         no session is given (tests/test_w16_session_cookie.py, K8, reads the name).
    R1b  The other safe methods: planted HEAD and OPTIONS routes under `require_token` answer it as they answer the
         API token, and a planted DELETE refuses it by name (no route of the app's own is gated by HEAD or OPTIONS
         today, so R1 cannot see them).
    R3   `NEXUS_API_TOKEN` keeps every right while a read-only token is set: S4's table of W16's base, measured here
         with `NEXUS_READ_TOKEN` set. R3b: so does the console's session cookie, the operator's (part 4a): with a
         read-only token set, the cookie from `GET /` reads a gated route and writes from the console's origin.
    R4   No read-only token unless one is set: unset, empty or spaces, a request bearing `Bearer ` and nothing after
         it, or the spaces, is refused 401 on a gated read. The setting is read on every call, like the API token's,
         so a token rotated is the new one at once and the old one is refused.
    R5   Proxy mode takes no bearer, so the read-only token is no credential there: a gated read bearing it is
         answered exactly as one bearing nothing; and with the identity gate removed (W4's I8), the dependency alone
         refuses it, 401.
    R6   The documents say it as the server does: the integration reference (md and html) quotes the refusal
         verbatim, and SECURITY.md, THREAT_MODEL.md and `.env.example` name the setting.
    Witnesses: a planted write route under `require_token`, by a method the fixture drives nowhere (PUT), refuses
         the read-only token by name and writes nothing; a planted write route without `require_token` is named, its
         answer and its write; a population of zero fails.
WHAT IS NOT HELD
    The console, whose session is the operator's (part 4a). What a read returns (S3, G1). A read-only token equal to
    the API token is the API token, since the API token is compared first (`.env.example` says so).
"""
from __future__ import annotations

import hashlib
import importlib

import pytest

READ = "w16-r-read-only-token"
SAFE = {"GET", "HEAD", "OPTIONS"}


def refusal() -> "str | None":
    """The refusal's name as the server states it (none on a base that has no read-only token)."""
    return getattr(importlib.import_module("backend.server"), "READ_ONLY_REFUSED", None)


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    from fastapi.testclient import TestClient
    from backend.server import create_app, create_services
    from tests.fixtures.advice_recall_fixture import build
    from tests.test_w16_s4_no_right_lost import TOKEN, _Stub
    env = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("w16_r")
    env.setenv("NEXUS_API_TOKEN", TOKEN)
    env.setenv("NEXUS_READ_TOKEN", READ)
    env.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    fx = build(tmp)
    svc = create_services(kb_db_path=fx.kb_path, chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                          archive_db_path=fx.archive_path, snapshots_dir=tmp / "snap", provider=_Stub())

    def client_for(app=None, peer=None):
        client = TestClient(app or create_app(svc), **({"client": peer} if peer else {}))
        client.headers.pop("Authorization", None)     # conftest's default bearer: these tests send their own
        return client
    yield fx, svc, client_for, tmp
    env.undo()


def digest(folder) -> dict:
    """{relative path: sha256} for every file under the fixture's folder."""
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def refused_writes(client, fx, folder) -> "tuple[dict, dict, list]":
    """Every route but the safe methods, called once with the read-only token: ({"METHOD path": (status, detail)},
    {write pair: n}, [files changed])."""
    from tests._fz_trace import WriteTrace
    from tests.test_w16_s4_no_right_lost import calls_of
    calls, unvalued = calls_of(client.app, fx)
    assert not unvalued, unvalued
    before, answers = digest(folder), {}
    with WriteTrace() as trace:
        for key, (url, spec) in sorted(calls.items()):
            method = key.split(" ", 1)[0]
            if method in SAFE:
                continue
            client.cookies.clear()
            if key in TAKES_NO_BEARER:              # the read-only token where the route takes its token
                spec = {"data": {"token": READ, "next": "/"}}
            r = client.request(method, url, json=spec.get("json"), data=spec.get("data"),
                               headers={"Authorization": f"Bearer {READ}"})
            try:
                detail = r.json().get("detail")
            except ValueError:
                detail = r.text[:80]
            answers[key] = (r.status_code, detail)
    after = digest(folder)
    changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    return answers, dict(trace.pairs()), changed


#: W16-B31 — the routes that take no bearer, with the answer each gives the read-only token sent where the route
#: takes its token: the token's exchange reads it from its form and refuses it 403 by name (K8 reads the name). Its
#: writes and files are read below as every route's are.
TAKES_NO_BEARER = {"POST /console/session": 403}


def r2_failures(answers: dict, writes: dict, changed: list, named: "str | None") -> list:
    print(f"\nR2 population: {len(answers)} route(s) that can change state, called with the read-only token")
    if not answers:
        return ["a population of zero fails"]
    found = [f"{key} answered {status} to the read-only token, not 403 by name ({detail!r})"
             for key, (status, detail) in sorted(answers.items())
             if key not in TAKES_NO_BEARER and (status != 403 or named is None or detail != named)]
    found += [f"{key} answered {status} to the read-only token in its form, not {TAKES_NO_BEARER[key]}"
              for key, (status, _detail) in sorted(answers.items())
              if key in TAKES_NO_BEARER and status != TAKES_NO_BEARER[key]]
    found += [f"written under the read-only token: {pair} x{n}" for pair, n in sorted(writes.items())]
    found += [f"a file changed under the read-only token: {path}" for path in changed]
    return found


# --- R1 to R5 -----------------------------------------------------------------------------------------------------

def test_r1_the_read_only_token_reads_every_get_as_the_api_token_does_and_writes_nothing(rig):
    from tests._fz_trace import WriteTrace
    from tests.test_w16_s4_no_right_lost import TOKEN, calls_of, rights_of
    fx, _svc, client_for, _tmp = rig
    client = client_for()
    calls, unvalued = calls_of(client.app, fx)
    gets = {key: call for key, call in calls.items() if key.split(" ", 1)[0] == "GET"}
    assert not unvalued and gets, (unvalued, len(gets))
    with WriteTrace() as trace:
        reader = rights_of(client, gets, token=READ)
    owner = rights_of(client, gets, token=TOKEN)
    gated = [key for key, (right, _s) in rights_of(client, gets, token=None).items() if right == "refused"]
    print(f"\nR1 population: {len(gets)} GET route(s), {len(gated)} of them gated")
    assert len(gated) >= 28, gated                     # the gated reads (W16 part 4b): the comparison is about them
    assert {k: v for k, v in reader.items() if v != owner[k]} == {}, "answered otherwise than for the API token"
    assert dict(trace.pairs()) == {}, trace.pairs()


def test_r1b_head_and_options_are_reads_and_delete_is_not(rig):
    from fastapi import Depends
    from backend.server import create_app, require_token
    from tests.test_w16_s4_no_right_lost import TOKEN
    _fx, svc, client_for, _tmp = rig
    app = create_app(svc)
    for method in ("HEAD", "OPTIONS", "DELETE"):
        app.add_api_route(f"/planted/{method.lower()}", lambda: {"answered": True}, methods=[method],
                          dependencies=[Depends(require_token)])
    client = client_for(app)
    seen = {}
    for method in ("HEAD", "OPTIONS", "DELETE"):
        path = f"/planted/{method.lower()}"
        reader = client.request(method, path, headers={"Authorization": f"Bearer {READ}"})
        owner = client.request(method, path, headers={"Authorization": f"Bearer {TOKEN}"})
        bare = client.request(method, path)
        seen[method] = (reader.status_code, owner.status_code, bare.status_code)
        assert owner.status_code == 200 and bare.status_code == 401, (method, seen[method])  # the route is gated
    print(f"\nR1b (read-only, API token, none): {seen}")
    assert seen["HEAD"][0] == 200 and seen["OPTIONS"][0] == 200, seen
    refused = client.request("DELETE", "/planted/delete", headers={"Authorization": f"Bearer {READ}"})
    assert refused.status_code == 403 and refused.json().get("detail") == refusal(), refused.text[:200]


def test_r2_every_route_that_can_change_state_refuses_it_by_name_and_nothing_is_written(rig):
    fx, _svc, client_for, tmp = rig
    answers, writes, changed = refused_writes(client_for(), fx, tmp)
    assert any(key.startswith("POST ") and key.endswith("/confirm") for key in answers), sorted(answers)
    assert r2_failures(answers, writes, changed, refusal()) == []


def test_r3_the_api_token_keeps_every_right_while_a_read_only_token_is_set(rig):
    import os
    from tests.test_w16_s4_no_right_lost import base_table, s4_failures
    fx, _svc, client_for, _tmp = rig
    assert os.environ["NEXUS_READ_TOKEN"] == READ
    assert s4_failures(client_for(), fx, base_table()) == []


def test_r3b_the_consoles_session_keeps_its_rights_while_a_read_only_token_is_set(rig):
    import os
    _fx, _svc, client_for, _tmp = rig
    assert os.environ["NEXUS_READ_TOKEN"] == READ
    client = client_for(peer=("127.0.0.1", 50000))   # a local client: the pages give the session to it (W16-B31)
    page = client.get("/")
    assert page.status_code == 200 and client.cookies.get("nexus_session"), page.headers.get("set-cookie")
    same = {"Sec-Fetch-Site": "same-origin"}
    read = client.get("/lineage/recent", headers=same)
    write = client.post("/kairos/cycle?force_snapshot=false", headers=same)
    print(f"\nR3b the cookie with a read-only token set: read {read.status_code}, write {write.status_code}")
    assert read.status_code == 200 and write.status_code == 200, (read.text[:200], write.text[:200])


@pytest.mark.parametrize("value", [None, "", "   "], ids=["unset", "empty", "spaces"])
def test_r4_no_read_only_token_unless_one_is_set(rig, monkeypatch, value):
    _fx, _svc, client_for, _tmp = rig
    if value is None:
        monkeypatch.delenv("NEXUS_READ_TOKEN", raising=False)
    else:
        monkeypatch.setenv("NEXUS_READ_TOKEN", value)
    client = client_for()
    for header in ("Bearer ", "Bearer    ", "Bearer", f"Bearer {READ}"):
        assert client.get("/lineage/recent", headers={"Authorization": header}).status_code == 401, header


def test_r4_the_setting_is_read_on_every_call(rig, monkeypatch):
    _fx, _svc, client_for, _tmp = rig
    client = client_for()
    monkeypatch.setenv("NEXUS_READ_TOKEN", "w16-r-first")
    assert client.get("/lineage/recent", headers={"Authorization": "Bearer w16-r-first"}).status_code == 200
    monkeypatch.setenv("NEXUS_READ_TOKEN", "w16-r-second")
    assert client.get("/lineage/recent", headers={"Authorization": "Bearer w16-r-first"}).status_code == 401
    assert client.get("/lineage/recent", headers={"Authorization": "Bearer w16-r-second"}).status_code == 200


def test_r5_proxy_mode_takes_no_bearer_so_the_read_only_token_is_no_credential(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.server import create_app, create_services
    monkeypatch.setenv("NEXUS_AUTH_MODE", "proxy")
    monkeypatch.setenv("NEXUS_OWNER_IDENTITY", "w16-r-owner")
    monkeypatch.setenv("NEXUS_READ_TOKEN", READ)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    app = create_app(create_services(kb_db_path=tmp_path / "kb.db", chroma_dir=tmp_path / "chroma",
                                     eval_log_path=tmp_path / "m.jsonl", archive_db_path=tmp_path / "a.db",
                                     snapshots_dir=tmp_path / "snap"))
    client = TestClient(app, client=("127.0.0.1", 50000))
    client.headers.pop("Authorization", None)
    for path in ("/lineage/recent", "/cortex/stats"):
        bearing = client.get(path, headers={"Authorization": f"Bearer {READ}"})
        bare = client.get(path)
        assert bearing.status_code == bare.status_code and bare.status_code in (401, 403), (path, bearing.text)
        assert bearing.json() == bare.json(), path
    from backend.identity import DEFAULT_HEADER
    owner = client.get("/lineage/recent", headers={DEFAULT_HEADER: "w16-r-owner"})
    assert owner.status_code == 200, owner.text[:200]          # non-vacuity: the owner's own request is answered
    # The gate removed before the stack is built, as W4's I8 does: the dependency alone stands in front.
    gateless = create_app(create_services(kb_db_path=tmp_path / "kb2.db", chroma_dir=tmp_path / "chroma2",
                                          eval_log_path=tmp_path / "m2.jsonl", archive_db_path=tmp_path / "a2.db",
                                          snapshots_dir=tmp_path / "snap2"))
    gateless.user_middleware = [m for m in gateless.user_middleware if m.cls.__name__ != "IdentityGate"]
    bare_client = TestClient(gateless, client=("127.0.0.1", 50000))
    bare_client.headers.pop("Authorization", None)
    for path in ("/lineage/recent", "/cortex/stats"):
        r = bare_client.get(path, headers={"Authorization": f"Bearer {READ}"})
        assert r.status_code == 401, (path, r.status_code, r.text[:200])


def test_r6_the_documents_quote_the_refusal_and_name_the_setting():
    import html
    from tests._tracked import REPO
    named = refusal()
    assert named, "the server states no refusal"
    md = (REPO / "docs" / "INTEGRATION_REFERENCE.md").read_text(encoding="utf-8")
    page = html.unescape((REPO / "docs" / "INTEGRATION_REFERENCE.html").read_text(encoding="utf-8"))
    assert named in md and named in page, "the integration reference does not quote the refusal verbatim"
    for name in ("SECURITY.md", "THREAT_MODEL.md", ".env.example"):
        assert "NEXUS_READ_TOKEN" in (REPO / name).read_text(encoding="utf-8"), name


# --- witnesses ----------------------------------------------------------------------------------------------------

def _planted(svc, gated: bool):
    """The rig's services under a fresh app with one planted write route, which adds a claim when it runs."""
    from fastapi import Depends
    from backend.kb.granularity import Granularity
    from backend.server import create_app, require_token
    app = create_app(svc)
    gran = sorted(Granularity.all())[0]

    def write():
        svc.store.add("w16 r planted subject", "contains", "w16 r planted object", weight=0.5, tier=1,
                      granularity=gran, source="human_assertion")
        return {"written": True}
    if gated:
        app.add_api_route("/planted/write", write, methods=["PUT"], dependencies=[Depends(require_token)])
    else:
        app.add_api_route("/planted/open-write", write, methods=["POST"])
    return app


def test_r2_witness_a_planted_write_by_a_method_driven_nowhere_refuses_it_by_name(rig):
    fx, svc, client_for, tmp = rig
    answers, writes, changed = refused_writes(client_for(_planted(svc, gated=True)), fx, tmp)
    assert "PUT /planted/write" in answers, sorted(answers)
    assert answers["PUT /planted/write"][0] == 403 and r2_failures(answers, writes, changed, refusal()) == []


def test_r2_witness_a_planted_write_without_the_gate_is_named_with_its_write(rig):
    fx, svc, client_for, tmp = rig
    answers, writes, changed = refused_writes(client_for(_planted(svc, gated=False)), fx, tmp)
    found = r2_failures(answers, writes, changed, refusal())
    assert any(f.startswith("POST /planted/open-write answered 200 to the read-only token") for f in found), found
    assert any(f.startswith("written under the read-only token: ('triples', ") for f in found), found


def test_r2_witness_the_exchange_answering_a_read_only_bearer_otherwise_is_named():
    found = r2_failures({"POST /console/session": (303, None)}, {}, [], "named")
    assert found == ["POST /console/session answered 303 to the read-only token in its form, not 403"], found


def test_r2_witness_a_population_of_zero():
    assert r2_failures({}, {}, [], "named") == ["a population of zero fails"]
