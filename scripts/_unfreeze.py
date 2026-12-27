"""UF-3 — what `unfreeze_decision.py` and `unfreeze_after.py` share: they open an instance's store read-only, refuse while a
process holds it, and read the same figures from it, so that what is said before an unfreeze can be held against what is
said after it.

THE CLAUSES (run/specs/UF-3.md D8 to D10). The store's path is the first line. It is opened read-only (scripts/_readonly.py)
and nothing is written in it or beside it. Neither script runs while NEXUS serves: a process that writes moves the figures
while they are read, and the answer is about one moment. Neither unfreezes anything: the switch is `NEXUS_LEARNING` in the
operator's own `.env`.
"""
from __future__ import annotations

import datetime
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from scripts._console import to_whoever_reads
from scripts._readonly import _redact_text, is_url, store_exists, store_line, store_target
from scripts.unit_ledger import INTERCEPTORS, OLDER, TABLES, UNSEEN, _row, _when

OK, NO, UNREADABLE, SERVING = 0, 1, 2, 3
ENOUGH = 30                                     # turns on a side before a window is compared
DAYS = 30.0                                     # of the record up to the last frozen turn: the baseline, before and after
LEARNED = ("consolidation", "procedural")       # the two classes learning writes; every other is somebody's claim
PROCEDURE = 'docs/OPERATOR_RUNBOOK.md, "The unfreeze decision"'
GO_BACK = "set NEXUS_LEARNING=frozen in .env and restart: nothing more is learned from then on, and what was written stays"


class Refused(Exception):
    """Said in words, with its exit code."""

    def __init__(self, code: int, why: str) -> None:
        super().__init__(why)
        self.code = code


def not_while_serving(db: str) -> None:
    from backend.store_lock import held_now
    from scripts.replay_check import nexus_serving
    try:
        holder = held_now(store_target(db))
    except OSError as e:
        raise Refused(UNREADABLE, f"whether a process holds this store could not be asked ({e.strerror or e}): run this as the account "
                                  "NEXUS runs as") from None
    if holder is not None:
        who = f"process {holder.get('pid', 'unknown')} ({holder.get('mode', 'unknown')}, since {holder.get('since', 'unknown')})"
        raise Refused(SERVING, f"this store is in use by {who}. Stop it first: a store that is being written gives no figure twice")
    where = nexus_serving()
    if where:
        raise Refused(SERVING, f"something is listening on {where}, where the instance serves. Stop it first")


def one_level(conn, classification: "str | None", *, hosted: bool):
    """The view of one level of an opened store, which is closed again where it cannot be read as one."""
    from backend.memory.lineage import INTERCEPTED, RAISED
    from backend.one_level import MixedClassification, bind
    try:
        missing = [t for t in (*TABLES, "hebbian_edges") if not conn.has_table(t)]
        if missing:
            own = "lineage_records" not in missing and not conn.has_table("triples") and not conn.execute(
                "SELECT COUNT(*) AS n FROM lineage_records WHERE record_scope IS NULL OR record_scope <> ?", (INTERCEPTED,)).fetchone()["n"]
            raise Refused(UNREADABLE, INTERCEPTORS if own else UNSEEN.format(", ".join(missing)) if hosted else OLDER)
        levels = [r["level"] for r in conn.execute(f"SELECT DISTINCT COALESCE(x.level, r.classification) AS level FROM lineage_records r {RAISED}")]
        try:
            return bind(levels, classification)
        except MixedClassification as e:
            raise Refused(UNREADABLE, f"this store holds records at several levels ({', '.join(e.levels)}): name one with --classification") from None
    except BaseException:
        conn.close()
        raise


def policy(conn) -> tuple:
    """CM-5 — (the policy in force, whether a person installed it, {claim: what it has moved it by}, in how many acts), over
    every level."""
    from backend.kb.recalibration import DEFAULT_ENVELOPE
    row = conn.execute("SELECT policy_json FROM envelope_versions ORDER BY ts DESC LIMIT 1").fetchone() if conn.has_table("envelope_versions") else None
    here = json.loads(row["policy_json"]) if row else DEFAULT_ENVELOPE.to_dict()
    acts = conn.execute("SELECT belief_id, delta FROM recalibration_events WHERE applied = 1 AND envelope_version = ?",
                        (here["version"],)).fetchall() if conn.has_table("recalibration_events") else []
    moved: dict = {}
    for act in acts:
        moved[act["belief_id"]] = moved.get(act["belief_id"], 0.0) + act["delta"]
    return here, row is not None, moved, len(acts)


