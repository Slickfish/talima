"""W16 part 3c: the API documentation pages, plain (the operator's ruling of 27 November; `backend/api_docs.py`).

WHAT IS HELD
    D1   `/docs`, `/docs/oauth2-redirect` and `/redoc` each answer the plain page under the default policy: a link to
         `/openapi.json`; one line saying it can be opened in any OpenAPI tool (Swagger Editor, Postman, Insomnia) for
         interactive use; the integration reference at its public URL
         (https://github.com/Slickfish/talima/blob/main/docs/INTEGRATION_REFERENCE.md), never a relative path the
         instance does not serve. No script, no style element or attribute, nothing loaded at all.
    D2   `/openapi.json` is the API's OpenAPI document as before, and the three pages are not in it (FastAPI's were
         not either).
    D3   No route that answers HTML loads a script, a stylesheet, an image or a frame from another host: every
         `src` and every stylesheet `href` is the instance's own. A hyperlink is navigation, not a load.
    Witnesses: FastAPI's own documentation pages (a planted app with its defaults) are named by D1 and D3; a page
         whose reference is relative, or whose tool line names a tool fewer, is named by D1.
WHAT IS NOT HELD
    That the pages render in a browser: S1 (`ROUTE_PAGES`). That they carry the headers: S3.
"""
from __future__ import annotations

import html.parser
import re

import pytest

REFERENCE = "https://github.com/Slickfish/talima/blob/main/docs/INTEGRATION_REFERENCE.md"
PATHS = ("/docs", "/docs/oauth2-redirect", "/redoc")
TOOLS = ("Swagger Editor", "Postman", "Insomnia")


class _Loads(html.parser.HTMLParser):
    """Every load a page makes: (tag, url) for each script, image, frame or media `src` and each stylesheet link."""

    def __init__(self):
        super().__init__()
        self.loads, self.links, self.styles, self.scripts, self.inline_attrs = [], [], 0, 0, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script":
            self.scripts += 1
        if tag == "style":
            self.styles += 1
        for name, _value in attrs:
            if name == "style" or name.startswith("on"):
                self.inline_attrs.append(f"<{tag} {name}=>")
        if a.get("src"):
            self.loads.append((tag, a["src"]))
        if tag == "link" and "stylesheet" in (a.get("rel") or "") and a.get("href"):
            self.loads.append((tag, a["href"]))
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])


def parsed(text: str) -> _Loads:
    parser = _Loads()
    parser.feed(text)
    return parser


def page_failures(path: str, text: str, policy: "str | None") -> list:
    """Every way one documentation page is not the ruling's plain page."""
    p, failures = parsed(text), []
    if "/openapi.json" not in p.links:
        failures.append(f"{path}: no link to /openapi.json")
    if REFERENCE not in p.links:
        failures.append(f"{path}: the integration reference is not linked at its public URL "
                        f"(links: {sorted(set(p.links))})")
    lines = [line for line in re.sub(r"<[^>]+>", "", text).splitlines()
             if "/openapi.json" in line and "OpenAPI tool" in line]
    if not any(all(tool in line for tool in TOOLS) and "interactive" in line for line in lines):
        failures.append(f"{path}: no one line naming /openapi.json, an OpenAPI tool ({', '.join(TOOLS)}) "
                        f"and interactive use")
    if p.scripts or p.styles or p.inline_attrs or p.loads:
        failures.append(f"{path}: {p.scripts} script(s), {p.styles} style element(s), inline attributes "
                        f"{p.inline_attrs}, loads {p.loads}")
    if policy is not None and "default-src 'none'" not in policy:
        failures.append(f"{path}: served under {policy!r}, not the default policy")
    return failures


def third_party_loads(pages: dict) -> list:
    """{path: html} -> every load from another host."""
    return [f"{path}: {tag} {url}" for path, text in sorted(pages.items()) for tag, url in parsed(text).loads
            if re.match(r"(?i)^(?:https?:)?//", url)]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from fastapi.testclient import TestClient
    from backend.server import create_app, create_services
    from tests.test_w16_s1_console_renders import _Stub
    env = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("w16_docs")
    env.setenv("NEXUS_API_TOKEN", "w16-docs-token")
    env.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    app = create_app(create_services(kb_db_path=tmp / "kb.db", chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                                     archive_db_path=tmp / "a.db", snapshots_dir=tmp / "snap", provider=_Stub()))
    with TestClient(app) as c:
        yield c
    env.undo()


