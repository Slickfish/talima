"""W16 part 3c: the security headers' own rules (`backend/security_headers.py`), beside S3 (every route carries them)
and S1 (the console renders under them).

WHAT IS HELD
    H1   One of each header on a response: a handler's `X-Content-Type-Options` and `Referrer-Policy` are replaced,
         never doubled; a handler's Content-Security-Policy is kept, and only a response without one gets the
         default, which loads nothing and frames nothing.
    H2   Every kind of response carries the three: a JSON route, a 404 no route answers, a 422 the framework writes, a
         static file from a mount, and a streamed response, whose body passes byte for byte.
    H3   Each console page's nonce is fresh on every response, at least 128 bits, carried by every script and style
         element the page opens (the token's script on `/` among them), and named by that response's policy, which
         holds neither `'unsafe-inline'` nor `'unsafe-eval'` and frames nothing.
    Witnesses: an app without the middleware is named by H2; a handler's weak `Referrer-Policy` under it is replaced;
         a fixed nonce is named by H3; a page element left without the nonce is named by H3.
WHAT IS NOT HELD
    A 500 Starlette's outermost handler writes for an unhandled exception (outside every user middleware). Whether
    the console renders: S1.
"""
from __future__ import annotations

import re

import pytest

from tests._tracked import REPO

NAMES = ("content-security-policy", "x-content-type-options", "referrer-policy")
OPENING = re.compile(r"<(script|style)(?=[\s>])[^>]*>", re.I)


def header_failures(raw: list, label: str) -> list:
    """Every way one response's raw headers fall short: a header missing, doubled, or not the value it must hold."""
    seen = {}
    for name, value in raw:
        seen.setdefault(name.decode("latin-1").lower(), []).append(value.decode("latin-1"))
    failures = [f"{label}: {name} sent {len(seen.get(name, []))} times" for name in NAMES if len(seen.get(name, [])) != 1]
    if seen.get("x-content-type-options") and seen["x-content-type-options"][0] != "nosniff":
        failures.append(f"{label}: X-Content-Type-Options {seen['x-content-type-options'][0]!r}")
    if seen.get("referrer-policy") and seen["referrer-policy"][0] != "no-referrer":
        failures.append(f"{label}: Referrer-Policy {seen['referrer-policy'][0]!r}")
    return failures


def planted_app(with_headers: bool = True):
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse, StreamingResponse
    from fastapi.staticfiles import StaticFiles
    from backend.security_headers import SecurityHeaders
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.get("/json")
    async def json_route():
        return {"ok": True}

    @app.get("/weak")
    async def weak():
        return JSONResponse({}, headers={"Referrer-Policy": "unsafe-url", "X-Content-Type-Options": "sniff",
                                         "Content-Security-Policy": "default-src 'self'; frame-ancestors 'self'"})

    @app.get("/needs/{n}")
    async def needs_int(n: int):
        return {"n": n}

    @app.get("/stream")
    async def stream():
        async def chunks():
            for i in range(3):
                yield f"data: {i}\n\n".encode("ascii")
        return StreamingResponse(chunks(), media_type="text/event-stream")
    app.mount("/vendor", StaticFiles(directory=REPO / "frontend" / "vendor"), name="vendor")
    if with_headers:
        app.add_middleware(SecurityHeaders)
    return app


def responses_of(app) -> dict:
    from fastapi.testclient import TestClient
    client = TestClient(app)
    out = {}
    for label, path in (("a JSON route", "/json"), ("a 404", "/nowhere"), ("a 422", "/needs/x"),
                        ("a static file", "/vendor/d3.v7.min.js"), ("a stream", "/stream"), ("weak", "/weak")):
        r = client.get(path)
        out[label] = (r.status_code, r.headers.raw, r.content)
    return out


