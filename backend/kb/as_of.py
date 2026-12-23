"""AS-1 — as-of on transaction time: what the store held at an instant.

THE PREDICATE (S1.2), verbatim on the surface and in the tests:
    A claim is held at D if it was first admitted on or before D, and, reading
    its archival events up to D in order, its last event is not an archival;
    a claim whose supersede act, at the view's level or below, is dated on
    or before D is held and superseded.

THE TIMESTAMPS IT READS (S1.1). Every one is a POSIX epoch second written
by `time.time()` — a REAL column with no zone stored, UTC by definition:
  * `triples.created_at` (schema.py:52) — the FIRST admission. The monotone
    upsert on re-assertion (tiered_store.py:604-608) does not name it in its
    SET list, so it never moves; `last_fired` and `weight`/`tier` do.
  * `archival_events.ts` (schema.py:102), one row per belief per act
    (tiered_store.py:814-823), direction `archived` | `unarchived`, read in
    `(ts, rowid)` order. The `triples.archived_at` column is cleared on
    unarchival (tiered_store.py:792-793) and is a terminal fallback only
    for a row with no event at all — a pre-ledger archival, or one made
    with `NEXUS_ARCHIVAL_LEDGER=off`.
  * `outcome_events.ts` (recalibration.py:314) on the accepted rows whose
    `recall_count IS NOT NULL` — the sealed supersede selector (A-3), never
    `notes`; the claims an act that names an answer is about are in
    `recalibration_events` (UI-1, `recalibration.supersede_acts`).

WHAT IT DOES NOT SHOW (A-1): no standing. `weight` (high-water) is a
monotone MAX with no history, `tier` is overwritten by `rebalance` with no
event, `fire_count` is a counter with no event row; the two tables that
carry a weight or a tier beside a timestamp (`recalibration_events.
stored_weight`, the lineage record's `weight_at_injection` /
`tier_at_injection`) are sampled observations, not change histories.

D IS AN INSTANT WITH AN OFFSET (AS-1b, ruled by Fable, 3 October, option
b). A bare date has no zone, so the record cannot know whose end of day is
meant — for an operator in UTC+8 a UTC reading is eight hours off, and a zone
setting breaks the moment two sites share an instance. A naive instant
read as UTC is the same convention in another spelling. Both are REFUSED
by name (422, `refused: bare_date | naive_instant`, with an example); the
conversion belongs in the client, where the zone is known.

THE LEDGER'S START IS STATED, NOT ITS BEGINNING. `archival_ledger_from` is
the earliest `archival_events.ts`; the table may have existed, empty,
before it, and the record does not say when the table was created. A row
archived before that by the column path and unarchived after it leaves no
event and is not visible to as-of; the note says so on every response.

Read-only: nothing here writes. The predicate is two SQL statements over
one CTE (the count and the page) with an indexed correlated lookup into
`archival_events` (idx_archival_belief), plus one statement over the
supersede selector; measured at 10,000 claims in tests/test_as_of.py.
"""
from __future__ import annotations

import re
from backend.store import Database, OperationalError
from datetime import datetime, timezone

from backend.classification import LEVELS
from backend.kb.recalibration import supersede_acts
from backend.kb.schema import SUBSTRATE_RELATIONS
from backend.kb.tiered_store import SOURCE_CLASS, UNKNOWN_CLASS

PREDICATE = ("a claim is held at D if it was first admitted on or before D, and, reading its "
             "archival events up to D in order, its last event is not an archival; a claim whose "
             "supersede act, at the view's level or below, is dated on or before D is held and superseded")

FIXED_SENTENCE = ("Transaction time only: when NEXUS admitted, archived or superseded a claim. "
                  "Valid time is not modelled. No standing at the date is shown, because standing "
                  "has no timed history yet. D must be an instant with an offset; timestamps are "
                  "stored as UTC epoch seconds.")

