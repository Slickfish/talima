"""CL-4 — outcome-steered association, built switched off (run/specs/CL-4.md).

THE THREE-FACTOR RULE, for an edge's stored weight: co-activity changes it only when an outcome follows
(propagation still marks each edge it fires, the idle cycle's decay still runs, and each retrieved claim still folds
in at its weight). With
`NEXUS_ASSOCIATION_OUTCOMES=on` the turn does not call the Hebbian update: it lays one eligibility trace for each
pair the update would have strengthened (`Hebbian.eligible_pairs`), keyed to the turn's lineage record, and moves
nothing. A later confirmed outcome on that record (`POST /outcome/confirm` with `references.lineage_id`) moves each
traced edge by `sign * |magnitude| * e`, where `e` is the trace's eligibility faded by its age, inside S.2's
envelope by S.2's own rules and names; every move, applied or refused, is a row of `association_events`, the ninth
governance table, sealed and recomputed like the other eight. Off (the default) nothing here runs and every turn
and every outcome is today's, byte for byte.

FROZEN. Both writers ask `learning_frozen()` first, write nothing and count every attempt (`record_skip`), so a frozen
instance lays no trace and moves no edge however it is asked: the switch is not a way round the freeze (law 12).

WHAT IS NOT HELD. The half-life is a named constant fitted to nothing. A contradicting outcome weakens only the edges
the record traced. The budget of `/governance/budget` is not spent by an edge move; the envelope's `cumulative_max`
bounds each edge instead.
"""
from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass

from backend.learning import learning_frozen, record_skip

SETTING = "NEXUS_ASSOCIATION_OUTCOMES"
HALF_LIFE_DAYS = 7.0               # provisional, fitted to nothing (run/specs/CL-4.md Q3)
HORIZON_HALF_LIVES = 8             # past this a trace moves nothing
DAY_SECONDS = 86400.0
EDGE_CLASS = "association"         # the class an envelope must name in movable_classes
DIRECTION_SIGN = {"confirming": 1.0, "contradicting": -1.0}

# The rig's one run (scripts/cl_association_rig.py, pre-registered in run/specs/CL-4.md Q8, run once on the build
# a0dbdbf0, 8 December): a proof of the mechanism with planted outcomes, measured against no null.
# tests/test_cl4_rig.py re-runs the rig and holds it to these figures.
MEASURED = {
    "a": {
        "edges_moved_by_the_update": 0,
        "events": 0,
        "traces": 30,
        "turns": 3
    },
    "b": {
        "moved": 0,
        "refused": 10,
        "rules": [
            "class_not_movable"
        ],
        "traced": 10,
        "weights_unchanged": True
    },
    "c": {
        "confirming": {
            "moved": 10,
            "refused": 0,
            "traced": 10
        },
        "contradicting": {
            "moved": 1,
            "refused": 9,
            "traced": 10
        },
        "contradicting_rules": [
            "",
            "no_edge"
        ],
        "moved_off_the_rule": 0,
        "other_records_edges_stayed": True,
        "untraced_edge_stayed": True,
        "verdict": "intact"
    },
    "d": {
        "largest_applied_total": 0.04,
        "over_max_delta": {
            "moved": 0,
            "refused": 10,
            "traced": 10
        },
        "refused_by_rule": {
            "cumulative_max": 7,
            "max_delta": 10
        },
        "within_cumulative_max": True
    },
    "e": {
        "counted": {
            "AssociationStore.lay_traces": 10,
            "AssociationStore.move": 10
        },
        "events_written_frozen": 0,
        "skipped_frozen": 10,
        "traces_written_frozen": 0
    },
    "f": "held by tests/test_cl_base_pins.py"
}


def enabled() -> bool:
    """Read at call time, as every switch is."""
    return (os.environ.get(SETTING) or "off").strip().lower() == "on"


def faded(eligibility: float, age_seconds: float) -> float:
    """A trace's eligibility at an outcome `age_seconds` after the turn: halved every `HALF_LIFE_DAYS`, nothing past
    `HORIZON_HALF_LIVES` half-lives."""
    half_lives = max(0.0, float(age_seconds)) / (HALF_LIFE_DAYS * DAY_SECONDS)
    if half_lives > HORIZON_HALF_LIVES:
        return 0.0
    return float(eligibility) * 2.0 ** (-half_lives)


