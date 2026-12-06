"""W16 part 4a: the console's session cookie in place of the inline token (run/specs/W16.md, part 4 in detail);
W16-B31: the session on this machine only, and beyond it the token once (run/specs/W16-B31.md).

WHAT IS HELD
    K1   In token mode `GET /` and `GET /memory` set `nexus_session` for a local client (a loopback peer whose request
         carries no proxy's header): HttpOnly, SameSite=Strict, Path=/, with no Expires or Max-Age (it ends with the
         browser's session). Neither page holds the API token.
    K2   The cookie is the operator's. With it alone a gated GET answers, and a gated write answers when it comes from
         the page's own origin (`Sec-Fetch-Site: same-origin`) or from a client that is no browser (neither header).
         The cross-site rule proxy mode applies (`backend/identity.py`, `is_cross_site`) refuses the same write, 403 by
         name, when `Sec-Fetch-Site` is anything else (`same-site` is the same host on another port: a cookie is scoped
         to the host, never the port) or when an `Origin` arrives without it (a browser too old to say, refused,
         failing closed). A read is never refused for where it came from. Without the cookie, 401; with another
         process's, 401.
    K3   Each process mints its own: two apps' secrets differ, and neither is the API token.
    K4   Proxy mode sets no cookie, and a cookie authenticates nothing there. Its pages are the pages, never the
         token's form, asked for with a proxy's header (X-Forwarded-For, Via: every hosted request comes through the
         loopback relay, which adds X-Forwarded-For) and without one (W16-B31's verifier, M3).
    K5   The pages say what a client beyond loopback meets (W16-B31): THREAT_MODEL.md, SECURITY.md, docs/DEPLOY.md,
         docs/SECURITY_MAPPING.md and deploy/Caddyfile each hold a sentence saying it is asked for the token,
         none still says that whoever reaches Caddy holds the console's session (C3's sentence, true until W16-B31)
         or that the console's page gives the session to whoever fetches it (SECURITY.md's, the verifier's M2),
         unless, in the match's own clause, a fetch is about a local client, or the token is entered or asked and
         not negated (the exchange), or the sentence reports what a page said; none says the token guards every
         route behind it.
    K6   Held: as the console profiles run behind Caddy (the token set, Caddy's name declared), a client beyond
         loopback addressing that name is refused with no credential, and the page it fetches is the token's form,
         with no cookie; the form names its own referrer policy, `same-origin` (K10 holds why). The token posted once
         to `/console/session` from the console's own origin gives it the session, by K1's rule and Secure, its reads
         and writes answer, and the page then opens with no new cookie.
    K7   The fresh host: cloud-init warns where the profile is chosen, and starts nothing while the token is still
         the placeholder it ships, `FILL-ME`, which the form would take (the verifier's S13), under `stub`, `ollama`
         and `api` and not under `hosted`, which reads no token. When it stops, its message says, to run as root,
         every command it skipped, and that line, run with `docker` and `systemctl` stood in for, makes exactly the
         calls the boot would have made, the backup's timer among them, a failed pull or not (the three delta
         checks). The daily backup's timer is enabled only once the stack is started.
    K8   The exchange's refusals: from another site (403, by name, before the token is read); no token or a wrong one
         (401, the form again, saying which, no cookie); the read-only token (403, by name, no cookie); a body over
         4096 bytes (413); a `next` that is not one of the console's two pages (sent to `/`); proxy mode (404, by
         name). A body of many fields within its bound is read as any other (it answered 500 at most eight).
    K9   A loopback peer is not local when its request carries a proxy's header (Forwarded, Via, X-Real-IP,
         X-Client-IP, True-Client-IP, CF-Connecting-IP, X-Forwarded, Forwarded-For, Client-IP, X-Cluster-Client-IP,
         Fastly-Client-IP, X-Original-Forwarded-For, X-Envoy-External-Address, CDN-Loop, or any X-Forwarded-*), or
         when it carries port 0, which no socket does: each gets the form. A peer uvicorn rewrote from
         X-Forwarded-For keeps the port its entry names (0.54.0) and is not local because the header stays in the
         request. A client beyond loopback with the bearer alone gets the form (the bearer is no browser's
         credential); with another process's cookie, the form.
    K10  In a real Chromium against a real server (S1's harness), a browser beyond loopback (a proxy's header on every
         request) is shown the form, a wrong token is the form again with no cookie, and the right one opens the page
         it came for, with the session HttpOnly, SameSite=Strict and Secure, the POST carrying the console's own
         origin. Under the console's `Referrer-Policy: no-referrer` a form's POST, a navigation, carries `Origin:
         null`, which the Host rule refuses: the form names `same-origin` for itself (the verifier's M1). With the
         session held, a link from another site is the form again (SameSite=Strict) and the typed address opens the
         console. Like S1, it fails where there is no Playwright or Chromium.
    Witnesses: a planted page that carries the token, and Set-Cookie headers each missing one attribute or carrying an
         expiry, are named by K1's rule; a planted app that sets no cookie is named.
WHAT IS NOT HELD
    A browser that sends neither `Sec-Fetch-Site` nor `Origin` on a write (no current one): the rule cannot tell where
    such a write came from, and lets it through, as it lets through a client that is no browser. The cookie's reach
    to another server on the same host name, which no cookie can prevent (THREAT_MODEL.md says so).
"""
from __future__ import annotations

import html
import os
import re
import shutil
import sys

import pytest

from tests._tracked import REPO

COOKIE = "nexus_session"
TOKEN = "w16-k-token"


class _Stub:
    async def stream_chat(self, model, messages, num_ctx=8192, **kw):
        yield "planted"

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


def _app(tmp, monkeypatch, **env):
    from backend.server import create_app, create_services
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    services = create_services(kb_db_path=tmp / "kb.db", chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                               archive_db_path=tmp / "a.db", snapshots_dir=tmp / "snap", provider=_Stub())
    return create_app(services)


LOCAL = ("127.0.0.1", 50000)


def _client(app, peer=LOCAL):
    """A client of the console: by default a local one (a loopback peer, no proxy's header), which the pages give the
    session to (W16-B31); conftest's default bearer is dropped, so these clients carry none."""
    from fastapi.testclient import TestClient
    client = TestClient(app, client=peer)
    client.headers.pop("Authorization", None)
    return client


def set_cookie_failures(set_cookie: "str | None", page: str, label: str) -> list:
    """Every way one page's response falls short of K1."""
    if not set_cookie:
        return [f"{label}: no Set-Cookie"]
    parts = [p.strip() for p in set_cookie.split(";")]
    name, _, value = parts[0].partition("=")
    attrs = {p.split("=", 1)[0].lower(): (p.split("=", 1)[1] if "=" in p else "") for p in parts[1:]}
    failures = []
    if name != COOKIE or not value:
        failures.append(f"{label}: the cookie is {parts[0]!r}, not {COOKIE}")
    if "httponly" not in attrs:
        failures.append(f"{label}: not HttpOnly")
    if attrs.get("samesite", "").lower() != "strict":
        failures.append(f"{label}: SameSite is {attrs.get('samesite')!r}, not Strict")
    if attrs.get("path") != "/":
        failures.append(f"{label}: Path is {attrs.get('path')!r}, not /")
    if "expires" in attrs or "max-age" in attrs:
        failures.append(f"{label}: it outlives the browser's session")
    if value and value == TOKEN:
        failures.append(f"{label}: the cookie is the API token")
    if TOKEN in page:
        failures.append(f"{label}: the page holds the API token")
    return failures


def test_k1_each_console_page_sets_the_session_cookie_and_holds_no_token(tmp_path, monkeypatch):
    client = _client(_app(tmp_path, monkeypatch))
    failures = []
    for path in ("/", "/memory"):
        r = client.get(path)
        assert r.status_code == 200, (path, r.status_code)
        failures += set_cookie_failures(r.headers.get("set-cookie"), r.text, path)
    print(f"\nK1 population: 2 console pages; failures {failures}")
    assert failures == []