READ_FROM = ("triples.created_at (first admission); archival_events in (ts, rowid) order, with "
             "triples.archived_at as the fallback for a row that has no event; outcome_events "
             "where recall_count IS NOT NULL (the sealed supersede selector), with recalibration_events "
             "for the claims an act on an answer counted for")

# 1: AS-1; 2: bare dates and naive instants refused, archival_ledger_from (AS-1b);
# 3: the view is bound to one level (UI-0): classification=, refused when mixed
CONTRACT_VERSION = 3
ROUTE = "/kb/as-of"
REFUSAL_EXAMPLE = "2026-03-12T23:59:59+08:00"
NO_EVENTS_REASON = "no archival events recorded"

_BARE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class AsOfRefused(ValueError):
    """A named refusal of the `date` parameter: `refused` is the rule
    (`bare_date` | `naive_instant` | `not_an_instant`), `reason` says why,
    `example` is an instant that would be accepted."""

    def __init__(self, refused: str, reason: str):
        super().__init__(reason)
        self.refused, self.reason, self.example = refused, reason, REFUSAL_EXAMPLE

    def payload(self) -> dict:
        return {"error": self.refused, "refused": self.refused, "reason": self.reason,
                "example": self.example}


def resolve_instant(text: str) -> dict:
    """The instant a request names, as an epoch second, with how it was read.

    `{"ts", "iso", "requested", "interpretation"}`. Refuses, by name, a bare
    date (`YYYY-MM-DD`), a naive instant (no offset and no `Z`), and a
    string that is not an ISO 8601 instant at all."""
    raw = (text or "").strip()
    if _BARE_DATE.match(raw):
        raise AsOfRefused("bare_date", "a date has no zone, so the record cannot know whose end of "
                                       "day is meant; send an instant with an offset")
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise AsOfRefused("not_an_instant", f"not an ISO 8601 instant: {raw!r}") from None
    if dt.tzinfo is None:
        raise AsOfRefused("naive_instant", "an instant without an offset has no zone either; a naive "
                                           "instant read as UTC would be the bare-date convention in "
                                           "another spelling; send an instant with an offset")
    return {"ts": dt.timestamp(), "iso": dt.astimezone(timezone.utc).isoformat(),
            "requested": raw, "interpretation": "instant with offset: read as given"}


def archival_ledger_from(conn: Database) -> dict:
    """The earliest archival event's time — the ledger's first RECORDED act,
    not its beginning. `{"ts", "iso", "reason"}`; on a store with no event
    both are None and `reason` says so, never blank."""
    row = conn.execute("SELECT MIN(ts) AS t FROM archival_events").fetchone()
    ts = None if row is None or row[0] is None else float(row[0])
    return {"ts": ts, "iso": iso_utc(ts), "reason": None if ts is not None else NO_EVENTS_REASON}


def ledger_sentence(from_iso: str | None) -> str:
    """The one sentence the fixed note carries about the ledger, verbatim when
    there is a from-date; the declared empty case otherwise."""
    if from_iso:
        return (f"No archival event is recorded before `{from_iso}`; a row archived before that by "
                f"the column path and unarchived after it leaves no event and is not visible to as-of.")
    return f"No archival event is recorded ({NO_EVENTS_REASON}); `archival_ledger_from` is null."


def iso_utc(ts: float | None) -> str | None:
    """An epoch second rendered as an ISO 8601 instant in UTC; None stays None."""
    return None if ts is None else datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


_iso = iso_utc


def supersede_times(acts) -> dict[int, float]:
    """belief id -> the earliest of `acts` (`recalibration.supersede_acts`'s, oldest first) that is about it."""
    out: dict[int, float] = {}
    for act in acts:
        for b in act.claims:
            out.setdefault(b, act.ts)
    return out


def earliest_admission(conn: Database) -> float | None:
    row = conn.execute("SELECT MIN(created_at) AS t FROM triples").fetchone()
    return None if row is None or row[0] is None else float(row[0])


