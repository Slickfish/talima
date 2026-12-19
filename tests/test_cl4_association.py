"""CL-4: outcome-steered association, built switched off (run/specs/CL-4.md, S4's sentinels).

Each drives the app: a real turn through `/chat` with a stub model, then a confirmed outcome on its record through
`/outcome/confirm`. Off, the turn is today's update and the outcome's response today's; on, the turn lays traces and
moves no edge, and an outcome moves exactly the record's traced edges inside the envelope, each move a sealed row.
Frozen, nothing is written and every attempt is counted.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.kb.granularity import Granularity
from backend.server import create_app, create_services

TOKEN = "cl4-token"
H = {"Authorization": f"Bearer {TOKEN}"}
SETTING = "NEXUS_ASSOCIATION_OUTCOMES"
QUESTION = "what was the qtc change at 600mg?"
PERMITS = {"version": "cl4-permits", "max_delta": 0.5, "movable_classes": ["asserted", "association"],
           "reason": "CL-4 fixture", "confirmed": True}


class _Answering:
    async def stream_chat(self, model, messages, num_ctx=8192):
        yield "The QTc change at 600mg was 11.4ms."

    async def get_embedding(self, text): return [0.0] * 768
    async def list_models(self): return []
    async def health(self): return False


class _Silent(_Answering):
    async def stream_chat(self, model, messages, num_ctx=8192):
        yield "I cannot say."


def _rig(tmp_path, monkeypatch, switch: str, learning: str = "live", envelope: dict | None = PERMITS,
         provider=None):
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv(SETTING, switch)
    monkeypatch.setenv("NEXUS_LEARNING", learning)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    svc = create_services(kb_db_path=tmp_path / "kb.db", chroma_dir=tmp_path / "chroma",
                          eval_log_path=tmp_path / "m.jsonl", archive_db_path=tmp_path / "a.db",
                          snapshots_dir=tmp_path / "snap", provider=provider or _Answering())
    svc.store.add(subject="qtc change at 600mg", relation="was", object="11.4ms", weight=0.8, tier=1,
                  granularity=Granularity.TOPIC, source="human_assertion")
    client = TestClient(create_app(svc))
    if envelope is not None:
        assert client.post("/governance/envelope/confirm", json=envelope, headers=H).status_code == 200
    return svc, client


def _turn(client) -> tuple:
    r = client.post("/chat", json={"message": QUESTION}, headers=H)
    frames = {}
    for block in r.text.split("\n\n"):
        lines = block.split("\n")
        if lines and lines[0].startswith("event: "):
            data = next((l[6:] for l in lines if l.startswith("data: ")), None)
            frames[lines[0][7:]] = json.loads(data) if data else None
    assert frames.get("done", {}).get("lineage_id"), "the turn wrote no record"
    return frames["done"]["lineage_id"], frames


def _outcome(client, lineage_id, direction="confirming", magnitude=0.2, references=None):
    return client.post("/outcome/confirm", headers=H, json={
        "event_type": "qc", "decision": "pass", "direction": direction, "magnitude": magnitude,
        "references": references or {"lineage_id": lineage_id}, "confirmed": True})


def _weights(svc) -> dict:
    return {(e.source, e.target): e.weight for e in svc.hippocampus.edges()}


def _rows(svc, sql: str) -> list:
    return [dict(r) for r in svc.recalibration.conn.execute(sql)]


def test_off_the_turn_is_todays_update_and_the_outcome_todays_response(tmp_path, monkeypatch):
    svc, client = _rig(tmp_path, monkeypatch, "off")
    before = _weights(svc)
    lineage_id, frames = _turn(client)
    assert frames["hebbian_update"]["strengthened"] > 0, "off, the turn's update ran as today"
    assert _weights(svc) != before
    resp = _outcome(client, lineage_id).json()
    assert "association" not in resp, "off, the outcome's response is today's"
    assert _rows(svc, "SELECT * FROM association_traces") == []
    assert _rows(svc, "SELECT * FROM association_events") == []


def test_on_no_outcome_moves_no_edge(tmp_path, monkeypatch):
    """Sentinel (a): with no outcome, no edge moves by this path. The turn's claim ingestion still folds each
    retrieved claim into the graph as its own edge at its stored weight, as it does today in both positions (the
    claim path, `assemble_context`); the update forms, strengthens, weakens and prunes nothing, so after two turns
    the graph holds that edge alone, at the claim's weight. Off, the same turns strengthen it and form others."""
    svc, client = _rig(tmp_path, monkeypatch, "on")
    _turn(client)
    _turn(client)
    assert _weights(svc) == {("qtc change at 600mg", "11.4ms"): 0.8}, _weights(svc)
    assert len(_rows(svc, "SELECT * FROM association_traces")) > 0, "non-vacuity: the turns laid traces"
    assert _rows(svc, "SELECT * FROM association_events") == []
    monkeypatch.setenv(SETTING, "off")
    _turn(client)
    after = _weights(svc)
    assert after[("qtc change at 600mg", "11.4ms")] != 0.8 and len(after) > 1, "witness: off, the update moves edges"


