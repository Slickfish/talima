"""CL-5: the plausibility rig (run/specs/CL-5.md, Q7 and its addendum; run/specs/CL.md, CL-5 and economy rule 9).

    python scripts/cl_plausibility_rig.py [--worlds 1-40] [--json]

Does a plausibility model fitted on the claims people confirmed tell true claims from false ones it never saw, on a
store whose truth has a structure? Pre-registered in the spec before this file existed, and run once: the figures
stand in `backend/learn/plausibility.py` (`MEASURED`).

A WORLD (tests/fixtures/cl_plaus_worlds.py; a function of its seed): 60 entities in 6 types; 4 relations, each from
a domain type to a range type; 600 claims of the `extraction` class, true with probability 0.7; the stored weight
0.6 for every claim; two spellings of one entity and five reversed copies of true claims planted; 360 claims
reviewed truthfully by claim, through the real route; one act in five held out.

GRADED on the held-out labels by the evaluation harness's own function (`scripts/cl_evaluate.py`): the prominence
null, CL-1's counts over the training labels, and the model fitted on the population (rule 1).

THE RULE, on an interval: over the worlds whose held-out set holds a pair, the mean of (the model less the null)
and its standard error; informative on the rig if the mean less two standard errors exceeds 0.02. Under 20 such
worlds the measurement is void. Printed beside it and deciding nothing: each mean with its standard error, the
positives a fit had, and two recalls: of the planted duplicate pairs (up to five: the variant entity's true claims
that are not already in capitals), how many the report offers; of the five planted reverses, how many it lists.

WHAT IT CANNOT SHOW. That an instance's confirmed claims have a structure the model can learn: the worlds' truth is
a type structure by construction. On an instance the promotion rule at install decides.

No instance is opened: every store is a temporary fixture made here.
"""
from __future__ import annotations

import argparse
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
from scripts._env import load_env                                # noqa: E402

FIRST_WORLD, LAST_WORLD = 1, 40
MARGIN = 0.02
MIN_COMPUTED = 20
SETTINGS_PREFIX = "NEXUS_"
SCORERS = ("null", "counts", "model")
RULE = ("over the worlds whose held-out set holds a pair, the mean of (the plausibility model less the prominence "
        "null) and its standard error; informative on the rig if the mean less two standard errors exceeds 0.02; "
        "under 20 such worlds the measurement is void")


def grade(world) -> dict:
    """One built world, graded: three scorers on its held-out labels, the positives, and the two recalls."""
    from backend.learn import components, evidence
    from backend.learn import plausibility as pl
    from scripts import cl_evaluate
    db = world.db
    candidate = components.fit_plausibility_candidate(db)
    art = candidate.artefact
    null = cl_evaluate.evaluate(db)
    out = {"pairs": null["counts"]["pairs"], "held_out_labels": null["counts"]["held_out_labels"],
           "training_labels": candidate.labels.count, "positives": candidate.positives,
           "null": None if null["null"] == cl_evaluate.NOT_COMPUTED else null["null"]}
    out["counts"] = cl_evaluate.evaluate(db, evidence.training_means)["component"]
    out["model"] = cl_evaluate.evaluate(db, components.plausibility_scorer(art))["component"]
    model = pl.model_of(art, components.reference_names(db, art))
    claims = components.live_claims(db)
    offered = {(min(c.triple_a["id"], c.triple_b["id"]), max(c.triple_a["id"], c.triple_b["id"]))
               for c in components.near_duplicate_pairs(model, claims, art["version"])}
    out["duplicates_found"] = sum(1 for a, b in world.duplicate_ids if (min(a, b), max(a, b)) in offered)
    listed = {item["belief_id"] for item in components.reversed_claims(model, claims)}
    out["reverses_found"] = sum(1 for _orig, back in world.reversed_ids if back in listed)
    out["planted_duplicates"], out["planted_reverses"] = len(world.duplicate_ids), len(world.reversed_ids)
    return out


def measure(seed: int, root: "Path | None" = None, **shape) -> dict:
    """One world in its own folder under `root` (a temporary one, removed afterwards, when the caller gives none);
    every `NEXUS_*` setting at its default. `shape` is for a check on a smaller world."""
    from tests.fixtures import cl_plaus_worlds
    saved = {name: value for name, value in os.environ.items() if name.startswith(SETTINGS_PREFIX)}
    made = root is None
    root = Path(tempfile.mkdtemp(prefix="cl-plaus-")) if made else Path(root)
    try:
        for name in saved:                      # the figures are the rig's, not a .env's
            del os.environ[name]
        os.environ["NEXUS_API_TOKEN"] = "cl-plausibility-rig"
        os.environ["NEXUS_CALIBRATION_LOG"] = str(root / "calibration.jsonl")
        with cl_plaus_worlds.world(root, seed, **shape) as world:
            graded = grade(world)
    finally:
        for name in [n for n in os.environ if n.startswith(SETTINGS_PREFIX)]:
            del os.environ[name]
        os.environ.update(saved)
        if made:
            shutil.rmtree(root, ignore_errors=True)
    computed = None not in tuple(graded[name] for name in SCORERS)
    return {"seed": seed, "computed": computed, **graded,
            "difference": (graded["model"] - graded["null"]) if computed else None}


def _mean(values: list) -> "float | None":
    return (sum(values) / len(values)) if values else None


def _standard_error(values: list) -> "float | None":
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    return (sum((value - mean) ** 2 for value in values) / (len(values) - 1) / len(values)) ** 0.5


