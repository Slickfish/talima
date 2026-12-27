"""UI-1 U2 and U4 (run/specs/UI-1.md): the flags of a record, what each of its sources is now, and `GET /lineage/search`,
the records to look through.

    F1   each flag is on a record made to have it, and not on its twin without it
    F2   a source's marking and grade as the record sealed them and as they are now are two facts, both shown
    F3   the list and the record give the same flags
    Q1   every filter, alone and in pairs, against a reading of the same records that shares nothing with the module
    Q2   the cursor gives each record once: ties on the instant, and records that arrive between two pages, included
    Q3   a match past what one request reads is reported as not reached, never as no match
    Q4   one level at a time, and a claim marked above the view is found by none of its words
    Q5   no person narrows, orders or counts the list, and no row names one
    Q6   an unknown value is refused by name; a question's text, or the reason there is none
    Q7   a review is the latest accepted act on the record: one refused, or about a claim, is none
    Q8   a record from before the used flag says that nobody recorded it, and never that nothing was used
    Q9   both editions of the reference name every key and every reason these answers can give
"""
from __future__ import annotations

import ast
import hashlib
import inspect
import itertools
import json
import pathlib
import re
import time
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timezone

import pytest

from backend import request_view, traces
from backend.loop.prompt_render import request_bytes_of
from backend.memory.lineage import REQUEST_ENCODING_HTTP_BODY
from tests.fixtures import cl_rig
from tests.test_ls_learning_state import FIXTURE_TURN
from tests.test_ui1_gateway_record import VERDICT

ROUTE = "/lineage/search"


@pytest.fixture()
def live(tmp_path):
    with cl_rig.session(tmp_path, stub=cl_rig.Stub()) as session:
        yield session


def after_a_tick(made):
    """What was made, once the clock has moved: on Windows it stands still for 16 ms, and two acts in one tick tie."""
    now = time.time()
    while time.time() == now:
        time.sleep(0.001)
    return made


def write(live, *, question: "str | None" = "what is held?", claims=(), injected=None, **more):
    """One record as a turn writes it, its request kept unless `question` is None: `claims` are (id, weight, cited)."""
    body = {} if question is None else {"request_body": request_bytes_of(
        [{"role": "system", "content": "P"}, {"role": "user", "content": question}])}
    if body:
        body["request_hash"] = hashlib.sha256(body["request_body"]).hexdigest()
    items = injected if injected is not None else [
        {"belief_id": b, "weight_at_injection": w, "tier_at_injection": 2, "cited": c} for b, w, c in claims]
    return after_a_tick(live.services.lineage.record_turn(
        **{**FIXTURE_TURN, "query": question or "", "injected": items, **body, **more}))


def claim(live, subject: str, source: str = "human_assertion", relation: str = "is_at", obj: str = "grid twelve", **marks) -> int:
    from backend.classification import SourceMarks
    from backend.kb.granularity import Granularity
    extra = {"marks": SourceMarks(route="test", **marks)} if marks else {}
    return live.services.store.add(subject=subject, relation=relation, object=obj, source=source, weight=0.9, tier=1,
                                   granularity=Granularity.TOPIC, **extra)


def search(live, **params):
    return live.client.get(ROUTE, headers=live.bearer, params=params)


def found(live, **params) -> list:
    resp = search(live, **{"limit": 100, **params})
    assert resp.status_code == 200, resp.text
    return [r["lineage_id"] for r in resp.json()["records"]]


def shown(live, record) -> dict:
    return live.client.get(f"/lineage/{record.lineage_id}", headers=live.bearer).json()


def flags(live, record) -> dict:
    return {f["flag"]: f for f in shown(live, record)["flags"]}


def act(live, record=None, decision="right", direction="confirming", **more) -> None:
    references = {"lineage_id": record.lineage_id} if record is not None else more.pop("references")
    resp = live.client.post("/outcome/confirm", headers=live.bearer, json={
        "event_type": "review", "decision": decision, "direction": direction, "references": references, "magnitude": 0.0,
        "confirmed": True, **more})
    assert after_a_tick(resp).status_code == 200, resp.text


# ---------------------------------------------------------------- F1

def test_f1_a_superseded_source_is_flagged_and_says_whether_it_was_since(live):
    replaced, kept = claim(live, "hobbern yard"), claim(live, "brastor gate")
    before, twin = (write(live, claims=[(b, 0.9, True)]) for b in (replaced, kept))
    assert flags(live, before) == {}
    act(live, references={"belief_ids": [replaced]}, decision="replaced", direction="contradicting",
        notes="superseded_by: a newer survey")
    after = write(live, claims=[(replaced, 0.9, True), (kept, 0.9, True)])
    assert flags(live, before)["superseded_source"] == {"flag": "superseded_source", "n": 1, "of": 1, "since": 1,
                                                        "belief_ids": [replaced]}
    assert flags(live, after)["superseded_source"] == {"flag": "superseded_source", "n": 1, "of": 2, "since": 0,
                                                       "belief_ids": [replaced]}, "it was shown when already replaced"
    assert flags(live, twin) == {}
    row = shown(live, before)["injected"][0]
    assert row["superseded_at"] > before.ts and row["superseded_since_record"] is True
    row = shown(live, after)["injected"][0]
    assert row["superseded_at"] < after.ts and row["superseded_since_record"] is False
    assert shown(live, twin)["injected"][0]["superseded_at"] is None


def as_of(live, belief_id: int, **params) -> dict:
    """What the store says of one claim today, by its own read."""
    body = live.client.get("/kb/as-of", headers=live.bearer, params={"date": "2099-01-01T00:00:00+00:00", "limit": 500, **params}).json()
    return next(c for c in body["claims"] if c["belief_id"] == belief_id)


def test_f1_an_act_on_an_answer_replaces_the_claims_it_counted_for_in_every_view(live):
    """`/outcome/confirm` takes an answer or claims. One that names an answer is about the claims that answer used."""
    used, unused = claim(live, "hobbern yard"), claim(live, "brastor gate")
    record = write(live, claims=[(used, 0.9, True), (unused, 0.9, False)])
    earlier = after_a_tick(datetime.fromtimestamp(time.time(), timezone.utc).isoformat())
    act(live, record, "replaced", "contradicting", notes="superseded_by: a newer survey")
    assert flags(live, record)["superseded_source"] == {"flag": "superseded_source", "n": 1, "of": 2, "since": 1,
                                                        "belief_ids": [used]}
    assert [i["superseded_at"] is not None for i in shown(live, record)["injected"]] == [True, False]
    assert search(live, flag="superseded_source").json()["records"][0]["lineage_id"] == record.lineage_id
    assert (as_of(live, used)["status_at"], as_of(live, unused)["status_at"]) == ("held_superseded", "held")
    assert as_of(live, used, date=earlier)["status_at"] == "held", "an act made after the date asked for is not told at it"
    recall = live.client.get("/cortex/stats", headers=live.bearer).json()["recall"]
    assert (recall["superseded_claims"], recall["records_resting"], recall["supersede_events"]) == (1, 1, 1)