def test_on_a_confirming_outcome_moves_exactly_the_records_traced_edges(tmp_path, monkeypatch):
    """Sentinel (c): each traced edge of the record moves by magnitude x faded eligibility, inside the envelope; an
    edge the record did not trace does not move; another record's traces do not move."""
    svc, client = _rig(tmp_path, monkeypatch, "on")
    first, _f = _turn(client)
    second, _f = _turn(client)
    svc.hippocampus.add_edge(__import__("backend.cortex.edges", fromlist=["SynapticEdge"]).SynapticEdge(
        source="untraced-a", target="untraced-b", weight=0.3))
    traced = {(r["source"], r["target"]): r["eligibility"]
              for r in _rows(svc, f"SELECT * FROM association_traces WHERE lineage_id = '{first}'")}
    before = _weights(svc)
    resp = _outcome(client, first, magnitude=0.2).json()
    assert resp["association"]["traced"] == len(traced) and resp["association"]["moved"] == len(traced), resp
    after = _weights(svc)
    for (s, t), e in traced.items():
        assert after[(s, t)] == pytest.approx(min(1.0, before.get((s, t), 0.0) + 0.2 * e), abs=1e-6), (s, t)
    assert after[("untraced-a", "untraced-b")] == 0.3
    events = _rows(svc, "SELECT * FROM association_events")
    assert {e["lineage_id"] for e in events} == {first}, "only the named record's traces moved"
    assert all(e["applied"] == 1 and e["outcome_ref"] == resp["event_id"] for e in events)


def test_a_contradicting_outcome_weakens_and_moves_no_missing_edge(tmp_path, monkeypatch):
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)
    traced = {(r["source"], r["target"]) for r in
              _rows(svc, f"SELECT * FROM association_traces WHERE lineage_id = '{lineage_id}'")}
    before = _weights(svc)
    held = {p for p in traced if p in before}
    assert held and traced - held, "non-vacuity: some traced pairs have an edge and some do not"
    resp = _outcome(client, lineage_id, direction="contradicting", magnitude=0.2).json()["association"]
    after = _weights(svc)
    for p in held:
        assert after[p] < before[p], p
    for p in traced - held:
        assert p not in after, "a contradicting outcome formed an edge"
    rules = {(e["source"], e["target"]): e["refusal_rule"] for e in _rows(svc, "SELECT * FROM association_events")}
    assert {rules[p] for p in traced - held} == {"no_edge"}
    assert resp["moved"] == len(held) and resp["refused"] == len(traced - held)


def test_under_v0_immovable_every_move_is_refused_and_recorded(tmp_path, monkeypatch):
    """Sentinel (b): the shipped envelope permits nothing: no edge moves, and each attempt is a sealed row."""
    svc, client = _rig(tmp_path, monkeypatch, "on", envelope=None)
    lineage_id, _f = _turn(client)
    before = _weights(svc)
    resp = _outcome(client, lineage_id).json()["association"]
    assert resp["moved"] == 0 and resp["refused"] == resp["traced"] > 0, resp
    assert _weights(svc) == before
    events = _rows(svc, "SELECT * FROM association_events")
    assert {e["refusal_rule"] for e in events} == {"class_not_movable"} and all(e["applied"] == 0 for e in events)


def test_a_move_over_max_delta_or_past_cumulative_max_is_refused(tmp_path, monkeypatch):
    """Sentinel (d): a move never exceeds the envelope. Every traced eligibility here is 0.4 or 1.0, so a magnitude
    of 0.5 exceeds a max_delta of 0.1 for all of them; at 0.1 a pair moves 0.04 or 0.1, and the second outcome on the
    same pairs takes each past a cumulative_max of 0.05, which is refused."""
    tight = {**PERMITS, "version": "cl4-tight", "max_delta": 0.1, "cumulative_max": 0.05}
    svc, client = _rig(tmp_path, monkeypatch, "on", envelope=tight)
    first, _f = _turn(client)
    over = _outcome(client, first, magnitude=0.5).json()["association"]
    assert over["moved"] == 0 and over["refused"] == over["traced"] > 0
    assert {e["refusal_rule"] for e in _rows(svc, "SELECT * FROM association_events")} == {"max_delta"}
    for _ in range(2):
        lineage_id, _f = _turn(client)
        _outcome(client, lineage_id, magnitude=0.1)
    rules = [e["refusal_rule"] for e in _rows(svc, f"SELECT * FROM association_events WHERE lineage_id != '{first}'")]
    assert "cumulative_max" in rules and "" in rules, rules
    totals = _rows(svc, "SELECT source, target, CAST(SUM(ABS(delta)) AS REAL) AS t FROM association_events "
                        "WHERE applied = 1 GROUP BY source, target")
    assert totals and all(r["t"] <= 0.05 + 1e-9 for r in totals), totals


