"""W16 sentinel S4 (Amendment 12): no right lost — the legacy NEXUS_API_TOKEN keeps every right it had at W16's base.

WHAT IS HELD
    S4   Every route in `app.routes` (each method but HEAD and OPTIONS, and each mount, by a file it serves) is called
         once with the legacy bearer, `Authorization: Bearer <NEXUS_API_TOKEN>`, on the advice-recall fixture, the
         write routes with FZ-2's confirmed payloads (`tests/_fz_trace.py`; the three that need the network have
         none there and are sent none, so they stop at validation, after the token check). A route is "refused" when it answers 401 or
         403, else "allowed". The golden table of W16's base, `tests/fixtures/w16/token_rights_base.json`, is pinned
         by its sha256 here; every route it holds must still exist and every right it allows must still be allowed
         (identical or wider, never narrower). Routes added since are printed with their right and not judged. Each
         route is called again with no token, and S4 fails when none refuses that: a client that authenticates by
         itself (the suite's conftest gives every TestClient the bearer; S4's clients drop it, and every call goes
         without cookies, since the console's session cookie of W16 part 4a) would measure nothing.
         A path parameter with no value here fails; the population is printed, and a population of zero fails.
    Witnesses: a confirm route that refuses the legacy token (the operator's), a gated evidence read that refuses
         it with 401, a route taken away, a route with a path parameter given no value here, an edited table (and
         its line ends rewritten), a population of zero, and an app that refuses nothing without the token.
WHAT IS NOT HELD
    What a route does once the token is past it: S4 reads the right, not the result. A route that refuses for another
    reason with 401 or 403 is read as refused (none does on the base: the table holds no refusal), so S4 errs to
    naming a narrowing that is not one. A request shape other than the one sent here; proxy mode, where the bearer
    is no credential. What `GET /` and `GET /memory` serve: S4's client is beyond loopback (the test client's
    peer), so since W16-B31 its "allowed" there is the token's form, 200, and not the page (a bearer is no browser's
    credential and earns no page); the page a local client is given is K1's, and a session from the form K6's
    (`tests/test_w16_session_cookie.py`; the verifier's S14).
"""
from __future__ import annotations

import hashlib
import json
import re

import pytest

from tests import _proc
from tests._tracked import REPO, built_console_script, tracked

TOKEN = "w16-s4-legacy-token"
TABLE = REPO / "tests" / "fixtures" / "w16" / "token_rights_base.json"
# The golden table's bytes, recorded at W16's base: a table that moves is a table re-recorded, which S4 refuses.
TABLE_SHA256 = "17b03c0a440d336495d04c7bff104694a643a489c7ddc4c24091e664f2ef243d"
SKIP_METHODS = {"HEAD", "OPTIONS"}
ABSENT = "w16-s4-absent"                       # a path value no fixture row has: the route answers past the token


class _Stub:
    async def stream_chat(self, model, messages, num_ctx=8192, **kw):
        yield "Sample isolation requires centrifuge at 3000g for 10 minutes."

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


def substitutions(fx) -> dict:
    """A value for every path parameter the app's routes take: the fixture's own rows, or a value no row has; for the
    console's assets (Amendment 14), the script its build wrote."""
    return {"{belief_id}": str(fx.rev3), "{lineage_id}": fx.lineage_ids[0], "{commitment_id}": ABSENT,
            "{action_id}": ABSENT, "{asset}": built_console_script()}


def calls_of(app, fx) -> "tuple[dict, list]":
    """({"METHOD path": (url, payload)}, [parameters with no value]) for every route of the app's own."""
    from tests._fz_trace import fixture_payloads
    payloads, subs = fixture_payloads(fx), substitutions(fx)
    calls, unvalued = {}, []
    for route in app.routes:
        path = getattr(route, "path", "")
        methods = getattr(route, "methods", None)
        if methods is None and hasattr(getattr(route, "app", None), "directory"):        # a mount of static files
            folder = route.app.directory
            served = sorted(p for p in tracked(f"{folder.relative_to(REPO).as_posix()}/") if p.is_file())
            if served:
                calls[f"GET {path}/*"] = (f"{path}/{served[0].relative_to(folder).as_posix()}", {})
            continue
        for method in sorted(set(methods or ()) - SKIP_METHODS):
            url = path
            for name in re.findall(r"\{[^}]+\}", path):
                if name not in subs:
                    unvalued.append(f"{method} {path}: {name}")
                    continue
                url = url.replace(name, subs[name])
            spec = payloads.get((method, path), {})       # FZ-2's network routes have none: they stop at validation
            calls[f"{method} {path}"] = (url + (("?" + spec["query"]) if spec.get("query") else ""), spec)
    return calls, unvalued


