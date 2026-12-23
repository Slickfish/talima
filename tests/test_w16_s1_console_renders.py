"""W16 sentinel S1 (Amendment 12): the console renders, in a real browser, through the real app with its headers.

WHAT IS HELD
    S1   Playwright loads every page of `tracked_frontends()` from a real server (uvicorn) of `create_app` over a
         temporary store, each page found among the app's own GET routes by its <title>; a page fails on any
         `securitypolicyviolation` event, any console error, page error, failed request or response of 400 or more,
         a Content-Security-Policy that holds 'unsafe-inline', a page whose own script did not run (PAGES' `ready`),
         or a missing graph, chat or panel element (each page's own, declared in PAGES; a tracked page with no entry
         fails, and so does one no route serves). It prints its population and the policy each page was served with;
         a population of zero fails, and so does a machine with no Playwright or no browser for it: the sentinel
         never skips (Amendment 12's CADENCE).
    S1   And every GET route that answers HTML (the operator's ruling of 27 November: S1 covers the three API
         documentation routes like every other page): each serves a tracked page or is declared in ROUTE_PAGES with
         what it shows, every entry there is answered, and each declared route renders by the same check. The three
         declared are the plain API pages: the `/openapi.json` link, the public integration reference and the line on
         opening the document in an OpenAPI tool. Their rendering was marked `xfail(strict=True,
         raises=AssertionError)` on the base, which served Swagger UI and ReDoc, until W16 part 3c built the pages,
         whose commit removed the mark. A route that serves no tracked page is printed with the population.
    Witnesses, through the same `check_page` on planted servers: an inline script without its nonce, on a planted
         page and on the real console under a planted nonce policy; 'unsafe-inline' in a policy, in three spellings
         the check does not name; a page error; a missing panel; a script that does not load; a response of 401;
         and a page that comes ready late under a policy without eval, which passes (the harness polls its ready
         check from outside the page, so it is never the violation).
WHAT IS NOT HELD
    That a page is usable: it renders, its own script ran, and nothing it asked for was refused. What the page shows
    with data is the rest of the suite's. A page only some routes reach by a parameter (none today). A CSP fault a
    browser other than Chromium reports differently. Before W16 builds its policy the base sends none, so the policy
    check is vacuous there, and the run's records say so; the witnesses plant the policies.
"""
from __future__ import annotations

import html.parser
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

from tests._tracked import REPO, tracked_frontends

TOKEN = "w16-s1-console-token"
LISTENER = """
window.__sentinel_installed = true;
window.__sentinel_csp = [];
document.addEventListener('securitypolicyviolation', (e) => {
  window.__sentinel_csp.push(e.violatedDirective + ' blocked ' + (e.blockedURI || 'inline') +
                             (e.sample ? ' (' + e.sample.slice(0, 60) + ')' : ''));
}, true);
"""
# Each tracked page: the expression that is true once its own script has run, and the elements that must be
# there and visible. The console's are exit condition 1's: graph, chat and the four panels.
PAGES = {
    "frontend/nexus_ui.html": {
        "ready": "typeof window.d3 === 'object' && document.getElementById('send') !== null"
                 " && document.getElementById('send').onclick !== null",
        "elements": {"graph": ["#graph-svg"], "chat": ["#chat-log", "#msg-input", "#send"],
                     "panels": ["#left", "#graph-card", "#chat-card", "#right"]},
    },
    "frontend/nexus_memory.html": {
        "ready": "document.getElementById('loading') === null",
        "elements": {"graph": ["#canvas"], "panels": [".header", ".status-bar"]},
    },
    # Amendment 14: the enterprise console's built page, checked here at the first address that serves it; its three
    # addresses are tests/test_ui0_app.py's A10.
    "frontend/app/index.html": {
        "ready": "document.documentElement.dataset.ready === 'yes'",
        "elements": {"navigation": ["nav[aria-label=Main]"], "page": ["main h1"]},
    },
}