@pytest.mark.parametrize("set_cookie, named", [
    (f"{COOKIE}=s; Path=/; SameSite=strict", "not HttpOnly"),
    (f"{COOKIE}=s; HttpOnly; Path=/; SameSite=lax", "not Strict"),
    (f"{COOKIE}=s; HttpOnly; SameSite=strict", "Path is None"),
    (f"{COOKIE}=s; HttpOnly; Path=/; SameSite=strict; Max-Age=600", "outlives the browser's session"),
    (f"{COOKIE}={TOKEN}; HttpOnly; Path=/; SameSite=strict", "the cookie is the API token"),
    (None, "no Set-Cookie"),
], ids=["no-httponly", "lax", "no-path", "max-age", "the-token", "no-cookie"])
def test_k1_witness_a_set_cookie_that_falls_short_is_named(set_cookie, named):
    failures = set_cookie_failures(set_cookie, "<html></html>", "/planted")
    assert len(failures) == 1 and named in failures[0], failures


def test_k1_witness_a_page_that_carries_the_token_is_named():
    page = f'<head><script>window.NEXUS_TOKEN="{TOKEN}";</script></head>'
    assert set_cookie_failures(f"{COOKIE}=s; HttpOnly; Path=/; SameSite=strict", page, "/planted") == [
        "/planted: the page holds the API token"]


WRITE = ("DELETE", "/model/override")
READ = "/lineage/recent"


def _with_cookie(tmp, monkeypatch):
    client = _client(_app(tmp, monkeypatch))
    assert client.get("/").status_code == 200 and client.cookies.get(COOKIE), "no cookie to carry"
    return client


def test_k2_the_cookie_reads_and_writes_from_the_pages_own_origin(tmp_path, monkeypatch):
    client = _with_cookie(tmp_path, monkeypatch)
    assert client.get(READ).status_code == 200
    own = client.request(*WRITE, headers={"Sec-Fetch-Site": "same-origin", "Origin": "http://testserver"})
    plain = client.request(*WRITE)                       # neither header: a client that is no browser
    assert (own.status_code, plain.status_code) == (200, 200), (own.text, plain.text)


@pytest.mark.parametrize("headers", [
    {"Sec-Fetch-Site": "cross-site"},
    {"Sec-Fetch-Site": "same-site"},
    {"Sec-Fetch-Site": "none"},
    {"Origin": "http://testserver:9999"},
    {"Origin": "http://testserver"},
], ids=["cross-site", "same-site", "none", "another-port", "own-origin-from-a-browser-too-old-to-say"])
def test_k2_a_write_carrying_the_cookie_from_elsewhere_is_refused_by_name(tmp_path, monkeypatch, headers):
    client = _with_cookie(tmp_path, monkeypatch)
    r = client.request(*WRITE, headers=headers)
    assert r.status_code == 403 and "the console's own origin" in r.json()["detail"], (r.status_code, r.text)
    assert client.request("GET", READ, headers=headers).status_code == 200, "a read is not a write"


def test_k2_a_write_from_another_host_meets_the_host_rule_first(tmp_path, monkeypatch):
    """K2's another-host case since W16 part 4d: an Origin naming another host is refused by the Host rule, by its
    own name, before the cookie's origin rule reads it, the write and the read alike (tests/test_w16_host_rule.py)."""
    client = _with_cookie(tmp_path, monkeypatch)
    for method, path in (WRITE, ("GET", READ)):
        r = client.request(method, path, headers={"Origin": "http://evil.example"})
        assert r.status_code == 403 and r.json().get("refused") == "host_not_allowed", (method, r.text)


def test_k2_without_the_cookie_or_with_another_processs(tmp_path, monkeypatch):
    first = _with_cookie(tmp_path / "a", monkeypatch)
    second = _client(_app(tmp_path / "b", monkeypatch))
    assert second.get(READ).status_code == 401
    second.cookies.set(COOKIE, first.cookies.get(COOKIE))
    assert second.get(READ).status_code == 401, "another process's cookie authenticated"


def test_k3_each_process_mints_its_own_secret_and_none_is_the_token(tmp_path, monkeypatch):
    a = _with_cookie(tmp_path / "a", monkeypatch).cookies.get(COOKIE)
    b = _with_cookie(tmp_path / "b", monkeypatch).cookies.get(COOKIE)
    assert a != b and TOKEN not in (a, b) and len(a) >= 32, (a, b)


