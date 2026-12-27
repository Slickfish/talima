"""CL-4: the association rig (run/specs/CL-4.md, Q8; run/specs/CL.md, CL-4 and decision 5).

    python scripts/cl_association_rig.py [--json]

Does an outcome move exactly the edges its record's turn traced, inside the envelope, and nothing else? A proof of
the mechanism with planted outcomes, measured against no null (CL.md's Done: CL-4 is proven on the rig only).
Pre-registered in the spec before this file existed, and run once on the build: the figures stand in
`backend/memory/association.py` (`MEASURED`), and tests/test_cl4_rig.py re-runs the rig and holds them to the digit.

A WORLD: a store made here in a temporary folder, three claims a person asserted, a stub model whose answer names
them, and the app driven through its own routes: `/chat` for each turn, `/outcome/confirm` for each planted outcome,
`/governance/envelope/confirm` for each envelope. The switch `NEXUS_ASSOCIATION_OUTCOMES` is on throughout.

THE FIGURES. (a) Turns with no outcome: how many edges the turns' update moved, read as every edge that is not a
retrieved claim's own edge at its stored weight (the claim path, as today). (b) Under the shipped `v0-immovable`: an
outcome's traced, moved and refused counts, and the rules. (c) Under an envelope that permits `association`: a
confirming outcome on one record and a contradicting one on another: the moves, how many traced edges moved by
anything but `sign x magnitude x faded eligibility`, whether an untraced edge and the other record's edges stayed.
(d) Under `max_delta` 0.1 and `cumulative_max` 0.05: the refusals by rule and the largest applied total. (e) Frozen:
the traces and moves written, and the attempts counted by method. (f) Off: today's request hashes, held by
tests/test_cl_base_pins.py and not re-derived here.

WHAT IT CANNOT SHOW. That an outcome makes the graph better: the worlds have no truth for an association to be right
about. No instance is opened: every store is a temporary fixture made here.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                    # noqa: E402
from scripts._env import auth_header, load_env                   # noqa: E402

TOKEN = "cl4-rig"
HEADERS = auth_header(TOKEN)
LEARNING = "NEXUS_LEARNING"
# Each world's settings, each named once; the calibration log's path is the world's own folder.
SETTINGS = {"NEXUS_API_TOKEN": TOKEN, "NEXUS_ALLOWED_HOSTS": "testserver", "NEXUS_ASSOCIATION_OUTCOMES": "on",
            LEARNING: "live", "NEXUS_CALIBRATION_LOG": ""}
CLAIMS = (("qtc change at 600mg", "was", "11.4ms"), ("sample isolation", "precedes", "the assay"),
          ("the assay", "requires", "a reference standard"))
ANSWER = ("The QTc change at 600mg was 11.4ms; sample isolation precedes the assay, and the assay requires a "
          "reference standard.")
QUESTIONS = ("what was the qtc change at 600mg?", "what does sample isolation precede?",
             "what does the assay require?")
PERMITS = {"version": "rig-permits", "max_delta": 0.5, "movable_classes": ["asserted", "association"],
           "reason": "CL-4 rig", "confirmed": True}
TIGHT = {**PERMITS, "version": "rig-tight", "max_delta": 0.1, "cumulative_max": 0.05}
TOLERANCE = 1e-6


@contextlib.contextmanager
def world(learning: str = "live"):
    """A temporary store, its services and a client, with the settings the rig needs; everything removed after."""
    from backend.kb.granularity import Granularity
    from tests.fixtures.ce_rig import RigClock
    from tests.fixtures.cl_worlds import Answering, app_world
    tmp = Path(tempfile.mkdtemp(prefix="cl4-rig-"))
    saved = {k: os.environ.get(k) for k in SETTINGS}
    log = next(k for k in SETTINGS if not SETTINGS[k])
    os.environ.update({**SETTINGS, LEARNING: learning, log: str(tmp / "cal.jsonl")})
    try:
        # The rig's clock, a microsecond a read: whether an edge fired within the last half second is no word on the host's speed.
        with RigClock().installed(), app_world(tmp, Answering(ANSWER)) as (svc, client):
            for s, r, o in CLAIMS:
                svc.store.add(subject=s, relation=r, object=o, weight=0.8, tier=1, granularity=Granularity.TOPIC,
                              source="human_assertion")
            yield svc, client
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)


def turn(client, question: str) -> str:
    r = client.post("/chat", json={"message": question}, headers=HEADERS)
    done = [b for b in r.text.split("\n\n") if b.startswith("event: done")]
    return json.loads(next(l[6:] for l in done[-1].split("\n") if l.startswith("data: ")))["lineage_id"]


def outcome(client, lineage_id: str, direction: str = "confirming", magnitude: float = 0.2) -> dict:
    r = client.post("/outcome/confirm", headers=HEADERS, json={
        "event_type": "qc", "decision": "pass", "direction": direction, "magnitude": magnitude,
        "references": {"lineage_id": lineage_id}, "confirmed": True})
    return r.json().get("association") or {}


def envelope(client, policy: dict) -> None:
    assert client.post("/governance/envelope/confirm", json=policy, headers=HEADERS).status_code == 200


def weights(svc) -> dict:
    return {(e.source, e.target): round(float(e.weight), 6) for e in svc.hippocampus.edges()}


def rows(svc, sql: str, *args) -> list:
    return [dict(r) for r in svc.recalibration.conn.execute(sql, args)]


def figure_a() -> dict:
    with world() as (svc, client):
        for q in QUESTIONS:
            turn(client, q)
        claim_edges = {(s, o) for s, _r, o in CLAIMS}
        moved = sum(1 for pair, w in weights(svc).items() if pair not in claim_edges or w != 0.8)
        return {"turns": len(QUESTIONS), "traces": len(rows(svc, "SELECT * FROM association_traces")),
                "edges_moved_by_the_update": moved, "events": len(rows(svc, "SELECT * FROM association_events"))}


def figure_b() -> dict:
    with world() as (svc, client):
        lineage_id = turn(client, QUESTIONS[0])
        before = weights(svc)
        resp = outcome(client, lineage_id)
        return {"traced": resp.get("traced"), "moved": resp.get("moved"), "refused": resp.get("refused"),
                "rules": sorted({e["refusal_rule"] for e in rows(svc, "SELECT * FROM association_events")}),
                "weights_unchanged": weights(svc) == before}


def figure_c() -> dict:
    from backend.cortex.edges import SynapticEdge
    with world() as (svc, client):
        envelope(client, PERMITS)
        first, second = turn(client, QUESTIONS[0]), turn(client, QUESTIONS[1])
        svc.hippocampus.add_edge(SynapticEdge(source="rig-untraced-a", target="rig-untraced-b", weight=0.3))
        traced = {(t["source"], t["target"]): t for t in
                  rows(svc, "SELECT * FROM association_traces WHERE lineage_id = ?", first)}
        others = {(t["source"], t["target"]) for t in
                  rows(svc, "SELECT * FROM association_traces WHERE lineage_id = ?", second)} - set(traced)
        before = weights(svc)
        confirm = outcome(client, first, "confirming", 0.2)
        after = weights(svc)
        off_rule = 0
        for pair, t in traced.items():
            ev = rows(svc, "SELECT * FROM association_events WHERE lineage_id = ? AND source = ? AND target = ?",
                      first, pair[0], pair[1])[0]
            expected = min(1.0, before.get(pair, 0.0) + 0.2 * ev["faded"])
            off_rule += int(abs(after[pair] - expected) > TOLERANCE or abs(ev["faded"] - t["eligibility"]) > 1e-3)
        untraced_stayed = after[("rig-untraced-a", "rig-untraced-b")] == 0.3
        others_stayed = all(after.get(p) == before.get(p) for p in others)
        contradict = outcome(client, second, "contradicting", 0.2)
        rules = sorted({e["refusal_rule"] for e in rows(
            svc, "SELECT * FROM association_events WHERE lineage_id = ?", second)})
        return {"confirming": {k: confirm.get(k) for k in ("traced", "moved", "refused")},
                "moved_off_the_rule": off_rule, "untraced_edge_stayed": untraced_stayed,
                "other_records_edges_stayed": others_stayed,
                "contradicting": {k: contradict.get(k) for k in ("traced", "moved", "refused")},
                "contradicting_rules": rules,
                "verdict": svc.recalibration.verify_governance_records()["verdict"]}


def figure_d() -> dict:
    with world() as (svc, client):
        envelope(client, TIGHT)
        over = outcome(client, turn(client, QUESTIONS[0]), magnitude=0.5)
        for q in QUESTIONS[:2]:
            outcome(client, turn(client, q), magnitude=0.1)
        counts: dict = {}
        for e in rows(svc, "SELECT refusal_rule FROM association_events WHERE applied = 0"):
            counts[e["refusal_rule"]] = counts.get(e["refusal_rule"], 0) + 1
        largest = max((r["t"] for r in rows(svc, "SELECT CAST(SUM(ABS(delta)) AS REAL) AS t FROM association_events "
                                                 "WHERE applied = 1 GROUP BY source, target")), default=0.0)
        return {"over_max_delta": {k: over.get(k) for k in ("traced", "moved", "refused")},
                "refused_by_rule": dict(sorted(counts.items())), "largest_applied_total": round(largest, 6),
                "within_cumulative_max": largest <= 0.05 + 1e-9}


def figure_e() -> dict:
    from backend.learning import skipped_writes
    with world() as (svc, client):
        lineage_id = turn(client, QUESTIONS[0])                 # live: traces for the frozen outcome to find
        traces = len(rows(svc, "SELECT * FROM association_traces"))
        os.environ[LEARNING] = "frozen"
        skips = dict(skipped_writes()["by_method"])
        turn(client, QUESTIONS[1])
        resp = outcome(client, lineage_id)
        after = skipped_writes()["by_method"]
        return {"traces_written_frozen": len(rows(svc, "SELECT * FROM association_traces")) - traces,
                "events_written_frozen": len(rows(svc, "SELECT * FROM association_events")),
                "skipped_frozen": resp.get("skipped_frozen"),
                "counted": {m: after.get(m, 0) - skips.get(m, 0)
                            for m in ("AssociationStore.lay_traces", "AssociationStore.move")}}


def run() -> dict:
    return {"a": figure_a(), "b": figure_b(), "c": figure_c(), "d": figure_d(), "e": figure_e(),
            "f": "held by tests/test_cl_base_pins.py"}


def main() -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="print the figures as one JSON document after the lines")
    args = ap.parse_args()
    print("store: temporary fixtures made here (the association rig's worlds); no instance is opened", flush=True)
    figures = run()
    for key in "abcdef":
        print(f"({key}) {json.dumps(figures[key], sort_keys=True)}", flush=True)
    from backend.memory import association
    recorded = getattr(association, "MEASURED", None)
    if recorded is not None:
        same = all(recorded.get(k) == figures[k] for k in "abcdef")
        print("the recorded run (backend/memory/association.py, MEASURED): "
              + ("this run matches it" if same else "THIS RUN DOES NOT MATCH IT"))
    if args.json:
        print(json.dumps(figures, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
