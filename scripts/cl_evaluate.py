"""CL-0: the evaluation harness (run/specs/CL-0.md, G3; run/specs/CL.md, rule 5).

    python scripts/cl_evaluate.py --db data/kb.db [--scorer module:function] [--until EPOCH] [--json]

Scores a learned component on the held-out labels, beside its null, with the label counts. A component is a
SCORER: a function `scorer(claim_ids, db) -> {claim id: score}`, higher meaning more likely right, named on the
command line as `module:function` and loaded then. This file imports no component (the `audit_pairs.py` rule): a
harness that shared a component's code would be grading itself.

THE MEASURE. Pairwise order accuracy on the held-out labels: of every pair of one claim whose last held-out
verdict is `confirmed` and one whose last is `refuted`, the share the scorer orders right; a tie counts half. 0.5
is what a constant scorer gets.
THE NULL. The claim's effective prominence now: what orders retrieval today (`(tier, -effective_prominence)`).
NOT COMPUTED. With no held-out claim of one verdict or of the other there is no pair, and the harness says
`not computed` with the counts; it never prints a number it did not measure.
THE HELD-OUT SET is the ledger's (`backend/learn/labels.py`): one act in five by a committed seed. No fit reads
one, and `held_out_labels()` is called by this harness alone (a display, such as a claim's counts, reads every
label). `--until` (and `evaluate(..., until=)`) keeps the held-out acts dated on or before an instant: the
exam as it stood then, which is how two fits made after it are graded on the same questions (CL-2's rig). The
store is opened read-only and nothing is written.

Exit: 0 printed (computed or not); 2 the store is not there, or the scorer cannot be loaded or does not score
every claim it was given.
"""
from __future__ import annotations

import argparse
import importlib
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                    # noqa: E402
from scripts._env import load_env                                # noqa: E402
from scripts._readonly import open_read_only, store_line         # noqa: E402

NOT_COMPUTED = "not computed"
CHANCE = 0.5


def last_verdicts(held: list) -> dict:
    """claim id -> its last held-out verdict (the labels come oldest first)."""
    return {label.claim_id: label.label for label in held}


def pairwise(scores: dict, verdicts: dict) -> "float | None":
    """The share of (confirmed, refuted) pairs the scores order right, a tie counting half; None with no pair."""
    confirmed = [claim for claim, verdict in verdicts.items() if verdict == "confirmed"]
    refuted = [claim for claim, verdict in verdicts.items() if verdict == "refuted"]
    if not confirmed or not refuted:
        return None
    right = sum(1.0 if scores[a] > scores[b] else 0.5 if scores[a] == scores[b] else 0.0
                for a in confirmed for b in refuted)
    return right / (len(confirmed) * len(refuted))


def prominence(claim_ids, db) -> dict:
    """The null: each claim's effective prominence now, by the store's own function over the rows as they are."""
    from backend.kb.recalibration import recalibration_enabled
    from backend.kb.tiered_store import TripleStore, effective_prominence
    ids, now, scores = sorted(claim_ids), time.time(), {}
    deltas: dict = {}
    if ids and recalibration_enabled() and db.has_table("recalibration_events"):
        marks = ", ".join("?" for _ in ids)
        for row in db.execute(f"SELECT belief_id, delta FROM recalibration_events WHERE applied = 1 "
                              f"AND belief_id IN ({marks})", ids).fetchall():
            deltas.setdefault(int(row[0]), []).append(float(row[1]))
    moved = {claim: math.fsum(values) for claim, values in deltas.items()}     # the store's own sum (D6)
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        marks = ", ".join("?" for _ in chunk)
        for row in db.execute(f"SELECT * FROM triples WHERE id IN ({marks})", chunk).fetchall():
            triple = TripleStore._row_to_triple(row)
            scores[triple.id] = effective_prominence(triple, now, moved.get(triple.id, 0.0))
    return scores


def load(name: str):
    module, _, function = name.partition(":")
    if not module or not function:
        raise ValueError(f"--scorer is `module:function`, not {name!r}")
    return getattr(importlib.import_module(module), function)