def test_frozen_lays_no_trace_and_moves_no_edge_and_counts_each(tmp_path, monkeypatch):
    """Sentinel (e): under NEXUS_LEARNING=frozen both writers refuse, write nothing and count every attempt."""
    from backend.learning import skipped_writes
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)                       # live: the trace laid, to give the frozen outcome work
    assert _rows(svc, "SELECT * FROM association_traces")
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    before_skips = dict(skipped_writes().get("by_method", {}))
    traces_before = len(_rows(svc, "SELECT * FROM association_traces"))
    weights = _weights(svc)
    _turn(client)
    resp = _outcome(client, lineage_id).json()["association"]
    after_skips = skipped_writes().get("by_method", {})
    assert len(_rows(svc, "SELECT * FROM association_traces")) == traces_before
    assert _rows(svc, "SELECT * FROM association_events") == []
    assert _weights(svc) == weights
    assert resp["skipped_frozen"] == resp["traced"] > 0 and resp["moved"] == 0
    for method in ("AssociationStore.lay_traces", "AssociationStore.move"):
        assert after_skips.get(method, 0) > before_skips.get(method, 0), method


def test_neutral_and_an_outcome_naming_claims_only_move_nothing(tmp_path, monkeypatch):
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)
    before = _weights(svc)
    neutral = _outcome(client, lineage_id, direction="neutral").json()["association"]
    assert neutral["moved"] == neutral["refused"] == 0
    claims = _outcome(client, lineage_id, references={"belief_ids": [1]}).json()
    assert "association" not in claims
    assert _weights(svc) == before and _rows(svc, "SELECT * FROM association_events") == []


def test_each_move_is_sealed_and_a_tampered_row_is_named(tmp_path, monkeypatch):
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)
    _outcome(client, lineage_id)
    assert svc.recalibration.verify_governance_records()["verdict"] == "intact"
    keys = {k for k, _h in svc.recalibration.unsealed()}
    events = _rows(svc, "SELECT * FROM association_events")
    assert {e["event_id"] for e in events} <= keys, "every move waits for the seal"
    svc.recalibration.conn.execute("UPDATE association_events SET delta = 0.49 WHERE event_id = ?",
                                   (events[0]["event_id"],))
    svc.recalibration.conn.commit()
    report = svc.recalibration.verify_governance_records()
    named = [f for f in report["row"]["failures"] if f["table"] == "association_events"]
    assert report["verdict"] != "intact" and [f["key"] for f in named] == [events[0]["event_id"]], report


def test_the_trace_fades_and_an_expired_one_is_refused():
    from backend.memory import association as a
    day = a.DAY_SECONDS
    assert a.faded(1.0, 0) == 1.0
    assert a.faded(1.0, a.HALF_LIFE_DAYS * day) == pytest.approx(0.5)
    assert a.faded(2.0, 2 * a.HALF_LIFE_DAYS * day) == pytest.approx(0.5)
    assert a.faded(1.0, (a.HORIZON_HALF_LIVES + 0.01) * a.HALF_LIFE_DAYS * day) == 0.0
    assert a.faded(1.0, -5.0) == 1.0, "a clock that runs back fades nothing"


def test_an_expired_trace_moves_nothing_and_is_recorded(tmp_path, monkeypatch):
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)
    from backend.memory import association as a
    svc.recalibration.conn.execute("UPDATE association_traces SET ts = ts - ?",
                                   ((a.HORIZON_HALF_LIVES + 1) * a.HALF_LIFE_DAYS * a.DAY_SECONDS,))
    svc.recalibration.conn.commit()
    before = _weights(svc)
    resp = _outcome(client, lineage_id).json()["association"]
    assert resp["moved"] == 0 and resp["refused"] == resp["traced"] > 0
    assert {e["refusal_rule"] for e in _rows(svc, "SELECT * FROM association_events")} == {"trace_expired"}
    assert _weights(svc) == before