def test_f1_a_supersede_is_at_the_level_of_the_answer_it_names_and_is_not_told_below_it(live):
    """The claim is nobody's secret. That it was replaced, and when, came of a SECRET answer."""
    told, other = claim(live, "hobbern yard"), claim(live, "vemplic mast", classification="SECRET")
    below, above = write(live, claims=[(told, 0.9, True)]), write(live, claims=[(told, 0.9, True), (other, 0.9, True)])
    assert (shown(live, below)["marking_in_force"], shown(live, above)["marking_in_force"]) == ("not declared", "SECRET")
    act(live, above, "replaced", "contradicting", notes="superseded_by: a newer survey")
    assert flags(live, above)["superseded_source"]["belief_ids"] == [told, other]
    assert flags(live, below) == {} and shown(live, below)["injected"][0]["superseded_at"] is None
    assert found(live, classification="SECRET", flag="superseded_source") == [above.lineage_id]
    assert found(live, classification="not declared", flag="superseded_source") == []
    assert as_of(live, told, classification="not declared")["status_at"] == "held"
    assert as_of(live, other, classification="SECRET")["status_at"] == "held_superseded"
    assert shown(live, below)["higher_levels"] == ["SECRET"] and shown(live, above)["higher_levels"] == [], (
        "a record below the highest level says that there is one, whatever was recorded there")
    act(live, references={"belief_ids": [told, other], "lineage_id": "a record of another store"}, decision="replaced",
        direction="contradicting", notes="superseded_by: the same")
    assert flags(live, below) == {}, "an act is at its highest claim's level too, where nothing says what the answer it names was at"
    act(live, references={"belief_ids": [told]}, decision="replaced", direction="contradicting", notes="superseded_by: the same")
    assert flags(live, below)["superseded_source"]["belief_ids"] == [told], "an act on the claim alone is at the claim's level"
    assert as_of(live, told, classification="not declared")["status_at"] == "held_superseded"


def test_f1_where_nothing_is_marked_every_supersede_is_told(live):
    told = claim(live, "hobbern yard")
    record = write(live, claims=[(told, 0.9, True)])
    act(live, references={"belief_ids": [told], "lineage_id": "a record of another store"}, decision="replaced",
        direction="contradicting", notes="superseded_by: a newer survey")
    assert flags(live, record)["superseded_source"]["belief_ids"] == [told] and shown(live, record)["higher_levels"] == []


def of_claim(live, belief_id: int, **params) -> dict:
    return live.client.get(f"/belief/{belief_id}/provenance", headers=live.bearer, params=params).json()


@pytest.mark.parametrize("marked", [False, True], ids=["nothing marked", "something marked"])
def test_f1_a_claim_someone_replaced_is_never_told_as_in_force_for_the_answer_they_named_beside_it(live, marked):
    """Nothing says what level an answer that is not here was at, so what they wrote is withheld and counted once anything
    is marked. That the claim was replaced is a fact about the claim, at its own level."""
    told = claim(live, "hobbern yard")
    record = write(live, claims=[(told, 0.9, True)])
    act(live, references={"belief_ids": [told], "lineage_id": "a record of another store"}, decision="replaced",
        direction="contradicting", notes="superseded_by: a newer survey")
    if marked:
        above = write(live, claims=[(told, 0.9, True), (claim(live, "vemplic mast", classification="SECRET"), 0.9, True)])
        assert flags(live, above)["superseded_source"]["belief_ids"] == [told]
    here = {"classification": "not declared"}
    row = shown(live, record)["injected"][0]
    assert flags(live, record)["superseded_source"]["belief_ids"] == [told] and row["superseded_since_record"] is True
    assert found(live, flag="superseded_source", **here) == [record.lineage_id]
    assert as_of(live, told, **here)["status_at"] == "held_superseded"
    assert (row["evidence"]["refutations"], row["provenance"]["refused"]) == (1, 1)
    trace = of_claim(live, told, **here)
    assert (len(trace["refused"]), trace.get("withheld_acts", 0)) == ((0, 1) if marked else (1, 0))
    assert trace["evidence"]["refutations"] == 1


def test_f1_nothing_done_with_a_higher_answer_changes_a_lower_records_own_answer(live):
    """Not a flag, not a time, not a count: everything but when the first act of all was made, which is said to remain."""
    told = claim(live, "hobbern yard")
    above = write(live, claims=[(told, 0.9, True), (claim(live, "vemplic mast", classification="SECRET"), 0.9, True)])
    below = write(live, claims=[(told, 0.9, True)])
    here, there = {"classification": "not declared"}, {"classification": "SECRET"}

    def says() -> tuple:
        record, trace = shown(live, below), of_claim(live, told, **here)
        del record["provenance_coverage"]
        return record, {k: v for k, v in trace.items() if k not in ("records_begin_at", "coverage", "other_levels")}
    before = says()
    act(live, above, "wrong", "contradicting")
    act(live, above, "replaced", "contradicting", notes="superseded_by: a newer survey")
    assert says() == before
    assert (before[0]["injected"][0]["evidence"]["refutations"], before[1]["evidence"]["refutations"]) == (0, 0)
    row = next(i for i in shown(live, above)["injected"] if i["belief_id"] == told)
    assert (row["evidence"]["refutations"], row["evidence"]["last_label_at"] is not None, row["provenance"]["refused"]) == (2, True, 2)
    assert of_claim(live, told, **there)["evidence"]["refutations"] == 2
    act(live, references={"belief_ids": [told]}, decision="wrong", direction="contradicting")
    assert says()[0]["injected"][0]["evidence"]["refutations"] == 1, "an act on the claim alone is at the claim's level"
    assert of_claim(live, told, **there)["evidence"]["refutations"] == 3, "and a higher view covers it"


def test_f1_a_weight_that_a_higher_answer_moved_is_counted_as_moved_at_its_level_alone(live):
    """Under a policy that lets one move. What the claim is worth now is every level's work, and is said to remain."""
    installed = live.client.post("/governance/envelope/confirm", headers=live.bearer, json={
        "version": "a-tenth", "max_delta": 0.1, "movable_classes": ["asserted"], "reason": "a bounded move", "confirmed": True})
    assert installed.status_code == 200, installed.text
    told = claim(live, "hobbern yard")
    above = write(live, claims=[(told, 0.9, True), (claim(live, "vemplic mast", classification="SECRET"), 0.9, True)])
    below = write(live, claims=[(told, 0.9, True)])
    act(live, above, "wrong", "contradicting", magnitude=0.05)
    assert live.client.post("/kairos/cycle", headers=live.bearer).status_code == 200
    there, here = (next(i for i in shown(live, r)["injected"] if i["belief_id"] == told)["provenance"] for r in (above, below))
    assert (there["recalibrations"], there["sealed"], here["recalibrations"], here["sealed"]) == (1, 1, 0, 0)
    assert there["recalibration_adjustment"] == here["recalibration_adjustment"] < 0