# UI-0 B4 — a claim's own marking, as its rank in LEVELS, and whether it is an
# association row. The marking is the one in force NOW, whatever D is: a mark
# says how the claim may be shown today, and there is no way down. Plain text,
# so W3b's guard reads the statements it is part of.
_MARKED_RANK = (
    ", (SELECT MAX(CASE m.classification WHEN 'UNOFFICIAL' THEN 0 WHEN 'OFFICIAL' THEN 1 "
    "WHEN 'OFFICIAL: Sensitive' THEN 2 WHEN 'PROTECTED' THEN 3 WHEN 'SECRET' THEN 4 WHEN 'TOP SECRET' THEN 5 END) "
    "FROM source_marks m WHERE m.triple_id = t.id) AS marked_rank ")
_ASSOCIATIONS = "(" + ", ".join(f"'{r}'" for r in SUBSTRATE_RELATIONS) + ")"
# `_admitted`'s filters, each behind a switch, for a statement whose text never changes.
_ADMITTED = (" FROM triples t WHERE t.created_at <= ? AND (? = 0 OR t.subject = ?) AND (? = 0 OR t.relation = ?) "
             "AND (? = 0 OR t.source = ?)")


# The predicate in SQL: candidates admitted by D, each with its last archival
# event by D (indexed on belief_id) and whether it has any event at all; held =
# the last event by D is not an archival, or, for a row the ledger never saw,
# the column does not say archived by D. A caller puts ` FROM triples t WHERE `
# and `_admitted`'s filters between the two.
_CANDIDATES = (
    "WITH cand AS ("
    "  SELECT t.id, t.subject, t.relation, t.object, t.source, t.created_at, "
    "         t.archived, t.archived_at, "
    "    (SELECT e.direction FROM archival_events e WHERE e.belief_id = t.id AND e.ts <= ? "
    "     ORDER BY e.ts DESC, e.rowid DESC LIMIT 1) AS last_dir, "
    "    (SELECT e.ts FROM archival_events e WHERE e.belief_id = t.id AND e.ts <= ? "
    "     ORDER BY e.ts DESC, e.rowid DESC LIMIT 1) AS last_ts, "
    "    EXISTS (SELECT 1 FROM archival_events e WHERE e.belief_id = t.id) AS has_events ")
_HELD = (
    "), held AS ("
    "  SELECT * FROM cand WHERE "
    "    (has_events AND (last_dir IS NULL OR last_dir != 'archived')) "
    "    OR (NOT has_events AND NOT (archived = 1 AND archived_at IS NOT NULL AND archived_at <= ?)))")


def _admitted(ts: float, *, subject: str | None = None, relation: str | None = None,
              source: str | None = None) -> "tuple[str, list]":
    """(the candidates' filters, the parameters of the whole predicate)."""
    where = ["t.created_at <= ?"]
    args = [ts]
    for col, val in (("subject", subject), ("relation", relation), ("source", source)):
        if val is not None:
            where.append(f"t.{col} = ?")
            args.append(val)
    return " AND ".join(where), [ts, ts, *args, ts]


def groups_held(conn: Database, ts: float, *, subject: str | None = None, relation: str | None = None,
                source: str | None = None) -> list[dict]:
    """The claims held at `ts`, counted by their own marking and by whether
    each is an association row: what a view's levels are judged on, over the
    whole set and never a page of it (UI-0 B4)."""
    filters = [x for value in (subject, relation, source) for x in (int(value is not None), value)]
    rows = conn.execute(
        _CANDIDATES + _MARKED_RANK + _ADMITTED + _HELD
        + f" SELECT marked_rank, CASE WHEN relation IN ({','.join('?' * len(SUBSTRATE_RELATIONS))}) THEN 1 ELSE 0 END "
        "AS association, COUNT(*) AS n FROM held GROUP BY 1, 2",
        [ts, ts, ts, *filters, ts, *SUBSTRATE_RELATIONS]).fetchall()
    return [{"marked": None if r["marked_rank"] is None else LEVELS[int(r["marked_rank"])],
             "association": bool(r["association"]), "n": int(r["n"])} for r in rows]