# The pages a route serves that no tracked file holds (FastAPI's own), each keyed by its route's path and declaring
# what it shows. The three API documentation pages are plain since W16 part 3c (the operator's ruling of 27 November):
# the OpenAPI document's link, the public integration reference and the line on opening it in an OpenAPI tool.
REFERENCE = "https://github.com/Slickfish/talima/blob/main/docs/INTEGRATION_REFERENCE.md"
PLAIN_DOCS = {"ready": "document.readyState === 'complete'",
              "elements": {"openapi": ["a[href='/openapi.json']"], "reference": [f"a[href='{REFERENCE}']"],
                           "tools": ["#openapi-tools"]}}
ROUTE_PAGES = {"/docs": PLAIN_DOCS, "/docs/oauth2-redirect": PLAIN_DOCS, "/redoc": PLAIN_DOCS}


class _Stub:
    """A provider that answers and is never reached: the pages load, they do not chat."""
    async def stream_chat(self, model, messages, num_ctx=8192):
        yield "ok"

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return False


class _Title(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside, self.title = False, None

    def handle_starttag(self, tag, attrs):
        self.inside = tag == "title" and self.title is None

    def handle_endtag(self, tag):
        self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.title = data.strip()


def title_of(text: str) -> "str | None":
    parser = _Title()
    parser.feed(text)
    return parser.title


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Served:
    """An ASGI app served by uvicorn on a free loopback port, in a thread, until `stop`."""

    def __init__(self, app):
        import uvicorn
        self.port = _free_port()
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        deadline = time.monotonic() + 30
        while not self.server.started and time.monotonic() < deadline and self.thread.is_alive():
            time.sleep(0.05)
        assert self.server.started, "the test server never came up"
        self.url = f"http://127.0.0.1:{self.port}"

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=30)


def policies_of(response) -> list:
    """Every Content-Security-Policy header of a response, as sent (more than one may be)."""
    return [h["value"] for h in response.headers_array() if h["name"].lower() == "content-security-policy"]


def wait_ready(page, expression: str, timeout_s: float = 20.0) -> bool:
    """Whether `expression` comes true in the page within the timeout, polled from here through `page.evaluate`, which
    the DevTools protocol runs outside the page's own policy. Never Playwright's `wait_for_function`: it polls a string
    predicate by compiling it inside the page, which a policy without 'unsafe-eval' refuses, so the harness itself was
    the violation it reported (found under W16's policy, part 3c)."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            if page.evaluate(expression) is True:
                return True
        except Exception:                                  # a page still navigating, or an expression that throws
            pass
        if time.monotonic() >= deadline:
            return False
        page.wait_for_timeout(100)


def check_page(browser, url: str, spec: dict) -> "tuple[list, dict]":
    """(findings, what was seen) for one page: every way it can fail S1, in order. Findings are empty when it
    rendered."""
    context = browser.new_context()
    page = context.new_page()
    page.add_init_script(LISTENER)
    seen = {"console": [], "errors": [], "failed": [], "refused": []}
    page.on("console", lambda m: seen["console"].append((m.type, m.text)))
    page.on("pageerror", lambda e: seen["errors"].append(str(e)))
    page.on("requestfailed", lambda r: seen["failed"].append(f"{r.url} ({r.failure})"))
    page.on("response", lambda r: r.status >= 400 and seen["refused"].append(f"{r.status} {r.url}"))
    findings = []
    try:
        response = page.goto(url, wait_until="load", timeout=30000)
        seen["policy"] = policies_of(response) if response is not None else []
        if response is None or response.status != 200:
            findings.append(f"the page answered {getattr(response, 'status', None)}")
        for policy in seen["policy"]:
            if "'unsafe-inline'" in policy.lower():
                findings.append(f"the policy holds 'unsafe-inline': {policy}")
        if not wait_ready(page, spec["ready"]):
            findings.append(f"the page's own script did not run: {spec['ready']}")
        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass                                           # a page that polls is never idle; what it did is in seen
        if page.evaluate("window.__sentinel_installed === true") is not True:
            findings.append("the violation listener was not installed: nothing below could have been seen")
        for kind, selectors in spec["elements"].items():
            for selector in selectors:
                locator = page.locator(selector)
                if locator.count() != 1 or not locator.first.is_visible():
                    findings.append(f"no visible {kind} element {selector}")
        findings += [f"CSP violation: {v}" for v in page.evaluate("window.__sentinel_csp || []")]
    finally:
        findings += [f"console error: {text}" for kind, text in seen["console"] if kind == "error"]
        findings += [f"page error: {e}" for e in seen["errors"]]
        findings += [f"failed request: {f}" for f in seen["failed"]]
        findings += [f"refused: {r}" for r in seen["refused"]]
        context.close()
    return findings, seen


@pytest.fixture(scope="module")
def browser():
    """A real Chromium. Without Playwright or its browser the sentinel fails: it checks nothing otherwise."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.fail("S1 needs Playwright: python -m pip install playwright, then python -m playwright install "
                    "chromium (a sentinel never skips; Amendment 12)", pytrace=False)
    with sync_playwright() as pw:
        try:
            instance = pw.chromium.launch()
        except Exception as e:
            pytest.fail(f"S1 could not launch Chromium ({type(e).__name__}): python -m playwright install chromium",
                        pytrace=False)
        yield instance
        instance.close()