def turns(conn) -> dict:
    """What the record says of learning, over every level: how many turns, where the marks of a freeze stand, and the last
    unfreeze it holds, or None: the last frozen turn that a live one follows (`after`), the first live turn since (`since`),
    and the first frozen one after the last live one (`until`, also `again`), None while learning is live."""
    marks = [(r["ts"], r["learning_mode"] == "frozen") for r in conn.execute("SELECT ts, learning_mode FROM lineage_records ORDER BY ts")]
    frozen, live = [ts for ts, was in marks if was], [ts for ts, was in marks if not was]
    after = max((ts for ts in frozen if live and ts < live[-1]), default=None)
    again = min((ts for ts in frozen if live and ts > live[-1]), default=None)
    unfrozen = None if after is None else {"after": after, "since": min(ts for ts in live if ts > after), "until": again}
    return {"marks": marks, "again": again, "records": len(marks), "first": marks[0][0] if marks else None, "last": marks[-1][0] if marks else None, "frozen": len(frozen),
            "frozen_from": frozen[0] if frozen else None, "frozen_to": frozen[-1] if frozen else None, "unfrozen": unfrozen}


def not_all(seen: dict, frozen: bool, since: "float | None", until: "float | None") -> "str | None":
    """How many turns of a window are not marked as the whole of it should be, or None where every one is: over every level,
    because learning is not of one level, and what a live turn has moved at one, a turn at another finds."""
    marks = [was for ts, was in seen["marks"] if (since is None or ts >= since) and (until is None or ts < until)]
    other = sum(1 for was in marks if was != frozen)
    return f"{other} of its {len(marks)} turn(s), over every level," if other else None


def gate() -> tuple:
    from backend.memory.neocortex import CONSOLIDATION_THRESHOLD, _default_recurrence_threshold
    return CONSOLIDATION_THRESHOLD, _default_recurrence_threshold()


def between_episodes() -> float:
    """The seconds after which a use opens another episode: the count's own (`NEXUS_REFRACTORY_HOURS`)."""
    from backend.cortex.edges import _default_refractory_seconds
    return _default_refractory_seconds()


def by_settings() -> str:
    """Whose numbers the gate's are, where they are not the ones NEXUS ships with."""
    from backend.cortex.edges import DEFAULT_REFRACTORY_HOURS
    from backend.memory.neocortex import DEFAULT_RECURRENCE_THRESHOLD
    if (gate()[1], between_episodes()) == (DEFAULT_RECURRENCE_THRESHOLD, DEFAULT_REFRACTORY_HOURS * 3600.0):
        return ""
    return f"; by your settings, where NEXUS ships with {DEFAULT_RECURRENCE_THRESHOLD} episodes {DEFAULT_REFRACTORY_HOURS:g} hours apart"


def cannot_open() -> "str | None":
    """Why no pair could clear such a gate in a month, or None. `NEXUS_RECURRENCE_THRESHOLD=999` was how consolidation was muted
    before there was a freeze switch, and an `.env` may hold it still."""
    apart, hours = gate()[1], between_episodes() / 3600.0
    takes = (apart - 1) * hours / 24.0
    if not by_settings() or takes <= DAYS:
        return None
    return (f"your settings ask a pair for {apart} episodes {hours:g} hours apart (NEXUS_RECURRENCE_THRESHOLD, NEXUS_REFRACTORY_HOURS), which takes "
            f"{takes:.0f} days: no association can be made before that, and what is said here of the gate is said of that one. Take them out of .env and "
            "run this again")