def test_stats_declare_the_switch_and_the_counts(tmp_path, monkeypatch):
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)
    _outcome(client, lineage_id)
    stats = client.get("/cortex/stats", headers=H).json()["association"]
    assert stats["mode"] == "on" and stats["traces"] > 0 and stats["events_applied"] > 0
    assert stats["half_life_days"] == 7.0 and stats["movable_class"] == "association"
    monkeypatch.setenv("NEXUS_ASSOCIATION_OUTCOMES", "off")
    assert client.get("/cortex/stats", headers=H).json()["association"]["mode"] == "off"


def test_the_traced_pairs_are_the_pairs_the_update_strengthens(tmp_path, monkeypatch):
    """The two pairings may not drift: what a turn would trace is what today's update would strengthen."""
    svc, client = _rig(tmp_path, monkeypatch, "off")
    _turn(client)                                            # the graph has nodes and edges
    from backend.cortex.hebbian import HebbianUpdater
    from backend.cortex.propagation import ActivationMap
    from backend.memory.hippocampus import Hippocampus
    fired = ("qtc", "change", "mg", "11.4ms", "qtc", "600mg")      # a node fires twice under the full pairing
    for mode in ("topk", "full"):
        monkeypatch.setenv("NEXUS_HEBBIAN_PAIRING", mode)
        act = ActivationMap(activations={n: 0.9 - 0.01 * i for i, n in enumerate(dict.fromkeys(fired))},
                            fired_sequence=[(n, 0) for n in fired])
        hebbian = HebbianUpdater()
        pairs, nothing = hebbian.eligible_pairs(act)
        assert nothing.strengthened == nothing.formed == nothing.weakened == 0
        hippo = Hippocampus()
        hebbian.update(hippo, act)
        moved = {(e.source, e.target) for e in hippo.edges()}
        assert {(s, t) for s, t, _m in pairs} == moved, mode


def test_under_the_recalibration_kill_switch_no_edge_moves_and_each_is_recorded(tmp_path, monkeypatch):
    """S.2's kill switch stops this path too, by S.2's own rule name."""
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)
    monkeypatch.setenv("NEXUS_RECALIBRATION", "off")
    before = _weights(svc)
    resp = _outcome(client, lineage_id).json()["association"]
    assert resp["moved"] == 0 and resp["refused"] == resp["traced"] > 0
    assert {e["refusal_rule"] for e in _rows(svc, "SELECT * FROM association_events")} == {"recalibration_disabled"}
    assert _weights(svc) == before


def test_a_move_is_clamped_to_the_envelopes_ceiling_and_persisted_when_it_moves(tmp_path, monkeypatch):
    """Two confirming outcomes take the claim's own edge past 1.0: it stops at the ceiling, and the row the graph store
    holds is the moved weight before any turn or cycle persists the graph."""
    from backend.memory.graph_store import HebbianGraphStore
    from backend.memory.hippocampus import Hippocampus
    svc, client = _rig(tmp_path, monkeypatch, "on")
    edge = ("qtc change at 600mg", "11.4ms")
    for _ in range(2):
        lineage_id, _f = _turn(client)
        _outcome(client, lineage_id, magnitude=0.5)
    assert _weights(svc)[edge] == 1.0, _weights(svc)[edge]
    rows = _rows(svc, "SELECT weight_before, weight_after, delta FROM association_events "
                      f"WHERE source = '{edge[0]}' AND target = '{edge[1]}' AND applied = 1")
    assert any(r["weight_before"] + r["delta"] > 1.0 and r["weight_after"] == 1.0 for r in rows), rows
    fresh = Hippocampus()
    HebbianGraphStore(tmp_path / "kb.db").load_into(fresh)
    stored = {(e.source, e.target): e.weight for e in fresh.edges()}
    assert stored[edge] == 1.0 and all(stored[p] == w for p, w in _weights(svc).items() if p in stored)


