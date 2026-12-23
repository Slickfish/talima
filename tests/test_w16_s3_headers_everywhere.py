"""W16 sentinel S3 (Amendment 12): headers everywhere.

WHAT IS HELD
    S3   Every route in `app.routes` (each method but HEAD and OPTIONS, and the `/vendor` mount by a file it serves) is
         called once, as S4 calls it (`tests/test_w16_s4_no_right_lost.py`: the advice-recall fixture, FZ-2's payloads,
         the legacy bearer), and every response must carry the security headers W16's table names for the console
         ("User application hardening"): a Content-Security-Policy holding a `frame-ancestors` directive and no
         `'unsafe-inline'`, `X-Content-Type-Options: nosniff`, and a Referrer-Policy of `no-referrer`, `same-origin`,
         `strict-origin` or `strict-origin-when-cross-origin`. Every route answers, and the population is printed (zero
         fails): that part passes on the base, unmarked. S3's client is beyond loopback (the test client's peer), so
         since W16-B31 `/` and `/memory` answer it the token's form; the two pages themselves, as this machine's own
         client is given them, are called again and held to the same headers (the verifier's S14).
    That every response carries them: none did on the base, where it was marked `xfail(strict=True,
         raises=AssertionError)` by the operator's ruling of 27 November, until W16 part 3c built the headers
         (`backend/security_headers.py`), whose commit removed the mark.
    Witnesses, unmarked, on a planted app that sends the headers: the operator's (a route added without them), each
         header left out in turn, a route whose path parameter has no value here, a policy without
         `frame-ancestors`, one holding `'unsafe-inline'`, a wrong `nosniff`, a Referrer-Policy that sends the URL;
         the planted app with nothing left out passes.
WHAT IS NOT HELD
    That a policy lets the console work: S1 runs it in a browser. A response the routes give only on another request
    shape (an error the fixture does not reach); a header a proxy in front adds or strips.
"""
from __future__ import annotations

import re

import pytest

REFERRER = {"no-referrer", "same-origin", "strict-origin", "strict-origin-when-cross-origin"}


def header_failures(responses: dict) -> list:
    """{"METHOD path": headers} -> every response that lacks a header, or carries one that does not hold."""
    print(f"\nS3 population: {len(responses)} route(s) called")
    if not responses:
        return ["a population of zero fails"]
    failures = []
    for key, headers in sorted(responses.items()):
        csp = headers.get("content-security-policy")
        if csp is None:
            failures.append(f"{key}: no Content-Security-Policy")
        else:
            if not re.search(r"(^|;)\s*frame-ancestors\s", csp + " "):
                failures.append(f"{key}: a Content-Security-Policy with no frame-ancestors directive")
            if "'unsafe-inline'" in csp.lower():
                failures.append(f"{key}: a Content-Security-Policy holding 'unsafe-inline'")
        if (headers.get("x-content-type-options") or "").strip().lower() != "nosniff":
            failures.append(f"{key}: X-Content-Type-Options is {headers.get('x-content-type-options')!r}, not nosniff")
        if (headers.get("referrer-policy") or "").strip().lower() not in REFERRER:
            failures.append(f"{key}: Referrer-Policy is {headers.get('referrer-policy')!r}")
    return failures


def responses_of(client, fx) -> "tuple[dict, list]":
    """({"METHOD path": the response's headers}, [routes with a path parameter given no value]): each route once."""
    from tests.test_w16_s4_no_right_lost import TOKEN, calls_of
    calls, unvalued = calls_of(client.app, fx)
    out = {}
    for key, (url, spec) in sorted(calls.items()):
        r = client.request(key.split(" ", 1)[0], url, json=spec.get("json"), data=spec.get("data"),
                           headers={"Authorization": f"Bearer {TOKEN}"})
        out[key] = {k.lower(): v for k, v in r.headers.items()}
    return out, unvalued


class _Stub:
    async def stream_chat(self, model, messages, num_ctx=8192, **kw):
        yield "Sample isolation requires centrifuge at 3000g for 10 minutes."

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    from fastapi.testclient import TestClient
    from backend.server import create_app, create_services
    from tests.fixtures.advice_recall_fixture import build
    from tests.test_w16_s4_no_right_lost import TOKEN
    env = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("w16_s3")
    env.setenv("NEXUS_API_TOKEN", TOKEN)
    env.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    fx = build(tmp)
    svc = create_services(kb_db_path=fx.kb_path, chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                          archive_db_path=fx.archive_path, snapshots_dir=tmp / "snap", provider=_Stub())

    def client_for(app=None):
        client = TestClient(app or create_app(svc))
        client.headers.pop("Authorization", None)
        return client
    yield fx, client_for
    env.undo()