def test_h1_h2_every_kind_of_response_carries_one_of_each():
    got = responses_of(planted_app())
    print(f"\nH2 population: {len(got)} kinds of response: {({k: v[0] for k, v in got.items()})}")
    assert [s for s, _r, _b in got.values()] == [200, 404, 422, 200, 200, 200]
    assert [f for label, (_s, raw, _b) in got.items() for f in header_failures(raw, label)] == []
    assert got["a stream"][2] == b"data: 0\n\ndata: 1\n\ndata: 2\n\n"
    weak = dict((k.decode().lower(), v.decode()) for k, v in got["weak"][1])
    assert weak["content-security-policy"] == "default-src 'self'; frame-ancestors 'self'", "the handler's kept"
    default = dict((k.decode().lower(), v.decode()) for k, v in got["a JSON route"][1])["content-security-policy"]
    assert "default-src 'none'" in default and "frame-ancestors 'none'" in default, default


def test_h2_witness_an_app_without_the_middleware_is_named():
    failures = [f for label, (_s, raw, _b) in responses_of(planted_app(with_headers=False)).items()
                for f in header_failures(raw, label)]
    assert "a 404: content-security-policy sent 0 times" in failures, failures
    assert "weak: X-Content-Type-Options 'sniff'" in failures and "weak: Referrer-Policy 'unsafe-url'" in failures


# --- H3: the console pages' nonces -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def console(tmp_path_factory):
    from backend.server import create_app, create_services
    from tests.test_w16_s1_console_renders import _Stub
    env = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("w16_h3")
    env.setenv("NEXUS_API_TOKEN", "w16-h3-token")
    env.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    app = create_app(create_services(kb_db_path=tmp / "kb.db", chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                                     archive_db_path=tmp / "a.db", snapshots_dir=tmp / "snap", provider=_Stub()))
    yield app
    env.undo()


def nonce_failures(pages: list) -> list:
    """[(path, policy, html)] -> every way the pages' nonces fall short."""
    failures, seen = [], {}
    for path, policy, html in pages:
        named = re.findall(r"'nonce-([^']+)'", policy)
        if len(set(named)) != 1:
            failures.append(f"{path}: the policy names {len(set(named))} nonces")
            continue
        nonce = named[0]
        if len(nonce) < 22:
            failures.append(f"{path}: a nonce of {len(nonce)} characters, under 128 bits")
        if nonce in seen:
            failures.append(f"{path}: the nonce {nonce} was sent before, by {seen[nonce]}")
        seen[nonce] = path
        bare = [m.group(0)[:60] for m in OPENING.finditer(html) if f'nonce="{nonce}"' not in m.group(0)]
        if bare:
            failures.append(f"{path}: {len(bare)} element(s) without the nonce, first {bare[0]!r}")
        for word in ("'unsafe-inline'", "'unsafe-eval'"):
            if word in policy:
                failures.append(f"{path}: the policy holds {word}")
        if "frame-ancestors 'none'" not in policy:
            failures.append(f"{path}: the policy lets the page be framed")
    return failures


def pages_of(app, times: int = 2) -> list:
    from fastapi.testclient import TestClient
    from backend.server import CONSOLE_PAGES
    client = TestClient(app, client=("127.0.0.1", 50000))   # a local client: the console's pages (W16-B31)
    client.headers.pop("Authorization", None)
    out = []
    for path in CONSOLE_PAGES:
        for _ in range(times):
            r = client.get(path)
            assert r.status_code == 200, (path, r.status_code)
            out.append((path, r.headers["content-security-policy"], r.text))
    return out


def test_h3_each_console_page_carries_a_fresh_nonce_on_every_element_it_opens(console):
    pages = pages_of(console)
    print(f"\nH3 population: {len(pages)} responses; elements opened per page: "
          f"{[(p, len(OPENING.findall(h))) for p, _c, h in pages[::2]]}")
    # The Phase 8 pages open their own scripts and styles; the enterprise console's page (Amendment 14) opens one
    # script, its built one, and links its stylesheet.
    floor = {"/legacy": 2, "/memory": 2}
    assert all(len(OPENING.findall(h)) >= floor.get(p, 1) for p, _c, h in pages), "a page opens too few elements"
    assert nonce_failures(pages) == []
    assert "window.NEXUS_TOKEN" not in pages[0][2] and nonce_failures(pages[:1]) == []   # no token since 4a