def test_k4_proxy_mode_sets_no_cookie_and_a_cookie_authenticates_nothing(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    token_mode = _with_cookie(tmp_path / "t", monkeypatch)
    app = _app(tmp_path / "p", monkeypatch, NEXUS_AUTH_MODE="proxy", NEXUS_OWNER_IDENTITY="owner@example")
    proxy = TestClient(app, client=("127.0.0.1", 50000))    # a loopback peer, so the identity gate lets pages through
    proxy.headers.pop("Authorization", None)
    owner = {"Tailscale-User-Login": "owner@example"}
    # The verifier's M3: a form here would answer only 404 at its exchange. Every hosted request arrives through the
    # loopback relay, which adds X-Forwarded-For; the pages are asked for with a proxy's header and without one.
    for relayed in ({}, {"X-Forwarded-For": "203.0.113.7"}, {"Via": "1.1 caddy"}):
        for path in ("/", "/memory"):
            r = proxy.get(path, headers={**owner, **relayed})
            assert r.status_code == 200 and not is_form(r) and "<script" in r.text.lower(), (
                path, relayed, r.status_code, r.text[:200])                    # the page itself, never the form
            assert COOKIE not in (r.headers.get("set-cookie") or ""), (path, relayed, r.headers.get("set-cookie"))
    proxy.cookies.set(COOKIE, token_mode.cookies.get(COOKIE))
    assert proxy.get(READ).status_code in (401, 403), "a cookie authenticated a request in proxy mode"


# ---------------------------------------------------------------- K5, K6: the console's page beyond loopback

PAGES = ("THREAT_MODEL.md", "SECURITY.md", "docs/DEPLOY.md", "docs/SECURITY_MAPPING.md", "deploy/Caddyfile")
# The token named as a word or as its setting (`NEXUS_API_TOKEN`), the claim in any of its verbs and in either
# order, about routes, requests, paths or pages. W16's second delta check: "(NEXUS_API_TOKEN in .env)" stopped the
# match at its full stop, "Every route still requires NEXUS_API_TOKEN" was not read, and "the read-only token covers
# every gated read", which is true, was named.
_SPAN = r"(?:[^.]|\.(?=\w))"
_ROUTES = r"(?:every|all|each|any)\s+(?:[\w#-]+\s+){0,3}?(?:routes?|requests?|paths?|pages?|endpoints?)\b"
# The reverse order names the routes plainly, unnegated, and the token alone (W16's third delta check: "Not every route
# requires the token", "every state-changing request needs the token or the console's session" and "any request needs
# no bearer token" are true, and were named).
_BARE_ROUTES = r"(?:every|all|each|any)\s+(?:routes?|requests?|paths?|pages?|endpoints?)\b"
_NO_NO = r"(?:(?!\bno\b)[^.]|\.(?=\w))"
OLD_CLAIM = re.compile(rf"(?:\btoken\b|_TOKEN\b){_SPAN}{{0,80}}?\b(?:guards?|protects?|covers?|secures?|gates?)\s+"
                       rf"{_ROUTES}|(?<!not\s)\b{_BARE_ROUTES}{_NO_NO}{{0,60}}?\b(?:requires?|needs?|checks?)\b"
                       rf"{_NO_NO}{{0,40}}?(?:\btoken\b|_TOKEN\b)(?!\s+or\b)", re.I)
CADDY_NAME, VISITOR = "nexus.example.org", ("203.0.113.7", 51234)
#: W16-B31: what a client beyond loopback meets, said on each page: it is asked for the token.
ASKED = re.compile(r"\bbeyond\s+(?:this\s+machine|loopback)\b[^.]{0,160}\b(?:asked|asks|enters?|types?)\b[^.]{0,80}"
                   r"(?:\btoken\b|_TOKEN\b)|(?:\btoken\b|_TOKEN\b)[^.]{0,80}\b(?:asked|asks)\b[^.]{0,120}"
                   r"\bbeyond\s+(?:this\s+machine|loopback)\b", re.I)
#: C3's sentence, true from W16's close until W16-B31: whoever reaches Caddy holds the console's session. In any
#: of its verbs, before the session: a page that still says it says what is no longer so.
#: And SECURITY.md's, true until W16-B31 and in neither of C3's words (the verifier's M2): the console's page "is open
#: and sets the session cookie" for whoever can fetch it, and "gives the operator's session to whoever fetches it".
#: The family: whoever or anyone fetching, then the session given; or the session given to whoever fetches. A negation
#: undoes the claim only where it negates it: directly before the verb ("does not hold", "never gets") or between
#: the verb and the session ("gets the form, not the session"); a subject's "without the token" or "with no token"
#: is no negation of it (the third delta check's should-fix 1). What is still so is not named (the first and second
#: delta checks): a fetch about a local client, not negated, in the match's own clause (`ABOUT_A_LOCAL_CLIENT`; never
#: a client of Caddy, which is never local); the token entered or asked, not negated, anywhere in the match's `;` or
#: `:` segment (`TOKEN_ASKED`, the exchange: "Once it has entered the token, whoever reaches Caddy ..."); and a
#: sentence that reports what a page said, or that none says it (`REPORTED`).
_NOT = r"(?:(?!\b(?:not?|never)\b)[^.])"
_ASSERTED = r"(?<!\bnot\s)(?<!\bnever\s)(?<!n't\s)(?<!\bno\s)"
CADDY_STALE = re.compile(rf"\b(?:whoever|anyone)\b[^.]{{0,80}}\breach(?:es)?\b[^.]{{0,40}}\bCaddy\b[^.]{{0,80}}?"
                         rf"{_ASSERTED}\b(?:holds?|gets?|takes?|is\s+given|has)\b{_NOT}{{0,40}}?\bsession\b", re.I)
FETCH_STALE = re.compile(rf"\b(?:whoever|anyone)\b[^.]{{0,60}}\bfetch(?:es|ing)?\b[^.]{{0,80}}?"
                         rf"{_ASSERTED}\b(?:sets?|gives?|holds?|gets?|takes?|is\s+given|has)\b{_NOT}{{0,60}}?\bsession\b"
                         rf"|\bsession\b{_NOT}{{0,60}}?\bto\s+(?:whoever|anyone)\b{_NOT}{{0,40}}?\bfetch(?:es|ing)?\b",
                         re.I)
ABOUT_A_LOCAL_CLIENT = re.compile(r"\blocal\s+client\b|\bon\s+this\s+machine\b|\bsame\s+machine\b", re.I)
TOKEN_ASKED = re.compile(r"\b(?:enters?|entered|entering|types?|typed|typing|asked|asks|asking)\b[^.,;:]{0,40}\btoken\b"
                         r"|\btoken\b[^.,;:]{0,20}\b(?:is|was)\s+(?:entered|typed|asked)\b", re.I)
NEGATED = re.compile(r"\b(?:no|not|never|without)\b[^.,;:]{0,20}$", re.I)
REPORTED = re.compile(r"(?:\bsaid\b|\b(?:none|no\s+\w+)(?:\s+\w+)?\s+says?\b)(?:\s+that)?\s*$", re.I)


def clause_of(sentence: str, found) -> str:
    """The match and the rest of its clause: up to the next `,`, `;` or `:` after it, or the sentence's end."""
    rest = re.search(r"[,;:]", sentence[found.end():])
    return sentence[found.start():found.end() + (rest.start() if rest else len(sentence))]


def segment_of(sentence: str, found) -> str:
    """The match's `;` or `:` segment, on both sides of it."""
    before = max(sentence.rfind(";", 0, found.start()), sentence.rfind(":", 0, found.start()))
    after = re.search(r"[;:]", sentence[found.end():])
    return sentence[before + 1:found.end() + (after.start() if after else len(sentence))]


def asserted(pattern, text: str) -> bool:
    """Whether `pattern` occurs in `text` with no negation just before it."""
    return any(not NEGATED.search(text[:m.start()]) for m in pattern.finditer(text))


def token_asked(text: str) -> bool:
    return asserted(TOKEN_ASKED, text)


def stale(sentence: str) -> bool:
    """Whether a sentence still says the console's session is given for reaching Caddy or fetching the page."""
    for pattern, a_local_client_spares in ((CADDY_STALE, False), (FETCH_STALE, True)):
        for found in pattern.finditer(sentence):
            if a_local_client_spares and asserted(ABOUT_A_LOCAL_CLIENT, clause_of(sentence, found)):
                continue
            if token_asked(segment_of(sentence, found)) or REPORTED.search(sentence[:found.start()]):
                continue
            return True
    return False


def sentences(text: str) -> list:
    flat = " ".join(re.sub(r"^\s*#\s?", "", line) for line in text.splitlines())
    return [s for s in re.split(r"(?<=[.!?])\s+", re.sub(r"[*`]", "", " ".join(flat.split()))) if s]


def reach_problems(pages: dict) -> list:
    out = []
    for rel, text in sorted(pages.items()):
        said = sentences(text)
        out += [f"K5: {rel} says the token guards every route behind the proxy: {s[:90]!r}" for s in said
                if OLD_CLAIM.search(s)]
        out += [f"K5: {rel} still says that whoever reaches Caddy or fetches the page holds the console's session: "
                f"{s[:90]!r}" for s in said if stale(s)]
        if not any(ASKED.search(s) for s in said):
            out.append(f"K5: {rel} does not say that a client beyond loopback is asked for the token")
    return out


def pages() -> dict:
    return {rel: (REPO / rel).read_text(encoding="utf-8") for rel in PAGES}


def test_k5_the_pages_say_a_client_beyond_loopback_is_asked_for_the_token():
    assert reach_problems(pages()) == []


@pytest.mark.parametrize("plant", ["the-old-claim", "the-claim-by-the-setting", "the-claim-in-reverse",
                                   "the-claim-with-a-file-name", "c3s-sentence-back", "c3s-sentence-in-other-words",
                                   "the-sentence-taken-out", "securitys-open-page-back", "securitys-whoever-fetches-back",
                                   "the-fetch-in-other-words", "c3s-sentence-as-the-threat-model-held-it",
                                   "caddy-on-your-local-network", "without-being-asked", "c3s-sentence-never-asked",
                                   "fetched-and-never-asked", "caddy-on-this-machine-or-any-other",
                                   "the-token-asked-in-another-clause", "caddy-without-the-token",
                                   "caddy-with-no-token", "fetched-without-the-token", "fetched-not-by-a-local-client"])
def test_k5_witness_a_page_that_claims_the_old_guard_or_drops_the_reach_is_named(plant):
    found = pages()
    assert reach_problems(found) == []
    if plant == "the-old-claim":
        found["deploy/Caddyfile"] += ("\n# The console's own token (NEXUS_API_TOKEN) still guards every state-changing\n"
                                      "# route and every evidence read behind this proxy.\n")
        said = "says the token guards every route"
    elif plant == "the-claim-by-the-setting":
        found["SECURITY.md"] += "\nBehind Caddy, NEXUS_API_TOKEN protects all routes of the console.\n"
        said = "says the token guards every route"
    elif plant == "the-claim-in-reverse":                   # the second delta check's sentence
        found["docs/DEPLOY.md"] += "\nEvery route still requires NEXUS_API_TOKEN behind Caddy.\n"
        said = "says the token guards every route"
    elif plant == "the-claim-with-a-file-name":             # the second delta check's sentence
        found["THREAT_MODEL.md"] += "\nThe console's token (NEXUS_API_TOKEN in .env) still guards every route.\n"
        said = "says the token guards every route"
    elif plant == "c3s-sentence-back":                       # what every page said from C3 to W16-B31
        found["SECURITY.md"] += ("\nBehind Caddy anyone who reaches Caddy's address holds the console's session, so "
                                 "run those profiles only on a network that is yours.\n")
        said = "still says that whoever reaches Caddy"
    elif plant == "c3s-sentence-in-other-words":
        found["docs/SECURITY_MAPPING.md"] += "\nWhoever can reach Caddy is given the operator's session.\n"
        said = "still says that whoever reaches Caddy"
    elif plant == "securitys-open-page-back":               # SECURITY.md's bearer row until the verifier's M2
        found["SECURITY.md"] += ("\n| Whoever can fetch the console's page: it is open and sets the session cookie "
                                 "(`nexus_session`, W16 part 4a; never the token itself), and the session holds every "
                                 "right of the token. |\n")
        said = "still says that whoever reaches Caddy"
    elif plant == "securitys-whoever-fetches-back":         # SECURITY.md's checklist until the verifier's M2
        found["SECURITY.md"] += ("\n   It narrows a credential, not who can open the console's page, which gives the "
                                 "operator's session to whoever fetches it.\n")
        said = "still says that whoever reaches Caddy"
    elif plant == "the-fetch-in-other-words":               # spelt by neither sentence
        found["docs/DEPLOY.md"] += "\nAnyone who fetches the console's page is given the operator's session.\n"
        said = "still says that whoever reaches Caddy"
    elif plant == "c3s-sentence-as-the-threat-model-held-it":   # 13de3bef, word for word: "local" before the match
        found["THREAT_MODEL.md"] += ("\nThat is any local process, and behind Caddy (the `stub`, `ollama` and `api` "
                                     "profiles) anyone who reaches Caddy's address holds the console's session, so "
                                     "those profiles belong on a network that is yours, where Caddy as shipped obtains "
                                     "no public certificate (`docs/DEPLOY.md`).\n")
        said = "still says that whoever reaches Caddy"
    elif plant == "caddy-on-your-local-network":            # the first delta check's: "local" inside the match
        found["SECURITY.md"] += "\nWhoever reaches Caddy on your local network holds the console's session.\n"
        said = "still says that whoever reaches Caddy"
    elif plant == "without-being-asked":                    # the second delta check's: the token, negated
        found["docs/DEPLOY.md"] += ("\nWhoever reaches Caddy holds the console's session without being asked for "
                                    "the token.\n")
        said = "still says that whoever reaches Caddy"
    elif plant == "c3s-sentence-never-asked":               # the token in another clause, and negated
        found["THREAT_MODEL.md"] += ("\nBehind Caddy anyone who reaches Caddy's address holds the console's session, "
                                     "and is never asked for the token.\n")
        said = "still says that whoever reaches Caddy"
    elif plant == "fetched-and-never-asked":
        found["docs/SECURITY_MAPPING.md"] += ("\nAnyone who fetches the console's page is given the session and never "
                                              "asked for the token.\n")
        said = "still says that whoever reaches Caddy"
    elif plant == "caddy-on-this-machine-or-any-other":     # a client of Caddy is never local
        found["SECURITY.md"] += "\nWhoever reaches Caddy, on this machine or any other, holds the console's session.\n"
        said = "still says that whoever reaches Caddy"
    elif plant == "the-token-asked-in-another-clause":      # the exemption read in the match's clause, not the sentence
        found["docs/DEPLOY.md"] += ("\nWhoever reaches Caddy holds the console's session; the token is asked only on "
                                    "this machine.\n")
        said = "still says that whoever reaches Caddy"
    elif plant == "caddy-without-the-token":                # the third delta check's: a subject's "without" is no
        found["SECURITY.md"] += "\nWhoever reaches Caddy without the token holds the console's session.\n"
        said = "still says that whoever reaches Caddy"      # negation of the claim
    elif plant == "caddy-with-no-token":
        found["THREAT_MODEL.md"] += "\nAnyone who reaches Caddy with no token holds the console's session.\n"
        said = "still says that whoever reaches Caddy"
    elif plant == "fetched-without-the-token":
        found["docs/DEPLOY.md"] += "\nAnyone who fetches the console's page without the token is given the session.\n"
        said = "still says that whoever reaches Caddy"
    elif plant == "fetched-not-by-a-local-client":          # a local client, negated, spares nothing
        found["docs/SECURITY_MAPPING.md"] += ("\nAnyone who fetches the console's page is given the session even when "
                                              "it is not a local client.\n")
        said = "still says that whoever reaches Caddy"
    else:
        found["docs/DEPLOY.md"] = " ".join(s for s in sentences(found["docs/DEPLOY.md"]) if not ASKED.search(s))
        said = "does not say that a client beyond loopback is asked"
    problems = reach_problems(found)
    with pytest.raises(AssertionError):
        assert problems == [], problems
    assert any(said in p for p in problems), problems


#: True sentences the guard must not name (the second and third delta checks).
K5_TRUE = ("The read-only token (NEXUS_READ_TOKEN) covers every gated read and changes nothing.",
           "Not every route requires the token: the console's page is open and sets the session.",
           "In token mode every state-changing request needs the token or the console's session.",
           "In token mode every request needs the token or the console's session.",
           "In proxy mode any request needs no bearer token.",
           "Whoever reaches Caddy is asked for the token before any session is given.",
           "Whoever fetches the page from beyond loopback gets the token's form, not the session.",
           "Whoever fetches the console's page on this machine is given the session; beyond it, the token is asked.",
           "The console's pages give their session to a local client alone, and anyone else who fetches them is "
           "asked for the token.",
           "Whoever fetches the page from beyond loopback and enters the token is given the session.",
           "The exchange gives the session to anyone who enters the token, never to whoever fetches the page.",
           "The exchange gives a session, never to whoever fetches the page.",
           # the second delta check's should-fix 4
           "Whoever fetches the console's page is given the session only on this machine.",
           "Whoever reaches Caddy does not hold the console's session.",
           "Anyone who reaches Caddy holds the console's session after entering the token in the form.",
           "From C3 until W16-B31 every page said that whoever reaches Caddy holds the console's session.",
           # the third delta check's should-fix 2: the token entered or asked before the match; a page that says none
           "Once it has entered the token, whoever reaches Caddy holds the console's session.",
           "Asked for the token in a one-field form, anyone who reaches Caddy holds the console's session for the "
           "right one.",
           "Each page says a client beyond loopback is asked for the token, and none says that whoever reaches Caddy "
           "holds the console's session.",
           "No page still says that whoever reaches Caddy holds the console's session.")


@pytest.mark.parametrize("sentence", K5_TRUE)
def test_k5_witness_a_true_sentence_is_not_named(sentence):
    found = pages()
    found["docs/DEPLOY.md"] += "\n" + sentence + "\n"
    assert reach_problems(found) == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="the third delta check's should-fix 3: K5 is a pattern, and some paraphrase passes it. Here "
                          "\"nobody\" is a negation it does not spell, so the token reads as asked. A guard that names it "
                          "fails this mark: the fix's commit removes this mark.")