def edges(conn) -> dict:
    """The association graph as it is stored: how many pairs, how many the old count of crossings would let through, how
    many the count of uses does, and where each count stands."""
    (need, apart), uses = gate(), counted(conn)
    n = lambda where, *given: conn.execute(f"SELECT COUNT(*) AS n FROM hebbian_edges WHERE {where}", given).fetchone()["n"]    # noqa: E731
    points = lambda a, b: [(r["a"], r["b"], r["n"]) for r in conn.execute(                                   # noqa: E731
        f"SELECT {a} AS a, {b} AS b, COUNT(*) AS n FROM hebbian_edges WHERE {a} > 0 GROUP BY {a}, {b} ORDER BY COUNT(*) DESC, {a}, {b} LIMIT 8")]
    return {"pairs": n("1 = 1"), "crossed_enough": n("fire_count >= ? AND recurrence_count >= ?", need, apart), "crossings": points("fire_count", "recurrence_count"),
            "used": n("uses > 0") if uses else 0, "used_enough": n("uses >= ? AND episodes >= ?", need, apart) if uses else 0,
            "uses": points("uses", "episodes") if uses else []}


def used_by_the_record(conn) -> dict:
    """What the record's own flags say a count of uses would have found among the claims: how many were used at all, and how
    many in as many turns, over as many episodes, as the gate asks. A pair of terms that no claim joins is not among them,
    and a use in the question's own words is in no flag."""
    (need, apart), window = gate(), between_episodes()
    count: dict = {}
    for row in conn.execute("SELECT ts, injected_json FROM lineage_records ORDER BY ts"):
        for claim in {i["belief_id"] for i in json.loads(row["injected_json"] or "[]") if i.get("cited") is True and i.get("belief_id") is not None}:
            uses, episodes, last = count.get(claim, (0, 0, None))
            opens = last is None or row["ts"] - last >= window
            count[claim] = (uses + 1, episodes + opens, row["ts"] if opens else last)
    return {"claims": len(count), "enough": sum(1 for uses, episodes, _last in count.values() if uses >= need and episodes >= apart)}


def level_with_another(conn) -> tuple:
    """(live claims that stand level with another in the order a search reads them, the live claims a question may be given, what that
    order goes by after the tier, every live claim): C-48, on this store and under the settings in force. An association claims nothing
    and is not one."""
    from backend.kb import injection
    from backend.kb.recalibration import RecalibrationStore
    from backend.kb.retriever import RANK_PRECISION
    from backend.kb.schema import SUBSTRATE_RELATIONS
    from backend.kb.tiered_store import Match
    rule = injection.rule(SimpleNamespace(conn=conn))
    claims = [Match(r["id"], r["tier"], r["weight"], r["last_fired"], r["source"], r["relation"]) for r in conn.execute(
        "SELECT id, tier, weight, last_fired, source, relation FROM triples WHERE archived = 0") if r["relation"] not in SUBSTRATE_RELATIONS]
    held = len(claims)
    if rule is not None:
        moved = RecalibrationStore.adjustments(SimpleNamespace(conn=conn))
        claims = [c for c in claims if rule.why(c) is None]
    stands = Counter((c.tier, c.weight if rule is None else round(rule.standing(c, moved.get(c.id, 0.0)), RANK_PRECISION)) for c in claims)
    return sum(n for n in stands.values() if n > 1), len(claims), "stored weight" if rule is None else "prominence", held


def of_the_claims(level: tuple) -> tuple:
    """(what the second number of `level_with_another` counts, what is said after it): where a setting leaves claims out, the
    store holds more than a question may be given."""
    return (f"{level[1]} live claims", "") if level[2] == "stored weight" else (
        f"{level[1]} live claims that a question may be given", f" This store holds {level[3]}.")


