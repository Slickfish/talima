"""UI — the base's pins, captured before any UI code (Amendment 14, run/specs/UI.md; Amendment 13's economy rules: the
request-hash pins are captured on the base before any part's code, and are never saved on).

WHAT IS HELD
    U1  The request, the record and the store. The CL rig's eight turns (tests/fixtures/cl_rig.py), one by one
        through `POST /chat`, under learning `live` and `frozen`, captured on the UI base by CL's own `capture()`
        (tests/test_cl_base_pins.py): the request hashes, each record's carried fields, the store's rows by source.
        A UI part that adds a record field keeps these with the field unstated: a turn that states none is today's.
    U2  The console as the base served it, whose `/` UI-0 serves at `/legacy` (SERVED_AT). For each page (`/` and
        `/memory`), as this machine's own client is given it in token mode: the status, the body's sha256 with this
        response's nonce written `NONCE`, the number of elements carrying the nonce, the page's policy with the nonce
        written the same way, and each cookie set with its value written `VALUE`. For every tracked file under
        `frontend/vendor/`, served at `/vendor/<its path there>`: the status and the body's sha256. Every body is
        hashed with its line endings written LF: a Windows checkout writes a text file CRLF on disk
        (`.gitattributes` records it), and the server serves the disk's bytes.
    Witnesses (each plants what its pin does not name, and asserts the pin fails): a line added to the system message
        moves every request hash; a byte changed in the console page's file moves the page's hash and nothing else;
        an element added with the page's nonce moves the hash and the count, so the normalisation hides the nonce's
        value and nothing more; a vendored file changed on disk moves that file's hash and nothing else.
    Captured by `capture()` below on the base (`tests/_ui_base_pins.json` names the commit), three times under
    PYTHONHASHSEED 0, 1 and 12345: the captures agreed.
WHAT IS NOT HELD
    The page's behaviour in a browser (UI-0's own check), the token form a client beyond loopback is given, proxy
    mode's pages, and the request shapes the rig does not make (CL's P1 names them). The type a vendored file is
    served with: Python's mimetypes reads it from the platform (on Windows, the registry), so it is not the code's.
    A checkout's line endings, by the rule above.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil

import pytest
from fastapi.testclient import TestClient

from tests._tracked import REPO, tracked
from tests.fixtures import cl_rig
from tests.test_cl_base_pins import STATES, TOKEN
from tests.test_cl_base_pins import capture as chat_capture

PIN = REPO / "tests" / "_ui_base_pins.json"
PAGES = ("/", "/memory")
SERVED_AT = {"/": "/legacy", "/memory": "/memory"}   # Ruling 1: the base's `/` is served at /legacy, byte for byte
VENDOR = REPO / "frontend" / "vendor"
NONCED = re.compile(r'nonce="([A-Za-z0-9_-]{16,})"')
COOKIE_VALUE = re.compile(r"^([^=;]+)=[^;]*")
LOCAL = ("127.0.0.1", 50000)            # this machine's own client: the one the console's pages give a session to


def _sha(data: bytes) -> str:
    """The body's sha256 with its line endings written LF (the checkout's, not the code's; see U2)."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _page(response) -> dict:
    nonces = set(NONCED.findall(response.text))
    assert len(nonces) == 1, f"one nonce per response, found {len(nonces)}"
    nonce = nonces.pop()
    return {"status": response.status_code,
            "sha256": _sha(response.content.replace(nonce.encode(), b"NONCE")),
            "nonced_elements": response.text.count(f'nonce="{nonce}"'),
            "policy": response.headers["content-security-policy"].replace(nonce, "NONCE"),
            "cookies": sorted(COOKIE_VALUE.sub(r"\1=VALUE", c) for c in response.headers.get_list("set-cookie"))}


def console_capture(root, monkeypatch) -> dict:
    """The console's pages (by the base's path, read where SERVED_AT says) and vendored files, as this machine's own
    client is served them."""
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(root / "calibration.jsonl"))
    with cl_rig.session(root) as live:
        local = TestClient(live.client.app, base_url="http://localhost", client=LOCAL)
        pages = {path: _page(local.get(SERVED_AT[path])) for path in PAGES}
        vendor = {}
        for path in tracked("frontend/vendor/**"):
            rel = path.relative_to(VENDOR).as_posix()
            served = local.get(f"/vendor/{rel}")
            vendor[rel] = {"status": served.status_code, "sha256": _sha(served.content)}
    return {"pages": pages, "vendor": vendor}


def capture(root, monkeypatch) -> dict:
    """The whole base capture: U2 first, under the environment its pin runs in, then U1 under each learning state."""
    (root / "console").mkdir()
    console = console_capture(root / "console", monkeypatch)
    states = {}
    for state in STATES:
        (root / state).mkdir()
        states[state] = chat_capture(root / state, monkeypatch, state)
    return {"states": states, "console": console}


