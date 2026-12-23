"""CL-2: the question card, in a real browser against a real server (run/specs/CL-2.md, S4).

The whole path, with nothing reconstructed: the idle cycle of the served process queues its questions; the next
turn sent from the page bridges them; the page draws a card for each; a click posts to the real route; the store
is read afterwards.

WHAT IS HELD
    A card is drawn for every question queued, with the claim, how many answers rest on it and what is known.
    Sentinel (Law 3): with the questions queued, bridged and drawn, no outcome has been recorded.
    Each of the three buttons posts exactly the body the offer carried for that answer, to the outcome route, and
        the store then holds what that answer means: `right` a confirmation by claim, `wrong` a refutation,
        `not sure` an accepted act that labels nothing and is remembered as an answer.
    Dismiss removes the card and sends nothing.
    The page throws nothing.
SKIPPED where Playwright is not installed, by name (tests/test_provenance_in_a_real_browser.py says why).
"""
from __future__ import annotations

import json
import os
import socket
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

pytest.importorskip(
    "playwright.sync_api",
    reason="playwright is not installed — `pip install playwright` to run the real-browser question card")

from backend.kb.granularity import Granularity          # noqa: E402
from backend.learn import labels as ledger              # noqa: E402
from backend.learn import questions                     # noqa: E402
from backend.server import create_app, create_services  # noqa: E402

TOKEN = "browser-question-token"
CLAIMS = (("amber anchor", "weekly inspection", 4), ("brisk bridge", "load testing", 3),
          ("calm candle", "trimmed wick", 2), ("dusty delta", "dredging", 1))


def _chromium_path() -> "str | None":
    root = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "/opt/pw-browsers"))
    for candidate in sorted(root.glob("chromium-*/chrome-linux/chrome"), reverse=True):
        return str(candidate)
    return None


class _Answering:
    async def stream_chat(self, model, messages, num_ctx=8192):
        for chunk in ("Nothing ", "to add."):
            yield chunk

    async def get_embedding(self, text): return [0.0] * 768
    async def list_models(self): return []
    async def health(self): return False


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def served():
    import uvicorn
    saved = {name: os.environ.get(name) for name in ("NEXUS_API_TOKEN", questions.SETTING)}
    os.environ["NEXUS_API_TOKEN"] = TOKEN
    os.environ[questions.SETTING] = "on"
    tmp = Path(tempfile.mkdtemp())
    svc = create_services(kb_db_path=tmp / "kb.db", chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                          archive_db_path=tmp / "a.db", snapshots_dir=tmp / "snap", provider=_Answering())
    ids = {}
    for subject, obj, records in CLAIMS:
        ids[subject] = svc.store.add(subject=subject, relation="requires", object=obj, weight=0.6, tier=2,
                                     granularity=Granularity.TOPIC, source="extraction")
        for _ in range(records):
            svc.lineage.record_turn(query="what is known?", contradictions=[], model_id="rig",
                                    response_text="an answer", prompt_prefix="p",
                                    injected=[{"belief_id": ids[subject], "weight_at_injection": 0.6,
                                               "tier_at_injection": 2, "cited": True}])
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(svc), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "the test server never came up"
    try:
        yield {"url": f"http://127.0.0.1:{port}", "svc": svc, "ids": ids}
    finally:
        server.should_exit = True
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


@pytest.fixture(scope="module")
def page(served):
    from playwright.sync_api import sync_playwright
    exe = _chromium_path()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**({"executable_path": exe} if exe else {}))
        pg = browser.new_page()
        pg.errors, pg.posted = [], []                    # type: ignore[attr-defined]
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.on("request", lambda r: pg.posted.append((r.url, r.post_data_json))
              if r.method == "POST" and urllib.parse.urlsplit(r.url).path == questions.ENDPOINT else None)
        pg.goto(served["url"] + "/legacy", wait_until="load")   # Amendment 14: the console CL-2 drew in
        yield pg
        browser.close()


def outcomes(svc) -> list:
    return [(r[0], int(r[1])) for r in svc.store.conn.execute(
        "SELECT direction, accepted FROM outcome_events ORDER BY ts").fetchall()]