def right(status: int) -> str:
    return "refused" if status in (401, 403) else "allowed"


def rights_of(client, calls: dict, token: "str | None" = TOKEN) -> dict:
    """{"METHOD path": (right, status)}: each call made once, in order, with the legacy bearer (or with none), and with
    no cookie: a cookie the client kept from an earlier answer (the console's session, since W16 part 4a) would
    authenticate the call by itself, and the column would measure the cookie, not the token."""
    out = {}
    for key, (url, spec) in sorted(calls.items()):
        method = key.split(" ", 1)[0]
        headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
        client.cookies.clear()
        r = client.request(method, url, json=spec.get("json"), data=spec.get("data"), headers=headers)
        out[key] = (right(r.status_code), r.status_code)
    return out


def narrowed(base: dict, now: dict) -> list:
    """Every way the legacy token's column is narrower than the base's: a route gone, or a right refused."""
    found = [f"removed: {key} (the token could reach it at the base)" for key in sorted(set(base) - set(now))]
    found += [f"refused: {key} ({now[key][1]}; allowed at the base)" for key in sorted(set(base) & set(now))
              if base[key] == "allowed" and now[key][0] == "refused"]
    return found


def s4_failures(client, fx, base: dict) -> list:
    calls, unvalued = calls_of(client.app, fx)
    now = rights_of(client, calls)
    without = rights_of(client, calls, token=None)
    gated = sorted(key for key, (r, _s) in without.items() if r == "refused")
    print(f"\nS4 population: {len(now)} route(s) called with the legacy token; the base table holds {len(base)}; "
          f"{len(gated)} refuse a request with no token")
    for key in sorted(set(now) - set(base)):
        print(f"   added since the base: {key}: {now[key][0]} ({now[key][1]})")
    failures = [f"a path parameter with no value here: {u}" for u in unvalued]
    if not now:
        failures.append("a population of zero fails")
    elif not gated:
        failures.append("no route refuses a request with no token: the token is not what is being measured")
    return failures + narrowed(base, now)


