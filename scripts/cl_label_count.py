"""CL-0: how many labels a store holds (run/specs/CL-0.md, S1.4; run/specs/CL.md, decision 6).

    python scripts/cl_label_count.py --db data/kb.db [--selftest] [--json]

For the operator, on the instance, with NEXUS running or stopped. The store is opened READ-ONLY (sqlite `mode=ro`,
`query_only`, and an authorizer that refuses every write: scripts/_readonly.py) and nothing is written anywhere.
It prints what the label ledger reads there (backend/learn/labels.py): the confirmed acts by kind and by verdict,
by claim and by record, how many a fit may read and how many are held out; and, before anything else it counts,
whether the usable labels are under the minimum a learned component needs.

A LABEL IS A CONFIRMED ACT'S VERDICT ON ONE CLAIM: an accepted outcome that is confirming or contradicting, for
each claim it resolved; a supersede; an assertion; an archival (counted, and used for neither verdict). An
extracted claim, a citation flag and an unconfirmed answer are not labels and are not read here.

Exit: 0 printed; 2 the store is not there or holds no claim table; 3 the selftest could not show a write refused.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                    # noqa: E402
from scripts._env import load_env                                # noqa: E402
from scripts._readonly import assert_write_refused, open_read_only, store_line  # noqa: E402


def events(db) -> dict:
    """The outcome events as the route recorded them: accepted by direction, and refused. A neutral outcome and a
    refused one label nothing; they are counted so that the difference is visible. A verdict on a whole answer (CM-4) labels
    nothing either, whatever it says, and is counted apart from both."""
    from backend.learn.labels import about_the_answer
    out = {"confirming": 0, "contradicting": 0, "neutral": 0, "refused": 0, "supersedes": 0,
           "answers": {"confirming": 0, "contradicting": 0, "neutral": 0}}
    if not db.has_table("outcome_events"):
        return out
    for row in db.execute("SELECT direction, accepted, references_json FROM outcome_events").fetchall():
        direction, accepted, verdict = row[0], row[1], about_the_answer(json.loads(row[2] or "{}"))
        if not accepted:
            out["refused"] += 1
        elif direction in out["answers"]:
            (out["answers"] if verdict else out)[direction] += 1
    out["supersedes"] = int(db.execute("SELECT COUNT(*) FROM outcome_events WHERE accepted = 1 "
                                       "AND recall_count IS NOT NULL").fetchone()[0])
    return out


def report(db) -> dict:
    from backend.learn import labels as ledger
    counts = ledger.counts(db)
    verdict = ledger.verify_labels(db)
    return {"counts": counts, "outcome_events": events(db),
            "verify": {"ok": verdict["ok"], "problems": verdict["problems"][:20],
                       "problem_count": len(verdict["problems"]),
                       "note": "the acts' own hashes are not recomputed here: GET /governance/verify does that"}}


def lines(found: dict) -> list:
    c, e, v = found["counts"], found["outcome_events"], found["verify"]
    out = []
    if c["under_minimum"]:
        out.append(f"UNDER THE MINIMUM: {c['usable']} usable labels, under {c['minimum']}. A component fitted on "
                   f"these is fitted on too little to measure; every surface says how many it had.")
    out += [
        f"usable labels (confirmed + refuted): {c['usable']}  = by claim {c['by_claim']} + by record {c['by_record']}",
        f"  confirmed {c['by_label']['confirmed']}, refuted {c['by_label']['refuted']}; on {c['claims']} claims, "
        f"from {c['acts']} acts",
        f"  outcome labels {c['by_kind']['outcome']} (outcome events accepted: confirming {e['confirming']}, "
        f"contradicting {e['contradicting']}, neutral {e['neutral']} which label nothing; refused {e['refused']} "
        f"which label nothing)",
        f"  verdicts on whole answers: {e['answers']['confirming']} right, {e['answers']['contradicting']} wrong, "
        f"{e['answers']['neutral']} not sure. They label no claim",
        f"  supersede labels {c['by_kind']['supersede']} (supersede acts {e['supersedes']})",
        f"  assertion labels {c['by_kind']['assertion']}",
        f"  archival labels {c['by_kind']['archival']} (archived {c['by_label']['archived']}, unarchived "
        f"{c['by_label']['unarchived']}; counted for neither verdict)",
        f"a fit may read {c['training']}; held out {c['held_out']} ({c['split']})",
        ("the ledger agrees with the acts it is read from" if v["ok"] else
         f"THE LEDGER DISAGREES WITH ITS ACTS: {v['problem_count']} problem(s), the first "
         f"{json.dumps(v['problems'][:3])}") + f" ({v['note']})",
    ]
    return out


def main() -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True, help="the instance's kb.db; opened read-only")
    ap.add_argument("--selftest", action="store_true",
                    help="attempt one UPDATE matching no row and print the refusal (exit 3 if it is not refused)")
    ap.add_argument("--json", action="store_true", help="print the figures as one JSON document after the lines")
    args = ap.parse_args()

    print(store_line(args.db), flush=True)                   # law 15: the store first
    if not Path(args.db).is_file():
        print(f"REFUSED: {args.db} is not a file")
        return 2
    from backend.store import as_database
    conn = open_read_only(args.db)
    db = as_database(conn)
    try:
        if not db.has_table("triples"):
            print("REFUSED: this file holds no `triples` table: it is not a knowledge store")
            return 2
        if args.selftest:
            try:
                print(f"selftest: write refused ({assert_write_refused(conn, table='triples')})")
            except AssertionError as e:
                print(f"SELFTEST FAILED: {e}")
                return 3
        found = report(db)
    finally:
        db.close()
    for line in lines(found):
        print(line)
    if args.json:
        print(json.dumps(found, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