def held_at(conn: Database, ts: float, *, subject: str | None = None,
            relation: str | None = None, source: str | None = None,
            limit: int = 100, offset: int = 0, groups: "list[dict] | None" = None,
            superseded: "dict[int, float] | None" = None) -> tuple[list[dict], int]:
    """Every claim held at `ts` under PREDICATE, ordered by admitted-at then
    claim key (subject, relation, object, source) — a total order, so pages
    partition the result (B.1 amended). Returns (page, total). `groups`, some
    of `groups_held`'s, keeps the claims of those and no other; `superseded`
    is when each was, of the acts a view may show, and every act without one."""
    where, params = _admitted(ts, subject=subject, relation=relation, source=source)
    base = _CANDIDATES + (_MARKED_RANK if groups is not None else "") + " FROM triples t WHERE " + where + _HELD
    keep = ""
    if groups is not None:
        if not groups:
            return [], 0
        kept = []
        for g in groups:
            kept.append(("marked_rank IS NULL" if g["marked"] is None else "marked_rank = ?")
                        + f" AND relation {'IN' if g['association'] else 'NOT IN'} {_ASSOCIATIONS}")
            params += [] if g["marked"] is None else [LEVELS.index(g["marked"])]
        keep = " WHERE (" + ") OR (".join(kept) + ")"
    total = int(conn.execute(base + " SELECT COUNT(*) FROM held" + keep, params).fetchone()[0])
    rows = conn.execute(
        base + " SELECT * FROM held" + keep + " ORDER BY created_at ASC, subject ASC, relation ASC, object ASC, "
        "source ASC LIMIT ? OFFSET ?", [*params, limit, offset]).fetchall()
    superseded = supersede_times(supersede_acts(conn, ts)) if superseded is None else superseded
    page = []
    for r in rows:
        sup = superseded.get(int(r["id"]))
        read_from = "ledger" if r["has_events"] else ("column" if r["archived"] else "none")
        page.append({
            "belief_id": int(r["id"]),
            "subject": r["subject"], "relation": r["relation"], "object": r["object"],
            "source": r["source"],
            "source_class": SOURCE_CLASS.get(r["source"], UNKNOWN_CLASS),
            "admitted_at": float(r["created_at"]), "admitted_at_iso": _iso(float(r["created_at"])),
            "status_at": "held_superseded" if sup is not None else "held",
            "superseded_at": sup, "superseded_at_iso": _iso(sup),
            "archival_at_d": {"last_event": r["last_dir"], "ts": r["last_ts"], "read_from": read_from},
        })
    return page, total


def coverage(conn: Database) -> dict:
    """The /cortex/stats block — derived on every read, never stored."""
    earliest = earliest_admission(conn)
    events = int(conn.execute("SELECT COUNT(*) FROM archival_events").fetchone()[0])
    try:
        acts = int(conn.execute(
            "SELECT COUNT(*) FROM outcome_events WHERE accepted = 1 AND recall_count IS NOT NULL"
        ).fetchone()[0])
    except OperationalError:
        acts = 0
    ledger = archival_ledger_from(conn)
    return {
        "earliest_admitted_at": earliest, "earliest_admitted_at_iso": _iso(earliest),
        "archival_events": events, "supersede_acts": acts,
        "archival_ledger_from": ledger["iso"], "archival_ledger_from_ts": ledger["ts"],
        "archival_ledger_reason": ledger["reason"],
        "read": ROUTE,
        "note": ("derived from the record on every read; before `earliest_admitted_at` an "
                 "as-of is empty by construction. " + FIXED_SENTENCE + " " + ledger_sentence(ledger["iso"])),
    }


__all__ = ["PREDICATE", "FIXED_SENTENCE", "READ_FROM", "CONTRACT_VERSION", "ROUTE", "REFUSAL_EXAMPLE",
           "NO_EVENTS_REASON", "AsOfRefused", "resolve_instant", "archival_ledger_from",
           "ledger_sentence", "held_at", "coverage", "earliest_admission", "iso_utc"]
