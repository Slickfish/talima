"""CM-4 (run/specs/CM-4.md, B-61) — a review says what it judges: the whole answer, or one claim it used.

WHAT IS HELD
    V1  An answer judged wrong, with the claim it used judged right, moves nothing down, under a policy that lets both classes
        move: the answer's act has no row in the recalibrations, and the claim's has one, up.
    V2  The verdict on an answer is one sealed act. It is the record's review, and the ledger per unit counts it; it labels no
        claim, and `cl_label_count.py` tells the two apart. The ledger of labels agrees with its acts.
    V3  What was never such an act is refused by name and recorded nowhere: another `about`, one beside claims, one that says a
        claim was replaced, one with a size, one on a record that is not here or to which no answer came.
    V4  Unconfirmed, it is refused and recorded, as every act is.
    V5  An answer that was given no source can be judged. Before, it could not be.
    V6  A review as v1.4.0 makes it, a record and no `about`, does what it did: the same response, a label for each claim the
        answer used, and the record's review; and the record says which kind of review it had. The event's hash is the base's.
    V7  With outcome-steered association on, the verdict on an answer moves no edge.
    V8  An answer leaves the queue when it is judged, and not when only a claim of it was.
    V9  A claim's label resolves the confidence stated of that claim in that answer; the answer's verdict resolves none.
"""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from tests import _proc
from tests._tracked import REPO
from tests.fixtures import cl_rig
from tests.test_ui1_traces import claim, did_search, found, write

POLICY = {"version": "both-may-move", "max_delta": 0.05, "cumulative_max": 0.2, "movable_classes": ["asserted", "external"], "reason": "a test's", "confirmed": True}


@pytest.fixture()
def live(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    with cl_rig.session(tmp_path, stub=cl_rig.Stub()) as session:
        yield session


def judge(live, status: int = 200, *, direction: str = "contradicting", references: dict, **more) -> dict:
    got = live.client.post("/outcome/confirm", headers=live.bearer, json={
        "event_type": "review", "decision": "wrong", "direction": direction, "references": references, "confirmed": True, **more})
    assert got.status_code == status, got.text
    return got.json()


def of_answer(record) -> dict:
    return {"lineage_id": record.lineage_id, "about": "answer"}


def rows(live, sql: str, *given) -> list:
    return [tuple(r) for r in live.services.store.conn.execute(sql, given).fetchall()]


def acts(live) -> int:
    return rows(live, "SELECT COUNT(*) FROM outcome_events")[0][0]


def page_of(live, record) -> dict:
    return live.client.get(f"/lineage/{record.lineage_id}", headers=live.bearer).json()


def labels(live) -> list:
    from backend.learn import labels as ledger
    return [(l.claim_id, l.label, l.via) for l in ledger.labels(live.services.store.conn) if l.kind == ledger.OUTCOME]


def test_v1_an_answer_judged_wrong_and_its_claim_right_moves_nothing_down(live):
    assert live.client.post("/governance/envelope/confirm", headers=live.bearer, json=POLICY).status_code == 200
    a, b = claim(live, "hobbern yard"), claim(live, "quillon lamp", source="wikidata")
    record = write(live, claims=[(a, 0.9, True), (b, 0.9, True)])
    said = judge(live, references=of_answer(record))
    assert (said["applied"], said["refused"]) == ([], []) and rows(live, "SELECT COUNT(*) FROM recalibration_events") == [(0,)]
    label = judge(live, direction="confirming", references={"belief_ids": [a], "lineage_id": record.lineage_id}, magnitude=0.05)
    assert [(m["belief_id"], m["delta"]) for m in label["applied"]] == [(a, pytest.approx(0.05))]
    moved = live.services.store.adjustments()
    assert moved.get(a) == pytest.approx(0.05) and b not in moved, "and nothing went down"


def test_v2_the_verdict_on_an_answer_is_sealed_and_counted_and_labels_no_claim(live, tmp_path):
    a = claim(live, "hobbern yard")
    record = write(live, claims=[(a, 0.9, True)], work_unit_id="case-7")
    said = judge(live, references=of_answer(record))
    assert said["resolution"] == "the answer: no claim is labelled or moved" and said["calibration_resolved"] == 0
    assert labels(live) == [], "it says nothing of the claim"
    judge(live, direction="confirming", references={"belief_ids": [a], "lineage_id": record.lineage_id})
    assert labels(live) == [(a, "confirmed", "claim")]
    from backend.learn import labels as ledger
    assert ledger.verify_labels(live.services.store.conn)["problems"] == []
    assert page_of(live, record)["review"] == {"state": "wrong", "n": 1, "at": page_of(live, record)["review"]["at"], "about": "answer"}
    units = live.client.get("/work-units/ledger", headers=live.bearer).json()["units"]
    assert next(u for u in units if u["work_unit_id"] == "case-7")["reviews"]["wrong"] == 1
    assert live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).status_code == 200
    assert all(block is not None for (block,) in rows(live, "SELECT sealed_block FROM outcome_events"))
    assert live.client.get("/governance/verify", headers=live.bearer).json()["verdict"] == "intact"