def test_a_traces_eligibility_is_the_multiplier_the_update_would_apply():
    """Confirmed targets carry the confirmed multiplier, surprised ones the surprise multiplier, others the plain
    one; under the full pairing a pair that fires twice carries both."""
    from backend.cortex.hebbian import DEFAULT_STRENGTHEN_MULT, HebbianUpdater
    from backend.cortex.predictive import CONFIRMED_MULTIPLIER, SURPRISE_MULTIPLIER
    from backend.cortex.propagation import ActivationMap

    class _Error:
        high_surprise = {"b"}
        confirmed = {"c"}
    act = ActivationMap(activations={"a": 0.9, "b": 0.8, "c": 0.7, "d": 0.6},
                        fired_sequence=[("a", 0), ("b", 0), ("c", 0), ("d", 0), ("a", 1), ("b", 1)])
    import os
    old = os.environ.get("NEXUS_HEBBIAN_PAIRING")
    os.environ["NEXUS_HEBBIAN_PAIRING"] = "full"
    try:
        pairs = {(s, t): m for s, t, m in HebbianUpdater().eligible_pairs(act, error=_Error())[0]}
    finally:
        if old is None:
            os.environ.pop("NEXUS_HEBBIAN_PAIRING", None)
        else:
            os.environ["NEXUS_HEBBIAN_PAIRING"] = old
    S, C, P = SURPRISE_MULTIPLIER, CONFIRMED_MULTIPLIER, DEFAULT_STRENGTHEN_MULT
    # (a, b) fires three times in [a, b, c, d, a, b]: positions 0-1, 0-5 and 4-5; b is surprised each time.
    assert pairs == {("a", "b"): 3 * S, ("a", "c"): C, ("a", "d"): P, ("b", "c"): C, ("b", "d"): P, ("b", "a"): P,
                     ("c", "d"): P, ("c", "a"): P, ("c", "b"): S, ("d", "a"): P, ("d", "b"): S}, pairs


def test_frozen_the_edge_persist_writes_nothing_and_counts(tmp_path, monkeypatch):
    """`save_edges` asks the freeze itself, as `save` does: frozen, no row is written and each edge is counted."""
    from backend.cortex.edges import SynapticEdge
    from backend.learning import skipped_writes
    from backend.memory.graph_store import HebbianGraphStore
    from backend.memory.hippocampus import Hippocampus
    store = HebbianGraphStore(tmp_path / "g.db")
    edge = SynapticEdge(source="x", target="y", weight=0.4)
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    before = skipped_writes()["by_method"].get("HebbianGraphStore.save_edges", 0)
    assert store.save_edges([edge]) == 0
    assert skipped_writes()["by_method"].get("HebbianGraphStore.save_edges", 0) == before + 1
    fresh = Hippocampus()
    assert store.load_into(fresh) == 0
    monkeypatch.setenv("NEXUS_LEARNING", "live")
    assert store.save_edges([edge]) == 1 and store.load_into(fresh) == 1


# ---- R1: the verifier's five must-fix, each seen failing first --------------------------------------------------
def test_a_failed_record_write_leaves_every_edge_where_it_was(tmp_path, monkeypatch):
    """CL-4's verifier (1): the live graph moved before the rows were written, so a failed INSERT left an edge moved
    in memory with no row, and the next persist stored it. The rows are written first; a failure moves nothing."""
    from backend.kb.recalibration import Actor
    from backend.memory.graph_store import HebbianGraphStore
    from backend.memory.hippocampus import Hippocampus
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)
    before = _weights(svc)
    real = svc.association.conn

    class _Failing:
        def executemany(self, sql, rows):
            if "INSERT INTO association_events" in sql:
                raise RuntimeError("database is locked")
            return real.executemany(sql, rows)

        def __getattr__(self, name):
            return getattr(real, name)
    svc.association.conn = _Failing()
    with pytest.raises(RuntimeError):
        svc.association.move(lineage_id=lineage_id, direction="confirming", magnitude=0.2, outcome_ref="planted",
                             actor=Actor("cl4", "person", "local"))
    svc.association.conn = real
    assert _weights(svc) == before, "an edge moved with no row"
    fresh = Hippocampus()
    HebbianGraphStore(tmp_path / "kb.db").load_into(fresh)
    assert all(before.get((e.source, e.target)) == e.weight for e in fresh.edges())


def test_on_the_turns_frame_says_no_prune_ran(tmp_path, monkeypatch):
    """CL-4's verifier (2): with the switch on the frame said `pruned: 0, protection: "ok"` for a prune that never
    ran. It says `pruned: null` and `protection: "not_run"`."""
    svc, client = _rig(tmp_path, monkeypatch, "on")
    _lineage_id, frames = _turn(client)
    frame = frames["hebbian_update"]
    assert frame["pruned"] is None and frame["protection"] == "not_run", frame
    assert frame["strengthened"] == frame["weakened"] == frame["formed"] == 0


def test_an_outcome_on_a_record_that_resolves_no_claim_moves_nothing_and_says_so(tmp_path, monkeypatch):
    """CL-4's verifier (3): an outcome naming a record whose answer cited nothing is refused (`no_beliefs_resolved`,
    recorded as not accepted) before any move; its traced edges move by no refused act, and the response says so."""
    svc, client = _rig(tmp_path, monkeypatch, "on", provider=_Silent())
    lineage_id, _f = _turn(client)
    traced = len(_rows(svc, f"SELECT * FROM association_traces WHERE lineage_id = '{lineage_id}'"))
    assert traced > 0, "non-vacuity: the turn laid traces"
    before = _weights(svc)
    r = _outcome(client, lineage_id)
    assert r.status_code == 422 and r.json()["error"] == "no_beliefs_resolved"
    assert r.json()["association"] == {"mode": "on", "traced": traced, "moved": 0, "refused": 0, "skipped_frozen": 0,
                                       "not_moved": "no_beliefs_resolved"}, r.json()
    assert _weights(svc) == before and _rows(svc, "SELECT * FROM association_events") == []