def evaluate(db, scorer=None, *, until: "float | None" = None, excluding=None) -> dict:
    """The held-out set graded: the null, and the scorer when one is given. With `excluding` (claim ids), the
    held-out claims it names are left out of the grading and `counts` also says how many there were in all: the
    caller names claims to leave out (CL-3's `--unseen`, the claims a fit saw labelled), never the held-out ones,
    which are read here and nowhere else."""
    from backend.learn import labels as ledger
    held = ledger.held_out_labels(db, until=until)
    verdicts = last_verdicts(held)
    in_all = len(verdicts)
    if excluding is not None:
        left_out = set(excluding)
        verdicts = {claim: verdict for claim, verdict in verdicts.items() if claim not in left_out}
    claims = sorted(verdicts)
    counts = {"held_out_labels": len(held), "held_out_claims": len(claims),
              "confirmed": sum(v == "confirmed" for v in verdicts.values()),
              "refuted": sum(v == "refuted" for v in verdicts.values()),
              "pairs": 0, "ledger": ledger.counts(db)}
    if excluding is not None:
        counts["held_out_claims_in_all"] = in_all
    counts["pairs"] = counts["confirmed"] * counts["refuted"]
    out = {"counts": counts, "null": NOT_COMPUTED, "component": None, "chance": CHANCE, "until": until}
    if not counts["pairs"]:
        out["reason"] = "the held-out set holds no claim of one verdict or of the other: there is no pair to order"
        return out
    null_scores = prominence(claims, db)
    missing = [claim for claim in claims if claim not in null_scores]
    if missing:
        raise KeyError(f"{len(missing)} held-out claim(s) are not rows of the store, the first {missing[0]}")
    out["null"] = pairwise(null_scores, verdicts)
    if scorer is not None:
        scores = scorer(claims, db)
        unscored = [claim for claim in claims if claim not in scores]
        if unscored:
            raise KeyError(f"the scorer left {len(unscored)} claim(s) unscored, the first {unscored[0]}")
        out["component"] = pairwise({claim: float(scores[claim]) for claim in claims}, verdicts)
    return out


def lines(found: dict, scorer_name: "str | None") -> list:
    c = found["counts"]
    as_of = "" if found.get("until") is None else f" (the acts dated on or before {found['until']:.6f})"
    out = [f"held out{as_of}: {c['held_out_labels']} labels on {c['held_out_claims']} claims "
           f"({c['confirmed']} confirmed, {c['refuted']} refuted; {c['pairs']} pairs); "
           f"the ledger holds {c['ledger']['usable']} usable labels, {c['ledger']['training']} of them a fit's"]
    if c["ledger"]["under_minimum"]:
        out.insert(0, f"UNDER THE MINIMUM: {c['ledger']['usable']} usable labels, under {c['ledger']['minimum']}.")
    if found["null"] == NOT_COMPUTED:
        return out + [f"null (prominence order): {NOT_COMPUTED}: {found['reason']}",
                      f"component: {NOT_COMPUTED}"]
    out.append(f"null (prominence order): {found['null']:.4f}   (chance {found['chance']:.1f})")
    if scorer_name is None:
        out.append("component: none given (--scorer module:function)")
    else:
        out.append(f"component {scorer_name}: {found['component']:.4f}   "
                   f"(against the null: {found['component'] - found['null']:+.4f})")
    return out


def main() -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True, help="the store's kb.db; opened read-only")
    ap.add_argument("--scorer", default=None, help="the component to grade, as module:function")
    ap.add_argument("--until", type=float, default=None,
                    help="grade on the held-out acts dated on or before this instant (epoch seconds)")
    ap.add_argument("--json", action="store_true", help="print the result as one JSON document after the lines")
    args = ap.parse_args()

    print(store_line(args.db), flush=True)                   # law 15: the store first
    if not Path(args.db).is_file():
        print(f"REFUSED: {args.db} is not a file")
        return 2
    try:
        scorer = load(args.scorer) if args.scorer else None
    except (ValueError, ImportError, AttributeError) as e:
        print(f"REFUSED: the scorer cannot be loaded: {type(e).__name__}: {e}")
        return 2
    from backend.store import as_database
    db = as_database(open_read_only(args.db))
    try:
        found = evaluate(db, scorer, until=args.until)
    except KeyError as e:
        print(f"REFUSED: {e.args[0]}")
        return 2
    finally:
        db.close()
    for line in lines(found, args.scorer):
        print(line)
    if args.json:
        print(json.dumps(found, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