@pytest.mark.sqlite_only("the script opens the SQLite file")
def test_v2_the_count_of_labels_tells_the_two_apart(live, tmp_path):
    a = claim(live, "hobbern yard")
    record = write(live, claims=[(a, 0.9, True)])
    judge(live, references=of_answer(record))
    judge(live, direction="neutral", references=of_answer(record))
    judge(live, direction="confirming", references={"belief_ids": [a], "lineage_id": record.lineage_id})
    out = _proc.run([sys.executable, str(REPO / "scripts" / "cl_label_count.py"), "--db", str(tmp_path / "kb.db")], cwd=REPO, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=120).stdout
    assert "verdicts on whole answers: 0 right, 1 wrong, 1 not sure. They label no claim" in out, out
    assert "refuted 0;" in out and "outcome labels 1 (outcome events accepted: confirming 1, contradicting 0, neutral 0" in out, out
    assert "the ledger agrees with the acts" in out, out


def test_v5_a_verdict_that_carries_a_claim_is_named(live):
    """The ledger's own check: an act on the whole answer has no row for a claim, whatever wrote it."""
    from backend.learn import labels as ledger
    a, conn = claim(live, "hobbern yard"), live.services.store.conn
    record = write(live, claims=[(a, 0.9, True)])
    verdict = judge(live, references=of_answer(record))["event_id"]
    label = judge(live, references={"belief_ids": [a], "lineage_id": record.lineage_id})["event_id"]
    assert ledger.verify_labels(conn)["problems"] == []
    conn.execute("UPDATE recalibration_events SET outcome_ref = ? WHERE outcome_ref = ?", (verdict, label))
    conn.commit()
    assert {(p["problem"], p["act_id"], p.get("claim_id")) for p in ledger.verify_labels(conn)["problems"]} == {
        ("claim_not_named_by_act", verdict, a), ("act_without_claims", label, None)}


@pytest.mark.parametrize("change, error", [
    ({"about": "everything"}, "unknown_about"), ({"about": "answer", "belief_ids": [1]}, "answer_names_no_claim"), ({"lineage_id": "nobody's"}, "no_such_record"),
    ({"lineage_id": ""}, "no_such_record")])
def test_v3_what_was_never_such_an_act_is_refused_by_name(live, change, error):
    record = write(live, claims=[(claim(live, "hobbern yard"), 0.9, True)])
    before = acts(live)
    assert judge(live, status=422, references={**of_answer(record), **change})["error"] == error
    assert acts(live) == before, "a request that was never valid is recorded nowhere"


@pytest.mark.parametrize("more, error", [({"magnitude": 0.05}, "answer_has_no_magnitude"), ({"notes": "superseded_by: grid nine"}, "answer_names_no_claim")])
def test_v3_a_verdict_on_an_answer_has_no_size_and_replaces_no_claim(live, more, error):
    record = write(live, claims=[(claim(live, "hobbern yard"), 0.9, True)])
    assert judge(live, status=422, references=of_answer(record), **more)["error"] == error and acts(live) == 0


@pytest.mark.parametrize("status, judged", [("200", True), ("529", False), (None, True)], ids=["answered", "refused by the model's server", "not known"])
def test_v3_an_exchange_is_judged_where_an_answer_came(live, status, judged):
    record = write(live, claims=[(claim(live, "hobbern yard"), 0.9, True)], record_scope="intercepted")
    did_search(live, record, "requested" if status is None else "completed", status, kind="model_exchange")
    if judged:
        judge(live, references=of_answer(record))
        assert page_of(live, record)["review"]["state"] == "wrong"
    else:
        assert judge(live, status=422, references=of_answer(record))["error"] == "no_answer" and acts(live) == 0


@pytest.mark.parametrize("kind", ["an empty answer", "a server's error", "disposed of"])
def test_v3_there_must_be_an_answer(live, kind):
    from tests.test_cm0_small_things import said_by_ollama
    from tests.test_uf1_answers import NOBODY
    a = claim(live, "hobbern yard")
    more = {"an empty answer": {"response_text": ""},
            "a server's error": {"model_id": "vemplic:9b", "response_text": said_by_ollama(404, "vemplic:9b")}}.get(kind, {})
    record = write(live, claims=[(a, 0.9, True)], **more)
    if kind == "disposed of":
        assert live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).status_code == 200
        live.services.lineage.tombstone(record.lineage_id, chain=live.services.archive_chain, actor=NOBODY, reason="asked to")
    before = acts(live)
    assert judge(live, status=422, references=of_answer(record))["error"] == "no_answer" and acts(live) == before