@dataclass(frozen=True)
class Trace:
    lineage_id: str
    source: str
    target: str
    eligibility: float
    ts: float


class AssociationStore:
    """The traces and the moves, on the governance store's connection (the ninth table is sealed there).
    `hippocampus` is the live graph a move changes; `graph_store` persists the moved edges when they move."""

    def __init__(self, recal, hippocampus=None, graph_store=None):
        self.recal = recal
        self.conn = recal.conn
        self.hippocampus = hippocampus
        self.graph_store = graph_store

    def on(self) -> bool:
        """The switch, read at call time: the loop and the route ask the store, and import nothing of it."""
        return enabled()

    # ---------- the turn ----------

    def lay_traces(self, lineage_id: str, pairs, *, now: float | None = None) -> int:
        """One trace per (source, target, eligibility) pair, keyed to the turn's record. Frozen: nothing written,
        each pair counted. Returns the number written."""
        rows = [(str(lineage_id), str(s), str(t), float(e)) for s, t, e in pairs]
        if not rows or not lineage_id:
            return 0
        if learning_frozen():
            record_skip("AssociationStore.lay_traces", len(rows))
            return 0
        ts = time.time() if now is None else float(now)
        try:
            self.conn.executemany(
                "INSERT INTO association_traces (lineage_id, source, target, eligibility, ts) VALUES (?, ?, ?, ?, ?)",
                [(lid, s, t, e, ts) for lid, s, t, e in rows])
            self.conn.commit()
        except BaseException:
            # The connection is the governance store's, shared: rows left open would be committed by its next write.
            self.conn.rollback()
            raise
        return len(rows)

    def traces_for(self, lineage_id: str) -> list:
        """The record's traces, in the codepoint order of (source, target): sorted here, not by the database,
        whose collation would decide a TEXT order (W3b)."""
        return sorted((Trace(r["lineage_id"], r["source"], r["target"], float(r["eligibility"]), float(r["ts"]))
                       for r in self.conn.execute(
                           "SELECT lineage_id, source, target, eligibility, ts FROM association_traces "
                           "WHERE lineage_id = ?", (str(lineage_id),))),
                      key=lambda t: (t.source, t.target))

    # ---------- the outcome ----------

    def applied_total(self, source: str, target: str) -> float:
        row = self.conn.execute(
            "SELECT CAST(SUM(ABS(delta)) AS REAL) AS total FROM association_events "
            "WHERE source = ? AND target = ? AND applied = 1", (source, target)).fetchone()
        return float(row["total"] or 0.0) if row is not None else 0.0

    def _refusal(self, who, trace: Trace, e: float, delta: float, edge) -> "tuple[str, str] | tuple[None, None]":
        """S.2's rules and names, in S.2's order, and the two this path adds (`trace_expired`, `no_edge`)."""
        from backend.kb.recalibration import recalibration_enabled
        if not recalibration_enabled():
            return "recalibration_disabled", "NEXUS_RECALIBRATION=off — no weight may move"
        if e <= 0.0:
            return "trace_expired", f"the trace is older than {HORIZON_HALF_LIVES} half-lives of {HALF_LIFE_DAYS} days"
        if EDGE_CLASS not in who.movable_classes:
            return "class_not_movable", (f"class {EDGE_CLASS!r} is not movable under envelope {who.version} "
                                         f"(movable: {list(who.movable_classes)})")
        if edge is None and delta < 0:
            return "no_edge", "a contradicting outcome moves no edge the graph does not hold"
        if abs(delta) > who.max_delta + 1e-12:
            return "max_delta", f"|delta| {abs(delta):.4f} exceeds max_delta {who.max_delta:.4f} of envelope {who.version}"
        if who.cumulative_max is not None:
            already = self.applied_total(trace.source, trace.target)
            if already + abs(delta) > who.cumulative_max + 1e-12:
                return "cumulative_max", (f"cumulative movement {already:.4f} + {abs(delta):.4f} exceeds "
                                          f"cumulative_max {who.cumulative_max:.4f} of envelope {who.version}")
        return None, None

    def move(self, *, lineage_id: str, direction: str, magnitude: float, outcome_ref: str, actor,
             now: float | None = None) -> dict:
        """Move every edge the record traced, by the outcome, inside the envelope in force; one sealed row per
        traced edge, applied or refused. Neutral, or a record with no trace, moves nothing and writes nothing.
        Frozen: nothing written, each traced edge counted."""
        from backend.cortex.edges import SynapticEdge
        from backend.kb.recalibration import ASSOC_REAL_FIELDS, association_event_hash, unsigned_zero

        out = {"mode": "on", "traced": 0, "moved": 0, "refused": 0, "skipped_frozen": 0}
        if direction not in DIRECTION_SIGN:
            return out
        traces = self.traces_for(lineage_id)
        out["traced"] = len(traces)
        if not traces:
            return out
        if learning_frozen():
            record_skip("AssociationStore.move", len(traces))
            out["skipped_frozen"] = len(traces)
            return out
        who = self.recal.active_envelope()
        sign = DIRECTION_SIGN[direction]
        now = time.time() if now is None else float(now)
        rows, changes = [], []
        for trace in traces:
            e = faded(trace.eligibility, now - trace.ts)
            delta = sign * abs(float(magnitude)) * e
            edge = None if self.hippocampus is None else self.hippocampus.get_edge(trace.source, trace.target)
            before = 0.0 if edge is None else float(edge.weight)
            rule, detail = self._refusal(who, trace, e, delta, edge)
            after = before if rule else min(max(before + delta, who.floor), who.ceiling)
            row = {"event_id": str(uuid.uuid4()), "ts": now, "lineage_id": str(lineage_id),
                   "outcome_ref": str(outcome_ref), "source": trace.source, "target": trace.target,
                   "eligibility": trace.eligibility, "faded": e, "delta": delta, "weight_before": before,
                   "weight_after": after, "envelope_version": who.version, "actor_id": actor.id,
                   "actor_role": actor.role, "actor_source": actor.source, "applied": 0 if rule else 1,
                   "refusal_rule": rule or "", "refusal_detail": detail or ""}
            for f in ASSOC_REAL_FIELDS:
                row[f] = unsigned_zero(float(row[f]))
            row["record_hash"] = association_event_hash(row)
            rows.append(row)
            if rule:
                out["refused"] += 1
            else:
                changes.append((trace, edge, after))
                out["moved"] += 1
        # The rows are the record of the moves (rule 3): they are written and committed first, and only then does
        # any edge move, so a failed write leaves every edge where it was. A failed write is rolled back: the
        # connection is the governance store's, shared, and rows left open would be committed by its next write.
        try:
            self.conn.executemany(
                "INSERT INTO association_events (event_id, ts, lineage_id, outcome_ref, source, target, eligibility, "
                "faded, delta, weight_before, weight_after, envelope_version, actor_id, actor_role, actor_source, "
                "applied, refusal_rule, refusal_detail, record_hash) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(r["event_id"], r["ts"], r["lineage_id"], r["outcome_ref"], r["source"], r["target"],
                  r["eligibility"], r["faded"], r["delta"], r["weight_before"], r["weight_after"],
                  r["envelope_version"], r["actor_id"], r["actor_role"], r["actor_source"], r["applied"],
                  r["refusal_rule"], r["refusal_detail"], r["record_hash"]) for r in rows])
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        moved = []
        for trace, edge, after in changes:
            if edge is None:
                edge = SynapticEdge(source=trace.source, target=trace.target, weight=after)
                self.hippocampus.add_edge(edge)
            else:
                edge.weight = after
            moved.append(edge)
        if moved and self.graph_store is not None:
            self.graph_store.save_edges(moved)
        return out

    def not_moved(self, lineage_id: str, reason: str) -> dict:
        """What an outcome the route refused before any move says of the record's traces: they were not moved."""
        return {"mode": "on", "traced": len(self.traces_for(lineage_id)), "moved": 0, "refused": 0,
                "skipped_frozen": 0, "not_moved": reason}

    # ---------- what is declared ----------

    def stats(self) -> dict:
        def one(sql: str) -> int:
            row = self.conn.execute(sql).fetchone()
            return int(row["n"] or 0) if row is not None else 0
        return {"mode": "on" if enabled() else "off", "setting": SETTING, "half_life_days": HALF_LIFE_DAYS,
                "horizon_half_lives": HORIZON_HALF_LIVES, "movable_class": EDGE_CLASS,
                "traces": one("SELECT COUNT(*) AS n FROM association_traces"),
                "events_applied": one("SELECT COUNT(*) AS n FROM association_events WHERE applied = 1"),
                "events_refused": one("SELECT COUNT(*) AS n FROM association_events WHERE applied = 0")}