def _services(tmp: Path):
    from backend.server import create_services
    return create_services(kb_db_path=tmp / "kb.db", chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                           archive_db_path=tmp / "a.db", snapshots_dir=tmp / "snap", provider=_Stub())


@pytest.fixture(scope="module")
def environment(tmp_path_factory):
    env = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("w16_s1")
    env.setenv("NEXUS_API_TOKEN", TOKEN)
    env.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    yield tmp
    env.undo()


@pytest.fixture(scope="module")
def real(environment):
    from backend.server import create_app
    served = Served(create_app(_services(environment / "real")))
    yield served
    served.stop()


def html_routes(app, base: str) -> dict:
    """{title: path} for every GET route of the app's own, with no path parameter, that answers 200 with HTML."""
    import httpx
    found = {}
    for route in app.routes:
        path = getattr(route, "path", "")
        if "GET" not in (getattr(route, "methods", None) or ()) or "{" in path:
            continue
        r = httpx.get(base + path, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=30)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("text/html"):
            found.setdefault(title_of(r.text), path)
    return found


def served_pages(app, base: str) -> dict:
    """{path: title} for every GET route of the app's own, with no path parameter, that answers 200 with HTML."""
    import httpx
    found = {}
    for route in app.routes:
        path = getattr(route, "path", "")
        if "GET" not in (getattr(route, "methods", None) or ()) or "{" in path:
            continue
        r = httpx.get(base + path, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=30)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("text/html"):
            found[path] = title_of(r.text)
    return found


def read_tracked(name: str) -> str:
    return (REPO / name).read_text(encoding="utf-8")


def s1_failures(served, browser, pages: list, read=read_tracked) -> dict:
    """{page: [why]} for every page of the population that does not render; a population of zero, a page with no
    entry in PAGES and a page no route serves are failures too."""
    print(f"\nS1 population: {len(pages)} page(s): {pages}")
    if not pages:
        return {"(the population)": ["empty: a population of zero fails"]}
    failures = {name: ["no entry in PAGES: say what renders"] for name in pages if name not in PAGES}
    routes = html_routes(served.server.config.app, served.url)
    for name in pages:
        if name in failures:
            continue
        title = title_of(read(name))
        path = routes.get(title)
        if path is None:
            failures[name] = [f"no GET route serves it (its title {title!r}; served: {sorted(routes)})"]
            continue
        findings, seen = check_page(browser, served.url + path, PAGES[name])
        print(f"   {name} at {path}: policy {seen.get('policy') or 'none sent'}; "
              f"{len(seen['console'])} console message(s), {len(findings)} finding(s)")
        if findings:
            failures[name] = findings
    return failures