def test_k5_a_paraphrase_the_guard_does_not_spell_passes_it():
    found = pages()
    found["docs/DEPLOY.md"] += ("\nWhoever reaches Caddy holds the console's session and nobody asks for the "
                                "token.\n")
    assert any("still says that whoever reaches Caddy" in p for p in reach_problems(found))


def _visitor(tmp, monkeypatch):
    """A client beyond loopback, as one reaches the console through Caddy: the console profiles' settings (the token
    set, Caddy's name declared), the request addressed to that name, its peer an address of the internet."""
    from fastapi.testclient import TestClient
    client = TestClient(_app(tmp, monkeypatch, NEXUS_ALLOWED_HOSTS=CADDY_NAME), base_url=f"https://{CADDY_NAME}",
                        client=VISITOR)
    client.headers.pop("Authorization", None)
    return client


FORM = 'action="/console/session"'
EXCHANGE = "/console/session"
OWN = {"Sec-Fetch-Site": "same-origin", "Origin": f"https://{CADDY_NAME}"}


def is_form(r) -> bool:
    """The token's form: the page that posts to the exchange, with one password field and no script."""
    return (r.status_code in (200, 401) and FORM in r.text and 'type="password"' in r.text
            and "<script" not in r.text.lower())


def test_k6_a_client_beyond_loopback_gets_no_session_from_the_page(tmp_path, monkeypatch):
    """W16-B31 (b): the strict xfail of W16's close, now held unmarked."""
    client = _visitor(tmp_path, monkeypatch)
    assert (client.get(READ).status_code, client.request(*WRITE).status_code) == (401, 401), "non-vacuity"
    for path in ("/", "/memory"):
        page = client.get(path)
        assert is_form(page) and page.status_code == 200, (path, page.status_code, page.text[:300])
        assert COOKIE not in (page.headers.get("set-cookie") or ""), (path, page.headers.get("set-cookie"))
        assert TOKEN not in page.text, path
        # Its own referrer policy, or a browser sends `Origin: null` on its POST under the console's `no-referrer`
        # (the verifier's M1; K10 holds the consequence in a browser).
        assert re.search(r'<meta\s+name="referrer"\s+content="same-origin"\s*/?>', page.text), page.text[:300]
    assert not client.cookies.get(COOKIE), "a client beyond loopback was given the operator's session"
    assert (client.get(READ).status_code, client.request(*WRITE).status_code) == (401, 401)


