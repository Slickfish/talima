"""CM-0 (run/specs/CM-0.md): the three pins, the icon, the review queue's faults, and an answer that never came.

WHAT IS HELD
    P   requirements.txt pins langgraph, langgraph-sdk and langsmith, each at a release from which none requires orjson or
        holds another under one that does not. Witnesses: a floor in place of a pin, a missing line, and an older release
        of each, named.
    I   `/favicon.ico` answers NEXUS's own icon to anybody, and the console's new page names it. That `/legacy` and
        `/memory` did not change is tests/test_ui_base_pins.py's.
    Q1  A question about a claim that somebody answered while its card waited, or whose claim was archived, is not put in
        Ask; the others are.
    Q2  A record none of whose claims the store holds waits for no review.
    A1  What a disposed record no longer says is not said for it: its door, on the four routes that name one and in the list
        of the records of one door; and how its accountable identity was established, in a claim's recall.
    A2  A kept copy of a type that cannot be decompressed is said to be unreadable, and ends no route in an error.
    A3  An error of Ollama's that was taken for the answer before 1.3.0 is told as one, with the text whose hash the record
        holds, on the record's two routes, and the record waits for no review. Expected: the text the provider itself gave
        (tests/test_server_error_claims.py, E3, holds that it is), hashed here. The list counts no source of it as used.
WHAT IS NOT HELD
    What the page says of A3: tests/test_cm0_screens.py. That an environment made from requirements.txt passes the orjson
    guard: run once and recorded (RUN_LOG.md), and the release's own audit reads the image.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re

import pytest
from fastapi.testclient import TestClient
from packaging.requirements import Requirement
from packaging.version import Version

from tests._tracked import REPO
from tests.fixtures import cl_rig
from tests.test_ui1_request import _chat
from tests.test_ui1_traces import claim, found, search, write
from tests.test_uf1_answers import NOBODY, answer, questions

# The first release of each that neither requires orjson nor holds another of the three under one that does not: what the
# operator's gate showed (OJ-B17), and OJ5's docstring for the two.
FROM = {"langgraph": "1.3.0", "langgraph-sdk": "0.4.16", "langsmith": "0.16.11"}
MODEL = "vemplic-coder:9b"


@pytest.fixture()
def live(tmp_path):
    with cl_rig.session(tmp_path, stub=cl_rig.Stub()) as session:
        yield session


# ---------------------------------------------------------------- P

def unpinned(text: str) -> list:
    """What is wrong with how these requirements hold the three."""
    held = [Requirement(line) for line in (row.split("#")[0].strip() for row in text.splitlines()) if line]
    wrong = []
    for name, first in FROM.items():
        pins = [[(s.operator, s.version) for s in r.specifier] for r in held if r.name.lower().replace("_", "-") == name]
        if len(pins) != 1 or len(pins[0]) != 1 or pins[0][0][0] != "==":
            wrong.append(f"{name} is not pinned")
        elif Version(pins[0][0][1]) < Version(first):
            wrong.append(f"{name} is older than {first}")
    return wrong


def test_p_the_three_are_pinned_together():
    assert unpinned((REPO / "requirements.txt").read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("text, named", [
    ("langgraph>=1.3.6\nlanggraph-sdk==0.4.17\nlangsmith==0.18.3", "langgraph is not pinned"),
    ("langgraph==1.3.6\nlangsmith==0.18.3", "langgraph-sdk is not pinned"),
    ("langgraph==1.2.0\nlanggraph-sdk==0.4.17\nlangsmith==0.18.3", "langgraph is older than 1.3.0"),
    ("langgraph==1.3.6\nlanggraph_sdk==0.3.15\nlangsmith==0.18.3", "langgraph-sdk is older than 0.4.16"),
    ("langgraph==1.3.6\nlanggraph-sdk==0.4.17\nlangsmith==0.16.10  # as it was", "langsmith is older than 0.16.11"),
])
def test_p_witness_each_other_way_to_hold_them_is_named(text, named):
    assert unpinned(text) == [named]


# ---------------------------------------------------------------- I

def test_i_the_icon_is_nexus_own_and_answers_anybody(live):
    ours = (REPO / "backend" / "mcp" / "bundle" / "icon.png").read_bytes()
    got = live.client.get("/favicon.ico", headers={"Authorization": ""})
    assert (got.status_code, got.headers["content-type"], got.content) == (200, "image/png", ours)
    at_this_machine = TestClient(live.client.app, base_url="http://localhost", client=("127.0.0.1", 50000))
    assert re.findall(r'<link rel="icon" type="([^"]+)" href="([^"]+)">', at_this_machine.get("/").text) == [("image/png", "/favicon.ico")]


# ---------------------------------------------------------------- Q1, Q2

def put_in_ask(live) -> list:
    """The claims the next turn's cards ask about."""
    resp = live.client.post("/chat", headers=live.bearer, json={"message": "zzzz qqqq?"})
    assert resp.status_code == 200, resp.text
    return [data["belief_id"] for event, data in cl_rig._frames(resp)
            if event == "kb_pressure_alert" and data.get("type") == "label_question"]