def html_pages(client) -> dict:
    """{path: html} for every GET route of the app's own, with no path parameter, that answers 200 with HTML."""
    out = {}
    for route in client.app.routes:
        path = getattr(route, "path", "")
        if "GET" not in (getattr(route, "methods", None) or ()) or "{" in path:
            continue
        r = client.get(path)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("text/html"):
            out[path] = r.text
    return out


def test_d1_each_documentation_route_answers_the_plain_page(client):
    failures = []
    for path in PATHS:
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html"), (path, r.status_code)
        failures += page_failures(path, r.text, r.headers.get("content-security-policy"))
    print(f"\nD1 population: {len(PATHS)} documentation route(s)")
    assert failures == []


def test_d2_the_openapi_document_is_as_it_was(client):
    r = client.get("/openapi.json")
    doc = r.json()
    assert r.status_code == 200 and doc.get("openapi", "").startswith("3.") and doc.get("paths"), r.status_code
    assert not [p for p in PATHS if p in doc["paths"]], "a documentation page entered the OpenAPI document"
    assert "/chat" in doc["paths"] and len(doc["paths"]) >= 30, sorted(doc["paths"])[:5]


def test_d3_no_page_loads_anything_from_another_host(client):
    pages = html_pages(client)
    print(f"\nD3 population: {len(pages)} route(s) answer HTML: {sorted(pages)}")
    assert set(PATHS) <= set(pages) and {"/", "/memory"} <= set(pages), sorted(pages)
    assert third_party_loads(pages) == []


def test_witness_fastapis_own_documentation_pages_are_named():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    stock = TestClient(FastAPI(title="planted"))
    pages = {path: stock.get(path).text for path in PATHS}
    loads = third_party_loads(pages)
    assert any("/docs: script https://cdn.jsdelivr.net" in f for f in loads), loads
    assert any("/redoc: script https://cdn.jsdelivr.net" in f for f in loads), loads
    named = page_failures("/docs", pages["/docs"], None)
    assert any("not linked at its public URL" in f for f in named) and any("script(s)" in f for f in named), named


@pytest.mark.parametrize("change, said", [
    (lambda t: t.replace(REFERENCE, "/docs/INTEGRATION_REFERENCE.md"), "not linked at its public URL"),
    (lambda t: t.replace('href="/openapi.json"', 'href="/openapi"'), "no link to /openapi.json"),
    (lambda t: t.replace("Insomnia", "a planted tool"), "no one line naming /openapi.json"),
    (lambda t: t.replace("</body>", '<script src="/vendor/planted.js"></script></body>'), "script(s)"),
    (lambda t: t.replace("</body>", "<script>planted()</script></body>"), "1 script(s)"),
    (lambda t: t.replace("<h1>", '<h1 style="color:red">'), "inline attributes"),
], ids=["a-relative-reference", "no-openapi-link", "a-tool-fewer", "a-script", "an-inline-script",
        "a-style-attribute"])
def test_witness_a_plain_page_that_falls_short_is_named(change, said):
    from backend.api_docs import page
    assert page_failures("/docs", page("NEXUS"), "default-src 'none'") == []
    failures = page_failures("/docs", change(page("NEXUS")), "default-src 'none'")
    assert len(failures) == 1 and said in failures[0], failures


def test_witness_a_weaker_policy_and_a_load_from_another_host_in_each_spelling():
    from backend.api_docs import page
    assert page_failures("/docs", page("NEXUS"), "default-src 'self'") == [
        "/docs: served under \"default-src 'self'\", not the default policy"]
    planted = {"/p": '<script src="//cdn.example.invalid/x.js"></script><link rel="stylesheet" '
                     'href="HTTPS://fonts.example.invalid/a.css"><img src="/vendor/own.png"><a href="https://x.invalid">'}
    assert third_party_loads(planted) == ["/p: script //cdn.example.invalid/x.js",
                                          "/p: link HTTPS://fonts.example.invalid/a.css"]