def summarise(worlds: list) -> dict:
    computed = [w for w in worlds if w["computed"]]
    rounded = lambda value: None if value is None else round(value, 4)      # noqa: E731
    difference = rounded(_mean([w["difference"] for w in computed]))
    error = rounded(_standard_error([w["difference"] for w in computed]))
    bound = None if difference is None or error is None else round(difference - 2 * error, 4)
    void = len(computed) < MIN_COMPUTED
    return {"worlds": len(worlds), "computed": len(computed), "void": void, "margin": MARGIN, "rule": RULE,
            **{name: rounded(_mean([w[name] for w in computed])) for name in SCORERS},
            "standard_errors": {name: rounded(_standard_error([w[name] for w in computed])) for name in SCORERS},
            "difference": difference, "standard_error": error, "lower_bound": bound,
            "model_better_in": sum(1 for w in computed if w["difference"] > 0),
            "null_better_in": sum(1 for w in computed if w["difference"] < 0),
            "counts_less_null": rounded(_mean([w["counts"] - w["null"] for w in computed])),
            "positives": rounded(_mean([w["positives"] for w in computed])),
            "training_labels": rounded(_mean([w["training_labels"] for w in computed])),
            "held_out_labels": rounded(_mean([w["held_out_labels"] for w in computed])),
            "pairs": rounded(_mean([w["pairs"] for w in computed])),
            "duplicates_found": sum(w["duplicates_found"] for w in computed),
            "reverses_found": sum(w["reverses_found"] for w in computed),
            "planted_duplicates": sum(w["planted_duplicates"] for w in computed),
            "planted_reverses": sum(w["planted_reverses"] for w in computed),
            "informative": bool(not void and bound is not None and bound > MARGIN)}


def world_line(w: dict) -> str:
    if not w["computed"]:
        return f"world {w['seed']:2d}: not computed (the held-out set holds {w['pairs']} pairs)"
    return (f"world {w['seed']:2d}: pairs {w['pairs']:4d}  positives {w['positives']:3d}  null {w['null']:.4f}  "
            f"counts {w['counts']:.4f}  model {w['model']:.4f}  difference {w['difference']:+.4f}  "
            f"duplicates {w['duplicates_found']}/{w['planted_duplicates']}  "
            f"reverses {w['reverses_found']}/{w['planted_reverses']}")


def summary_lines(s: dict) -> list:
    if not s["computed"]:
        return [f"no world of {s['worlds']} has a held-out set with a pair: the measurement is void",
                "informative on the rig: no"]
    e = s["standard_errors"]

    def figure(name: str) -> str:
        return f"{s[name]:.4f} ({'not computed' if e[name] is None else f'{e[name]:.4f}'})"
    return [f"worlds: {s['worlds']}, with a held-out set that holds a pair: {s['computed']}"
            + ("  (VOID: under the minimum)" if s["void"] else ""),
            f"mean a world: {s['training_labels']} training labels, {s['positives']} positives, "
            f"{s['held_out_labels']} held-out labels ({s['pairs']} pairs)",
            f"held-out score, mean (standard error): the prominence null {figure('null')}; CL-1's counts "
            f"{figure('counts')}; the plausibility model {figure('model')}",
            f"the model less the null, mean: {s['difference']:+.4f}  (standard error "
            + ("not computed" if s["standard_error"] is None else f"{s['standard_error']:.4f}")
            + "; the mean less two standard errors: "
            + ("not computed" if s["lower_bound"] is None else f"{s['lower_bound']:+.4f}")
            + f"; the margin is {s['margin']}); the higher in {s['model_better_in']} worlds, the null in "
            f"{s['null_better_in']}",
            f"beside it, deciding nothing: of {s['planted_duplicates']} planted duplicate pairs the report offered "
            f"{s['duplicates_found']}; of {s['planted_reverses']} planted reverses it listed {s['reverses_found']}; the "
            f"counts less the null {s['counts_less_null']:+.4f}",
            f"informative on the rig: {'yes' if s['informative'] else 'no'}"]


def parse_worlds(text: str) -> list:
    first, _, last = text.partition("-")
    return list(range(int(first), int(last or first) + 1))


def main() -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--worlds", default=f"{FIRST_WORLD}-{LAST_WORLD}",
                    help="the seeds to run, as FIRST-LAST (the measurement is 1-40; fewer is a check, not a figure)")
    ap.add_argument("--json", action="store_true", help="print the figures as one JSON document after the lines")
    args = ap.parse_args()
    print("store: temporary fixtures made here (the plausibility rig's worlds); no instance is opened", flush=True)
    seeds = parse_worlds(args.worlds)
    worlds = []
    for seed in seeds:
        worlds.append(measure(seed))
        print(world_line(worlds[-1]), flush=True)
    summary = summarise(worlds)
    registered = seeds == list(range(FIRST_WORLD, LAST_WORLD + 1))
    if not registered:
        print(f"NOT THE MEASUREMENT: {len(seeds)} worlds, where the pre-registered run is worlds "
              f"{FIRST_WORLD} to {LAST_WORLD}")
    for line in summary_lines(summary):
        print(line)
    from backend.learn import plausibility as pl
    recorded = getattr(pl, "MEASURED", None)
    if registered and recorded is not None:
        same = all(recorded[key] == summary[key] for key in summary if key in recorded)
        print("the recorded measurement (backend/learn/plausibility.py, MEASURED): "
              + ("this run matches it" if same else "THIS RUN DOES NOT MATCH IT"))
    if args.json:
        print(json.dumps({"summary": summary, "worlds": worlds}, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