def three_waiting(live, monkeypatch) -> list:
    _chat(live, "what does interval training improve?")
    monkeypatch.setenv("NEXUS_LABEL_QUESTIONS", "on")
    monkeypatch.setenv("NEXUS_LABEL_QUESTIONS_PER_DAY", "3")
    asyncio.run(live.services.kairos.run_one_cycle(force_snapshot=False))
    waiting = [p["belief_id"] for p in live.services.pending_alerts if p.get("type") == "label_question"]
    assert len(waiting) == 3, "non-vacuity: three cards wait"
    return waiting


def test_q1_a_question_answered_while_its_card_waited_is_not_put_again(live, monkeypatch):
    first, second, third = three_waiting(live, monkeypatch)
    said = {q["belief_id"]: q["answers"] for q in questions(live)["questions"]}
    assert live.client.post("/outcome/confirm", headers=live.bearer, json=said[second]["not_sure"]).status_code == 200
    live.services.pending_alerts.append({"event": "kb_pressure_alert", "type": "gap", "belief_id": second, "action": "x"})
    assert put_in_ask(live) == [first, third], "the one somebody answered is left out, and only it"
    assert live.services.pending_alerts == [], "and it does not wait any longer"


def test_q1_a_question_whose_claim_was_archived_while_its_card_waited_is_not_put(live, monkeypatch):
    first, second, third = three_waiting(live, monkeypatch)
    live.services.store.archive_ids([first], reason="asked to")
    assert put_in_ask(live) == [second, third]


def test_q2_a_record_whose_claims_the_store_does_not_hold_waits_for_no_review(live):
    here = claim(live, "hobbern yard")
    gone = max(t.id for t in live.services.store.all()) + 1000
    kept = write(live, claims=[(here, 0.9, True)])
    write(live, claims=[(gone, 0.9, True)])
    both = write(live, claims=[(gone, 0.9, True), (here, 0.9, True)])
    write(live, claims=[(gone, 0.9, True), (here, 0.9, False)])
    assert found(live, review="awaiting", order="oldest") == [kept.lineage_id, both.lineage_id], "what the outcome route counts"


# ---------------------------------------------------------------- A1, A2

def read(live, path: str) -> dict:
    resp = live.client.get(path, headers=live.bearer)
    assert resp.status_code == 200, (path, resp.text[:300])
    return resp.json()


@pytest.mark.parametrize("door", ["mcp_block", "intercepted", None])
def test_a1_a_disposed_records_door_is_not_known_and_none_is_said(live, door):
    record = write(live, answer_text="It is so.", response_text="It is so.", **({"record_scope": door} if door else {}))
    path = f"/lineage/{record.lineage_id}"
    before = [read(live, path)["record_scope"], read(live, f"{path}/request")["record_scope"], read(live, f"{path}/answer")["record_scope"]]
    assert before == [door or "full_turn"] * 3, "while it says one"
    assert live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).status_code == 200
    live.services.lineage.tombstone(record.lineage_id, chain=live.services.archive_chain, actor=NOBODY, reason="asked to")
    whole, words = read(live, path), read(live, f"{path}/answer")
    row = next(r for r in search(live).json()["records"] if r["lineage_id"] == record.lineage_id)
    recent = next(r for r in read(live, "/lineage/recent")["records"] if r["lineage_id"] == record.lineage_id)
    assert [x["record_scope"] for x in (whole, whole["scope_declaration"], read(live, f"{path}/request"), words, row, recent)] == [None] * 6
    assert whole["scope_declaration"]["violations"] is None, "nothing was looked at, and not that nothing was found"
    assert (words["hash"], words["hash_of"], words["reason"]) == (None, None, "disposed")