def test_the_cycle_queues_the_turn_bridges_and_the_page_draws_a_card_for_each_question(served, page):
    svc, ids = served["svc"], served["ids"]
    req = urllib.request.Request(served["url"] + "/kairos/cycle?force_snapshot=false", method="POST",
                                 headers={"Authorization": f"Bearer {TOKEN}"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        cycle = json.loads(resp.read().decode("utf-8"))
    # The served process runs its own idle cycles (the lifespan's daemon), and its first may have asked already:
    # then this one finds the four within the window and asks nothing. Either way they are asked exactly once.
    assert cycle["label_questions"] in (0, 4) and cycle["label_questions_error"] == ""
    queued = [dict(p) for p in svc.pending_alerts if p.get("type") == "label_question"]
    assert [p["belief_id"] for p in queued] == [ids[s] for s, _o, _n in CLAIMS], "once each, most rested on first"
    served["offers"] = {p["belief_id"]: p for p in queued}

    page.fill("#msg-input", "hello")
    page.click("#send")
    page.wait_for_function("() => document.querySelectorAll('#chat-log .label-question').length === 4",
                           timeout=20_000)
    drawn = page.evaluate("""() => [...document.querySelectorAll('#chat-log .label-question')].map(c => ({
        id: c.dataset.beliefId, claim: c.querySelector('.label-claim').textContent,
        rests: c.querySelector('.label-rests').textContent, known: c.querySelector('.label-evidence').textContent,
        buttons: [...c.querySelectorAll('button')].map(b => b.dataset.answer)}))""")
    assert [d["id"] for d in drawn] == [str(ids[s]) for s, _o, _n in CLAIMS]
    assert drawn[0]["claim"] == "amber anchor | requires | weekly inspection"
    assert drawn[0]["rests"].startswith("4 answers rest on it") and drawn[3]["rests"].startswith("1 answer rests on it")
    assert "never checked" in drawn[0]["known"]
    assert all(d["buttons"] == ["right", "wrong", "not_sure", "dismiss"] for d in drawn)
    assert outcomes(svc) == [] and page.posted == [], "queued, bridged and drawn: nothing recorded, nothing sent"
    assert page.errors == [], page.errors


@pytest.mark.parametrize("subject, answer, said", [("amber anchor", "right", "recorded: right"),
                                                   ("brisk bridge", "wrong", "recorded: wrong"),
                                                   ("calm candle", "not_sure", "recorded: not sure")])
def test_a_click_posts_the_body_the_offer_carried_and_the_store_holds_what_it_means(served, page, subject, answer,
                                                                                     said):
    svc, claim = served["svc"], served["ids"][subject]
    offer = served["offers"][claim]
    before, sent = len(outcomes(svc)), len(page.posted)
    card = f"#chat-log .label-question[data-belief-id='{claim}']"
    page.click(f"{card} button[data-answer='{answer}']")
    page.wait_for_selector(f"{card} .label-result", timeout=15_000)
    assert said in page.inner_text(card)
    assert len(page.posted) == sent + 1 and page.posted[-1][1] == offer["answers"][answer], "the offer's own body"
    assert len(outcomes(svc)) == before + 1 and outcomes(svc)[-1] == (offer["answers"][answer]["direction"], 1)
    mine = [(l.label, l.via) for l in ledger.labels(svc.store.conn, claim_ids=[claim])]
    assert mine == {"right": [(ledger.CONFIRMED, ledger.BY_CLAIM)], "wrong": [(ledger.REFUTED, ledger.BY_CLAIM)],
                    "not_sure": []}[answer]
    assert claim in ledger.asked_since(svc.store.conn, 0.0), "answered, whatever the answer"
    assert page.errors == [], page.errors


def test_an_answer_the_route_refuses_is_shown_as_not_recorded(served, page):
    """A card for a claim that is not in the store (a payload from elsewhere, or a claim gone since): the route
    answers 422 by name, and the card says so; it never prints a success it did not get."""
    svc = served["svc"]
    ghost = {**questions.answers(987654)["right"]}
    offer = {"type": "label_question", "action": "proposed", "domain": "kb", "endpoint": "/outcome/confirm",
             "belief_id": 987654, "subject": "nobody", "relation": "requires", "object": "nothing",
             "source": "extraction", "rests_on": 1, "evidence": {"state": "never checked", "confidence": None},
             "order": "ranked", "answers": questions.answers(987654)}
    before = len(outcomes(svc))
    page.evaluate("d => handleFrame('event: kb_pressure_alert\\ndata: ' + JSON.stringify(d), "
                  "document.createElement('div'))", offer)
    card = "#chat-log .label-question[data-belief-id='987654']"
    page.click(f"{card} button[data-answer='right']")
    page.wait_for_selector(f"{card} .label-result", timeout=15_000)
    text = page.inner_text(card)
    assert "not recorded" in text and "no_beliefs_resolved" in text and "✓" not in text
    assert page.posted[-1][1] == ghost
    assert [o for o in outcomes(svc)[before:] if o[1] == 1] == [], "the route recorded a refusal, and no accepted act"
    page.click(f"{card} button")                 # the one button left: dismiss
    assert page.errors == [], page.errors


def test_dismiss_removes_the_card_and_sends_nothing(served, page):
    svc, claim = served["svc"], served["ids"]["dusty delta"]
    before, sent = len(outcomes(svc)), len(page.posted)
    card = f"#chat-log .label-question[data-belief-id='{claim}']"
    page.click(f"{card} button[data-answer='dismiss']")
    page.wait_for_function(f"() => !document.querySelector(\"{card}\")", timeout=5_000)
    assert len(outcomes(svc)) == before and len(page.posted) == sent
    assert [o for o in outcomes(svc) if o[1] == 1] == [("confirming", 1), ("contradicting", 1), ("neutral", 1)]
    assert claim not in ledger.asked_since(svc.store.conn, 0.0)
    assert page.errors == [], page.errors