def drawn(conn, since: "float | None", until: "float | None") -> dict:
    """{how: turns}: in which ways the turns of a window, over every level, were given claims read out of the model's own answers, and
    under which floor, by what each record says. One that names no render was given them as claims, as every turn was before 1.5.0.
    A record that an interceptor made, or that says nothing of its context, is not counted. What was shown and used compares only
    between turns that were given it in one way."""
    from backend.memory.lineage import INTERCEPTED
    found: Counter = Counter()
    for row in conn.execute("SELECT ts, context_json FROM lineage_records WHERE context_json IS NOT NULL AND (record_scope IS NULL OR record_scope <> ?)",
                            (INTERCEPTED,)):
        if (since is None or row["ts"] >= since) and (until is None or row["ts"] < until):
            context = json.loads(row["context_json"])
            floor = context.get("min_weight")
            found[context.get("self_extraction", "claim") + (f" with a floor of {floor:g}" if floor else "")] += 1
    return dict(sorted(found.items()))


def ways(found: dict) -> str:
    """Said of `drawn`."""
    return " and ".join(f"{n} turn(s) under {how}" for how, n in found.items())


def of_a_side(totals: dict) -> dict:
    """What one side of an unfreeze comes to: the claims shown and used, without what learning itself wrote, and the turns
    they are spread over. A turn that found nothing is one of them, before and after alike, and so is one that found
    nothing but associations; one whose sources nobody judged (an exchange's, or one that got no answer) is not."""
    rows = [c for of, c in totals["by_class"].items() if of not in LEARNED]
    return {"shown": sum(c["used"] + c["not_used"] for c in rows), "used": sum(c["used"] for c in rows),
            "turns": totals["records"] - totals["records_with_a_source"] + totals["records_judged"], "judged": totals["records_judged"],
            "right": totals["reviews"]["right"], "wrong": totals["reviews"]["wrong"]}


def counted(conn) -> bool:
    """Whether this version has opened the store, and given its pairs the columns of a use."""
    return {c.name for c in conn.columns("hebbian_edges")} >= {"uses", "episodes"}


def associations(conn) -> dict:
    """{(a, b): (uses, episodes)}: what the count of uses stands at for each pair, by the words `add()` would give its row:
    an edge can carry an older spelling, and two that differ by a space are one association. The one nearest to the gate."""
    from backend.kb.tiered_store import TripleStore
    (need, apart), out = gate(), {}
    for r in conn.execute("SELECT source, target, uses, episodes FROM hebbian_edges WHERE uses > 0") if counted(conn) else ():
        a, _relation, b = TripleStore.stored_form(r["source"], "co_activated", r["target"])
        out[a, b] = max(out.get((a, b), (0, 0)), (r["uses"], r["episodes"]), key=lambda n: (min(n[0], need), min(n[1], apart), *n))
    return out


def told(name: str, said: dict) -> list:
    return [f"   {line}" for line in _row(name, said["totals"])]


def day(ts: "float | None") -> str:
    return "never" if ts is None else datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d")


def run(name: str, args, body) -> int:
    """`body(args)` with the store named first, and whatever goes wrong said in words: exit 1 is an answer, and never a
    crash or a reader that stopped."""
    return to_whoever_reads(_run, name, args, body, stopped=UNREADABLE)


def _run(name: str, args, body) -> int:
    try:
        print(store_line(args.db), flush=True)
        there, why = store_exists(args.db)
        if not there:
            raise Refused(UNREADABLE, why)
        not_while_serving(args.db)
        return body(args)
    except Refused as e:
        print(f"{name}: {e}")
        return e.code
    except Exception as e:                                       # noqa: BLE001 — see above
        why = " ".join(str(e).split()) or type(e).__name__
        print(f"{name}: it could not be read: {_redact_text(why, args.db) if is_url(args.db) else why} ({type(e).__name__})")
        store = None if is_url(args.db) else Path(args.db)
        if store is not None and store.with_name(store.name + "-journal").is_file():
            print("   a crash left a write to finish beside the store, and this only reads: start NEXUS once, which finishes it, stop it, and "
                  "run this again")
        return UNREADABLE


__all__ = ["DAYS", "ENOUGH", "GO_BACK", "LEARNED", "NO", "OK", "PROCEDURE", "Refused", "SERVING", "UNREADABLE", "_when",
           "associations", "between_episodes", "by_settings", "cannot_open", "counted", "day", "drawn", "edges", "gate", "level_with_another", "not_all", "of_a_side", "of_the_claims",
           "one_level", "run", "told", "turns", "used_by_the_record", "ways"]