@pytest.mark.parametrize("brought", ["a turn", "a claim"])
def test_f1_a_record_says_that_there_are_higher_levels_whichever_brought_them(live, brought):
    record = write(live, claims=[(claim(live, "hobbern yard"), 0.9, True)])
    assert shown(live, record)["higher_levels"] == []
    if brought == "a turn":
        write(live, classification="SECRET")
    else:
        claim(live, "vemplic mast", classification="SECRET")
    assert shown(live, record)["higher_levels"] == ["SECRET"]


def test_f1_a_claim_replaced_twice_was_replaced_the_first_time_and_a_refused_act_replaces_nothing(live):
    told, kept = claim(live, "hobbern yard"), claim(live, "brastor gate")
    record = write(live, claims=[(told, 0.9, True), (kept, 0.9, True)])
    for _ in range(2):
        act(live, references={"belief_ids": [told]}, decision="replaced", direction="contradicting", notes="superseded_by: a survey")
    live.services.recalibration.record_outcome(
        event_type="review", decision="replaced", direction="contradicting", references={"belief_ids": [kept]}, accepted=False,
        refusal_reason="law3_unconfirmed", recall_count=1, recall_route="/belief/recall")
    first, second = [r[0] for r in live.services.store.conn.execute("SELECT ts FROM outcome_events WHERE accepted = 1 ORDER BY ts ASC")]
    assert first < second and [source["superseded_at"] for source in shown(live, record)["injected"]] == [first, None]


def test_f1_self_sourced_is_said_when_nothing_shown_came_from_outside(live):
    own = [claim(live, f"vemplic mast {n}", "extraction") for n in range(3)]
    trail = claim(live, "vemplic", "hippocampus_consolidation", "co_activated", "mast")
    told, fetched = claim(live, "brastor gate"), claim(live, "quillon lamp", "wikidata")
    all_own = write(live, claims=[(b, 0.5, False) for b in (*own, trail)])
    assert flags(live, all_own) == {"self_sourced": {"flag": "self_sourced", "n": 4, "of": 4, "belief_ids": [*own, trail]}}
    for outside in (told, fetched):
        assert flags(live, write(live, claims=[(b, 0.5, False) for b in (*own, outside)])) == {}
    assert flags(live, write(live, claims=[])) == {}, "nothing was shown: nothing to say of its sources"
    unresolved = write(live, claims=[(own[0], 0.5, False), (999_999, 0.5, False)])
    assert flags(live, unresolved) == {}, "a source that cannot be read is not said to be the instance's own"


def did_search(live, record, state: str = "completed", status: "str | None" = "200", at: float = 1.0, kind: str = "web_search",
               known: str = "runtime") -> None:
    """The row a turn's confirmed web search leaves beside its record."""
    live.services.lineage.action_requested({
        "action_id": f"{kind}-{at}-{record.lineage_id}", "kind": kind, "evidence_class": known, "method": "GET",
        "target": "http://search.invalid/search", "request_hash": "0" * 64, "credentials_json": "[]",
        "lineage_id": record.lineage_id, "trigger_route": None, "accountable_identity": None, "identity_mechanism": None,
        "identity_salt": None, "identity_commitment": None, "signature_key_id": None, "signature": None,
        "requested_at": at, "state": "requested"})
    if state != "requested":
        live.services.lineage.action_outcome(f"{kind}-{at}-{record.lineage_id}", state=state, status=status, response_hash=None,
                                             completed_at=at + 1, record_hash="0" * 64)


WITHHELD = {**VERDICT, "admitted": 0, "withheld": 1, "withheld_results": [{"rank": 1, "rules": ["imperative_shape"]}]}


@pytest.mark.parametrize("ran, gateway, shown_, own", [
    (("completed", "200"), None, None, False), (("completed", "500"), None, False, True), (("failed", "ConnectError"), None, False, True),
    (("requested", None), None, False, True), (("completed", "200"), VERDICT, True, False), (("completed", "200"), WITHHELD, False, True),
], ids=["nobody judged them", "the engine refused", "the engine did not answer", "no outcome", "some let through", "all withheld"])
def test_f1_an_answer_shown_web_results_is_not_said_to_rest_on_its_own_earlier_answers(live, ran, gateway, shown_, own):
    """With the gateway off nothing records how many results there were: that they were shown is then not ruled out."""
    made = claim(live, "vemplic mast", "extraction")
    record, twin = (write(live, claims=[(made, 0.5, False)], **({"reference_gateway": g} if g else {})) for g in (gateway, None))
    did_search(live, record, *ran)
    state, status = ran
    said = {"state": state, "status": status, "shown": shown_}
    assert shown(live, record)["web_search"] == said and shown(live, twin)["web_search"] is None
    rows = {r["lineage_id"]: r for r in search(live).json()["records"]}
    assert rows[record.lineage_id]["web_search"] == said and rows[twin.lineage_id]["web_search"] is None
    assert ("self_sourced" in flags(live, record)) is own and "self_sourced" in flags(live, twin)
    assert (record.lineage_id in found(live, flag="self_sourced")) is own, "the list and the record give the same flags"


def test_f1_the_last_of_a_turns_searches_is_told_and_no_other_action_is_one(live):
    """An engine that did not answer is followed by another. What an application asked its model for is no search, and
    one a client says it made is the client's own, whose results this instance neither saw nor judged."""
    record, other, client = (write(live) for _ in range(3))
    did_search(live, record, "completed", "200", at=2.0)
    did_search(live, record, "failed", "ConnectError", at=1.0)
    did_search(live, other, "completed", "200", kind="model_exchange")
    did_search(live, client, "completed", "200", known="client_reported")
    told = {record.lineage_id: {"state": "completed", "status": "200", "shown": None}, other.lineage_id: None, client.lineage_id: None}
    assert {r.lineage_id: shown(live, r)["web_search"] for r in (record, other, client)} == told
    assert {r["lineage_id"]: r["web_search"] for r in search(live).json()["records"]} == told


def test_f1_what_an_exchange_used_of_its_sources_was_not_tested_and_is_not_said(live):
    """The interceptor writes `cited: false` on what it added and tests nothing (docs/INTERCEPTOR.md)."""
    added = claim(live, "hobbern yard")
    record = write(live, claims=[(added, 0.9, False)], record_scope="intercepted")
    console = write(live, claims=[(added, 0.9, False)])
    assert {r["lineage_id"]: r["cited"] for r in search(live).json()["records"]} == {record.lineage_id: None, console.lineage_id: 0}
    assert shown(live, record)["use_tested"] is False and shown(live, console)["use_tested"] is True


def test_f2_an_action_is_shown_with_what_became_of_it(live):
    """An exchange whose model's server answered 500 is `completed`: its state alone reads as an answer."""
    record = write(live)
    did_search(live, record, "completed", "500")
    assert [(a["kind"], a["state"], a["status"]) for a in shown(live, record)["actions"]] == [("web_search", "completed", "500")]


