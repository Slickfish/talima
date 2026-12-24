"""UF-2 (W12) — the ledger per work unit of one instance, read-only, in words.

    python scripts/unit_ledger.py --db data/kb.db [--since 2026-10-01T00:00:00+08:00] [--until …]
                                  [--work-unit case-7] [--classification OFFICIAL] [--json]

What the answers of each unit used of what they were shown, over a window of the record's own time; the reviews in force on
them; what was shown and used, by where it came from; and the same figures counted a second way. It is what an unfreeze is
measured by: run it before one, keep what it prints, and run it over an equal window after.

THE CLAUSES. The store is opened read-only (scripts/_readonly.py: `mode=ro` and an authorizer that refuses every write, or
for a postgresql:// URL a read-only session and a role that cannot write), its path is the first line, and nothing is
written. It calls the function `GET /work-units/ledger` answers with (backend/ledger.py), without that route's bound on how
many records one request reads, so `--json` is what the route gives. No figure is by a person, and no line names one. A store
that holds records at several levels is asked for one, as the route is, and what the turns of the others wrote is left out.

Exit 0 with a ledger; 1 when the two ways of counting do not agree, and for nothing else; 2 when it could not be read, with
why (no such store, not one, one from before the ledger or not open to this role, an interceptor's own, a level that must
be named, a date with no offset), and when whoever was reading its output stopped.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio, to_whoever_reads                    # noqa: E402
from scripts._env import load_env                                                  # noqa: E402
from scripts._readonly import _redact_text, is_url, open_read_only, store_exists, store_line  # noqa: E402

LISTED = 40                                      # units, or claims, printed; the rest are counted
TABLES = ("lineage_records", "work_unit", "triple_work_unit", "record_tombstones", "records_raised", "triples")
INTERCEPTORS = ("this is an interceptor's own store: it holds exchanges and no work units, so there is no ledger of them to read "
                "(`talima-intercept` says what it does hold)")
OLDER = "this store is older than the ledger: start its instance once on this version, which adds what is missing"
UNSEEN = ("this role cannot see {}: either the store is older than the ledger, and starting its instance once on this version adds "
          "them, or the role was never granted them, and the GRANT in docs/OPERATOR_RUNBOOK.md is to be repeated")


def _instant(text: "str | None") -> "float | None":
    from backend.kb.as_of import resolve_instant
    return resolve_instant(text)["ts"] if text else None


def _when(ts: "float | None") -> str:
    import datetime
    return "never" if ts is None else datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _plain(text: str) -> str:
    """Someone else's words on one line: what a terminal would act on is written as its code."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii") for c in text[:160])


def _name(row: dict) -> str:
    return {"unit": f"unit {_plain(row['work_unit_id'] or '')}", "session": f"turns that named no unit ({_plain(row['work_unit_id'] or '')})",
            "exchange": "exchanges an application sent, which name no unit",
            "no_unit_recorded": "records from before units were recorded",
            "disposed": "disposed records, which no longer say whose they were"}[row["kind"]]


def _apart(of: dict) -> str:
    """The sources nobody judged, said beside the ones somebody did, and never counted among them."""
    left = [f"{of[k]} {words}" for k, words in (("not_recorded", "with no word of use"), ("not_tested", "never judged")) if of[k]]
    return f" ({' and '.join(left)})" if left else ""


def _row(name: str, row: dict) -> list:
    of, use, review = row["sources"], row["claims"], row["reviews"]
    split = ", ".join(f"{of[k]} {words}" for k, words in (
        ("used", "used"), ("not_used", "not used"), ("not_recorded", "with no word of use"), ("not_tested", "never judged")) if of[k])
    out = [f"{name}: {row['records']} record(s), {row['live']} live and {row['frozen']} frozen, {_when(row['first_at'])} to {_when(row['last_at'])}",
           f"    sources shown {of['shown']}{': ' + split if split else ''}"]
    if row["records_judged"]:
        out[-1] += (f"; {row['records_that_used_one']} of the {row['records_judged']} record(s) whose use was judged used one "
                    f"(judged by {', '.join(f'{test} on {n}' for test, n in sorted(row['judged_by'].items()))})")
    judged = f"{use['used']} of the {use['judged']} judged used" if use["judged"] else "none judged"
    out.append(f"    different claims: {use['shown']} shown, {judged}, {use['new']} new to their unit out of these turns' answers")
    if row["by_class"]:
        out.append("    by where each came from, used of judged: " + ", ".join(
            f"{k} {c['used']} of {c['used'] + c['not_used']}{_apart(c)}" for k, c in row["by_class"].items()))
    out.append(f"    reviews in force: {review['right']} right, {review['wrong']} wrong, {review['not_sure']} not sure, {review['none']} none")
    return out