def pin() -> dict:
    return json.loads(PIN.read_text(encoding="utf-8"))


@pytest.mark.memory_as_of("1.4.0")
@pytest.mark.parametrize("state", STATES)
def test_u1_the_eight_turns_give_the_base_capture(tmp_path, monkeypatch, state):
    """The literals were captured on the base by these functions, before any UI code; a pin of unchanged behaviour
    passes on the base by construction, and its failures are the witnesses below."""
    want, got = pin()["states"][state], chat_capture(tmp_path, monkeypatch, state)
    for n, (a, e) in enumerate(zip(got["request_hashes"], want["request_hashes"]), 1):
        print(f"U1 {state} turn {n}: {a} {'==' if a == e else '!='} {e}")
    assert len(want["request_hashes"]) == len(cl_rig.QUESTIONS) == len(set(want["request_hashes"])), "eight requests"
    assert got == want


def test_u2_the_console_is_served_as_on_the_base(tmp_path, monkeypatch):
    want, got = pin()["console"], console_capture(tmp_path, monkeypatch)
    assert sorted(want["pages"]) == sorted(PAGES) and len(want["vendor"]) >= 20, "non-vacuity: both pages, every file"
    assert all(page["status"] == 200 and page["nonced_elements"] > 0 and page["cookies"]
               for page in want["pages"].values()), "non-vacuity: each page served with its nonce and its session"
    assert got == want


@pytest.mark.memory_as_of("1.4.0")
def test_u1_witness_a_planted_system_line_moves_every_hash(tmp_path, monkeypatch):
    from backend.loop import agentic_loop
    monkeypatch.setattr(agentic_loop, "STABLE_SYSTEM_PREFIX",
                        agentic_loop.STABLE_SYSTEM_PREFIX + "\nA planted extra system line.")
    want = pin()["states"]["live"]["request_hashes"]
    got = chat_capture(tmp_path, monkeypatch, "live")["request_hashes"]
    assert [n for n, (a, e) in enumerate(zip(got, want), 1) if a != e] == list(range(1, len(want) + 1))
    with pytest.raises(AssertionError):
        assert got == want


def _planted_frontend(tmp_path, monkeypatch, plant):
    """A copy of the frontend folder with `plant(folder)` applied, served in its place."""
    from backend import server
    copy = tmp_path / "frontend"
    shutil.copytree(REPO / "frontend", copy)
    plant(copy)
    monkeypatch.setattr(server, "FRONTEND", copy / "nexus_ui.html")
    (tmp_path / "served").mkdir()
    return console_capture(tmp_path / "served", monkeypatch)


def test_u2_witness_a_byte_changed_in_the_page_moves_its_hash_alone(tmp_path, monkeypatch):
    def plant(folder):
        page = folder / "nexus_ui.html"
        text = page.read_text(encoding="utf-8")
        assert "<title>" in text, "non-vacuity: the page has a title to change"
        page.write_text(text.replace("<title>", "<title>planted ", 1), encoding="utf-8")
    want, got = pin()["console"], _planted_frontend(tmp_path, monkeypatch, plant)
    assert got["pages"]["/"]["sha256"] != want["pages"]["/"]["sha256"]
    assert got["pages"]["/memory"] == want["pages"]["/memory"] and got["vendor"] == want["vendor"]
    with pytest.raises(AssertionError):
        assert got == want


def test_u2_witness_an_element_added_with_the_nonce_moves_the_hash_and_the_count(tmp_path, monkeypatch):
    def plant(folder):
        page = folder / "nexus_ui.html"
        text = page.read_text(encoding="utf-8")
        page.write_text(text.replace("</body>", "<script>window.planted = 1;</script></body>", 1), encoding="utf-8")
    want, got = pin()["console"], _planted_frontend(tmp_path, monkeypatch, plant)
    assert got["pages"]["/"]["nonced_elements"] == want["pages"]["/"]["nonced_elements"] + 1
    assert got["pages"]["/"]["sha256"] != want["pages"]["/"]["sha256"]
    with pytest.raises(AssertionError):
        assert got == want


def test_u2_witness_a_vendored_file_changed_on_disk_moves_its_hash_alone(tmp_path, monkeypatch):
    target = "fonts/fonts.css"

    def plant(folder):
        css = folder / "vendor" / "fonts" / "fonts.css"
        css.write_bytes(css.read_bytes() + b"\n/* planted */\n")
    want, got = pin()["console"], _planted_frontend(tmp_path, monkeypatch, plant)
    moved = sorted(rel for rel in want["vendor"] if got["vendor"].get(rel) != want["vendor"][rel])
    assert moved == [target], moved
    assert got["pages"] == want["pages"]
    with pytest.raises(AssertionError):
        assert got == want