def test_v4_unconfirmed_it_is_refused_and_recorded(live):
    record = write(live, claims=[(claim(live, "hobbern yard"), 0.9, True)])
    assert judge(live, status=422, references=of_answer(record), confirmed=False)["recorded"] is True
    assert [(accepted, json.loads(refs)) for accepted, refs in rows(live, "SELECT accepted, references_json FROM outcome_events")] == [(0, of_answer(record))]
    assert page_of(live, record)["review"]["state"] == "none"


def test_v5_an_answer_that_was_given_no_source_can_be_judged(live):
    record = write(live)
    assert judge(live, status=422, references={"lineage_id": record.lineage_id})["error"] == "no_beliefs_resolved", "as before, by the old act"
    judge(live, references=of_answer(record))
    assert page_of(live, record)["review"]["state"] == "wrong"


def test_v6_a_review_as_1_4_0_makes_it_does_what_it_did(live):
    a, b, c = claim(live, "hobbern yard"), claim(live, "quillon lamp"), claim(live, "vemplic mast")
    record = write(live, claims=[(a, 0.9, True), (b, 0.9, False), (c, 0.9, None)])
    said = judge(live, references={"lineage_id": record.lineage_id}, magnitude=0.0)
    assert said["resolution"] == "lineage_id -> 2 cited belief(s)" and [r["belief_id"] for r in said["refused"]] == [a, c]
    assert set(said) == {"event_id", "resolution", "envelope", "applied", "refused", "calibration_resolved", "calibration_note"}
    assert labels(live) == [(a, "refuted", "record"), (c, "refuted", "record")]
    review = page_of(live, record)["review"]
    assert (review["state"], review["about"]) == ("wrong", "answer and claims")
    judge(live, direction="confirming", references=of_answer(record))
    assert (page_of(live, record)["review"]["state"], page_of(live, record)["review"]["about"]) == ("right", "answer"), "and the latest counts, of either kind"


def test_v6_an_events_hash_is_the_bases(live, monkeypatch):
    """Computed on the code before CM-4 and held as a literal: a key in `references` is inside a hash that every event had."""
    from backend.kb import recalibration
    from backend.kb.recalibration import Actor
    with monkeypatch.context() as here:             # undone in here: after `live` it would put the rig's clock back into the process
        here.setattr(recalibration.time, "time", lambda: 1_800_000_000.0)
        here.setattr(recalibration.uuid, "uuid4", lambda: "00000000-0000-4000-8000-000000000001")
        ev = live.services.recalibration.record_outcome(event_type="review", decision="wrong", direction="contradicting", references={"lineage_id": "a-record"},
                                                        actor=Actor(id="operator"), workflow_ref="", notes="")
    assert ev.record_hash == PINNED


PINNED = "806d32afd8484b461956d243f5e8a26b76dc6eb2726eb411bee769ab6caef86f"


def test_v7_with_outcome_steered_association_on_no_edge_moves(live, monkeypatch):
    monkeypatch.setenv("NEXUS_ASSOCIATION_OUTCOMES", "on")
    asked = []
    real = live.services.association.move
    monkeypatch.setattr(live.services.association, "move", lambda **more: asked.append(more) or real(**more))
    record = write(live, claims=[(claim(live, "hobbern yard"), 0.9, True)])
    assert "association" not in judge(live, references=of_answer(record)) and asked == []
    assert "association" in judge(live, references={"lineage_id": record.lineage_id}) and len(asked) == 1, "non-vacuity: the old act asks it"


def test_v8_an_answer_leaves_the_queue_when_it_is_judged(live):
    a = claim(live, "hobbern yard")
    first, second = write(live, claims=[(a, 0.9, True)]), write(live, claims=[(a, 0.9, True)])
    waits = lambda: found(live, review="awaiting", order="oldest")                                         # noqa: E731
    judge(live, direction="confirming", references={"belief_ids": [a], "lineage_id": first.lineage_id})
    assert waits() == [first.lineage_id, second.lineage_id], "a claim of it was judged, and the answer was not"
    judge(live, references=of_answer(first))
    assert waits() == [second.lineage_id]


def test_v9_a_claims_label_resolves_the_confidence_stated_of_it_and_the_answers_none(live):
    from backend.eval import calibration_log
    a, b = claim(live, "hobbern yard"), claim(live, "quillon lamp")
    record = write(live, claims=[(a, 0.9, True), (b, 0.9, True)])
    for one in (a, b):
        calibration_log.log_confidence("triple", 0.8, belief_id=one, context={"lineage_id": record.lineage_id})
    assert judge(live, references=of_answer(record))["calibration_resolved"] == 0
    assert judge(live, direction="confirming", references={"belief_ids": [a], "lineage_id": record.lineage_id})["calibration_resolved"] == 1