def test_s1_every_tracked_page_renders(real, browser):
    failures = s1_failures(real, browser, [p.relative_to(REPO).as_posix() for p in tracked_frontends()])
    assert not failures, f"S1: pages that did not render: {failures}"


def untracked_routes(served, tracked: list, read=read_tracked) -> "tuple[dict, dict]":
    """({path: title} for every route answering HTML that serves no tracked page, {path: why} for each that fails
    the accounting): a route with no entry in ROUTE_PAGES, and an entry no route answers with HTML."""
    titles = {title_of(read(name)) for name in tracked}
    pages = served_pages(served.server.config.app, served.url)
    untracked = {path: title for path, title in sorted(pages.items()) if title not in titles}
    print(f"\nS1 population: {len(pages)} route(s) answer HTML, {len(untracked)} serving no tracked page: "
          f"{sorted(untracked)}")
    failures = {path: ["no entry in ROUTE_PAGES: say what it shows"] for path in untracked if path not in ROUTE_PAGES}
    failures.update({path: ["an entry no route answers with HTML"] for path in ROUTE_PAGES if path not in pages})
    return untracked, failures


def test_s1_every_route_that_answers_html_is_a_tracked_page_or_declared(real):
    """Every GET route answering HTML serves a tracked page or is declared in ROUTE_PAGES, and every entry there is
    answered. The operator's ruling of 27 November: S1 covers the three API documentation routes like every page."""
    untracked, failures = untracked_routes(real, [p.relative_to(REPO).as_posix() for p in tracked_frontends()])
    assert untracked, "no route serves a page outside the tracked files: the declared pages are checked against nothing"
    assert failures == {}


def test_s1_every_declared_route_renders(real, browser):
    failures = {}
    for path, spec in sorted(ROUTE_PAGES.items()):
        findings, seen = check_page(browser, real.url + path, spec)
        print(f"   {path}: policy {seen.get('policy') or 'none sent'}; {len(findings)} finding(s)")
        if findings:
            failures[path] = findings
    assert not failures, f"S1: declared routes that did not render: {failures}"


def test_s1_witness_a_route_with_no_entry_and_an_entry_no_route_answers(real, monkeypatch):
    from fastapi.responses import HTMLResponse
    app = real.server.config.app
    app.add_api_route("/planted-html", lambda: HTMLResponse("<html><head><title>planted</title></head></html>"),
                      methods=["GET"])
    try:
        monkeypatch.setitem(ROUTE_PAGES, "/planted-gone", PLAIN_DOCS)
        _untracked, failures = untracked_routes(real, [p.relative_to(REPO).as_posix() for p in tracked_frontends()])
        assert failures == {"/planted-html": ["no entry in ROUTE_PAGES: say what it shows"],
                            "/planted-gone": ["an entry no route answers with HTML"]}, failures
    finally:
        app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", "") != "/planted-html"]


PLAIN_PAGE = ("<p>The API: <a href='/openapi.json'>/openapi.json</a>.</p><p id=openapi-tools>Open it in any OpenAPI "
              f"tool.</p><p><a href='{REFERENCE}'>the integration reference</a></p>")


def test_s1_witness_a_plain_page_that_shows_what_it_declares_passes(browser):
    assert findings_on(browser, PLAIN_PAGE, "default-src 'none'; frame-ancestors 'none'", spec=PLAIN_DOCS) == []


@pytest.mark.parametrize("old, new, named", [
    (REFERENCE, "/docs/INTEGRATION_REFERENCE.md", f"no visible reference element a[href='{REFERENCE}']"),
    ("href='/openapi.json'", "href='/openapi'", "no visible openapi element a[href='/openapi.json']"),
    ("id=openapi-tools", "id=planted", "no visible tools element #openapi-tools"),
], ids=["a-relative-reference", "no-openapi-link", "no-tools-line"])
def test_s1_witness_a_plain_page_missing_what_it_declares(browser, old, new, named):
    missing = findings_on(browser, PLAIN_PAGE.replace(old, new), "default-src 'none'; frame-ancestors 'none'",
                          spec=PLAIN_DOCS)
    assert missing == [named], missing