def test_f1_a_source_archived_for_a_higher_claim_is_archived_at_every_level_and_the_other_is_not_named(live):
    """The one act over a claim at a higher level that a record below it does tell, as docs/CONTRACTS.md says."""
    low, high = claim(live, "hobbern yard"), claim(live, "vemplic mast", classification="SECRET")
    record = write(live, claims=[(low, 0.9, True)])
    of = lambda: next(s for s in shown(live, record)["injected"] if s["belief_id"] == low)                    # noqa: E731
    before, body = of(), {"confirmed": True, "keep": "b"}
    for side, held in (("a", live.services.store.get_by_id(low)), ("b", live.services.store.get_by_id(high))):
        body |= {f"subject_{side}": held.subject, f"relation_{side}": held.relation, f"object_{side}": held.object, f"source_{side}": held.source}
    assert live.client.post("/kb/dedup/confirm", headers=live.bearer, json=body).status_code == 200
    after = of()
    moved = {key for key in after if after[key] != before.get(key)} - {"current_prominence", "current_weight"}
    assert moved == {"archived", "archived_at", "archive_reason", "evidence"}, moved
    assert {key for key in after["evidence"] if after["evidence"][key] != before["evidence"][key]} == {"archivals"}
    assert (after["archive_reason"], after["evidence"]["archivals"]) == ("dedup", 1)
    assert "vemplic" not in json.dumps(shown(live, record))


def test_f2_a_disposed_record_says_when_and_why_and_that_it_is_disposed_of(live):
    record, other = write(live, claims=[(claim(live, "hobbern yard"), 0.9, True)]), write(live)
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
    live.services.lineage.tombstone(record.lineage_id, chain=live.services.archive_chain, reason="a request for erasure",
                                    actor={"id": "steward-1", "role": "steward", "source": "test"})
    said = shown(live, record)["disposed"]
    assert said["reason"] == "a request for erasure" and record.ts < said["at"] <= time.time()
    assert said["keeps"] == ["injected", "lineage_id", "ts"], "and which of its fields can still be proven"
    assert "steward-1" not in json.dumps(shown(live, record)), "who disposed of it is in the governance record, by name, and not here"
    assert shown(live, other)["disposed"] is None
    rows = {r["lineage_id"]: r for r in search(live).json()["records"]}
    assert (rows[record.lineage_id]["disposed"], rows[other.lineage_id]["disposed"]) == (True, False)


def test_f2_a_disposed_record_gives_no_word_of_its_turn_but_what_its_sources_hold(live):
    """What the page says of one: the notes beside its hash stay, and they are lengths, names of rules and flags; its
    sources stay too, and here one of them names what was asked about."""
    record = write(live, question="where is the vemplic mast of hobbern yard?", answer_text="the brastor gate", response_text="the brastor gate",
                   claims=[(claim(live, "hobbern yard"), 0.9, True)],
                   reasoning_text="think of tollan pier", work_unit_id="quillon-7", accountable_identity="j. rivera")
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
    live.services.lineage.tombstone(record.lineage_id, chain=live.services.archive_chain, reason="a request for erasure",
                                    actor={"id": "steward-1", "role": "steward", "source": "test"})
    of_it = f"/lineage/{record.lineage_id}"
    said = "".join(live.client.get(path, headers=live.bearer).text for path in (of_it, f"{of_it}/request", f"{of_it}/verify", ROUTE))
    assert shown(live, record)["answer_chars"] == 16, "a note beside its hash, which the page says is kept"
    assert [word for word in ("vemplic", "brastor", "tollan", "quillon", "rivera", "hobbern") if word in said] == ["hobbern"]


def test_f2_a_disposed_record_does_not_say_that_an_answer_used_none_of_its_sources(live):
    """Its door is gone with it, and at one door nobody looks: only a source that was found used still says so."""
    a, b = claim(live, "hobbern yard"), claim(live, "brastor gate")
    used, silent = write(live, claims=[(a, 0.9, True), (b, 0.9, False)]), write(live, claims=[(a, 0.9, False)], record_scope="intercepted")
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
    for record in (used, silent):
        live.services.lineage.tombstone(record.lineage_id, chain=live.services.archive_chain, reason="a request for erasure",
                                        actor={"id": "steward-1", "role": "steward", "source": "test"})
    assert {r["lineage_id"]: r["cited"] for r in search(live).json()["records"]} == {used.lineage_id: 1, silent.lineage_id: None}
    assert shown(live, used)["use_tested"] is True and shown(live, silent)["use_tested"] is None


def test_f1_every_class_of_source_is_answered_for():
    from backend.kb.tiered_store import SOURCE_CLASS, UNKNOWN_CLASS
    assert {*SOURCE_CLASS.values(), UNKNOWN_CLASS} == traces.FROM_OUTSIDE | traces.OWN_MAKING
    assert not traces.FROM_OUTSIDE & traces.OWN_MAKING


def test_f1_a_source_shown_at_prominence_zero_is_flagged_by_what_the_prompt_showed(live):
    a, b, c = (claim(live, s) for s in ("hobbern yard", "brastor gate", "quillon lamp"))
    record = write(live, claims=[(a, 0.0, False), (b, 0.0049, False), (c, 0.006, False)])
    assert flags(live, record) == {"prominence_zero": {"flag": "prominence_zero", "n": 2, "of": 3, "belief_ids": [a, b]}}
    assert [f"{w:.2f}" for w in (0.0, 0.0049, 0.006)] == ["0.00", "0.00", "0.01"], "the prompt's own two decimals"


def test_f1_a_prominence_nobody_recorded_is_not_said_to_be_zero():
    held = {1: traces.Claim("hobbern yard is_at grid twelve", "is_at", "asserted", None)}
    said = lambda **item: [f["flag"] for f in traces.flags_of([{"belief_id": 1, **item}], 0.0, None, held, None)]  # noqa: E731
    assert said() == said(weight_at_injection=None) == [] and said(weight_at_injection=0.0) == ["prominence_zero"]


def test_f1_a_result_the_gateway_withheld_is_flagged(live):
    told = write(live, reference_gateway=VERDICT)
    assert flags(live, told) == {"gateway_withheld": {"flag": "gateway_withheld", "n": 1, "of": 4,
                                                      "by_rule": {"imperative_shape": 1}}}
    clean = write(live, reference_gateway={**VERDICT, "withheld": 0, "by_rule": {}, "withheld_results": []})
    assert flags(live, clean) == {} == flags(live, write(live))


# ---------------------------------------------------------------- F2, F3