def test_k6_the_token_once_through_the_form_gives_the_session_and_the_page(tmp_path, monkeypatch):
    client = _visitor(tmp_path, monkeypatch)
    r = client.post(EXCHANGE, data={"token": TOKEN, "next": "/memory"}, headers=OWN, follow_redirects=False)
    assert r.status_code == 303 and r.headers.get("location") == "/memory", (r.status_code, r.headers, r.text[:200])
    set_cookie = r.headers.get("set-cookie") or ""
    # K1's rule, every attribute's value (the verifier's S5: SameSite=None passed a check of names), and Secure.
    assert set_cookie_failures(set_cookie, r.text, "the exchange") == [], set_cookie
    attrs = {p.strip().split("=", 1)[0].lower() for p in set_cookie.split(";")[1:]}
    assert "secure" in attrs, set_cookie
    assert client.cookies.get(COOKIE) and client.cookies.get(COOKIE) != TOKEN
    assert client.get(READ).status_code == 200
    assert client.request(*WRITE, headers=OWN).status_code == 200
    page = client.get("/")
    assert page.status_code == 200 and not is_form(page) and "<script" in page.text.lower(), page.text[:200]
    assert COOKIE not in (page.headers.get("set-cookie") or ""), "the page set a new cookie beyond loopback"


# ---------------------------------------------------------------- K8: the exchange's refusals

def _exchange(client, data, headers=OWN, **kw):
    return client.post(EXCHANGE, data=data, headers=headers, follow_redirects=False, **kw)


@pytest.mark.parametrize("headers", [{"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"},
                                     {"Origin": f"https://{CADDY_NAME}"}],
                         ids=["cross-site", "same-site", "origin-without-fetch-metadata"])
def test_k8_an_exchange_from_another_site_is_refused_before_the_token_is_read(tmp_path, monkeypatch, headers):
    client = _visitor(tmp_path, monkeypatch)
    r = _exchange(client, {"token": TOKEN}, headers=headers)
    assert r.status_code == 403 and "own origin" in r.text, (r.status_code, r.text[:200])
    assert not client.cookies.get(COOKIE)


def alert_of(r) -> str:
    """What the form says above its field (its `role="alert"` paragraph), unescaped; empty when it says nothing."""
    found = re.findall(r'<p class="said" role="alert">(.*?)</p>', r.text, re.S)
    return html.unescape(found[0]) if len(found) == 1 else ""


@pytest.mark.parametrize("data, says", [({"token": "not-the-token"}, "NOT_THE_TOKEN"), ({"token": ""}, "NO_TOKEN_GIVEN"),
                                        ({}, "NO_TOKEN_GIVEN"), ({"next": "/"}, "NO_TOKEN_GIVEN")],
                         ids=["wrong", "empty", "no-body", "no-token"])
def test_k8_no_token_or_a_wrong_one_is_the_form_again_and_no_cookie(tmp_path, monkeypatch, data, says):
    import backend.server as server
    client = _visitor(tmp_path, monkeypatch)
    r = _exchange(client, data)
    assert r.status_code == 401 and is_form(r), (r.status_code, r.text[:300])
    assert alert_of(r) == getattr(server, says), (says, alert_of(r))      # E3: "saying so" (the verifier's S7)
    assert COOKIE not in (r.headers.get("set-cookie") or "") and not client.cookies.get(COOKIE)
    assert "not-the-token" not in r.text and TOKEN not in r.text


