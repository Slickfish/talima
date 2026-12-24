"""UF-2 (W12; run/specs/UF-2.md): the ledger per work unit: what the turns of each unit were shown, and what their
answers used of it, read from the record.

NOTHING IS STORED. A ledger that is kept is a second record that can drift from the first, so every figure is counted again
on every read, and `reconciliation` counts three of them another way: the records by a statement of their own, the sources
and the uses in the text each record stores, with no parse and no unit. `counters` holds each claim's `fire_count` against
the record by AS-2's rule. A difference is named with its size and never adjusted.

WHAT "USED" IS. The record's own flag: the claim's subject and object both stand in the answer as whole words. It misses
about one use in five, and says nothing of how good an answer was. There have been two such tests, and `judged_by` says
which flagged the records of a row: the older also called an association used when its two words were in the answer. An
exchange that an application sent was never judged, a turn that got no answer had none to judge by, and the oldest records
do not say; all of them are kept apart from a source that was judged and not used, in every split.

EVERY RECORD IS IN ONE ROW. A unit's, a session's (turns that named no unit), the exchanges', the row of the records
written before units were recorded, or the row of the disposed ones, which keep what they were shown and not whose they
were. So the records, the sources, the uses and the reviews of the rows add up to the record. Claims do not: one claim can
be shown under two units.

NO PERSON. A unit is what the work was for. Who opened it, or answers for it, is read by nothing here, and no figure is
counted, ordered or grouped by one (the just-culture line; tests/test_just_culture_guard.py reads this module).

AT ONE LEVEL. A claim's counter is moved by the turns of every level, so where the records hold several it is left out. A
unit's own row, its type and when it was opened and closed, is never told: any turn may have written it, one that left no
record among them. `/work-units/events` tells its closes, each at its own level.

The route and the operator's read-only script call one function, `read`, over a connection.
"""
from __future__ import annotations

import json
import re

from backend import traces
from backend.answer_view import NOTHING
from backend.kb.citation import PRE_RULE_TEST_VERSION
from backend.kb.work_units import STATUS_UNATTRIBUTED
from backend.memory.lineage import INTERCEPTED, Window

CONTRACT_VERSION = 1
CLAIMS_LISTED = 500
RECORDS_MAX = 5000                      # a window's, for the route (MEASURED by the rule registered in UF-2.md S2)
UNIT, SESSION, EXCHANGE, UNRECORDED, DISPOSED = "unit", "session", "exchange", "no_unit_recorded", "disposed"
USED, NOT_USED, NOT_RECORDED, NOT_TESTED = "used", "not_used", "not_recorded", "not_tested"
SPLIT = (USED, NOT_USED, NOT_RECORDED, NOT_TESTED)
JUDGED = (USED, NOT_USED)
UNKNOWN = "no longer in the store"
SEVERAL_LEVELS = "a claim's counter: the turns of every level move it, and this shows one"
NOTE = ("`used` is the record's own flag, set by the test `judged_by` names: whole words of a claim's subject and object in the "
        "answer, which misses about one use in five; `live` is every record without the mark of a freeze, one frozen by the "
        "operator's word alone among them; `new` is a claim that one of these turns was the first of its unit to read out of "
        "an answer; no figure here is by a person, and no row names one")


def _items(row) -> list:
    """The claims one record was shown, as it holds them. One that cannot be read is named, whatever its text is."""
    try:
        return [{**i, "belief_id": int(i["belief_id"])} for i in json.loads(row["injected_json"] or "[]") if i.get("belief_id") is not None]
    except (ValueError, TypeError, AttributeError):
        raise ValueError(f"the sources of record {row['lineage_id']} cannot be read") from None


def _uses(row, disposed: bool) -> list:
    """[(the claim, what the record says of its use)] for each source one record was shown. A disposed record no longer
    says its door or its answer, but still names the test that judged it, where one did, and how long the answer was."""
    items = _items(row)
    if disposed:
        tested = (row["answer_chars"] != 0 if row["citation_test"] is not None else traces.use_tested(row["record_scope"], items, disposed))
    else:
        tested = traces.use_tested(row["record_scope"], items, disposed) and row["said_hash"] != NOTHING
    said = {True: USED, False: NOT_USED}
    return [(int(i["belief_id"]), NOT_TESTED if tested is False else NOT_RECORDED if tested is None
             else said.get(i.get("cited"), NOT_RECORDED)) for i in items]