def committed(path) -> bytes:
    """A tracked file's committed bytes (git's index), so a checkout's line endings do not move the pin."""
    done = _proc.run(["git", "cat-file", "blob", f":{path.relative_to(REPO).as_posix()}"], cwd=REPO,
                     capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


def base_table(data: "bytes | None" = None) -> dict:
    data = committed(TABLE) if data is None else data
    assert hashlib.sha256(data).hexdigest() == TABLE_SHA256, "S4: the base table moved; it is W16's base, never re-recorded"
    return json.loads(data)["rights"]


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    from fastapi.testclient import TestClient
    from backend.server import create_app, create_services
    from tests.fixtures.advice_recall_fixture import build
    env = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("w16_s4")
    env.setenv("NEXUS_API_TOKEN", TOKEN)
    env.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    fx = build(tmp)
    svc = create_services(kb_db_path=fx.kb_path, chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                          archive_db_path=fx.archive_path, snapshots_dir=tmp / "snap", provider=_Stub())
    def client_for(app=None):
        client = TestClient(app or create_app(svc))
        client.headers.pop("Authorization", None)     # conftest's default bearer: S4 sends its own, or none
        return client
    yield fx, svc, client_for
    env.undo()


def test_s4_the_legacy_token_keeps_every_right_it_had(rig):
    fx, _svc, client_for = rig
    assert s4_failures(client_for(), fx, base_table()) == []


# --- witnesses ----------------------------------------------------------------------------------------------------

def _refusing(app, key: str, status: int):
    """The app, with the one route `key` ("METHOD path") refusing the legacy bearer with `status`."""
    method, path = key.split(" ", 1)
    pattern = re.compile("^" + re.sub(r"\\\{[^}]+\\\}", "[^/]+", re.escape(path)) + "$")

    @app.middleware("http")
    async def refuse(request, call_next):
        if request.method == method and pattern.match(request.url.path):
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail": "refused: planted for S4"}, status_code=status)
        return await call_next(request)
    return app


def test_s4_witness_a_confirm_route_that_refuses_the_legacy_token(rig):
    """The operator's witness: the first confirm route of the app's own that the base's table holds refuses the
    legacy token, and S4 names it. A confirm route added since the base had no right there to lose: S4 prints it
    and does not judge it, so a witness that planted its refusal on one would show nothing."""
    fx, svc, client_for = rig
    from backend.server import create_app
    app = create_app(svc)
    held = base_table()
    confirm = next(f"POST {r.path}" for r in app.routes if getattr(r, "path", "").endswith("/confirm")
                   and f"POST {r.path}" in held)
    failures = s4_failures(client_for(_refusing(app, confirm, 403)), fx, held)
    assert failures == [f"refused: {confirm} (403; allowed at the base)"], failures


def test_s4_witness_a_gated_read_that_refuses_with_401(rig):
    fx, svc, client_for = rig
    from backend.server import create_app
    app = create_app(svc)
    read = next(f"GET {r.path}" for r in app.routes
                if "GET" in (getattr(r, "methods", None) or ()) and "{" in getattr(r, "path", "")
                and base_table().get(f"GET {r.path}") == "allowed")
    failures = s4_failures(client_for(_refusing(app, read, 401)), fx, base_table())
    assert failures == [f"refused: {read} (401; allowed at the base)"], failures


def test_s4_witness_a_route_taken_away(rig):
    fx, svc, client_for = rig
    from backend.server import create_app
    app = create_app(svc)
    gone = next(r for r in app.router.routes if getattr(r, "path", "") == "/whoami")
    app.router.routes.remove(gone)
    failures = s4_failures(client_for(app), fx, base_table())
    assert failures == ["removed: GET /whoami (the token could reach it at the base)"], failures


def test_s4_witness_an_edited_table():
    edited = json.loads(committed(TABLE))
    edited["rights"][sorted(edited["rights"])[0]] = "refused"
    with pytest.raises(AssertionError, match="the base table moved"):
        base_table((json.dumps(edited, indent=1) + "\n").encode("utf-8"))
    with pytest.raises(AssertionError, match="the base table moved"):
        base_table(committed(TABLE).replace(b"\n", b"\r\n"))        # its line ends rewritten: moved too


def test_s4_witness_a_population_of_zero(rig):
    fx, svc, client_for = rig
    from fastapi import FastAPI
    assert s4_failures(client_for(FastAPI(openapi_url=None, docs_url=None, redoc_url=None)), fx, {}) == [
        "a population of zero fails"]


def test_s4_witness_a_path_parameter_with_no_value(rig):
    fx, svc, client_for = rig
    from backend.server import create_app
    app = create_app(svc)

    @app.get("/planted/{planted_key}")
    async def planted(planted_key: str):
        return {"key": planted_key}
    failures = s4_failures(client_for(app), fx, base_table())
    assert failures == ["a path parameter with no value here: GET /planted/{planted_key}: {planted_key}"], failures


def test_s4_witness_a_cookie_the_client_keeps_does_not_measure_for_the_token(rig):
    """A planted app whose page sets a cookie that authenticates by itself, as the console's session does since W16
    part 4a: the client that called the page keeps it, and S4 still sees the gated route refuse a request with no
    token, because each call goes without cookies."""
    fx, _svc, client_for = rig
    from fastapi import Cookie, FastAPI, Header, HTTPException
    from fastapi.responses import HTMLResponse
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.get("/planted-page")
    async def planted_page():
        response = HTMLResponse("<html></html>")
        response.set_cookie("planted_session", "s3cret", httponly=True, samesite="strict")
        return response

    @app.post("/planted/confirm")
    async def planted_confirm(authorization: str = Header(default=""), planted_session: str = Cookie(default="")):
        if authorization != f"Bearer {TOKEN}" and planted_session != "s3cret":
            raise HTTPException(status_code=401)
        return {}
    client = client_for(app)
    assert client.get("/planted-page").status_code == 200 and client.cookies.get("planted_session")
    failures = s4_failures(client, fx, {"GET /planted-page": "allowed", "POST /planted/confirm": "allowed"})
    assert failures == [], failures


def test_s4_witness_an_app_that_refuses_nothing_without_the_token(rig):
    """An app whose routes take no token: a request with none reaches every route, and S4 says it measures nothing."""
    fx, _svc, client_for = rig
    from fastapi import FastAPI
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.get("/planted/open")
    async def planted_open():
        return {}

    @app.post("/planted/confirm")
    async def planted_confirm():
        return {}
    failures = s4_failures(client_for(app), fx, {"GET /planted/open": "allowed", "POST /planted/confirm": "allowed"})
    assert failures == ["no route refuses a request with no token: the token is not what is being measured"], failures