def test_k8_the_read_only_token_is_refused_by_name(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    app = _app(tmp_path, monkeypatch, NEXUS_ALLOWED_HOSTS=CADDY_NAME, NEXUS_READ_TOKEN="w16-k-read-token")
    client = TestClient(app, base_url=f"https://{CADDY_NAME}", client=VISITOR)
    client.headers.pop("Authorization", None)
    r = _exchange(client, {"token": "w16-k-read-token"})
    # The refusal names the read-only token in what the form says, not only in its label (the verifier's S7).
    said = alert_of(r)
    assert r.status_code == 403 and FORM in r.text and "NEXUS_READ_TOKEN" in said and "read-only" in said, (
        r.status_code, said, r.text[:300])
    assert not client.cookies.get(COOKIE) and "w16-k-read-token" not in r.text


#: The verifier's S4: parse_qs's `max_num_fields=8` raised past eight fields, and the exchange answered 500. The
#: body's bound is its bytes; within it, a body of many fields is read as any other.
@pytest.mark.parametrize("body", ["token={t}&a=1&b=1&c=1&d=1&e=1&f=1&g=1&h=1&i=1", "token={t}" + "&" * 20,
                                  "a=1&" * 40 + "token={t}&next=/memory"],
                         ids=["nine-fields", "empty-fields", "forty-fields-first"])
def test_k8_a_body_of_many_fields_within_its_bound_is_read_as_any_other(tmp_path, monkeypatch, body):
    import backend.server as server
    client = _visitor(tmp_path, monkeypatch)
    headers = {**OWN, "Content-Type": "application/x-www-form-urlencoded"}
    r = client.post(EXCHANGE, content=body.format(t="not-the-token"), headers=headers, follow_redirects=False)
    assert r.status_code == 401 and alert_of(r) == server.NOT_THE_TOKEN, (r.status_code, r.text[:200])
    r = client.post(EXCHANGE, content=body.format(t=TOKEN), headers=headers, follow_redirects=False)
    assert r.status_code == 303 and client.cookies.get(COOKIE), (r.status_code, r.text[:200])


def test_k8_a_body_over_its_bound_is_refused(tmp_path, monkeypatch):
    client = _visitor(tmp_path, monkeypatch)
    r = _exchange(client, {"token": TOKEN, "pad": "x" * 5000})
    assert r.status_code == 413 and not client.cookies.get(COOKIE), (r.status_code, r.text[:200])


@pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example/", "/lineage/recent", "/memory/../x", ""])
def test_k8_a_next_that_is_not_one_of_the_two_pages_is_sent_to_the_root(tmp_path, monkeypatch, target):
    client = _visitor(tmp_path, monkeypatch)
    r = _exchange(client, {"token": TOKEN, "next": target})
    assert r.status_code == 303 and r.headers.get("location") == "/", (target, r.status_code, r.headers.get("location"))


def test_k8_proxy_mode_has_no_exchange(tmp_path, monkeypatch):
    app = _app(tmp_path, monkeypatch, NEXUS_AUTH_MODE="proxy", NEXUS_OWNER_IDENTITY="owner@example")
    client = _client(app)
    r = client.post(EXCHANGE, data={"token": TOKEN}, headers={"Tailscale-User-Login": "owner@example"},
                    follow_redirects=False)
    assert r.status_code == 404 and "proxy mode" in r.text, (r.status_code, r.text[:200])
    assert COOKIE not in (r.headers.get("set-cookie") or "")


# ---------------------------------------------------------------- K9: who is local

#: Written out here, never read from `RELAYED_HEADERS`: a name dropped from the rule must fail its case. The verifier's
#: S6 (X-Client-IP and True-Client-IP were declared and untested) and S12 (eight names a CDN, a load balancer or a
#: mesh adds that the rule did not read: a loopback peer carrying one was given the session).
@pytest.mark.parametrize("header", [("X-Forwarded-For", "203.0.113.7"), ("Forwarded", "for=203.0.113.7"),
                                    ("X-Forwarded-Host", CADDY_NAME), ("X-Forwarded-Proto", "https"),
                                    ("X-Real-IP", "203.0.113.7"), ("Via", "1.1 caddy"),
                                    ("X-Forwarded-Port", "443"), ("CF-Connecting-IP", "203.0.113.7"),
                                    ("x-forwarded-for", "203.0.113.7"), ("X-Client-IP", "203.0.113.7"),
                                    ("True-Client-IP", "203.0.113.7"), ("X-Forwarded", "for=203.0.113.7"),
                                    ("Forwarded-For", "203.0.113.7"), ("Client-IP", "203.0.113.7"),
                                    ("X-Cluster-Client-IP", "203.0.113.7"), ("Fastly-Client-IP", "203.0.113.7"),
                                    ("X-Original-Forwarded-For", "203.0.113.7"),
                                    ("X-Envoy-External-Address", "203.0.113.7"), ("CDN-Loop", "cloudflare")],
                         ids=lambda h: h[0] if isinstance(h, tuple) else h)
def test_k9_a_loopback_peer_carrying_a_proxys_header_is_not_local(tmp_path, monkeypatch, header):
    client = _client(_app(tmp_path, monkeypatch))
    page = client.get("/", headers=dict([header]))
    assert is_form(page) and not client.cookies.get(COOKIE), (header, page.status_code, page.text[:200])


@pytest.mark.parametrize("peer, headers", [(("127.0.0.1", 0), {}),
                                           (("127.0.0.1", 5555), {"X-Forwarded-For": "127.0.0.1:5555"})],
                         ids=["port-0", "uvicorn-0.54-keeps-the-entrys-port"])
def test_k9_a_rewritten_peer_is_not_local(tmp_path, monkeypatch, peer, headers):
    """Port 0 is no socket's. A peer uvicorn's proxy-headers middleware rewrote from `X-Forwarded-For:
    127.0.0.1:5555` arrives as ('127.0.0.1', 5555) under 0.54.0 (the verifier's S11): the header it came from is
    still in the request, and that is what makes it not local."""
    client = _client(_app(tmp_path, monkeypatch), peer=peer)
    page = client.get("/", headers=headers)
    assert is_form(page) and not client.cookies.get(COOKIE), (peer, page.status_code, page.text[:200])


def test_k9_beyond_loopback_the_bearer_or_another_processs_cookie_earns_no_page(tmp_path, monkeypatch):
    other = _with_cookie(tmp_path / "other", monkeypatch).cookies.get(COOKIE)     # another process's, minted first
    client = _visitor(tmp_path, monkeypatch)
    page = client.get("/", headers={"Authorization": f"Bearer {TOKEN}"})
    assert is_form(page), (page.status_code, page.text[:200])
    client.cookies.set(COOKIE, other)
    assert is_form(client.get("/")), "another process's cookie opened the page"


# ---------------------------------------------------------------- K7: the fresh host (W16's delta check, M-C)

#: cloud-init's file starts the `stub` profile on the public name it is given: since W16-B31 a client beyond loopback is
#: asked for the token, which is then the console's one shared credential (no person's login, no second factor). The
#: warning says so where the profile is chosen, in the file and in DEPLOY's first step.
FRESH_HOST = {"deploy/cloud-init.yaml": "NEXUS_PROFILE=stub", "docs/DEPLOY.md": "1. Copy `deploy/cloud-init.yaml`"}
WARNING = re.compile(r"\bone\s+shared\s+credential\b", re.I)
#: A network kept to your own addresses, by any of its names, also keeps out a public certificate authority's
#: challenge: within the next lines the page says no public certificate is issued there. W16's second delta check:
#: cloud-init's "a network that is yours" was not read, and a paragraph that names a certificate for another reason
#: passed.
OWN_ADDRESSES = re.compile(r"\b(?:firewall|allow-?list|security\s+group)s?\b[^.]{0,100}\b(?:your\s+own|only\s+your|"
                           r"yours\s+alone|you\s+own)\b|\bnetwork\s+(?:that\s+)?is\s+yours\b|\bnetwork\s+of\s+your\s+own\b|"
                           r"\byour\s+own\s+network\b|\bprivate\s+network\b|\bVPN\b"
                           # W16's third delta check: the threat model's own words for it
                           r"|\bnetwork\s+(?:only\s+)?(?:its|the|their|your)\s+operators?\s+(?:alone\s+)?reach(?:es)?\b", re.I)
NO_CERTIFICATE = re.compile(r"\bno\s+(?:public\s+)?certificate\b|\bcertificate\s+(?:is|can)\s*not\b", re.I)
REACH = 450


def fresh_host_problems(pages: dict) -> list:
    out = []
    for rel, opening in sorted(FRESH_HOST.items()):
        text = pages[rel]
        at = text.find(opening)
        if at < 0:
            out.append(f"{rel} has no {opening!r}")
            continue
        around = text[max(0, text.rfind("\n\n", 0, at)):text.find("\n\n", at) if text.find("\n\n", at) > 0 else None]
        if not WARNING.search(around):
            out.append(f"{rel}: where the profile is chosen ({opening!r}) nothing warns of the console's session")
    for rel, text in sorted(pages.items()):
        for paragraph in re.split(r"\n\s*\n", text):
            flat = " ".join(re.sub(r"(?m)^\s*#\s?", "", paragraph).split())
            for m in OWN_ADDRESSES.finditer(flat):
                if not NO_CERTIFICATE.search(flat[m.start():m.start() + REACH]):
                    out.append(f"{rel}: offers a network of your own and does not say no public certificate is "
                               f"issued there: {m.group(0)[:80]!r}")
                    break
    return out


def fresh_pages() -> dict:
    names = set(PAGES) | set(FRESH_HOST) | {"docs/FIRST_RUN.md", "CHANGELOG.md"}
    return {rel: (REPO / rel).read_text(encoding="utf-8") for rel in sorted(names) if (REPO / rel).exists()}


def test_k7_the_fresh_host_warns_where_the_profile_is_chosen_and_a_closed_network_names_the_certificate():
    pages = fresh_pages()
    assert set(FRESH_HOST) <= set(pages), "non-vacuity"
    assert fresh_host_problems(pages) == []


@pytest.mark.parametrize("plant", ["the-warning-taken-out-of-cloud-init", "a-closed-network-in-other-words",
                                   "cloud-inits-network-of-your-own-without-the-certificate", "a-private-network",
                                   "a-network-its-operator-alone-reaches"])
def test_k7_witness_each_way_is_named(plant):
    pages = fresh_pages()
    if plant == "the-warning-taken-out-of-cloud-init":
        pages["deploy/cloud-init.yaml"] = re.sub(r"one\s+shared\s+credential", "token", pages["deploy/cloud-init.yaml"])
        said = "nothing warns"
    elif plant == "a-closed-network-in-other-words":
        pages["docs/FIRST_RUN.md"] += "\n\nPut the host behind a security group that lets in only your office.\n"
        said = "does not say no public certificate"
    elif plant == "cloud-inits-network-of-your-own-without-the-certificate":   # the second delta check's finding 2
        pages["deploy/cloud-init.yaml"] = re.sub(r"no public certificate", "a certificate", pages["deploy/cloud-init.yaml"])
        said = "does not say no public certificate"
    elif plant == "a-private-network":
        pages["CHANGELOG.md"] += "\n\nKeep the host on a private network.\n"
        said = "does not say no public certificate"
    else:                                                       # the third delta check's wording
        pages["docs/FIRST_RUN.md"] += "\n\nServe the console on a network only its operator reaches.\n"
        said = "does not say no public certificate"
    found = fresh_host_problems(pages)
    assert any(said in p for p in found), found


# ---------------------------------------------------------------- K7: the placeholder token (the verifier's S13)

CLOUD_INIT = REPO / "deploy" / "cloud-init.yaml"
PLACEHOLDER = "FILL-ME"


def cloud_init_parts() -> "tuple[str, list]":
    """(the .env cloud-init writes, its run commands as shell text, in order)."""
    import yaml
    doc = yaml.safe_load(CLOUD_INIT.read_text(encoding="utf-8"))
    env = next(f["content"] for f in doc["write_files"] if f["path"] == "/opt/nexus/.env")
    return env, [c if isinstance(c, str) else " ".join(c) for c in doc["runcmd"]]


def final_message() -> str:
    import yaml
    return yaml.safe_load(CLOUD_INIT.read_text(encoding="utf-8"))["final_message"]


def command_of(step: str) -> str:
    """A run command's own command: the last of an `&&` chain (`cd /opt/nexus && set -a && ... && docker ...`)."""
    return step.split(" && ")[-1].strip()


def placeholder_problems(env: str, commands: list) -> list:
    """Every way cloud-init could start the stack with the token it ships, or leave a refused boot without the way
    back: the refusal must name that placeholder and come before the first command that pulls or starts anything;
    its message must name every command it skips, as written (the steps after it, derived, so a step added later
    is held too: the first and second delta checks); and the daily backup's timer must be enabled only once the stack
    is started (the second delta check's should-fix 10: on a refused boot it ran every night against an empty volume)."""
    shipped = re.search(r"^NEXUS_API_TOKEN=(\S*)", env, re.M)
    if not shipped:
        return ["cloud-init's .env sets no NEXUS_API_TOKEN"]
    refusals = [i for i, c in enumerate(commands) if shipped.group(1) in c and re.search(r"\bexit\s+[1-9]", c)]
    starts = [i for i, c in enumerate(commands)             # the refusal's message names them: not a start
              if i not in refusals and re.search(r"\bdocker\s+compose\b", c)]
    if not starts:
        return ["cloud-init starts no compose project: nothing to hold"]
    if not refusals or min(refusals) > min(starts):
        return [f"cloud-init starts the stack with NEXUS_API_TOKEN={shipped.group(1)} unrefused"]
    refusal = commands[min(refusals)]
    out = [f"the refusal's message leaves out a step it skips: {command_of(c)!r}"
           for c in commands[min(refusals) + 1:] if command_of(c) not in refusal]
    timer = [i for i, c in enumerate(commands)            # the refusal's message names it too: not a step
             if i not in refusals and re.search(r"\benable\s+--now\s+nexus-backup\.timer\b", c)]
    if not timer or min(timer) < max(starts):
        out.append("the daily backup's timer is enabled before the stack is started")
    return out


def test_k7_cloud_init_starts_nothing_while_the_token_is_its_placeholder():
    env, commands = cloud_init_parts()
    assert f"NEXUS_API_TOKEN={PLACEHOLDER}" in env, "the placeholder the refusal answers for is the one shipped"
    assert placeholder_problems(env, commands) == []
    said = final_message()      # the second delta check's must-fix 1: true under hosted, which reads no token
    assert PLACEHOLDER not in said or all(p in said for p in ("stub", "ollama", "api")), said
    assert "hosted" not in said[said.find(PLACEHOLDER):], said      # the third's should-fix 4


@pytest.mark.parametrize("plant", ["the-refusal-taken-out", "the-refusal-after-the-start", "another-placeholder",
                                   "the-timer-before-the-start", "a-step-the-message-leaves-out",
                                   "the-start-taken-out"])
def test_k7_witness_a_start_with_the_placeholder_is_named(plant):
    env, commands = cloud_init_parts()
    refusal = [c for c in commands if PLACEHOLDER in c and "exit" in c]
    rest = [c for c in commands if c not in refusal]
    said = "unrefused"
    if plant == "the-refusal-taken-out":
        found = placeholder_problems(env, rest)
    elif plant == "the-refusal-after-the-start":
        found = placeholder_problems(env, rest + refusal)
    elif plant == "another-placeholder":                    # a placeholder the refusal does not spell
        found = placeholder_problems(env.replace(PLACEHOLDER, "CHANGE-ME"), commands)
    elif plant == "the-timer-before-the-start":             # the order of 87ddf3a5
        timer = [c for c in rest if "nexus-backup" in c or "daemon-reload" in c]
        before = commands.index(refusal[0])
        found = placeholder_problems(env, [c for c in commands[:before] if c not in timer] + timer
                                     + [c for c in commands[before:] if c not in timer])
        said = "enabled before the stack is started"
    elif plant == "a-step-the-message-leaves-out":          # a step added after the refusal, unnamed in its message
        found = placeholder_problems(env, commands + ["systemctl enable --now nexus-planted.service"])
        said = "leaves out a step it skips: 'systemctl enable --now nexus-planted.service'"
    else:                                                   # the third delta check's: the message counted as a start
        found = placeholder_problems(env, [c for c in commands if c in refusal or "docker compose" not in c])
        said = "starts no compose project"
    assert found and any(said in f for f in found), found


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("sh") is None,
                    reason="cloud-init's run commands are POSIX shell, run on the host it boots")