def test_s1_witness_the_population_rules(real, browser, monkeypatch):
    """A population of zero, a tracked page with no entry, and a page no route serves each fail S1."""
    assert s1_failures(real, browser, []) == {"(the population)": ["empty: a population of zero fails"]}
    assert s1_failures(real, browser, ["frontend/planted.html"]) == {
        "frontend/planted.html": ["no entry in PAGES: say what renders"]}
    monkeypatch.setitem(PAGES, "frontend/planted.html", PLANTED_SPEC)
    failures = s1_failures(real, browser, ["frontend/planted.html"],
                           read=lambda name: "<html><head><title>no route serves this</title></head></html>")
    assert list(failures) == ["frontend/planted.html"] and failures["frontend/planted.html"][0].startswith(
        "no GET route serves it"), failures


# --- the witnesses: the same check, on planted servers ------------------------------------------------------------

PLANTED_SPEC = {"ready": "window.__planted === true",
                "elements": {"graph": ["#graph"], "chat": ["#chat"], "panels": ["#a", "#b", "#c", "#d"]}}
PLANTED_BODY = ("<div id=graph>g</div><div id=chat>c</div><div id=a>a</div><div id=b>b</div><div id=c>c</div>"
                "<div id=d>d</div>")


def planted_app(page: str, policy: "str | None" = None, *, status: int = 200, second_policy: "str | None" = None):
    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse, JSONResponse
    app = FastAPI()

    @app.get("/")
    async def index():
        headers = {"Content-Security-Policy": policy} if policy else {}
        response = HTMLResponse(f"<!doctype html><html><head><title>planted</title></head><body>{page}</body></html>",
                                headers=headers, status_code=status)
        if second_policy:
            response.raw_headers.append((b"content-security-policy", second_policy.encode("ascii")))
        return response

    @app.get("/refused")
    async def refused():
        return JSONResponse({"detail": "unauthorized"}, status_code=401)

    @app.get("/ready.js")
    async def ready_js():
        from fastapi.responses import Response
        return Response("window.__planted = true;", media_type="text/javascript")
    return app


def findings_on(browser, page: str, policy: "str | None" = None, spec: "dict | None" = None, **planted) -> list:
    served = Served(planted_app(page, policy, **planted))
    try:
        findings, _seen = check_page(browser, served.url + "/", spec or PLANTED_SPEC)
    finally:
        served.stop()
    return findings


def test_s1_witness_a_clean_planted_page_passes(browser):
    """The planted pages are sound: with nothing planted, the check finds nothing."""
    page = PLANTED_BODY + '<script nonce="w1">window.__planted = true;</script>'
    assert findings_on(browser, page, "script-src 'nonce-w1'") == []


def test_s1_witness_a_page_that_comes_ready_late_under_a_policy_without_eval(browser):
    """The harness is not the violation: a page whose own script comes ready after a delay, under a policy that
    allows no eval, renders clean. Polled by Playwright's `wait_for_function`, S1 compiled its predicate inside the
    page, the policy refused it, and S1 reported an eval violation and a script that did not run (W16 part 3c)."""
    page = PLANTED_BODY + '<script nonce="w2">setTimeout(() => { window.__planted = true; }, 400);</script>'
    assert findings_on(browser, page, "default-src 'self'; script-src 'nonce-w2'; object-src 'none'") == []


def test_s1_witness_an_inline_script_without_its_nonce(browser):
    page = PLANTED_BODY + '<script nonce="w1">window.__planted = true;</script><script>document.title = "x";</script>'
    findings = findings_on(browser, page, "script-src 'nonce-w1'")
    assert any(f.startswith("CSP violation: script-src") for f in findings), findings