def _split() -> dict:
    return {"shown": 0, **dict.fromkeys(SPLIT, 0)}


def _counts() -> dict:
    return {"first_at": None, "last_at": None, "records": 0, "live": 0, "frozen": 0, "records_with_a_source": 0,
            "records_judged": 0, "records_that_used_one": 0, "judged_by": {}, "sources": _split(),
            "reviews": {**dict.fromkeys(traces.SAYS.values(), 0), "none": 0}, "_claims": {}, "_new": set()}


def _add(into: dict, row, uses: list, review: str, new: set) -> None:
    into["records"] += 1
    into["frozen" if row["learning_mode"] == "frozen" else "live"] += 1
    into["first_at"], into["last_at"] = into["first_at"] or row["ts"], row["ts"]                  # they come in time's order
    into["records_with_a_source"] += bool(uses)
    into["reviews"][review] += 1
    into["_new"] |= new
    if any(said in JUDGED for _claim, said in uses):
        by = row["citation_test"] or PRE_RULE_TEST_VERSION
        into["records_judged"] += 1
        into["judged_by"][by] = into["judged_by"].get(by, 0) + 1
        into["records_that_used_one"] += any(said == USED for _claim, said in uses)
    for claim, said in uses:
        for split in (into["sources"], into["_claims"].setdefault(claim, _split())):
            split["shown"] += 1
            split[said] += 1


def _told(row: dict, claims: dict) -> dict:
    """A row as it is given: how many claims where it held which, and its sources again by where each claim came from."""
    counted, new = row.pop("_claims"), row.pop("_new")
    by_class: dict = {}
    for claim, times in counted.items():
        into = by_class.setdefault(claims[claim].evidence_class if claim in claims else UNKNOWN, _split())
        for part, n in times.items():
            into[part] += n
    return {**row, "claims": {"shown": len(counted), "judged": sum(1 for times in counted.values() if times[USED] or times[NOT_USED]),
                              "used": sum(1 for times in counted.values() if times[USED]), "new": len(new)},
            "by_class": dict(sorted(by_class.items()))}


def counters(conn) -> dict:
    """AS-2's rule over the whole record: each claim's `fire_count` against the number of records that used it and are not
    marked frozen. `higher` and `lower` hold every claim where they differ."""
    record: dict = {}
    for row in conn.execute("SELECT lineage_id, injected_json FROM lineage_records WHERE learning_mode IS NULL OR learning_mode <> 'frozen'"):
        for item in _items(row):
            if item.get("cited") is True:
                record[int(item["belief_id"])] = record.get(int(item["belief_id"]), 0) + 1
    counter = {int(r["id"]): int(r["fire_count"]) for r in conn.execute("SELECT id, fire_count FROM triples WHERE fire_count > 0")}
    differ = [(claim, counter.get(claim, 0), record.get(claim, 0)) for claim in sorted({*counter, *record})
              if counter.get(claim, 0) != record.get(claim, 0)]
    told = lambda rows: [{"belief_id": c, "fire_count": f, "record": r} for c, f, r in rows]                 # noqa: E731
    return {"claims": len({*counter, *record}), "equal": len({*counter, *record}) - len(differ),
            "higher": told(d for d in differ if d[1] > d[2]), "lower": told(d for d in differ if d[1] < d[2])}


_AN_ID, _A_USE = re.compile(r'"belief_id": \d'), '"cited": true'


def recount(records: list, before: int, after: int) -> dict:
    """The same three counted again. The records by a statement of their own, run before they were read and once more after:
    a turn that ends meanwhile, or a claim marked at another level, lies between the two, and a record that the read lost,
    or read twice, does not. The sources and the uses in the stored text of the records that were read, with no parse and
    no flag's meaning: `record_turn` writes each source's id as `"belief_id": 7` and a use as `"cited": true`, and a text
    written in another form is counted by one of the two and not by the other."""
    texts = [r["injected_json"] or "" for r in records]
    return {"records": min(max(len(records), min(before, after)), max(before, after)),
            "shown": sum(len(_AN_ID.findall(t)) for t in texts), "used": sum(t.count(_A_USE) for t in texts)}


