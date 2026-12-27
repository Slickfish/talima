"""UF-2 (W12; run/specs/UF-2.md): the ledger per work unit.

WHAT IS HELD
    B1-B5  The plan registered in the spec before the code, ten records written one by one: every figure of every row is
           the one written there by hand, and the rows add up to the record. The rows stand by each one's first record. A
           source nobody judged is told apart from one that was judged and not used; the test that judged is named; an
           exchange is no record from before units.
    B6     Reconciled. The second count is over the stored text and does not parse it: a use written in another form is
           seen by one and not by the other, and the difference is named; a record written while the ledger reads is no
           difference. Each claim's `fire_count` equals the ledger's uses on records not marked frozen, on CE's rig, by
           AS-2's rule; a counter that moved and a use added to a record are each named.
    L2-L4  The route: gated, refused by name for a window too large and a date with no offset; at one level, with what the
           turns of the others wrote left out; it changes no byte of the store. The operator's script gives what the route
           gives, its words are held whole, and it ends in words and exit 2 on whatever it cannot read.
    Witnesses: the plants named above; an aggregate by the accountable person, which the just-culture guard names.
WHAT IS NOT HELD
    That a use the record holds was one: the flag is a word test's (AO measured it). The instance's own figures.
"""
from __future__ import annotations

import datetime
import functools
import hashlib
import json
import os
import re
import sys
from types import SimpleNamespace

import pytest

from backend import ledger
from backend.kb.citation import CITATION_TEST_VERSION, PRE_RULE_TEST_VERSION
from backend.memory.lineage import Window
from tests import _proc
from tests._tracked import REPO
from tests.fixtures import cl_rig
from tests.test_ui1_traces import act, claim, write

ACTOR = {"id": "op", "role": "user", "source": "ui"}
PLAN = {"case-7": ("r0", "r1", "r2", "r3"), "case-8": ("r4", "r5", "r9"), "session:default": ("r6", "r7")}
NOW, OLDER = CITATION_TEST_VERSION, PRE_RULE_TEST_VERSION


@pytest.fixture()
def live(tmp_path):
    with cl_rig.session(tmp_path, stub=cl_rig.Stub()) as session:
        yield session