def test_s1_witness_the_real_console_under_a_planted_nonce_policy(environment, browser):
    """The console as it is today, its inline scripts without a nonce, under a nonce policy planted in front of the
    real app: S1 sees the violations and the script that did not run."""
    from backend.server import create_app
    app = create_app(_services(environment / "planted"))

    @app.middleware("http")
    async def planted_policy(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "script-src 'self' 'nonce-w16-s1-witness'"
        return response
    served = Served(app)
    try:
        findings, _seen = check_page(browser, served.url + "/legacy", PAGES["frontend/nexus_ui.html"])
    finally:
        served.stop()
    assert any(f.startswith("CSP violation: script-src") for f in findings), findings
    assert any(f.startswith("the page's own script did not run") for f in findings), findings


@pytest.mark.parametrize("policy", ["script-src 'self' 'unsafe-inline'", "default-src 'UNSAFE-INLINE'",
                                    "style-src 'self' 'Unsafe-Inline'; script-src 'self'"])
def test_s1_witness_unsafe_inline_in_the_policy(browser, policy):
    page = PLANTED_BODY + '<script src="/ready.js"></script>'
    findings = findings_on(browser, page, policy)
    assert any(f.startswith("the policy holds 'unsafe-inline'") for f in findings), findings


def test_s1_witness_a_page_error(browser):
    page = PLANTED_BODY + '<script src="/ready.js"></script><script>null.planted();</script>'
    assert any(f.startswith("page error") for f in findings_on(browser, page)), "a page error was not seen"


def test_s1_witness_a_missing_panel(browser):
    page = PLANTED_BODY.replace("<div id=c>c</div>", "") + '<script src="/ready.js"></script>'
    assert any(f == "no visible panels element #c" for f in findings_on(browser, page))


def test_s1_witness_a_script_that_does_not_load(browser):
    page = PLANTED_BODY + '<script src="/ready.js"></script><script src="/vendor/planted-missing.js"></script>'
    findings = findings_on(browser, page)
    assert any(f.startswith("refused: 404") for f in findings), findings


def test_s1_witness_the_listener_not_installed(browser, monkeypatch):
    """A listener that never installs is named: a check that could see no violation is not a pass."""
    monkeypatch.setattr(sys.modules[__name__], "LISTENER", "window.__planted_listener = 'broken';", raising=True)
    page = PLANTED_BODY + '<script src="/ready.js"></script>'
    assert any(f.startswith("the violation listener was not installed") for f in findings_on(browser, page))


def test_s1_witness_a_refused_request(browser):
    page = PLANTED_BODY + '<script src="/ready.js"></script><script>fetch("/refused");</script>'
    findings = findings_on(browser, page)
    assert any(f.startswith("refused: 401") for f in findings), findings


def test_s1_witness_a_console_error(browser):
    page = PLANTED_BODY + '<script src="/ready.js"></script><script>console.error("planted for S1");</script>'
    assert "console error: planted for S1" in findings_on(browser, page)


def test_s1_witness_a_request_that_fails(browser):
    page = PLANTED_BODY + '<script src="/ready.js"></script><img src="http://127.0.0.1:1/planted.png">'
    assert any(f.startswith("failed request: http://127.0.0.1:1/planted.png") for f in findings_on(browser, page))


def test_s1_witness_a_hidden_panel(browser):
    page = PLANTED_BODY.replace("<div id=b>b</div>", '<div id=b style="display:none">b</div>') + \
        '<script src="/ready.js"></script>'
    assert "no visible panels element #b" in findings_on(browser, page)


def test_s1_witness_a_page_that_does_not_answer_200(browser):
    page = PLANTED_BODY + '<script src="/ready.js"></script>'
    assert "the page answered 503" in findings_on(browser, page, status=503)


def test_s1_witness_unsafe_inline_in_a_second_policy(browser):
    page = PLANTED_BODY + '<script src="/ready.js"></script>'
    findings = findings_on(browser, page, "script-src 'self'", second_policy="style-src 'self' 'unsafe-inline'")
    assert any(f.startswith("the policy holds 'unsafe-inline': style-src") for f in findings), findings