def test_a_contradicting_move_on_a_retrieved_claims_edge_is_undone_at_its_next_retrieval(tmp_path, monkeypatch):
    """CL-4's verifier (4): the claim path keeps the higher of an edge's weight and its claim's, so a contradicting
    move on a retrieved claim's own edge is undone the next time the claim is retrieved; a confirming move is not.
    Shown here, and declared on every page that describes CL-4 (test_the_pages_declare_the_claim_paths_asymmetry)."""
    svc, client = _rig(tmp_path, monkeypatch, "on")
    edge = ("qtc change at 600mg", "11.4ms")
    lineage_id, _f = _turn(client)
    _outcome(client, lineage_id, direction="contradicting", magnitude=0.2)
    assert _weights(svc)[edge] == pytest.approx(0.6, abs=1e-6)
    _turn(client)
    assert _weights(svc)[edge] == 0.8, "the claim path restored the claim's weight"


CL4_PAGES = ("CLAUDE.md", "docs/CONTRACTS.md", "CHANGELOG.md")


def test_the_pages_declare_the_claim_paths_asymmetry_and_say_no_more_than_the_turn_does():
    """CL-4's verifier (4): CHANGELOG said "a turn moves no edge of the association graph", false for the claim path.
    Each page that describes CL-4 says the claim path still folds a retrieved claim in at its weight and that a
    contradicting move on its edge is undone at the claim's next retrieval; none says the turn moves no edge."""
    import re
    from tests._tracked import REPO
    for page in CL4_PAGES:
        path = REPO / page
        if not path.is_file():
            continue                                    # the public tree holds no CLAUDE.md
        raw = path.read_text(encoding="utf-8")
        start = raw.index("Outcome-steered association")
        ends = [i for i in (raw.find("\n\n", start), raw.find("\n- ", start)) if i > 0]
        section = " ".join(raw[start:min(ends) if ends else len(raw)].split())
        assert not re.search(r"moves no edge of the association graph", section), page
        assert ("below the claim's own weight is undone, as far as that weight, the next time the claim is "
                "retrieved") in section, page


def test_off_a_refused_outcome_is_todays_response(tmp_path, monkeypatch):
    """R1's mutants: off, an outcome refused before any move (`no_beliefs_resolved`) answers as it did before CL-4,
    with no `association` key."""
    svc, client = _rig(tmp_path, monkeypatch, "off", provider=_Silent())
    lineage_id, _f = _turn(client)
    r = _outcome(client, lineage_id)
    assert r.status_code == 422 and r.json()["error"] == "no_beliefs_resolved"
    assert set(r.json()) == {"error", "detail", "event_id", "recorded"}, r.json()


# ---- R2: delta check 1's must-fix, each seen failing first -------------------------------------------------------
def test_a_failed_commit_leaves_no_row_for_a_later_write_to_commit(tmp_path, monkeypatch):
    """Delta check 1 (M1): when the commit failed the rows stayed open on the shared governance connection, and the
    next governance write committed them: rows saying applied for edges that never moved. A failure rolls back."""
    from backend.kb.recalibration import Actor
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)
    before = _weights(svc)
    real = svc.association.conn

    class _Failing:
        def commit(self):
            raise RuntimeError("database is locked")

        def __getattr__(self, name):
            return getattr(real, name)
    svc.association.conn = _Failing()
    with pytest.raises(RuntimeError):
        svc.association.move(lineage_id=lineage_id, direction="confirming", magnitude=0.2, outcome_ref="planted",
                             actor=Actor("cl4", "person", "local"))
    svc.association.conn = real
    real.commit()                    # the next write on the shared connection commits whatever was left open
    assert _rows(svc, "SELECT * FROM association_events") == [], "a row records a move that never happened"
    assert _weights(svc) == before