def instant(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat()


def asked(live, **params):
    return live.client.get("/work-units/ledger", headers=live.bearer, params=params)


def read(live, **params) -> dict:
    resp = asked(live, **params)
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture()
def planned(live):
    """The spec's ten records. `live.ids` are its claims a to d, `live.records` its r0 to r9, `live.window` the instant
    between r0 and r1. r8 was judged by the older test, and the others by today's."""
    units = live.services.work_units
    for unit in ("case-7", "case-8"):
        units.open(unit, work_unit_type="case", opened_by=ACTOR)
    units.pseudo_unit_for_session("default")
    ids = {name: claim(live, subject, source=source) for name, subject, source in (
        ("a", "hobbern yard", "human_assertion"), ("b", "brastor gate", "wikidata"), ("c", "vemplic mast", "extraction"),
        ("d", "quillon lamp", "hippocampus_consolidation"))}
    shown = lambda **uses: [(ids[name], 0.5, used) for name, used in uses.items()]                          # noqa: E731
    made = {}
    for name, claims, more in (
            ("r0", shown(a=True), {}), ("r1", shown(a=True, b=True, c=False), {}), ("r2", shown(a=True, c=False), {}),
            ("r3", shown(a=True, d=True), {"learning_mode": "frozen"}), ("r4", shown(a=False), {"record_scope": "mcp_block"}),
            ("r5", shown(b=False), {"record_scope": "intercepted"}), ("r6", [], {}),
            ("r7", None, {"injected": [{"belief_id": ids["c"], "weight_at_injection": 0.5, "tier_at_injection": 2}]}),
            ("r8", shown(c=True), {"citation_test": None}), ("r9", shown(a=True), {})):
        unit = next((u for u, records in PLAN.items() if name in records), None)
        made[name] = write(live, claims=claims or (), work_unit_id=unit, **{"citation_test": NOW, **more})
    act(live, made["r1"])
    act(live, made["r2"], decision="wrong", direction="contradicting")
    act(live, made["r2"])
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
    live.services.lineage.tombstone(made["r9"].lineage_id, chain=live.services.archive_chain, actor=ACTOR, reason="asked to")
    live = cl_rig.Session(client=live.client, services=live.services, bearer=live.bearer, seeded=live.seeded)
    object.__setattr__(live, "ids", ids)
    object.__setattr__(live, "records", made)
    object.__setattr__(live, "window", instant((made["r0"].ts + made["r1"].ts) / 2))
    return live


def figures(row: dict) -> dict:
    """A row without its dates and its classes, its zeros left out: what the spec's plan states."""
    flat = {k: row[k] for k in ("records", "live", "frozen", "records_with_a_source", "records_judged", "records_that_used_one")}
    flat |= row["sources"] | {f"claims_{k}": v for k, v in row["claims"].items()}
    flat |= {f"review_{k}": v for k, v in row["reviews"].items()} | {f"by {k}": v for k, v in row["judged_by"].items()}
    return {k: v for k, v in flat.items() if v}


def classes(row: dict) -> dict:
    """{class: (shown, used, judged and not used, nobody's word, never judged)}"""
    return {k: (c["shown"], c["used"], c["not_used"], c["not_recorded"], c["not_tested"]) for k, c in row["by_class"].items()}


# ---------------------------------------------------------------- B1 to B5

def test_b1_to_b5_every_row_holds_the_figures_registered_before_the_code(planned):
    said = read(planned, since=planned.window)
    rows = {(row["kind"], row["work_unit_id"]): row for row in said["units"]}
    assert {key: figures(row) for key, row in rows.items()} == {
        ("unit", "case-7"): {"records": 3, "live": 2, "frozen": 1, "records_with_a_source": 3, "records_judged": 3,
                             "records_that_used_one": 3, f"by {NOW}": 3, "shown": 7, "used": 5, "not_used": 2, "claims_shown": 4,
                             "claims_judged": 4, "claims_used": 3, "review_right": 2, "review_none": 1},
        ("unit", "case-8"): {"records": 2, "live": 2, "records_with_a_source": 2, "records_judged": 1, f"by {NOW}": 1, "shown": 2,
                             "not_used": 1, "not_tested": 1, "claims_shown": 2, "claims_judged": 1, "review_none": 2},
        ("session", "session:default"): {"records": 2, "live": 2, "records_with_a_source": 1, "shown": 1, "not_recorded": 1,
                                         "claims_shown": 1, "review_none": 2},
        ("no_unit_recorded", None): {"records": 1, "live": 1, "records_with_a_source": 1, "records_judged": 1, "records_that_used_one": 1,
                                     f"by {OLDER}": 1, "shown": 1, "used": 1, "claims_shown": 1, "claims_judged": 1, "claims_used": 1, "review_none": 1},
        ("disposed", None): {"records": 1, "live": 1, "records_with_a_source": 1, "records_judged": 1, "records_that_used_one": 1,
                             f"by {NOW}": 1, "shown": 1, "used": 1, "claims_shown": 1, "claims_judged": 1, "claims_used": 1, "review_none": 1},
    }
    assert figures(said["totals"]) == {
        "records": 9, "live": 8, "frozen": 1, "records_with_a_source": 8, "records_judged": 6, "records_that_used_one": 5,
        f"by {NOW}": 5, f"by {OLDER}": 1, "shown": 12, "used": 7, "not_used": 3, "not_recorded": 1, "not_tested": 1,
        "claims_shown": 4, "claims_judged": 4, "claims_used": 4, "review_right": 2, "review_none": 7}
    assert [classes(row) for row in [*rows.values(), said["totals"]]] == [
        {"asserted": (3, 3, 0, 0, 0), "external": (1, 1, 0, 0, 0), "extraction": (2, 0, 2, 0, 0), "consolidation": (1, 1, 0, 0, 0)},
        {"asserted": (1, 0, 1, 0, 0), "external": (1, 0, 0, 0, 1)}, {"extraction": (1, 0, 0, 1, 0)}, {"extraction": (1, 1, 0, 0, 0)},
        {"asserted": (1, 1, 0, 0, 0)},
        {"asserted": (5, 4, 1, 0, 0), "external": (2, 1, 0, 0, 1), "extraction": (4, 1, 2, 1, 0), "consolidation": (1, 1, 0, 0, 0)}]
    assert said["reconciliation"] == {"ledger": {"records": 9, "shown": 12, "used": 7}, "record": {"records": 9, "shown": 12, "used": 7},
                                      "agrees": True, "differences": {}}
    for row in [*said["units"], said["totals"]]:
        assert row["sources"]["shown"] == sum(row["sources"][k] for k in ledger.SPLIT), "the split leaves nothing out"
        assert row["records"] == sum(row["reviews"].values()) == row["live"] + row["frozen"]
    for part in ("records", "live", "frozen", "records_judged"):
        assert sum(row[part] for row in said["units"]) == said["totals"][part], "the rows add up to the record"
    made, seven = planned.records, rows["unit", "case-7"]
    assert (seven["first_at"], seven["last_at"]) == (made["r1"].ts, made["r3"].ts)
    assert set(seven) == {"kind", "work_unit_id", "first_at", "last_at", "records", "live", "frozen", "records_with_a_source", "records_judged",
                          "records_that_used_one", "judged_by", "sources", "by_class", "claims", "reviews"}, "nothing of the unit's own row"
    assert (said["totals"]["first_at"], said["totals"]["last_at"]) == (made["r1"].ts, made["r9"].ts)


def test_b1_a_unit_stands_where_its_first_record_does(live):
    units = live.services.work_units
    for unit in ("case-b", "case-a"):
        units.open(unit, work_unit_type="case", opened_by=ACTOR)
    for unit in ("case-a", "case-b", "case-b", "case-a"):
        write(live, work_unit_id=unit)
    assert [row["work_unit_id"] for row in read(live)["units"]] == ["case-a", "case-b"]
    write(live, work_unit_id="case-b")
    assert [row["work_unit_id"] for row in read(live)["units"]] == ["case-a", "case-b"]


def test_b4_one_unit_is_told_with_the_claims_its_turns_were_shown(planned):
    said, ids = read(planned, since=planned.window, work_unit=" case-7 "), planned.ids
    assert [row["work_unit_id"] for row in said["units"]] == ["case-7"] and said["totals"]["records"] == 9
    assert [(c["belief_id"], c["used"], c["shown"], c["evidence_class"]) for c in said["claims"]] == [
        (ids["a"], 3, 3, "asserted"), (ids["b"], 1, 1, "external"), (ids["d"], 1, 1, "consolidation"), (ids["c"], 0, 2, "extraction")]
    assert said["claims"][0]["words"] == "hobbern yard is_at grid twelve" and said["claims_not_listed"] == 0
    nobody = read(planned, work_unit="case-99")
    assert (nobody["units"], nobody["claims"], nobody["totals"]["records"]) == ([], [], 10)


def test_b1_the_window_holds_its_first_instant_and_not_its_last(planned):
    first, last = planned.records["r1"], planned.records["r3"]
    said = read(planned, since=instant(first.ts), until=instant(last.ts))
    assert said["totals"]["records"] == 2 and said["window"] == {"since": first.ts, "until": last.ts}
    assert read(planned)["totals"]["records"] == 10 and read(planned)["window"] == {"since": None, "until": None}


def test_b2_new_is_a_claim_a_unit_had_not_read_out_of_an_answer_before(live):
    """Through `/chat`: what extraction admitted is linked to the record, and the record to the unit. The junction keeps the
    first time alone, so a second turn that reads the same claims out again is told as bringing its unit nothing new."""
    def chat(message, unit):
        resp = live.client.post("/chat", headers=live.bearer, json={"message": message, "work_unit": unit})
        return next(data for event, data in cl_rig._frames(resp) if event == "done")
    said = {unit: chat(q, unit) for unit, q in (("case-1", "what is nexus built on?"), ("case-2", "what helps recovery?"))}
    rows = {row["work_unit_id"]: row for row in read(live)["units"]}
    assert {unit: rows[unit]["claims"]["new"] for unit in said} == {unit: done["admitted_to_unit"] for unit, done in said.items()}
    assert all(done["admitted_to_unit"] > 0 for done in said.values()), "non-vacuity"
    after = instant(live.services.lineage.recent(1)[0].ts + 1e-6)
    chat("what is nexus built on?", "case-1")
    again = read(live, since=after)["units"]
    assert [(row["work_unit_id"], row["records"], row["claims"]["new"]) for row in again] == [("case-1", 1, 0)]


def test_b3_an_association_that_learning_made_is_shown_and_todays_test_never_calls_it_used(tmp_path):
    """AU's rule: a row that says two words fired together is no claim an answer can use. The older test did call it one, so a
    row says which test judged it, and what learning added is read in what was shown."""
    class Says(cl_rig.Stub):
        async def stream_chat(self, model, messages, num_ctx):
            self.calls += 1
            yield "the hobbern and the brastor stand together: hobbern yard is at grid twelve" if self.calls % 2 else "[]"

    told = {}
    for name, rules in (("today", "on"), ("older", "off")):
        with cl_rig.session(tmp_path / name, stub=Says()) as live, pytest.MonkeyPatch.context() as patched:
            patched.setenv("NEXUS_CITATION_RULES", rules)
            claim(live, "hobbern", source="hippocampus_consolidation", relation="co_activated", obj="brastor")
            claim(live, "hobbern yard", source="human_assertion")
            cl_rig._frames(live.client.post("/chat", headers=live.bearer, json={"message": "hobbern brastor?", "work_unit": "case-1"}))
            row = next(r for r in read(live)["units"] if r["work_unit_id"] == "case-1")
        told[name] = row["judged_by"], classes(row)
    assert told == {"today": ({NOW: 1}, {"asserted": (1, 1, 0, 0, 0), "consolidation": (1, 0, 1, 0, 0)}),
                    "older": ({OLDER: 1}, {"asserted": (1, 1, 0, 0, 0), "consolidation": (1, 1, 0, 0, 0)})}


def test_b3_a_turn_that_got_no_answer_had_none_to_judge_by(live):
    """The word test marks every source unused against an empty answer. An outage must not read as learning doing worse."""
    a = claim(live, "hobbern yard")
    write(live, claims=[(a, 0.5, False)], response_text="", answer_text="", work_unit_id="case-1", citation_test=NOW)
    write(live, claims=[(a, 0.5, False)], work_unit_id="case-1", citation_test=NOW)
    said = read(live)["totals"]
    assert (said["records_judged"], classes(said)) == (1, {"asserted": (2, 0, 1, 0, 1)}) and said["claims"]["judged"] == 1


def test_b5_a_disposed_record_still_says_that_it_was_judged(live):
    a = claim(live, "hobbern yard")
    record = write(live, claims=[(a, 0.5, False)], citation_test=NOW)
    before = read(live)["totals"]
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
    live.services.lineage.tombstone(record.lineage_id, chain=live.services.archive_chain, actor=ACTOR, reason="asked to")
    after = read(live)
    assert [u["kind"] for u in after["units"]] == ["disposed"] and after["totals"] == before, "judged, and not used, as it was"


def test_b5_an_exchange_names_no_unit_and_is_no_record_from_before_them(live):
    a = claim(live, "hobbern yard")
    write(live, claims=[(a, 0.5, False)], record_scope="intercepted", work_unit_id=None)
    write(live, claims=[(a, 0.5, False)], work_unit_id=None)
    assert [(row["kind"], row["records_judged"], classes(row)) for row in read(live)["units"]] == [
        ("exchange", 0, {"asserted": (1, 0, 0, 0, 1)}), ("no_unit_recorded", 1, {"asserted": (1, 0, 1, 0, 0)})]


# ---------------------------------------------------------------- B6

@pytest.mark.memory_as_of("1.4.0")
def test_b6_on_the_rig_each_counter_is_the_ledgers_uses_on_the_records_not_marked_frozen(tmp_path, monkeypatch):
    """CE's 50 turns, 30 live, 10 frozen, 10 live, the first 25 under one unit and the rest under another."""
    from backend.kb.work_units import WorkUnitStore
    from backend.loop.agentic_loop import run_turn
    from backend.one_level import View
    from tests.fixtures import ce_rig
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    monkeypatch.delenv("NEXUS_LEARNING", raising=False)
    rig = ce_rig.CERig(tmp_path / "rig", pairs=0, answer_chars=800, kb_lines=17, user_chars=76)
    try:
        units = WorkUnitStore(rig.store.conn)
        for turn in range(1, 51):
            monkeypatch.setenv("NEXUS_LEARNING", "frozen" if 30 < turn <= 40 else "live")
            monkeypatch.setattr(ce_rig, "run_turn", functools.partial(
                run_turn, work_units=units, work_unit="first" if turn <= 25 else "second", session_id="default"))
            rig.run_one()
        said = {unit: ledger.read(rig.lineage.conn, View("not declared"), work_unit=unit) for unit in ("first", "second")}
        rows = {unit: s["units"][0] for unit, s in said.items()}
        uses = {}
        for s in said.values():
            for c in s["claims"]:
                uses[c["belief_id"]] = uses.get(c["belief_id"], 0) + c["used"]
        stored = {t.id: t.fire_count for t in rig.store.all() if t.fire_count}
    finally:
        rig.close()
    assert [(r["records"], r["live"], r["frozen"]) for r in rows.values()] == [(25, 25, 0), (25, 15, 10)]
    assert len(stored) == 5 and all(uses[c] - n == 10 for c, n in stored.items()), "each use while frozen moved no counter"
    assert all(s["counters"] == {"claims": 5, "equal": 5, "higher": [], "lower": []} for s in said.values())
    assert all(s["reconciliation"]["agrees"] for s in said.values()) and set(uses) >= set(stored)


def test_b6_a_use_written_in_another_form_is_named_with_its_size(planned):
    """The two counts read the record in two ways: one parses it, and the other never does."""
    conn, r4 = planned.services.lineage.conn, planned.records["r4"].lineage_id
    text = conn.execute("SELECT injected_json FROM lineage_records WHERE lineage_id = ?", (r4,)).fetchone()["injected_json"]
    conn.execute("UPDATE lineage_records SET injected_json = ? WHERE lineage_id = ?", (text.replace('"cited": false', '"cited":true'), r4))
    conn.commit()
    both = read(planned)["reconciliation"]
    assert (both["agrees"], both["differences"]) == (False, {"used": 1})


def test_b6_a_record_written_while_the_ledger_reads_is_no_difference(planned, monkeypatch):
    """NEXUS may be running: the two counts are of the same records, read once."""
    from backend.memory.lineage import Window
    real = Window.records

    def then_a_turn_ends(self, conn):
        out = real(self, conn)
        write(planned, claims=[(planned.ids["a"], 0.5, True)])
        return out
    monkeypatch.setattr(Window, "records", then_a_turn_ends)
    both = read(planned)["reconciliation"]
    assert both["agrees"] is True and both["record"]["records"] == 10
    assert read(planned)["totals"]["records"] == 11, "non-vacuity: it was written"


def test_b6_a_record_the_first_statement_loses_is_named(planned, monkeypatch):
    from backend.memory.lineage import Window
    real = Window.records
    monkeypatch.setattr(Window, "records", lambda self, conn: [r for r in real(self, conn) if r["lineage_id"] != planned.records["r2"].lineage_id])
    both = read(planned)["reconciliation"]
    assert (both["agrees"], both["differences"]) == (False, {"records": -1})


def test_b6_a_counter_that_moved_and_a_use_added_to_a_record_are_named(planned):
    conn, ids = planned.services.lineage.conn, planned.ids
    before = read(planned)["counters"]
    assert before["higher"] == [] and {d["belief_id"]: d["record"] for d in before["lower"]} == {
        ids["a"]: 4, ids["b"]: 1, ids["c"]: 1}, "the plan's records were written with no turn, so no counter moved; r3 was frozen"
    planned.services.store.conn.execute("UPDATE triples SET fire_count = 7 WHERE id = ?", (ids["d"],))
    planned.services.store.conn.commit()
    r5 = planned.records["r5"].lineage_id
    text = conn.execute("SELECT injected_json FROM lineage_records WHERE lineage_id = ?", (r5,)).fetchone()["injected_json"]
    conn.execute("UPDATE lineage_records SET injected_json = ? WHERE lineage_id = ?", (text.replace('"cited": false', '"cited": true'), r5))
    conn.commit()
    after = read(planned)["counters"]
    assert after["higher"] == [{"belief_id": ids["d"], "fire_count": 7, "record": 0}]
    assert {d["belief_id"]: d["record"] for d in after["lower"]} == {ids["a"]: 4, ids["b"]: 2, ids["c"]: 1}


# ---------------------------------------------------------------- L2 to L4

def test_l2_the_route_is_gated_bounded_and_refuses_by_name(planned, monkeypatch):
    assert planned.client.get("/work-units/ledger", headers={"Authorization": ""}).status_code == 401
    bare = asked(planned, since="2026-12-24")
    assert bare.status_code == 422 and bare.json()["error"] == "bare_date"
    monkeypatch.setattr(ledger, "RECORDS_MAX", 9)
    large = asked(planned)
    assert large.status_code == 422 and (large.json()["error"], large.json()["records"], large.json()["max"]) == ("window_too_large", 10, 9)
    said = read(planned, since=planned.window)
    assert said["counters"] is None and "the whole record holds more than 9 records" in said["counters_withheld"], "never a part's"
    assert said["contract_version"] == ledger.CONTRACT_VERSION == 1


def test_l2_a_counter_is_left_out_where_the_records_hold_several_levels(live):
    """SECRET records alone use a claim: its counter is not told at the level below. Where they hold one level, it is."""
    a, b = claim(live, "hobbern yard"), claim(live, "brastor gate")
    write(live, claims=[(a, 0.5, True)], work_unit_id="case-1", citation_test=NOW)
    live.services.store.fire(a)
    alone = read(live)
    assert alone["counters"] == {"claims": 1, "equal": 1, "higher": [], "lower": []} and "withheld" not in " ".join(alone)
    write(live, claims=[(b, 0.5, True)], work_unit_id="case-1", classification="SECRET", citation_test=NOW)
    refused = asked(live)
    assert refused.status_code == 409 and refused.json()["refused"] == "mixed_classification"
    for level, other in (("not declared", "SECRET"), ("SECRET", "not declared")):
        said = read(live, classification=level)
        assert said["other_levels"] == [other] and said["totals"]["records"] == 1 and said["reconciliation"]["agrees"]
        assert said["counters"] is None and "the turns of every level move it" in said["counters_withheld"]
    assert "brastor" not in json.dumps(read(live, classification="not declared", work_unit="case-1"))


def test_l2_nothing_of_a_unit_that_a_turn_above_wrote_is_told_even_where_that_turn_left_no_record(tmp_path):
    """A SECRET turn names the unit first, gives it its type, and ends with the model down: no record says that it was."""
    class Down(cl_rig.Stub):
        down = True

        async def stream_chat(self, model, messages, num_ctx):
            if self.down:
                raise RuntimeError("the model's server is down")
            async for part in super().stream_chat(model, messages, num_ctx):
                yield part
    stub = Down()
    with cl_rig.session(tmp_path, stub=stub) as live:
        with pytest.raises(RuntimeError):
            live.client.post("/chat", headers=live.bearer, json={"message": "what is nexus?", "work_unit": "op-x",
                                                                "work_unit_type": "kestrel-extraction", "classification": "SECRET"})
        opened = live.services.work_units.conn.execute("SELECT work_unit_type, opened_at FROM work_unit WHERE work_unit_id = 'op-x'").fetchone()
        assert opened["work_unit_type"] == "kestrel-extraction" and live.services.lineage.count() == 0, "non-vacuity"
        stub.down, stub.calls = False, 0
        cl_rig._frames(live.client.post("/chat", headers=live.bearer, json={"message": "what is nexus?", "work_unit": "op-x"}))
        said = json.dumps(read(live)) + json.dumps(read(live, work_unit="op-x"))
    assert '"op-x"' in said and "kestrel" not in said and str(opened["opened_at"]) not in said


def test_l2_an_empty_record_is_an_empty_ledger_that_agrees(live):
    said = read(live)
    assert said["units"] == [] and figures(said["totals"]) == {} and said["totals"]["first_at"] is None
    assert said["reconciliation"]["agrees"] and said["counters"] == {"claims": 0, "equal": 0, "higher": [], "lower": []}


def test_l4_reading_it_changes_nothing_the_store_holds(planned):
    conn = planned.services.lineage.conn

    def held() -> dict:
        return {t: sorted(repr(tuple(row)) for row in conn.execute(f"SELECT * FROM {t}").fetchall()) for t in conn.tables()}
    before = held()
    read(planned), read(planned, work_unit="case-7")
    assert held() == before and sum(map(len, before.values())) > 60 and "ledger" not in " ".join(before)


def _run(db, *more):
    done = _proc.run([sys.executable, str(REPO / "scripts" / "unit_ledger.py"), "--db", str(db), *more], cwd=REPO, capture_output=True,
                     text=True, encoding="utf-8", errors="replace", timeout=120)
    return done.returncode, done.stdout, done.stderr


WORDS = f"""level: not declared
window: T to now, by the record's own time

unit case-7: 3 record(s), 2 live and 1 frozen, T to T
    sources shown 7: 5 used, 2 not used; 3 of the 3 record(s) whose use was judged used one (judged by {NOW} on 3)
    different claims: 4 shown, 3 of the 4 judged used, 0 new to their unit out of these turns' answers
    by where each came from, used of judged: asserted 3 of 3, consolidation 1 of 1, external 1 of 1, extraction 0 of 2
    reviews in force: 2 right, 0 wrong, 0 not sure, 1 none
unit case-8: 2 record(s), 2 live and 0 frozen, T to T
    sources shown 2: 1 not used, 1 never judged; 0 of the 1 record(s) whose use was judged used one (judged by {NOW} on 1)
    different claims: 2 shown, 0 of the 1 judged used, 0 new to their unit out of these turns' answers
    by where each came from, used of judged: asserted 0 of 1, external 0 of 0 (1 never judged)
    reviews in force: 0 right, 0 wrong, 0 not sure, 2 none
turns that named no unit (session:default): 2 record(s), 2 live and 0 frozen, T to T
    sources shown 1: 1 with no word of use
    different claims: 1 shown, none judged, 0 new to their unit out of these turns' answers
    by where each came from, used of judged: extraction 0 of 0 (1 with no word of use)
    reviews in force: 0 right, 0 wrong, 0 not sure, 2 none
records from before units were recorded: 1 record(s), 1 live and 0 frozen, T to T
    sources shown 1: 1 used; 1 of the 1 record(s) whose use was judged used one (judged by {OLDER} on 1)
    different claims: 1 shown, 1 of the 1 judged used, 0 new to their unit out of these turns' answers
    by where each came from, used of judged: extraction 1 of 1
    reviews in force: 0 right, 0 wrong, 0 not sure, 1 none
disposed records, which no longer say whose they were: 1 record(s), 1 live and 0 frozen, T to T
    sources shown 1: 1 used; 1 of the 1 record(s) whose use was judged used one (judged by {NOW} on 1)
    different claims: 1 shown, 1 of the 1 judged used, 0 new to their unit out of these turns' answers
    by where each came from, used of judged: asserted 1 of 1
    reviews in force: 0 right, 0 wrong, 0 not sure, 1 none

ALL: 9 record(s), 8 live and 1 frozen, T to T
    sources shown 12: 7 used, 3 not used, 1 with no word of use, 1 never judged; 5 of the 6 record(s) whose use was judged used one (judged by {OLDER} on 1, {NOW} on 5)
    different claims: 4 shown, 4 of the 4 judged used, 0 new to their unit out of these turns' answers
    by where each came from, used of judged: asserted 4 of 5, consolidation 1 of 1, external 1 of 1 (1 never judged), extraction 1 of 3 (1 with no word of use)
    reviews in force: 2 right, 0 wrong, 0 not sure, 7 none

counted a second way: the same records, sources and uses
every claim's fire_count against the record (AS-2's rule, over the whole record): 0 of 3 equal; higher than the record on 0, lower on 3
    lower: a use recorded and not counted, as under a freeze the record did not yet say, with reinforcement switched off, or in a turn cut short after its record (one being written now, if the instance is running)

{ledger.NOTE}
"""


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL is read by the smoke test")
def test_l3_the_script_gives_what_the_route_gives_in_words_that_are_held_whole(planned, tmp_path):
    db = tmp_path / "kb.db"
    planned.services.lineage.conn.commit()
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    code, out, err = _run(db, "--since", planned.window, "--work-unit", "case-7", "--json")
    first, body = out.split("\n", 1)
    assert code == 0 and db.as_posix() in first and "read-only" in first, (first, err)
    assert json.loads(body) == read(planned, since=planned.window, work_unit="case-7")
    code, out, _err = _run(db, "--since", planned.window)
    assert (code, re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d UTC", "T", out.split("\n", 1)[1])) == (0, WORDS)
    code, out, _err = _run(db, "--work-unit", "case-7")
    assert "what it was shown, the most used first:\n    #" in out and "hobbern yard is_at grid twelve (asserted): used 4 of 4 time(s)" in out
    assert "no turn of a unit called case-99 in this window, at this level" in _run(db, "--work-unit", "case-99")[1]
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before
    conn = planned.services.lineage.conn
    conn.execute("UPDATE lineage_records SET injected_json = REPLACE(injected_json, '\"cited\": true', '\"cited\":true')")
    conn.commit()
    code, out, _err = _run(db)
    assert code == 1 and "NOT THE SAME: the ledger less the record is {'used': 8}" in out


def test_l3_the_words_the_plan_has_no_use_for_are_held_too(live, monkeypatch):
    """Exchanges, a counter above the record, and lists longer than are printed."""
    from backend.one_level import View
    from scripts import unit_ledger
    ids = [claim(live, f"yard {n}") for n in range(4)]
    write(live, claims=[(i, 0.5, False) for i in ids], record_scope="intercepted", work_unit_id=None)
    for unit in ("case-1", "case-2", "case-3"):
        write(live, claims=[(i, 0.5, True) for i in ids], work_unit_id=unit, citation_test=NOW)
    live.services.store.conn.execute("UPDATE triples SET fire_count = 9 WHERE id = ?", (ids[0],))
    live.services.store.conn.commit()
    monkeypatch.setattr(unit_ledger, "LISTED", 1)
    conn = live.services.lineage.conn
    said = re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d UTC", "T", "\n".join(unit_ledger.lines(ledger.read(conn, View("not declared")), None)))
    assert """
exchanges an application sent, which name no unit: 1 record(s), 1 live and 0 frozen, T to T
    sources shown 4: 4 never judged
    different claims: 4 shown, none judged, 0 new to their unit out of these turns' answers
    by where each came from, used of judged: asserted 0 of 0 (4 never judged)
    reviews in force: 0 right, 0 wrong, 0 not sure, 1 none
    …and 3 more row(s); --json has them all

ALL: """ in said, said
    assert "0 of 4 equal; higher than the record on 1, lower on 3\n    higher: a use counted that no record read here holds, as before the record " \
           "began, while every retrieval counted as one, or in a turn that ended while this was reading\n    lower: a use recorded" in said, said
    monkeypatch.setattr(ledger, "CLAIMS_LISTED", 3)
    one = "\n".join(unit_ledger.lines(ledger.read(conn, View("not declared"), work_unit="case-2"), "case-2"))
    assert f"what it was shown, the most used first:\n    #{ids[0]} yard 0 is_at grid twelve (asserted): used 1 of 1 time(s)\n    …and 3 more claim(s)" in one


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL is read by the smoke test")
@pytest.mark.skipif(os.name == "nt", reason="a shell's own pipe, which this test closes; Windows has no bash of its own")
@pytest.mark.parametrize("asked", [["--json"], ["--since", "2026-12-24"], ["--classification", "Secret"]], ids=["a ledger", "a refusal", "another"])
def test_l3_a_reader_that_stops_reading_is_no_disagreement(live, tmp_path, asked):
    for n in range(260):
        write(live, work_unit_id=f"case-{n}")
    write(live, classification="SECRET")
    live.services.lineage.conn.commit()
    asked += ["--classification", "SECRET"] if asked == ["--json"] else []
    done = _proc.run(["bash", "-c", 'set -o pipefail; "$0" "$@" | head -n 1', sys.executable, str(REPO / "scripts" / "unit_ledger.py"),
                      "--db", str(tmp_path / "kb.db"), *asked], cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert done.returncode == 2 and "read-only" in done.stdout and done.stderr == "", (done.returncode, done.stderr)


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL is read by the smoke test")
@pytest.mark.skipif(os.name == "nt" or not os.path.exists("/dev/full"), reason="Linux's own device that no byte can be written to")
@pytest.mark.parametrize("out", ["> /dev/full", ">&-"], ids=["a full disk", "no output at all"])
@pytest.mark.parametrize("asked", [["--json"], [], ["--since", "2026-12-24"]], ids=["a ledger", "its words", "a refusal"])
def test_l3_what_cannot_be_written_is_no_disagreement(live, tmp_path, asked, out):
    """`--json > before.json` on a full disk is the everyday one."""
    write(live, work_unit_id="case-1")
    live.services.lineage.conn.commit()
    done = _proc.run(["bash", "-c", f'"$0" "$@" {out}', sys.executable, str(REPO / "scripts" / "unit_ledger.py"),
                      "--db", str(tmp_path / "kb.db"), *asked], cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert done.returncode == 2 and "Traceback" not in done.stderr, (done.returncode, done.stderr)
    assert out == ">&-" or "could not be written" in done.stderr, done.stderr


@pytest.mark.parametrize("gone", [BrokenPipeError(32, "Broken pipe"), OSError(22, "Invalid argument")], ids=["Linux", "Windows"])
@pytest.mark.parametrize("asked", [["--json"], ["--since", "2026-12-24"]], ids=["a ledger", "a refusal"])
@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL is read by the smoke test")
def test_l3_the_same_by_what_each_system_calls_a_pipe_that_nobody_reads(live, tmp_path, monkeypatch, gone, asked):
    """Windows calls it an invalid argument. The stand-in for stdout raises it once its first line is out."""
    import io
    from scripts import unit_ledger
    write(live, work_unit_id="case-1")
    live.services.lineage.conn.commit()

    class Closed(io.TextIOBase):
        said, sink = 0, (tmp_path / "sink").open("w")
        fileno = lambda self: self.sink.fileno()                                                                # noqa: E731

        def write(self, text):
            if self.said:
                raise gone
            self.said += text.count("\n")
            return len(text)
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", Closed())
        code = unit_ledger.main(["--db", str(tmp_path / "kb.db"), *asked])
    Closed.sink.close()
    assert code == 2


def test_l3_over_a_url_a_table_that_cannot_be_seen_is_not_called_an_old_store(live, monkeypatch, capsys):
    """A role that was given no read of a table sees none. The store stands in for a database here, and lacks one."""
    from scripts import unit_ledger
    monkeypatch.setattr(unit_ledger, "TABLES", (*unit_ledger.TABLES, "a_table_nobody_made"))
    for name, value in (("is_url", lambda _db: True), ("store_line", lambda _db: "database: one"), ("store_exists", lambda _db: (True, "")),
                        ("open_read_only", lambda *_a, **_k: live.services.lineage.conn)):
        monkeypatch.setattr(unit_ledger, name, value)
    monkeypatch.setattr("backend.store.as_database", lambda conn: SimpleNamespace(has_table=conn.has_table, execute=conn.execute, close=lambda: None))
    assert unit_ledger.main(["--db", "postgresql://nobody@nowhere/one"]) == 2
    said = capsys.readouterr().out
    assert "a_table_nobody_made" in said and "GRANT" in said and "older than the ledger" in said and unit_ledger.OLDER not in said, said


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL is read by the smoke test")
def test_l3_what_cannot_be_read_is_said_in_words_and_never_as_a_disagreement(planned, tmp_path):
    """Exit 1 is one thing: the two counts differ. Whatever else goes wrong is exit 2, and no traceback."""
    from backend.memory.lineage import LineageStore

    def said(db, *more) -> str:
        code, out, err = _run(db, *more)
        assert code == 2 and "Traceback" not in out + err and out.splitlines()[1].startswith("unit_ledger: "), (code, out, err)
        return out
    (tmp_path / "other.db").write_bytes(b"no store at all, and long enough to be read as one by its size alone" * 20)
    (tmp_path / "empty.db").write_bytes(b"")
    kb = tmp_path / "kb.db"
    assert "is not a file" in said(tmp_path / "none.db") and "is not a file" in said(tmp_path)
    assert "too long" in said(tmp_path / ("x" * 300)).lower() or os.name == "nt"
    assert "file is not a database" in said(tmp_path / "other.db") and "older than the ledger" in said(tmp_path / "empty.db")
    assert "a date has no zone" in said(kb, "--since", "2026-12-24") and "OverflowError" in said(kb, "--since", "0001-01-01T00:00:00+14:00")
    own = LineageStore(tmp_path / "interceptor.db")
    own.record_turn(query="", injected=[], contradictions=[], model_id="m", response_text="", prompt_prefix="", record_scope="intercepted")
    own.close()
    for _started in range(2):
        assert "an interceptor's own store" in said(tmp_path / "interceptor.db")
        LineageStore(tmp_path / "interceptor.db").close()
    write(planned, claims=[(planned.ids["a"], 0.5, True)], classification="SECRET", citation_test=NOW)
    assert "several levels (SECRET, not declared): name one with --classification" in said(kb)
    code, out, _err = _run(kb, "--classification", "SECRET")
    assert code == 0 and "level: SECRET; records at other levels are not read (not declared)" in out and "counters not held against the record" in out
    conn = planned.services.lineage.conn
    conn.execute("UPDATE lineage_records SET injected_json = '[{' WHERE lineage_id = ?", (planned.records["r4"].lineage_id,))
    conn.commit()
    assert f"the sources of record {planned.records['r4'].lineage_id} cannot be read" in said(kb, "--classification", "not declared")


@pytest.mark.parametrize("text", ["[{", "null", "7", "[1]", '["x"]', '[{"belief_id": "abc"}]', '[{"belief_id": [1]}]', '{"belief_id": 3}'])
def test_l3_a_record_whose_sources_cannot_be_read_is_named_whatever_stands_there(live, text):
    from backend.one_level import View
    record = write(live, claims=[(claim(live, "hobbern yard"), 0.5, True)], citation_test=NOW)
    live.services.lineage.conn.execute("UPDATE lineage_records SET injected_json = ?", (text,))
    with pytest.raises(ValueError, match=f"the sources of record {record.lineage_id} cannot be read"):
        ledger.read(live.services.lineage.conn, View("not declared"))


@pytest.mark.parametrize("cut, agrees", [(lambda r: r, True), (lambda r: r[2:], False), (lambda r: r[:-2], False), (lambda r: [], False),
                                         (lambda r: [*r, r[-1]], False)],
                         ids=["none", "the first two", "the last two", "all of them", "one read twice"])
def test_l1_a_record_the_read_loses_is_a_difference(live, monkeypatch, cut, agrees):
    one = claim(live, "hobbern yard")
    for _n in range(6):
        write(live, claims=[(one, 0.5, True)], citation_test=NOW)
    real = Window.records
    monkeypatch.setattr(Window, "records", lambda self, conn: cut(sorted(real(self, conn), key=lambda r: r["ts"])))
    both = read(live)["reconciliation"]
    assert both["agrees"] is agrees and (agrees or both["differences"]["records"] == len(cut(list(range(6)))) - 6), both


@pytest.mark.parametrize("meanwhile", ["a turn ends", "one ends whose clock was set back", "a claim is marked"])
def test_l1_what_happens_while_it_reads_is_no_difference(live, monkeypatch, meanwhile):
    a, b = claim(live, "hobbern yard"), claim(live, "brastor gate")
    first = write(live, claims=[(b, 0.5, True)], citation_test=NOW)
    write(live, claims=[(a, 0.5, True)], citation_test=NOW)
    real, conn = Window.records, live.services.lineage.conn

    def then(self, c):
        rows = real(self, c)
        if meanwhile == "a claim is marked":
            claim(live, "brastor gate", classification="SECRET")
        else:
            late = write(live, claims=[(a, 0.5, True)], citation_test=NOW)
            if "clock" in meanwhile:
                conn.execute("UPDATE lineage_records SET ts = ? WHERE lineage_id = ?", (first.ts - 1, late.lineage_id))
                conn.commit()
        return rows
    monkeypatch.setattr(Window, "records", then)
    assert read(live)["reconciliation"]["agrees"] is True


def test_l1_a_turn_that_got_no_answer_is_still_untested_when_it_is_disposed_of(live):
    record = write(live, claims=[(claim(live, "hobbern yard"), 0.5, False)], response_text="", answer_text="", citation_test=NOW)
    for disposed in (False, True):
        if disposed:
            assert live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).status_code == 200
            live.services.lineage.tombstone(record.lineage_id, chain=live.services.archive_chain, actor=ACTOR, reason="asked to")
        total = read(live)["totals"]
        assert (total["sources"]["not_tested"], total["sources"]["not_used"], total["records_judged"]) == (1, 0, 0), disposed


@pytest.mark.parametrize("module, old, new, form", [
    ("backend.memory.lineage", '"SELECT r.lineage_id, r.ts, r.work_unit_id, r.record_scope, r.learning_mode, r.citation_test, r.injected_json, "',
     '"SELECT r.accountable_identity, COUNT(r.accountable_identity) AS n, r.injected_json, "', "sql:adds_up"),
    ("backend.ledger", "    claims = traces.claims_now(conn, total[\"_claims\"], {})\n",
     "    claims = traces.claims_now(conn, total[\"_claims\"], {})\n    by = {r['closed_by']: r for r in rows}\n", "py:comprehension-key"),
], ids=["counted in its statement", "grouped by who closed the unit"])
def test_witness_a_ledger_that_adds_up_by_a_person_is_named(live, module, old, new, form):
    """The spec's exit: the just-culture guard, which reads the whole backend."""
    from tests.test_just_culture_guard import planted_hits
    assert planted_hits(live.client.app, module, (old, new)) == [form]