def test_a1_a_disposed_record_is_in_no_doors_list_and_its_identity_is_not_called_asserted(live):
    a = claim(live, "hobbern yard")
    records = [write(live, claims=[(a, 0.9, True)], accountable_identity="op@example.test", identity_mechanism="proxy", **door)
               for door in ({"record_scope": "intercepted"}, {})]
    assert live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).status_code == 200
    gone, stays = records
    label = lambda: {r["lineage_id"]: r["identity_label"] for r in read(live, f"/belief/{a}/recall")["records"]}       # noqa: E731
    assert label() == {gone.lineage_id: "proxy", stays.lineage_id: "proxy"} and found(live, record_scope="intercepted") == [gone.lineage_id]
    live.services.lineage.tombstone(gone.lineage_id, chain=live.services.archive_chain, actor=NOBODY, reason="asked to")
    assert label() == {gone.lineage_id: None, stays.lineage_id: "proxy"}
    assert found(live, record_scope="full_turn") == [stays.lineage_id] and found(live, record_scope="intercepted") == []
    assert set(found(live)) == {gone.lineage_id, stays.lineage_id}, "asked for no door, it is there"


def test_a2_a_kept_request_that_is_no_bytes_ends_no_route_in_an_error(live):
    first = write(live, answer_text="It is so.", response_text="It is so.")
    second = write(live, question="and now?", answer_text="Yes.", response_text="Yes.")
    conn = live.services.lineage.conn
    conn.execute("UPDATE request_bodies SET body = 'told as text' WHERE request_hash = ?", (second.request_hash,))
    conn.commit()
    assert read(live, f"/lineage/{first.lineage_id}/answer")["reason"] == "not_kept", "a later request that cannot be read is passed over"
    asked = read(live, f"/lineage/{second.lineage_id}/request")
    assert (asked["kept"], asked["verified"], asked["raw"]) == (True, False, None) and "does not decompress" in asked["why"]
    assert search(live, q="and now").status_code == 200


# ---------------------------------------------------------------- A3

def said_by_ollama(status: int, model: str) -> str:
    """The text that was taken for the answer, written out here."""
    error = (f"Model not found in Ollama: '{model}'. Fix: ollama pull {model}" if status == 404
             else f"Ollama error {status} for model '{model}'")
    return json.dumps({"event": "done", "error": error, "full_response": error})


@pytest.mark.parametrize("status", [404, 500])
@pytest.mark.parametrize("apart", [True, False], ids=["the answer hashed apart", "before it was"])
def test_a3_an_error_taken_for_the_answer_is_told_as_one(live, status, apart):
    text, a = said_by_ollama(status, MODEL), claim(live, "hobbern yard")
    record = write(live, model_id=MODEL, response_text=text, claims=[(a, 0.9, False)], **({"answer_text": text} if apart else {}))
    whole, words = (read(live, f"/lineage/{record.lineage_id}{of}") for of in ("", "/answer"))
    assert whole["server_error"] == words["server_error"], "one proof, on both"
    told = words["server_error"]
    assert told["status"] == status and told["said"] == json.loads(text)["error"]
    assert hashlib.sha256(told["reply"].encode("utf-8")).hexdigest() == words["hash"], "the reader can check it"
    assert (words["kept"], words["reason"], words["words"]) == (False, "no_answer", None) and words["contract_version"] == 2


def test_a3_an_answer_and_another_models_error_are_told_as_none(live):
    a = claim(live, "hobbern yard")
    answered = write(live, model_id=MODEL, response_text="It is so.", answer_text="It is so.", claims=[(a, 0.9, True)])
    other = write(live, model_id="another:7b", response_text=said_by_ollama(404, MODEL), claims=[(a, 0.9, True)])
    client = write(live, model_id=MODEL, response_text=said_by_ollama(404, MODEL), record_scope="mcp_block", claims=[(a, 0.9, True)])
    for record in (answered, other, client):
        assert read(live, f"/lineage/{record.lineage_id}")["server_error"] is None, "only the console's own turn took one"
        assert read(live, f"/lineage/{record.lineage_id}/answer")["reason"] != "no_answer"


def test_a3_an_error_waits_for_no_review(live):
    a = claim(live, "hobbern yard")
    answered = write(live, claims=[(a, 0.9, True)])
    write(live, model_id=MODEL, response_text=said_by_ollama(503, MODEL), claims=[(a, 0.9, True)])
    assert found(live, review="awaiting", order="oldest") == [answered.lineage_id]


def test_a3_the_list_counts_no_source_of_an_error_as_used(live):
    a = claim(live, "hobbern yard")
    text = said_by_ollama(404, MODEL)
    error, answered = write(live, model_id=MODEL, response_text=text, claims=[(a, 0.9, True)]), write(live, claims=[(a, 0.9, True)])
    cited = {r["lineage_id"]: r["cited"] for r in search(live).json()["records"]}
    assert cited == {error.lineage_id: None, answered.lineage_id: 1}, "nothing used it, for nothing was answered"