def lines(said: dict, work_unit: "str | None") -> list:
    units, both, counted = said["units"], said["reconciliation"], said["counters"]
    beside = f"; records at other levels are not read ({', '.join(said['other_levels'])})" if said["other_levels"] else ""
    out = [f"level: {said['classification']}{beside}",
           f"window: {_when(said['window']['since']) if said['window']['since'] else 'the first record'} to "
           f"{_when(said['window']['until']) if said['window']['until'] else 'now'}, by the record's own time", ""]
    for row in units[:LISTED]:
        out += _row(_name(row), row)
    if work_unit and not units:
        out.append(f"no turn of a unit called {_plain(work_unit)} in this window, at this level")
    if len(units) > LISTED:
        out.append(f"    …and {len(units) - LISTED} more row(s); --json has them all")
    if said.get("claims"):
        out += ["", "what it was shown, the most used first:"]
        out += [f"    #{c['belief_id']} {_plain(c['words'] or 'no longer in the store')} ({c['evidence_class']}): used {c['used']} of {c['shown']} time(s)"
                for c in said["claims"][:LISTED]]
        left = len(said["claims"]) - LISTED + said["claims_not_listed"]
        out += [f"    …and {left} more claim(s)"] if left > 0 else []
    out += ["", *_row("ALL", said["totals"]), "",
            "counted a second way: " + (
                "the same records, sources and uses" if both["agrees"] else
                f"NOT THE SAME: the ledger less the record is {both['differences']}")]
    if counted is None:
        out.append(f"counters not held against the record: {said['counters_withheld']}")
    else:
        out.append(f"every claim's fire_count against the record (AS-2's rule, over the whole record): {counted['equal']} of {counted['claims']} equal"
                   + (f"; higher than the record on {len(counted['higher'])}, lower on {len(counted['lower'])}"
                      if counted["higher"] or counted["lower"] else ""))
        if counted["higher"]:
            out.append("    higher: a use counted that no record read here holds, as before the record began, while every retrieval counted as "
                       "one, or in a turn that ended while this was reading")
        if counted["lower"]:
            out.append("    lower: a use recorded and not counted, as under a freeze the record did not yet say, with reinforcement "
                       "switched off, or in a turn cut short after its record (one being written now, if the instance is running)")
    return [*out, "", said["note"]]


def _refused(why: str) -> int:
    print(f"unit_ledger: {why}")
    return 2


def _read(args) -> int:
    from backend import ledger
    from backend.memory.lineage import INTERCEPTED, RAISED
    from backend.one_level import bind
    from backend.store import as_database
    conn = as_database(open_read_only(args.db, url_ok=True))
    try:
        missing = [t for t in TABLES if not conn.has_table(t)]
        if missing:
            own = "lineage_records" not in missing and not conn.has_table("triples") and not conn.execute(
                "SELECT COUNT(*) AS n FROM lineage_records WHERE record_scope IS NULL OR record_scope <> ?", (INTERCEPTED,)).fetchone()["n"]
            return _refused(INTERCEPTORS if own else UNSEEN.format(", ".join(missing)) if is_url(args.db) else OLDER)
        levels = [r["level"] for r in conn.execute(f"SELECT DISTINCT COALESCE(x.level, r.classification) AS level FROM lineage_records r {RAISED}")]
        unit = (args.work_unit or "").strip() or None
        said = ledger.read(conn, bind(levels, args.classification), since=_instant(args.since), until=_instant(args.until), work_unit=unit)
    finally:
        conn.close()
    print(json.dumps(said, indent=1, ensure_ascii=False) if args.json else "\n".join(lines(said, unit)))
    return 0 if said["reconciliation"]["agrees"] else 1


def _told(args) -> int:
    from backend.kb.as_of import AsOfRefused
    from backend.one_level import MixedClassification
    try:
        print(store_line(args.db), flush=True)
        there, why = store_exists(args.db)
        return _read(args) if there else _refused(why)
    except MixedClassification as e:
        return _refused(f"this store holds records at several levels ({', '.join(e.levels)}): name one with --classification")
    except AsOfRefused as e:
        return _refused(e.payload().get("reason") or str(e))
    except Exception as e:                                       # noqa: BLE001 — exit 1 says one thing, and a crash must not say it
        why = " ".join(str(e).split()) or type(e).__name__
        return _refused(f"it could not be read: {_redact_text(why, args.db) if is_url(args.db) else why} ({type(e).__name__})")


def main(argv=None) -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="data/kb.db", help="the store's kb.db, or a postgresql:// URL")
    ap.add_argument("--since", help="an instant with its offset; the first record when it is not given")
    ap.add_argument("--until", help="an instant with its offset; now when it is not given")
    ap.add_argument("--work-unit", help="one unit alone, with the claims its turns were shown")
    ap.add_argument("--classification", help="the level to read, where the store holds several")
    ap.add_argument("--json", action="store_true", help="the ledger as the route gives it")
    args = ap.parse_args(argv)
    return to_whoever_reads(_told, args)


if __name__ == "__main__":
    raise SystemExit(main())