def test_a_contradicting_move_that_leaves_the_edge_above_the_claims_weight_survives_its_next_retrieval(
        tmp_path, monkeypatch):
    """Delta check 1 (M2b): the claim path keeps the higher of an edge's weight and its claim's, so a contradicting
    move is undone at the claim's next retrieval only when it took the edge below the claim's weight."""
    svc, client = _rig(tmp_path, monkeypatch, "on")
    edge = ("qtc change at 600mg", "11.4ms")
    first, _f = _turn(client)
    _outcome(client, first, "confirming", 0.2)
    assert _weights(svc)[edge] == pytest.approx(1.0, abs=1e-6)
    second, _f = _turn(client)
    traced = {(r["source"], r["target"]) for r in
              _rows(svc, f"SELECT * FROM association_traces WHERE lineage_id = '{second}'")}
    assert edge in traced, "non-vacuity: the second turn traced the claim's own edge"
    _outcome(client, second, "contradicting", 0.1)
    moved = _weights(svc)[edge]
    assert 0.8 < moved < 1.0, moved
    _turn(client)
    assert _weights(svc)[edge] == moved, "the claim path kept the higher weight: the move stands"


#: The three-factor rule's own words, one word allowed between the verb and "only when" (delta check 2, MF4).
ONLY_WHEN = __import__("re").compile(r"\b(?:changes?|moves?)\b(?:\s+\w+)?\s+only\s+when\b")
CL4_SENTENCE_PAGES = ("CLAUDE.md", "docs/CONTRACTS.md", "CHANGELOG.md", "docs/INTEGRATION_REFERENCE.md",
                      "docs/INTEGRATION_REFERENCE.html")


def cl4_sentence_problems(texts: dict) -> list:
    """Every sentence of the five pages, read for what it says of CL-4 (delta check 1, M2): one saying the turn
    "moves no edge" says by what (co-activity, or this path); one saying a contradicting move is "undone" says when
    (only below the claim's weight); one about an outcome that "resolves no claim" names the refusal."""
    import re
    problems = []
    for page in CL4_SENTENCE_PAGES:
        if page not in texts:
            continue
        plain = re.sub(r"<[^>]+>", " ", texts[page])
        for s in re.split(r"\n\s*\n|(?<=[.;])\s+|\s\|\s", plain):
            s = " ".join(s.split())
            low = s.lower()
            if "moves no edge" in low and not ("co-activity" in low or "by this path" in low):
                problems.append(f"{page}: says the turn moves no edge without saying by what: {s[:90]!r}")
            if "undone" in low and "retriev" in low and "below" not in low:
                problems.append(f"{page}: says a move is undone at a retrieval without saying when: {s[:90]!r}")
            if "resolves no claim" in low and "no_beliefs_resolved" not in low:
                problems.append(f"{page}: says an outcome resolving no claim is refused without naming the refusal: "
                                f"{s[:90]!r}")
            elif re.search(r"\brecords?\s+resolves\s+no\s+claim", low):
                problems.append(f"{page}: ties the refusal to the record, which `belief_ids` beside it overrule: "
                                f"{s[:90]!r}")
            if re.search(r"\bcarr(?:y|ies)\b.*\bassociation\b", low) and "lineage_id" not in low:
                problems.append(f"{page}: says a response carries `association` without the `lineage_id` it needs "
                                f"(delta check 2): {s[:90]!r}")
            if ONLY_WHEN.search(low) and "stored weight" not in low:
                problems.append(f"{page}: says an edge changes only when an outcome follows without limiting it to "
                                f"the stored weight (delta check 2): {s[:90]!r}")
    return problems


def test_the_sentence_check_names_each_plain_member_in_a_table_row_markup_or_capitals():
    """The witness (OQ-16 rule 1): each planted sentence, in a page whose own sentences pass, is named once; the
    qualified forms pass."""
    from tests._tracked import REPO
    texts = {p: (REPO / p).read_text(encoding="utf-8") for p in CL4_SENTENCE_PAGES if (REPO / p).is_file()}
    clean = cl4_sentence_problems(texts)
    for page, plant, what in (
            ("docs/INTEGRATION_REFERENCE.md", "\n| 20 | `x` | object | With it on the turn Moves no edge |\n",
             "moves no edge"),
            ("docs/INTEGRATION_REFERENCE.html", "\n<li>a contradicting move is <em>undone</em> when the claim is "
                                                "<code>retrieved</code></li>\n", "undone at a retrieval"),
            ("CHANGELOG.md", "\n- An outcome whose record resolves no claim is refused (`no_beliefs_resolved`).\n",
             "ties the refusal to the record"),
            ("docs/CONTRACTS.md", "\nAn outcome that resolves no claim is refused before any move.\n",
             "without naming the refusal"),
            ("docs/INTEGRATION_REFERENCE.md", "\n- Refused, with the switch on, its body carries `association`.\n",
             "without the `lineage_id` it needs"),
            ("docs/INTEGRATION_REFERENCE.html", "\n<p>An edge <em>moves</em> only when an outcome follows.</p>\n",
             "without limiting it to the stored weight"),
            ("CHANGELOG.md", "\n- The edge changes only when co-activity is followed by an outcome.\n",
             "without limiting it to the stored weight"),
            ("docs/CONTRACTS.md", "\nCo-activity changes it only when an outcome follows.\n",
             "without limiting it to the stored weight")):
        found = cl4_sentence_problems({**texts, page: texts[page] + plant})
        new = [f for f in found if f not in clean]
        assert len(new) == 1 and what in new[0] and new[0].startswith(page), (plant, new)
    for page, innocent in (("CHANGELOG.md", "\n- Its co-activity moves no edge.\n"),
                           ("docs/CONTRACTS.md", "\nOne below the claim's weight is undone when it is retrieved.\n"),
                           ("CLAUDE.md", "\nAn outcome that resolves no claim is refused (`no_beliefs_resolved`).\n"),
                           ("docs/CONTRACTS.md", "\nWith a `lineage_id` the body carries `association`.\n"),
                           ("CHANGELOG.md", "\n- Its stored weight moves only when an outcome follows.\n")):
        if page in texts:
            assert cl4_sentence_problems({**texts, page: texts[page] + innocent}) == clean, innocent