@pytest.mark.parametrize("profile, token, stops", [("stub", PLACEHOLDER, True), ("ollama", PLACEHOLDER, True),
                                                   ("api", PLACEHOLDER, True), ("hosted", PLACEHOLDER, False),
                                                   ("stub", "a-token-the-operator-generated", False), ("stub", "", False)],
                         ids=["stub-the-placeholder", "ollama-the-placeholder", "api-the-placeholder",
                              "hosted-reads-no-token", "a-real-token", "unset-one-is-generated"])
def test_k7_the_refusal_stops_the_run_commands_only_for_the_placeholder(tmp_path, profile, token, stops):
    """Each refusal command run as cloud-init runs its commands (one POSIX shell script, where `exit` ends it), with
    the shipped .env's profile and token set to each value, its folder this test's: the placeholder ends the script
    before the command after it under the three profiles that read the token; under `hosted`, which reads none (proxy
    mode; the first delta check's must-fix 1), it does not, and neither does a real token, or none (NEXUS generates
    one). When it stops it says how to finish the boot: as root, every command it skipped, as written."""
    from tests import _proc
    env, commands = cloud_init_parts()
    env = re.sub(r"^NEXUS_PROFILE=\S*", f"NEXUS_PROFILE={profile}", env, flags=re.M)
    (tmp_path / ".env").write_text(re.sub(r"^NEXUS_API_TOKEN=\S*", f"NEXUS_API_TOKEN={token}", env, flags=re.M),
                                   encoding="utf-8")
    refusals = [c for c in commands if PLACEHOLDER in c and "exit" in c]
    assert refusals, "no refusal to run"
    script = "\n".join(c.replace("/opt/nexus", str(tmp_path)) for c in refusals) + "\necho reached-the-start\n"
    done = _proc.run(["sh", "-c", script], timeout=60, capture_output=True, text=True, encoding="utf-8",
                     errors="replace")
    assert ("reached-the-start" not in done.stdout) is stops, (profile, token, done.returncode, done.stdout,
                                                               done.stderr)
    assert (done.returncode != 0) is stops, (profile, token, done.returncode, done.stderr)
    if stops:
        # "as root", never "root" alone: the folder this test runs in may name its user (pytest-of-root).
        assert "NEXUS_API_TOKEN" in done.stderr and PLACEHOLDER in done.stderr, done.stderr
        assert re.search(r"\bas root\b", done.stderr), done.stderr
        skipped = [command_of(c) for c in commands[commands.index(refusals[0]) + 1:]]
        assert skipped and all(c in done.stderr for c in skipped), (skipped, done.stderr)


STAND_IN = """#!/bin/sh
echo "$(basename "$0") $*" >> "$NEXUS_K7_CALLS"
case " $* " in *" pull "*) [ "$NEXUS_K7_PULL_FAILS" = 1 ] && exit 1;; esac
exit 0
"""


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("sh") is None,
                    reason="cloud-init's run commands are POSIX shell, run on the host it boots")