def population_failures(responses: dict, unvalued: list) -> list:
    print(f"\nS3 population: {len(responses)} route(s) called on the app")
    return (["a population of zero fails"] if not responses else []) + [
        f"a path parameter with no value here: {u}" for u in unvalued]


def test_s3_every_route_is_called_and_answers(rig):
    fx, client_for = rig
    assert population_failures(*responses_of(client_for(), fx)) == []


def test_s3_witness_a_route_whose_parameter_has_no_value(rig):
    from fastapi import FastAPI
    fx, client_for = rig
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.add_api_route("/planted/{planted_key}", (lambda planted_key: {}), methods=["GET"])
    assert population_failures(*responses_of(client_for(app), fx)) == [
        "a path parameter with no value here: GET /planted/{planted_key}: {planted_key}"]


def test_s3_every_route_carries_the_security_headers(rig):
    fx, client_for = rig
    responses, _unvalued = responses_of(client_for(), fx)
    assert header_failures(responses) == []


def test_s3_the_console_pages_as_this_machines_client_carry_them_too(rig):
    """W16-B31: the pages a local client is given (the test client's default peer is beyond loopback, and is given
    the token's form); each is the page, not the form, and each carries the headers."""
    from fastapi.testclient import TestClient
    from backend.server import CONSOLE_PAGES
    from tests.test_w16_session_cookie import FORM
    _fx, client_for = rig
    local = TestClient(client_for().app, client=("127.0.0.1", 50000))
    local.headers.pop("Authorization", None)
    out = {}
    for path in CONSOLE_PAGES:
        r = local.get(path)
        assert r.status_code == 200 and "<script" in r.text.lower() and FORM not in r.text, (
            path, r.status_code, r.text[:200])
        out[f"GET {path} (this machine's client)"] = {k.lower(): v for k, v in r.headers.items()}
    assert header_failures(out) == []


# --- witnesses, unmarked: a planted app that does send them ---------------------------------------------------------

GOOD = {"Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer"}


def planted(rig, overrides: dict, bare: "tuple | None" = None):
    """The planted app's responses: three routes, every response given GOOD with `overrides` (None drops a header),
    and the route `bare` ("GET /path") given none at all."""
    from fastapi import FastAPI
    fx, client_for = rig
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    for path in ("/planted/a", "/planted/b", "/planted/c"):
        app.add_api_route(path, (lambda: {}), methods=["GET"])

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        if bare is None or request.url.path != bare:
            for name, value in {**GOOD, **overrides}.items():
                if value is not None:
                    response.headers[name] = value
        return response
    responses, _ = responses_of(client_for(app), fx)
    return header_failures(responses)


def test_s3_witness_the_planted_app_with_nothing_left_out_passes(rig):
    assert planted(rig, {}) == []


def test_s3_witness_a_route_added_without_them(rig):
    failures = planted(rig, {}, bare="/planted/b")
    assert failures and all(f.startswith("GET /planted/b:") for f in failures) and len(failures) == 3, failures


@pytest.mark.parametrize("name", sorted(GOOD))
def test_s3_witness_each_header_left_out(rig, name):
    failures = planted(rig, {name: None})
    assert len(failures) == 3 and all(name.split("-")[0] in f or "Content-Security" in f for f in failures), failures


@pytest.mark.parametrize("override, said", [
    ({"Content-Security-Policy": "default-src 'self'"}, "no frame-ancestors directive"),
    ({"Content-Security-Policy": "script-src 'self' 'Unsafe-Inline'; frame-ancestors 'self'"},
     "holding 'unsafe-inline'"),
    ({"X-Content-Type-Options": "sniff"}, "not nosniff"),
    ({"Referrer-Policy": "unsafe-url"}, "Referrer-Policy is 'unsafe-url'"),
], ids=["no-frame-ancestors", "unsafe-inline", "sniff", "unsafe-url"])
def test_s3_witness_a_header_that_does_not_hold(rig, override, said):
    failures = planted(rig, override)
    assert len(failures) == 3 and all(said in f for f in failures), failures


def test_s3_witness_a_population_of_zero():
    assert header_failures({}) == ["a population of zero fails"]