def test_a_failed_edge_persist_leaves_no_transaction_open_and_the_next_turn_records(tmp_path, monkeypatch):
    """Delta check 2 (MF3): `save_edges`, the move's third writer, left its connection mid-transaction when its
    commit failed, holding the write lock; the next turn's record waited it out and failed. A failure rolls back."""
    from backend.kb.recalibration import Actor
    svc, client = _rig(tmp_path, monkeypatch, "on")
    lineage_id, _f = _turn(client)
    store = svc.association.graph_store
    real = store.conn

    class _Failing:
        def commit(self):
            raise RuntimeError("database is locked")

        def __getattr__(self, name):
            return getattr(real, name)
    store.conn = _Failing()
    try:
        with pytest.raises(RuntimeError):
            svc.association.move(lineage_id=lineage_id, direction="confirming", magnitude=0.2,
                                 outcome_ref="planted", actor=Actor("cl4", "person", "local"))
    finally:
        store.conn = real
    assert not real.in_transaction, "the edge persist left its transaction open"
    after, _f = _turn(client)
    assert after and _rows(svc, f"SELECT lineage_id FROM lineage_records WHERE lineage_id = '{after}'"), \
        "the next turn's record was not written"


def test_a_failed_trace_commit_leaves_no_trace_for_a_later_write_to_commit(tmp_path, monkeypatch):
    """M1's other writer: a trace whose commit failed stayed open on the shared governance connection for the next
    write to commit, for an outcome to move later. A failure rolls back."""
    svc, client = _rig(tmp_path, monkeypatch, "on")
    real = svc.association.conn

    class _Failing:
        def commit(self):
            raise RuntimeError("database is locked")

        def __getattr__(self, name):
            return getattr(real, name)
    svc.association.conn = _Failing()
    with pytest.raises(RuntimeError):
        svc.association.lay_traces("planted-lineage", [("a", "b", 1.0), ("b", "c", 0.5)])
    svc.association.conn = real
    real.commit()
    assert _rows(svc, "SELECT * FROM association_traces") == [], "a trace no write recorded"


def test_every_cl4_sentence_says_by_what_when_and_which_refusal():
    from tests._tracked import REPO
    texts = {p: (REPO / p).read_text(encoding="utf-8") for p in CL4_SENTENCE_PAGES if (REPO / p).is_file()}
    assert cl4_sentence_problems(texts) == []


def test_the_module_states_the_three_factor_rule_for_the_stored_weight():
    """Delta check 3 (must-fix 2): association.py's own docstring still said "An edge changes only when co-activity is
    followed by an outcome", the sentence the pages had already limited to the stored weight (delta check 2, MF4).
    The page check's rule, read over the module's docstring alone; the old sentence planted back is named."""
    import ast
    import re
    from tests._tracked import REPO
    source = (REPO / "backend/memory/association.py").read_text(encoding="utf-8")

    def unlimited(doc: str) -> list:
        return [s for s in re.split(r"\n\s*\n|(?<=[.;])\s+", doc)
                if ONLY_WHEN.search(" ".join(s.split()).lower()) and "stored weight" not in " ".join(s.split()).lower()]
    doc = ast.get_docstring(ast.parse(source))
    assert "THE THREE-FACTOR RULE" in doc, "non-vacuity: the rule's paragraph is read"
    assert unlimited(doc) == []
    assert unlimited(doc + "\n\nAn edge changes only when co-activity is followed by an outcome.") != [], "witness"