def test_f2_what_the_record_sealed_and_what_is_so_now_are_both_shown(live):
    graded = claim(live, "hobbern yard", reliability="B2")
    record = write(live, injected=[{"belief_id": graded, "weight_at_injection": 0.9, "tier_at_injection": 1, "cited": True,
                                    "reliability": "B2"}])
    row = shown(live, record)["injected"][0]
    assert row["evidence_class"] == "asserted"
    assert (row["reliability"], row["reliability_now"], row.get("classification"), row["classification_now"]) == (
        "B2", "B2", None, None)
    assert claim(live, "hobbern yard", reliability="D5", classification="SECRET") == graded
    row = shown(live, record)["injected"][0]
    assert (row["reliability"], row["reliability_now"], row.get("classification"), row["classification_now"]) == (
        "B2", "D5", None, "SECRET")


def _spread(live) -> list:
    """Records with every flag, none, and several at once."""
    own, zero, told = claim(live, "vemplic mast", "extraction"), claim(live, "brastor gate"), claim(live, "hobbern yard")
    replaced = claim(live, "quillon lamp")
    records = [write(live, claims=c, **more) for c, more in (
        ([(own, 0.0, False)], {}), ([(zero, 0.0, False), (told, 0.9, True)], {}), ([(told, 0.9, True)], {}),
        ([(replaced, 0.4, True), (own, 0.0, False)], {"reference_gateway": VERDICT}), ([], {}),
        ([], {"context": {"render": "r", "withheld": {"under_floor": 0, "at_zero": 1, "unconfirmed": 3}, "withheld_of": "matches"}}))]
    act(live, references={"belief_ids": [replaced]}, decision="replaced", direction="contradicting",
        notes="superseded_by: another")
    return records


def test_f3_the_list_and_the_record_give_the_same_flags(live):
    records = _spread(live)
    rows = {r["lineage_id"]: r for r in search(live, limit=100).json()["records"]}
    assert set(rows) == {r.lineage_id for r in records}
    for record in records:
        assert rows[record.lineage_id]["flags"] == shown(live, record)["flags"]
    assert {f["flag"] for r in rows.values() for f in r["flags"]} == set(traces.FLAGS), "the fixture has every flag"


# ---------------------------------------------------------------- Q1

@dataclass(frozen=True)
class Made:
    """What the test knows of a record because it wrote it: nothing here is read back through the module."""
    record: object
    words: str
    flags: frozenset
    review: str
    more: dict = field(default_factory=dict)