def test_h3_the_tokens_form_carries_a_fresh_nonce_on_its_style(console):
    """W16-B31: a client beyond loopback is given the token's form, which opens a style element and no script; the
    verifier's S14 found no H3 test of its nonce."""
    from fastapi.testclient import TestClient
    from backend.server import CONSOLE_PAGES
    from tests.test_w16_session_cookie import FORM
    client = TestClient(console, client=("203.0.113.7", 51234))           # beyond loopback: the form
    client.headers.pop("Authorization", None)
    forms = []
    for path in CONSOLE_PAGES:
        for _ in range(2):
            r = client.get(path)
            assert r.status_code == 200 and FORM in r.text, (path, r.status_code)
            forms.append((path, r.headers["content-security-policy"], r.text))
    assert all(len(OPENING.findall(h)) >= 1 for _p, _c, h in forms), "the form opens no style element"
    assert nonce_failures(forms) == []


def test_h3_witness_a_fixed_nonce_and_a_bare_element_are_named(console, monkeypatch):
    import backend.security_headers as headers
    monkeypatch.setattr(headers, "new_nonce", lambda: "fixed-nonce-planted-for-h3-xx")
    failures = nonce_failures(pages_of(console))
    assert any("was sent before" in f for f in failures), failures
    monkeypatch.undo()
    path, policy, html = pages_of(console, times=1)[0]
    planted = html.replace("</body>", "<script>planted()</script></body>", 1)
    assert nonce_failures([(path, policy, planted)]) == [
        f"{path}: 1 element(s) without the nonce, first '<script>'"]


# ---------------------------------------------------------------- what the pages say "every response" means (M6)

HEADER_STATEMENTS = {"docs/SECURITY_MAPPING.md": "| The security headers |",
                     "THREAT_MODEL.md": "- **Security headers on every response**"}


def headers_page_problems(pages: dict) -> list:
    """Each statement of the headers names the 500 they are not on (an unhandled exception's, W16-B7)."""
    out = []
    for rel, opening in sorted(HEADER_STATEMENTS.items()):
        lines = pages[rel].splitlines()
        at = next((n for n, line in enumerate(lines) if line.startswith(opening)), None)
        if at is None:
            out.append(f"{rel} has no statement opening {opening!r}")
            continue
        said = lines[at] if opening.startswith("|") else " ".join(
            [lines[at]] + [l for l in lines[at + 1:at + 12] if l.startswith("  ")][: next(
                (i for i, l in enumerate(lines[at + 1:at + 12]) if not l.startswith("  ")), 11)])
        if "500" not in said:
            out.append(f"{rel}'s statement of the headers does not name the 500 that carries none")
    return out


def test_h10_the_pages_name_the_response_that_carries_no_headers():
    pages = {rel: (REPO / rel).read_text(encoding="utf-8") for rel in HEADER_STATEMENTS}
    assert headers_page_problems(pages) == []


def test_h10_witness_a_statement_without_the_exception_is_named():
    pages = {rel: (REPO / rel).read_text(encoding="utf-8") for rel in HEADER_STATEMENTS}
    row = next(l for l in pages["docs/SECURITY_MAPPING.md"].splitlines() if l.startswith("| The security headers |"))
    pages["docs/SECURITY_MAPPING.md"] = pages["docs/SECURITY_MAPPING.md"].replace(row, row.replace("500", "five hundred"))
    found = headers_page_problems(pages)
    assert any("SECURITY_MAPPING.md's statement" in p for p in found), found