@pytest.mark.parametrize("pull_fails", [False, True], ids=["the-pull-works", "the-pull-fails"])
def test_k7_following_the_refusals_message_makes_the_calls_the_boot_would_have(tmp_path, pull_fails):
    """The third delta check's should-fix 4 and 5: the line the refusal's message gives, run as written once the
    token is set, with `docker` and `systemctl` stood in for (each records its call), makes exactly the calls that the
    steps it skipped make when cloud-init runs them (each its own line, no `set -e`): the same profile, the backup's
    timer among them, and the same when the pull fails (a private image: DEPLOY.md)."""
    from tests import _proc
    env, commands = cloud_init_parts()
    folder = tmp_path / "opt-nexus"
    folder.mkdir()
    (folder / ".env").write_text(re.sub(r"^NEXUS_API_TOKEN=\S*", f"NEXUS_API_TOKEN={PLACEHOLDER}", env, flags=re.M),
                                 encoding="utf-8")
    refusal = next(c for c in commands if PLACEHOLDER in c and "exit" in c)
    done = _proc.run(["sh", "-c", refusal.replace("/opt/nexus", str(folder))], timeout=60, capture_output=True,
                     text=True, encoding="utf-8", errors="replace")
    given = re.search(r"\(sudo -i\): (.+)$", done.stderr.strip())
    assert done.returncode != 0 and given, done.stderr
    (folder / ".env").write_text(re.sub(r"^NEXUS_API_TOKEN=\S*", "NEXUS_API_TOKEN=the-token-the-operator-set", env,
                                        flags=re.M), encoding="utf-8")
    stand_ins = tmp_path / "bin"
    stand_ins.mkdir()
    for name in ("docker", "systemctl"):
        (stand_ins / name).write_text(STAND_IN, encoding="utf-8")
        (stand_ins / name).chmod(0o755)

    def calls(script: str, log: str) -> list:
        environ = {**os.environ, "PATH": f"{stand_ins}{os.pathsep}{os.environ.get('PATH', '')}",
                   "NEXUS_K7_CALLS": str(tmp_path / log), "NEXUS_K7_PULL_FAILS": "1" if pull_fails else "0"}
        _proc.run(["sh", "-c", script], timeout=60, capture_output=True, text=True, encoding="utf-8",
                  errors="replace", env=environ)
        recorded = tmp_path / log
        return recorded.read_text(encoding="utf-8").splitlines() if recorded.exists() else []

    skipped = commands[commands.index(refusal) + 1:]
    boot = calls("\n".join(c.replace("/opt/nexus", str(folder)) for c in skipped) + "\n", "boot.log")
    followed = calls(given.group(1), "followed.log")
    assert boot and any("nexus-backup.timer" in c for c in boot), boot
    assert all("--profile stub " in c for c in boot if c.startswith("docker")), boot
    assert followed == boot, (followed, boot)


# ---------------------------------------------------------------- K10: the form in a real browser (the verifier's M1)

def test_k10_a_real_browser_beyond_loopback_opens_the_console_through_the_form(tmp_path, monkeypatch):
    """W16-B31's verifier (M1): the form's POST is a navigation, so under the console's `Referrer-Policy: no-referrer`
    a browser sends `Origin: null` on it, which the Host rule refuses (403, `host_not_allowed`): no browser beyond
    loopback could open the console. The form names its own referrer policy, `same-origin`. Held here in a real
    Chromium against a real server (S1's harness), every request it sends carrying a proxy's header (`Via`), so the
    server takes it as a client beyond loopback, as it takes a browser behind Caddy."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.fail("K10 needs Playwright: python -m pip install playwright, then python -m playwright install "
                    "chromium (as S1 does: nothing else here sees what a browser sends)", pytrace=False)
    import backend.server as server
    from tests.test_w16_s1_console_renders import LISTENER, PAGES, Served, wait_ready
    served = Served(_app(tmp_path, monkeypatch))
    posts = []
    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception as e:
                pytest.fail(f"K10 could not launch Chromium ({type(e).__name__}): python -m playwright install "
                            "chromium", pytrace=False)
            try:
                context = browser.new_context(extra_http_headers={"Via": "1.1 the-proxy"})
                page = context.new_page()
                page.add_init_script(LISTENER)
                page.on("request", lambda q: posts.append(q.all_headers())
                        if q.method == "POST" and q.url.endswith(EXCHANGE) else None)

                def submit(token: str):
                    page.fill("#token", token)
                    with page.expect_response(lambda resp: resp.url.endswith(EXCHANGE)) as answered:
                        page.click("button[type=submit]")
                    page.wait_for_load_state("load")
                    return answered.value

                first = page.goto(served.url + "/memory", wait_until="load")
                assert first is not None and first.status == 200, getattr(first, "status", None)
                assert page.locator(f'form[action="{EXCHANGE}"]').count() == 1, "beyond loopback, not the form"
                assert not [c for c in context.cookies() if c["name"] == COOKIE]

                wrong = submit("not-the-token")
                assert wrong.status == 401 and page.locator("#token").count() == 1, wrong.status
                assert server.NOT_THE_TOKEN in page.inner_text("body")
                assert not [c for c in context.cookies() if c["name"] == COOKIE], "a wrong token earned a session"

                right = submit(TOKEN)
                assert right.status == 303 and right.headers.get("location") == "/memory", (
                    right.status, right.headers, posts)
                assert page.url == served.url + "/memory" and page.locator(f'form[action="{EXCHANGE}"]').count() == 0
                assert wait_ready(page, PAGES["frontend/nexus_memory.html"]["ready"]), "the memory page's script"
                # The third delta check's should-fix 6: its ready check holds on any page without #loading, so the
                # page is held to its own element, and a read the page itself makes answers with the session.
                assert page.locator("#canvas").count() == 1, "not the console's memory page"
                assert page.evaluate("fetch('/events/recent').then(r => r.status)") == 200, "the session reads nothing"
                cookies = [c for c in context.cookies() if c["name"] == COOKIE]
                assert len(cookies) == 1 and cookies[0]["value"] != TOKEN, cookies
                assert (cookies[0]["httpOnly"], cookies[0]["secure"], cookies[0]["sameSite"]) == (True, True, "Strict"), \
                    cookies
                assert len(posts) == 2 and {h.get("origin") for h in posts} == {served.url}, posts
                assert page.evaluate("window.__sentinel_csp || []") == []

                # The session is SameSite=Strict (the first delta check's must-fix 4): a link from another site
                # arrives with no cookie, so it is the form again while the browser holds the session; the address
                # typed (a navigation the browser starts) opens the console.
                other = Served(_another_site(served.url + "/memory"))
                try:
                    page.goto(other.url.replace("127.0.0.1", "localhost") + "/", wait_until="load")
                    page.click("#to-the-console")
                    page.wait_for_load_state("load")
                    assert page.url == served.url + "/memory", page.url
                    assert page.locator(f'form[action="{EXCHANGE}"]').count() == 1, "a link from another site opened it"
                    assert [c for c in context.cookies() if c["name"] == COOKIE], "the browser dropped the session"
                    typed = page.goto(served.url + "/memory", wait_until="load")
                    assert typed is not None and typed.status == 200, getattr(typed, "status", None)
                    assert page.locator(f'form[action="{EXCHANGE}"]').count() == 0, "the typed address is the form"
                    assert page.locator("#canvas").count() == 1, "the typed address is not the console's page"
                    assert page.evaluate("fetch('/events/recent').then(r => r.status)") == 200, \
                        "the typed address's page reads nothing with the session"
                finally:
                    other.stop()
            finally:
                browser.close()
    finally:
        served.stop()


def _another_site(target: str):
    """A page on another site (served at `localhost`, the console at `127.0.0.1`) with one link to the console."""
    from starlette.applications import Starlette
    from starlette.responses import HTMLResponse
    from starlette.routing import Route

    async def home(request):
        return HTMLResponse(f'<!doctype html><a id="to-the-console" href="{html.escape(target)}">the console</a>')
    return Starlette(routes=[Route("/", home)])