def _varied(live) -> list:
    own, told, zero = claim(live, "vemplic mast", "extraction"), claim(live, "hobbern yard"), claim(live, "brastor gate")
    shapes = [([(own, 0.5, False)], {"self_sourced"}, "vemplic mast is_at grid twelve"),
              ([(told, 0.9, True)], set(), "hobbern yard is_at grid twelve"),
              ([(zero, 0.0, True), (told, 0.9, True)], {"prominence_zero"}, "brastor gate hobbern yard is_at grid twelve"),
              ([], set(), "")]
    questions = ["Where is the crane?", "who signed the crane permit", "What of the berth?"]
    reviews = ["none", "right", "wrong", "not_sure"]
    made = []
    for n in range(48):
        claims, has, words = shapes[n % 4]
        question, review = questions[n % 3], reviews[(n // 4) % 4] if claims and any(c for _, _, c in claims) else "none"
        scope, unit, model = ["default", "berth-7"][n % 2], [None, "CR-1", "CR-2"][n % 3], ["m-one", "m-two"][(n // 2) % 2]
        record = write(live, question=question, claims=claims, scope=scope, work_unit_id=unit, model_id=model)
        if review != "none":
            act(live, record, review, {"right": "confirming", "wrong": "contradicting", "not_sure": "neutral"}[review])
        made.append(Made(record, f"{question} {words} {unit or ''} {model}".lower(), frozenset(has), review,
                         {"scope": scope, "work_unit": unit, "model": model}))
    return made


FILTERS = {
    "q": ("crane", lambda m: "crane" in m.words),
    "q two words": ("yard permit", lambda m: "yard" in m.words and "permit" in m.words),
    "q the unit": ("cr-1", lambda m: "cr-1" in m.words),
    "q the model": ("m-two", lambda m: "m-two" in m.words),
    "flag": ("self_sourced", lambda m: "self_sourced" in m.flags),
    "flag any": ("any", lambda m: bool(m.flags)),
    "review": ("wrong", lambda m: m.review == "wrong"),
    "review none": ("none", lambda m: m.review == "none"),
    "review any": ("any", lambda m: m.review != "none"),
    "scope": ("berth-7", lambda m: m.more["scope"] == "berth-7"),
    "work_unit": ("CR-2", lambda m: m.more["work_unit"] == "CR-2"),
    "model": ("m-two", lambda m: m.more["model"] == "m-two"),
}


def test_q1_every_filter_alone_and_in_pairs_against_a_plain_reading(live):
    made = _varied(live)
    middle = made[len(made) // 2].record.ts
    filters = {**FILTERS, "since": (_iso(middle), lambda m: m.record.ts >= middle),
               "until": (_iso(middle), lambda m: m.record.ts < middle)}
    newest_first = sorted(made, key=lambda m: m.record.ts, reverse=True)
    sizes = {}
    for one, two in [*((n, None) for n in filters), *itertools.combinations(filters, 2)]:
        chosen = [n for n in (one, two) if n is not None]
        if len({n.split()[0] for n in chosen}) < len(chosen):
            continue                                                        # one parameter cannot be given twice
        want = [m.record.lineage_id for m in newest_first if all(filters[n][1](m) for n in chosen)]
        got = found(live, **{n.split()[0]: filters[n][0] for n in chosen})
        assert got == want, chosen
        sizes[tuple(chosen)] = len(want)
    assert all(0 < sizes[(n,)] < len(made) for n in filters), "each filter keeps some and leaves some out"
    assert found(live) == [m.record.lineage_id for m in newest_first]
    one = made[5].record.lineage_id
    assert found(live, q=one[:12]) == [one] and found(live, q=one[1:12]) == [], "an id is found by how it starts"


def test_q1_the_case_of_a_word_does_not_matter_on_either_side(live):
    shouted, quiet = write(live, question="Where is HOBBERN yard?"), write(live, question="where is hobbern gate?")
    for typed in ("hobbern", "HOBBERN", "Hobbern"):
        assert found(live, q=typed) == [quiet.lineage_id, shouted.lineage_id], typed
    assert found(live, q="HOBBERN Yard") == [shouted.lineage_id]


@pytest.mark.parametrize("asked_for, given", [(-5, 1), (0, 1), (1, 1), (7, 7), (100, 100), (5000, 100)])
def test_q2_a_page_gives_between_one_and_a_hundred_whatever_is_asked(live, monkeypatch, asked_for, given):
    monkeypatch.setattr("tests.test_ui1_traces.after_a_tick", lambda made: made)
    for n in range(104):
        write(live, question=None, request_hash=None)
    body = search(live, limit=asked_for).json()
    assert len(body["records"]) == given and body["next"]


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


# ---------------------------------------------------------------- Q2, Q3

def test_q2_the_cursor_gives_each_record_once_whatever_arrives_between(live):
    records = [write(live, question=f"question {n}") for n in range(23)]
    same = records[9].ts
    for record in records[6:13]:                                            # seven of one instant, across a page's edge
        live.services.lineage.conn.execute("UPDATE lineage_records SET ts = ? WHERE lineage_id = ?", (same, record.lineage_id))
    live.services.lineage.conn.commit()
    seen, cursor, pages = [], None, 0
    while True:
        body = search(live, limit=5, **({"cursor": cursor} if cursor else {})).json()
        seen += [r["lineage_id"] for r in body["records"]]
        pages, cursor = pages + 1, body["next"]
        if cursor is None:
            break
        write(live, question="arrived since")
    assert sorted(seen) == sorted(r.lineage_id for r in records) and len(seen) == 23 and pages == 5


def test_q3_a_match_past_the_read_is_not_reported_as_none(live, monkeypatch):
    monkeypatch.setattr(traces, "READ_MAX", 10)
    rare = write(live, question="the rare hobbern one")
    for n in range(24):
        write(live, question=f"question {n}")
    first = search(live, q="hobbern").json()
    assert first["records"] == [] and first["read"] == 10 and first["next"], "none so far, and it says how far it got"
    second = search(live, q="hobbern", cursor=first["next"]).json()
    third = search(live, q="hobbern", cursor=second["next"]).json()
    assert second["records"] == [] and [r["lineage_id"] for r in third["records"]] == [rare.lineage_id]
    assert third["read"] == 5 and third["next"] is None and third["read_back_to"] == rare.ts
    assert first["read_back_to"] > second["read_back_to"] > third["read_back_to"]


@pytest.mark.parametrize("at_once", [500, 3, 2])
def test_q3_words_are_looked_for_in_a_bounded_weight_of_kept_requests(live, monkeypatch, at_once):
    """A harness's request carries its whole history, so a thousand of them are too much for one page. The bound counts
    their bytes; a request over it alone is still read, or the list would never pass it."""
    long = [f"question {n} " + "w" * 1500 for n in range(9)]
    weight = len(request_bytes_of([{"role": "system", "content": "P"}, {"role": "user", "content": long[0]}]))
    monkeypatch.setattr(traces, "READ_BYTES", 3 * weight)
    monkeypatch.setattr(traces, "READ_AT_ONCE", at_once)
    rare = write(live, question="the rare hobbern one")
    for question in (*long, "w" * 9000):
        write(live, question=question)
    pages, cursor = [], None
    while not pages or cursor:
        pages.append(search(live, q="hobbern", **({"cursor": cursor} if cursor else {})).json())
        cursor = pages[-1]["next"]
        assert len(pages) < 12, "it never gets to the end"
    assert [p["read"] for p in pages] == [1, 3, 3, 3, 1] and pages[0]["read_limit_bytes"] == 3 * weight
    assert [[r["lineage_id"] for r in p["records"]] for p in pages] == [[], [], [], [], [rare.lineage_id]]
    whole = search(live, limit=100).json()
    assert whole["read"] == len(whole["records"]) == 11 and whole["next"] is None, "with no words, no request is searched"


# ---------------------------------------------------------------- Q4

def test_q4_one_level_at_a_time_and_a_record_whose_source_was_marked_since_is_at_that_marking(live):
    crane, mast = claim(live, "hobbern crane"), claim(live, "vemplic mast")
    both = write(live, claims=[(crane, 0.9, True), (mast, 0.9, True)])
    plain = write(live, question="of the crane", claims=[(crane, 0.9, True)])
    assert found(live, q="vemplic") == [both.lineage_id] and sorted(found(live)) == sorted([both.lineage_id, plain.lineage_id])
    assert claim(live, "vemplic mast", classification="SECRET") == mast                 # marked since
    refused = search(live)
    assert refused.status_code == 409 and refused.json()["levels"] == ["SECRET", "not declared"]
    secret = write(live, question="of the mast", claims=[(mast, 0.9, True)], classification="SECRET")
    assert found(live, classification="SECRET") == [secret.lineage_id, both.lineage_id]
    assert found(live, classification="SECRET", q="vemplic") == [secret.lineage_id, both.lineage_id]
    assert found(live, classification="not declared") == [plain.lineage_id]
    assert found(live, classification="not declared", q="vemplic") == []
    body = search(live, classification="SECRET").json()
    assert body["classification"] == "SECRET" and body["other_levels"] == ["not declared"]


def test_q4_an_association_row_is_no_claim_and_a_record_is_not_found_by_its_words(live):
    crane = claim(live, "hobbern crane")
    trail = claim(live, "hobbern crane", "hippocampus_consolidation", "co_activated", "vemplic mast")
    record = write(live, claims=[(crane, 0.9, True), (trail, 0.4, False)])
    assert found(live, q="hobbern crane") == [record.lineage_id] and found(live, q="vemplic") == []


# ---------------------------------------------------------------- Q5

def people() -> set:
    from tests.test_just_culture_guard import person_field_population
    return set(person_field_population())


def names_a_person(source: str, population: set) -> list:
    """Every string, name, attribute and parameter of a source that is one of the person fields."""
    tree, out = ast.parse(source), []
    for node in ast.walk(tree):
        said = {ast.Constant: lambda n: n.value, ast.Name: lambda n: n.id, ast.Attribute: lambda n: n.attr,
                ast.arg: lambda n: n.arg, ast.keyword: lambda n: n.arg}.get(type(node), lambda n: None)(node)
        if isinstance(said, str) and set(said.replace("'", " ").replace(",", " ").split()) & population:
            out.append(said)
    return out


def test_q5_no_person_narrows_orders_or_counts_the_list_and_no_row_names_one(live):
    record = write(live, accountable_identity="alice")
    act(live, record, actor_id="alice") if record.injected and record.injected[0].get("cited") else None
    body = search(live, limit=100).json()
    assert "alice" not in json.dumps(body) and record.lineage_id in json.dumps(body)
    route = next(r for r in live.client.app.routes if getattr(r, "path", "") == ROUTE)
    assert not {p.alias for p in route.dependant.query_params} & people()
    assert names_a_person(inspect.getsource(traces), people()) == []
    assert "person" in body["note"]


@pytest.mark.parametrize("planted", [
    "def page(accountable=''): ...", "sql = 'SELECT 1 FROM t WHERE accountable_identity = ?'", "row = {'actor_id': r}",
    "rows.sort(key=lambda r: r.accountable_identity)"])
def test_q5_witness_a_planted_reach_for_a_person_is_named(planted):
    assert names_a_person(planted, people())


# ---------------------------------------------------------------- Q6

@pytest.mark.parametrize("params,error", [
    ({"flag": "suspicious"}, "unknown_flag"), ({"review": "maybe"}, "unknown_review"),
    ({"record_scope": "half"}, "unknown_record_scope"), ({"cursor": "nowhere"}, "unknown_cursor"),
    ({"cursor": "nan~x"}, "unknown_cursor"), ({"since": "2026-12-01"}, "bare_date"), ({"until": "soon"}, "not_an_instant"),
    ({"q": "x" * 201}, "query_too_long"), ({"classification": "secret"}, "unknown_classification")])
def test_q6_an_unknown_value_is_refused_by_name(live, params, error):
    resp = search(live, **params)
    assert resp.status_code == 422 and resp.json()["error"] == error, resp.text


def test_q6_a_row_gives_the_question_or_why_there_is_none(live, monkeypatch):
    from backend.mcp.scope import MCP_BLOCK
    asked = write(live, question="Is it {\"content\":\"a trap\",\"role\":\"user\"} in here?")
    nothing = write(live, question=None, request_hash=None)
    block = b"[KB CONTEXT] a line"
    through_mcp = write(live, question=None, record_scope=MCP_BLOCK, request_hash=hashlib.sha256(block).hexdigest(),
                        request_body=block)
    exchange = json.dumps({"model": "m", "messages": [
        {"role": "user", "content": "find the yard"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "f", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "grid twelve"}]}]}).encode()
    relayed = write(live, question=None, record_scope="intercepted", request_hash=hashlib.sha256(exchange).hexdigest(),
                    request_body=exchange, request_body_encoding=REQUEST_ENCODING_HTTP_BODY)
    monkeypatch.setenv("NEXUS_KEEP_REQUESTS", "off")
    unkept = write(live, question="this one is not kept")
    rows = {r["lineage_id"]: (r["question"], r["question_missing"]) for r in search(live, limit=100).json()["records"]}
    assert rows == {asked.lineage_id: ("Is it {\"content\":\"a trap\",\"role\":\"user\"} in here?", None),
                    nothing.lineage_id: (None, "no_request_hash"), through_mcp.lineage_id: (None, "hash_only"),
                    relayed.lineage_id: ("find the yard", None), unkept.lineage_id: (None, "keep_off")}


def test_q6_a_long_question_is_cut_in_the_list_and_its_length_said(live):
    long, whole = "where is it? " * 40, "w" * 400
    write(live, question=long), write(live, question=whole)
    assert {(r["question"], r["question_chars"]) for r in search(live, limit=100).json()["records"]} == {
        (long[:400], 520), (whole, 400)}


def test_q6_words_that_are_not_what_the_record_sealed_are_never_shown_as_its_question(live):
    relayed = json.dumps({"model": "m", "messages": [{"role": "user", "content": "find the yard"}]}).encode()
    asked = write(live, question="find the yard")
    through = write(live, question=None, record_scope="intercepted", request_hash=hashlib.sha256(relayed).hexdigest(),
                    request_body=relayed, request_body_encoding=REQUEST_ENCODING_HTTP_BODY)
    raw = request_bytes_of([{"role": "user", "content": "a question"}, {"role": "assistant", "content": "an answer"}])
    unasked = write(live, question=None, request_hash=hashlib.sha256(raw).hexdigest(), request_body=raw)
    rows = lambda: {r["lineage_id"]: (r["question"], r["question_missing"])                         # noqa: E731
                    for r in search(live, limit=100).json()["records"]}
    assert rows() == {asked.lineage_id: ("find the yard", None), through.lineage_id: ("find the yard", None),
                      unasked.lineage_id: (None, "no_question")}
    conn = live.services.lineage.conn
    for record, body in ((asked, request_bytes_of([{"role": "user", "content": "find the gate"}])),
                         (through, relayed.replace(b"yard", b"gate"))):
        conn.execute("UPDATE request_bodies SET body = ? WHERE request_hash = ?", (zlib.compress(body), record.request_hash))
    conn.commit()
    assert rows() == {asked.lineage_id: (None, "not_verified"), through.lineage_id: (None, "not_verified"),
                      unasked.lineage_id: (None, "no_question")}
    assert found(live, q="gate") == [], "nor is a record found by them"


@pytest.mark.parametrize("raw", [b"not json", b"\xff\xfe", b"[]", b'{"messages": 7}', b'{"messages": [7, null]}',
                                 b'{"input": "another protocol"}', b'{"messages": [{"role": "user", "content": 7}]}',
                                 b'{"messages": ' + b"[" * 100_000 + b"]" * 100_000 + b"}"], ids=range(8))
def test_q6_a_verified_request_with_no_question_in_it_is_not_said_to_be_altered(live, raw):
    write(live, question=None, record_scope="intercepted", request_hash=hashlib.sha256(raw).hexdigest(), request_body=raw,
          request_body_encoding=REQUEST_ENCODING_HTTP_BODY)
    assert [(r["question"], r["question_missing"]) for r in search(live).json()["records"]] == [(None, "no_question")]


def test_q6_the_question_of_an_exchange_is_the_last_words_a_user_wrote(live):
    """Not an answer the harness began for the model, and not a user's message with nothing in it."""
    raw = json.dumps({"messages": [{"role": "user", "content": "find the gate"}, {"role": "user", "content": "find the yard"},
                                   {"role": "user", "content": " \n"}, {"role": "assistant", "content": "It is"}]}).encode()
    write(live, question=None, record_scope="intercepted", request_hash=hashlib.sha256(raw).hexdigest(), request_body=raw,
          request_body_encoding=REQUEST_ENCODING_HTTP_BODY)
    assert [r["question"] for r in search(live).json()["records"]] == ["find the yard"]


def test_q6_a_record_opened_gives_the_question_its_row_gives(live, monkeypatch):
    """One derivation for both. An exchange most often ends with a tool's result, which is sent as a user's and is no
    one's words: its record is headed by the last words a person wrote, in the list and when it is opened."""
    from backend.mcp.scope import MCP_BLOCK
    raw = json.dumps({"model": "m", "messages": [
        {"role": "user", "content": "find the yard"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "f", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "grid twelve"}]}]}).encode()
    through = dict(question=None, record_scope="intercepted", request_body_encoding=REQUEST_ENCODING_HTTP_BODY)
    block, silent = b"[KB CONTEXT] a line", b'{"messages": []}'
    held = {write(live, question="where is " + "w" * 500).lineage_id: ("where is " + "w" * 500, None),
            write(live, question=None, request_hash=None).lineage_id: (None, "no_request_hash"),
            write(live, question=None, record_scope=MCP_BLOCK, request_hash=hashlib.sha256(block).hexdigest(),
                  request_body=block).lineage_id: (None, "hash_only"),
            write(live, **through, request_hash=hashlib.sha256(raw).hexdigest(), request_body=raw).lineage_id:
                ("find the yard", None),
            write(live, **through, request_hash=hashlib.sha256(silent).hexdigest(), request_body=silent).lineage_id:
                (None, "no_question")}
    altered = write(live, question="find the gate")
    live.services.lineage.conn.execute("UPDATE request_bodies SET body = ? WHERE request_hash = ?",
                                       (zlib.compress(b"no request at all"), altered.request_hash))
    live.services.lineage.conn.commit()
    monkeypatch.setenv("NEXUS_KEEP_REQUESTS", "off")
    unkept = write(live, question=None, record_scope=MCP_BLOCK, request_hash="0" * 64, request_body=block)
    held |= {altered.lineage_id: (None, "not_verified"), write(live, question="unkept").lineage_id: (None, "keep_off"),
             unkept.lineage_id: (None, "hash_only")}
    rows = {r["lineage_id"]: r for r in search(live, limit=100).json()["records"]}
    assert set(rows) == set(held)
    for lineage_id, (question, missing) in held.items():
        opened = live.client.get(f"/lineage/{lineage_id}/request", headers=live.bearer).json()
        assert (opened["question"], opened["question_missing"]) == (question, missing)
        assert (rows[lineage_id]["question"], rows[lineage_id]["question_missing"]) == (question and question[:400], missing)


def test_q6_half_a_character_in_a_harnesss_request_does_not_stop_the_list(live):
    """A harness that cuts its text inside an emoji sends half of it, which is JSON and is not text any page can carry."""
    raw = b'{"messages": [{"role": "user", "content": "find the \\ud83d yard"}]}'
    write(live, question=None, record_scope="intercepted", request_hash=hashlib.sha256(raw).hexdigest(), request_body=raw,
          request_body_encoding=REQUEST_ENCODING_HTTP_BODY)
    answer = search(live, q="yard")
    assert answer.status_code == 200 and [r["question"] for r in answer.json()["records"]] == ["find the \\ud83d yard"]


@pytest.mark.parametrize("last", [b'{"content":[1],"role":"user"}', b'{"content":"\\ud83d","role":"user"}', b'{"content":7}',
                                  b'{"content":' + b"[" * 100_000 + b"]" * 100_000 + b"}"], ids=range(4))
def test_q6_a_kept_copy_someone_altered_does_not_stop_the_list(live, last):
    record = write(live, question="find the yard")
    conn = live.services.lineage.conn
    conn.execute("UPDATE request_bodies SET body = ? WHERE request_hash = ?", (zlib.compress(b"[" + last + b"]"), record.request_hash))
    conn.commit()
    answer = search(live, q="yard")
    assert answer.status_code == 200 and answer.json()["records"] == []
    assert [r["question_missing"] for r in search(live).json()["records"]] in (["not_verified"], ["no_question"])


def test_q6_the_route_is_gated_and_is_not_taken_for_a_records_id(live):
    record = write(live)
    assert live.client.get(ROUTE, headers={"Authorization": ""}).status_code == 401
    row = search(live).json()["records"][0]
    assert set(row) == {"lineage_id", "ts", "question", "question_chars", "question_missing", "model_id", "record_scope", "scope",
                        "work_unit_id", "sealed", "sources", "cited", "web_search", "disposed", "flags", "review"}
    assert row["lineage_id"] == record.lineage_id and search(live).json()["contract_version"] == traces.CONTRACT_VERSION == 4


# ---------------------------------------------------------------- Q7

def test_q7_a_review_is_the_latest_accepted_act_on_the_record(live):
    told = claim(live, "hobbern yard")
    record, untouched = (write(live, claims=[(told, 0.9, True)]) for _ in range(2))

    def review(rec) -> dict:
        row = next(r for r in search(live, limit=100).json()["records"] if r["lineage_id"] == rec.lineage_id)
        assert row["review"] == shown(live, rec)["review"], "the list and the record say the same"
        return row["review"]
    assert review(record) == {"state": "none", "n": 0, "at": None, "about": None}
    live.client.post("/outcome/confirm", headers=live.bearer, json={
        "event_type": "review", "decision": "wrong", "direction": "contradicting", "references": {"lineage_id": record.lineage_id},
        "confirmed": False})
    act(live, references={"belief_ids": [told]}, decision="wrong", direction="contradicting")
    assert review(record)["state"] == "none", "an act that was refused, or was about a claim, reviews no record"
    act(live, references={"belief_ids": [told], "lineage_id": record.lineage_id}, decision="wrong", direction="contradicting")
    assert review(record)["state"] == "none", "one claim was called wrong, in this answer: the answer was not"
    act(live, record, "replaced", "contradicting", notes="superseded_by: a newer survey")
    assert review(record)["state"] == "none", "a supersede says a claim was replaced, not that the answer was wrong"
    act(live, record, "right", "confirming")
    act(live, record, "wrong", "contradicting")
    assert (review(record)["state"], review(record)["n"]) == ("wrong", 2) and review(record)["at"] > record.ts
    assert review(record)["about"] == "answer and claims", "what such a review judged before CM-4 it still does"
    act(live, record, "not_sure", "neutral")
    assert review(record)["state"] == "not_sure" and review(untouched)["state"] == "none"


# ---------------------------------------------------------------- Q8

def test_q8_a_record_from_before_the_used_flag_is_not_said_to_have_used_nothing(live):
    """The outcome route and the label ledger read a missing flag as used, and an explicit `false` alone as not."""
    told = claim(live, "hobbern yard")
    old, unused, both = (write(live, injected=[{"belief_id": told, "weight_at_injection": 0.9, **flag} for flag in flags_])
                         for flags_ in ([{}], [{"cited": False}], [{"cited": True}, {}]))
    cited = {r["lineage_id"]: (r["sources"], r["cited"]) for r in search(live).json()["records"]}
    assert cited == {old.lineage_id: (1, None), unused.lineage_id: (1, 0), both.lineage_id: (2, None)}


# ---------- the documents ----------

def _section(page: str, route: str) -> str:
    """What one edition of the reference says of one route, from its heading to the next."""
    text = (pathlib.Path(__file__).resolve().parents[1] / page).read_text(encoding="utf-8")
    starts, ends = (rf'<span class="path">{re.escape(route)}</span>', '<div class="endpoint">') if page.endswith("html") \
        else (rf"^### [\w.]+ `GET {re.escape(route)}`", "^### ")
    (found,) = re.findall(rf"{starts}(.*?){ends}", text, re.M | re.S)
    return found


@pytest.mark.parametrize("page", ["docs/INTEGRATION_REFERENCE.md", "docs/INTEGRATION_REFERENCE.html"])
def test_q9_the_reference_names_every_key_and_every_reason_these_answers_can_give(live, page):
    record = write(live, question="where is the hobbern yard?", claims=[(claim(live, "hobbern yard"), 0.6, True)])
    listed = live.client.get(ROUTE).json()
    kept = live.client.get(f"/lineage/{record.lineage_id}/request").json()
    said = {ROUTE: [*listed, *listed["records"][0], *request_view.NO_QUESTION],
            "/lineage/{lineage_id}/request": [*kept, *kept["parts"][0], *request_view.NOT_KEPT],
            "/lineage/{lineage_id}": ["web_search", "disposed", "use_tested", "higher_levels", "review", "flags",
                                      "flag_meaning", "marking_in_force", "reference_gateway", *traces.FLAGS]}
    for route, names in said.items():
        section = _section(page, route)
        assert len(names) > 8 and not [n for n in names if n not in section], (page, route)