class TooLarge(ValueError):
    """The window holds more records than one request reads."""

    def __init__(self, n: int) -> None:
        super().__init__(f"{n} records")
        self.said = {"error": "window_too_large", "records": n, "max": RECORDS_MAX,
                     "hint": "narrow it with since and until, or run scripts/unit_ledger.py, which reads the whole record"}


def _kind(row, disposed: bool) -> str:
    if disposed:
        return DISPOSED
    if row["work_unit_id"] is None:
        return EXCHANGE if row["record_scope"] == INTERCEPTED else UNRECORDED
    return SESSION if row["attribution_status"] == STATUS_UNATTRIBUTED else UNIT


def read(conn, view, *, since: "float | None" = None, until: "float | None" = None, work_unit: "str | None" = None,
         most: "int | None" = None) -> dict:
    """The ledger of one window at `view`'s level, a row for each unit; with `work_unit`, that row alone and its claims.
    `most` is the most records a caller will wait for: the route's bound, and none for the operator's script."""
    window = Window(view.level, since, until)
    before = window.count(conn)
    if most is not None and before > most:
        raise TooLarge(before)
    disposed = {r["lineage_id"] for r in conn.execute("SELECT lineage_id FROM record_tombstones")}
    said = traces.reviews(conn) if conn.has_table("outcome_events") else {}          # a store no act was ever made on
    new: dict = {}
    for r in window.admitted(conn):
        new.setdefault(r["lineage_id"], set()).add(int(r["triple_id"]))
    rows, total = {}, _counts()
    records = sorted(window.records(conn), key=lambda r: (r["ts"], r["lineage_id"]))
    for r in records:
        lid = r["lineage_id"]
        kind = _kind(r, lid in disposed)
        name = r["work_unit_id"] if kind in (UNIT, SESSION) else None
        if (kind, name) not in rows:
            rows[kind, name] = {"kind": kind, "work_unit_id": name, **_counts()}
        uses, review = _uses(r, lid in disposed), said.get(lid, traces.UNREVIEWED)["state"]
        for into in (rows[kind, name], total):
            _add(into, r, uses, review, new.get(lid, set()))
    claims = traces.claims_now(conn, total["_claims"], {})
    one = next((row for row in rows.values() if work_unit and row["work_unit_id"] == work_unit), None)
    listed = sorted(((c, t["shown"], t[USED]) for c, t in one["_claims"].items()), key=lambda c: (-c[2], -c[1], c[0])) if one else []
    units = [_told(row, claims) for row in rows.values()]                      # in the order of each one's first record
    out = {
        "window": {"since": since, "until": until},
        "units": units if not work_unit else [u for u in units if u["work_unit_id"] == work_unit],
        "totals": _told(total, claims), "note": NOTE, "contract_version": CONTRACT_VERSION,
    }
    if work_unit:
        out["claims"] = [{"belief_id": c, "words": claims[c].words if c in claims else None,
                          "evidence_class": claims[c].evidence_class if c in claims else UNKNOWN,
                          "shown": shown, "used": used} for c, shown, used in listed[:CLAIMS_LISTED]]
        out["claims_not_listed"] = max(0, len(listed) - CLAIMS_LISTED)
    ours = {"records": out["totals"]["records"], "shown": out["totals"]["sources"]["shown"],
            "used": out["totals"]["sources"][USED]}
    theirs = recount(records, before, window.count(conn))
    out["reconciliation"] = {"ledger": ours, "record": theirs, "agrees": ours == theirs,
                             "differences": {k: ours[k] - theirs[k] for k in ours if ours[k] != theirs[k]}}
    if view.others:
        out |= {"counters": None, "counters_withheld": SEVERAL_LEVELS}
    elif most is not None and int(conn.execute("SELECT COUNT(*) AS n FROM lineage_records").fetchone()["n"]) > most:
        out |= {"counters": None, "counters_withheld": f"the whole record holds more than {most:,} records: scripts/unit_ledger.py reads it"}
    else:
        out["counters"] = counters(conn)
    return {**out, **view.declared()}
