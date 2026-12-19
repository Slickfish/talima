"""CL-3: the ranking rig (run/specs/CL-3.md, Q8; run/specs/CL.md, CL-3's exit and economy rule 9).

    python scripts/cl_rank_rig.py [--worlds 1-60] [--json]
    python scripts/cl_rank_rig.py --unseen [--worlds 1-60]

Does a scorer fitted on confirmed labels order unlabelled claims better than retrieval's own order does?
Pre-registered in the spec before this file existed, and run once: the figures stand in `backend/learn/fit.py`
(`MEASURED`).

A WORLD (tests/fixtures/cl_rank_worlds.py; a function of its seed): 400 claims of the `extraction` class, each with
a vector of 16 drawn coordinates, a quality the stored weight partly carries, and a truth that turns on a hidden
direction of the vector and on the quality; 1,200 records of 3 claims; 240 records reviewed by an outcome that
names the record and 160 claims by one that names the claim, through the real route. One act in five is held out.

GRADED on the held-out labels by the evaluation harness's own function (`scripts/cl_evaluate.py`), four scorers:
the prominence null (retrieval's order today); CL-1's counts over the training labels; the fitted scorer with no
projection (the stored weight and the age); the fitted scorer with its projection.

THE RULE, on an interval (CL-2's registered block of forty overstated its difference ten times over). Over the
worlds whose held-out set holds a pair: the mean of (the scorer with its projection less the null), and its
standard error. It is promotable on the rig if the mean less two standard errors exceeds 0.02. Under 30 such
worlds the measurement is void. Printed beside it and deciding nothing: each scorer's mean with its standard
error, the mean label counts, and what a scorer that knew each claim's truth would read on the same exams (the
exam's own ceiling: a record's outcome calls three claims wrong when one is).

WHAT IT CANNOT SHOW. That an instance's vectors carry what its people confirm: the worlds' vectors carry the
truth by construction. On an instance the promotion rule at install is the measurement that counts.

`--unseen`: BESIDE THE MEASUREMENT, DECIDING NOTHING, computed after the registered run (the verifier's M9). The
split is by act, not by claim: a claim reviewed in a training act and in a held-out act is in both sets, and in
the registered run 82.7% of the held-out claims carried a training label. This grades the null and the scorer with
its projection on the held-out claims the fit saw no label for, each world built afresh and graded by the harness,
told to leave out the claims the fit saw (the held-out set keeps its one reader). Over the 57 of 60 worlds whose unseen claims hold a pair: +0.0477, standard error
0.0233, a bound of +0.0011, under the margin. The registered verdict stands as registered; the gain the rig shows
is mostly on claims a confirmed act had already judged. `fit.UNSEEN` holds the figures.

No instance is opened: every store is a temporary fixture made here.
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
from scripts._env import load_env                                # noqa: E402

FIRST_WORLD, LAST_WORLD = 1, 60
MARGIN = 0.02
MIN_COMPUTED = 30
SETTINGS_PREFIX = "NEXUS_"
SCORERS = ("null", "counts", "scorer", "projected")
RULE = ("over the worlds whose held-out set holds a pair, the mean of (the fitted scorer with its projection less "
        "the prominence null) and its standard error; promotable on the rig if the mean less two standard errors "
        "exceeds 0.02; under 30 such worlds the measurement is void")


def grade(world) -> dict:
    """One built world, graded: the four scorers and the ceiling on its held-out labels, with the label counts."""
    from backend.learn import components, evidence, fit
    from scripts import cl_evaluate
    db = world.db
    found = components.read_for_fit(db)
    candidate = components.fit_examples(found)
    plain = fit.scorer_artefact("s-plain", fit.fit_scorer(found.examples, None), found.examples,
                                projection_version=None, labels=found.labels)
    truth = world.truth_of()
    null = cl_evaluate.evaluate(db)
    out = {"pairs": null["counts"]["pairs"], "training_labels": found.labels.count,
           "held_out_labels": null["counts"]["held_out_labels"], "examples": len(found.examples),
           "null": None if null["null"] == cl_evaluate.NOT_COMPUTED else null["null"]}
    out["counts"] = cl_evaluate.evaluate(db, evidence.training_means)["component"]
    out["scorer"] = cl_evaluate.evaluate(db, components.harness_scorer(plain, None))["component"]
    out["projected"] = cl_evaluate.evaluate(
        db, components.harness_scorer(candidate.scorer, candidate.projection))["component"]
    out["ceiling"] = cl_evaluate.evaluate(db, lambda claims, _db: {c: float(truth[c]) for c in claims})["component"]
    out["no_projection"] = candidate.no_projection
    return out


@contextlib.contextmanager
def rig_world(seed: int, root: "Path | None" = None, **shape):
    """One world in its own folder under `root` (a temporary one, removed afterwards, when the caller gives
    none); every `NEXUS_*` setting at its default. `shape` is for a check on a smaller world: the measurement's
    worlds have the spec's shape."""
    from tests.fixtures import cl_rank_worlds
    saved = {name: value for name, value in os.environ.items() if name.startswith(SETTINGS_PREFIX)}
    made = root is None
    root = Path(tempfile.mkdtemp(prefix="cl-rank-")) if made else Path(root)
    try:
        for name in saved:                      # the figures are the rig's, not a .env's
            del os.environ[name]
        os.environ["NEXUS_API_TOKEN"] = "cl-rank-rig"
        os.environ["NEXUS_CALIBRATION_LOG"] = str(root / "calibration.jsonl")
        with cl_rank_worlds.world(root, seed, **shape) as world:
            yield world
    finally:
        for name in [n for n in os.environ if n.startswith(SETTINGS_PREFIX)]:
            del os.environ[name]
        os.environ.update(saved)
        if made:
            shutil.rmtree(root, ignore_errors=True)


def measure(seed: int, root: "Path | None" = None, **shape) -> dict:
    """One world, graded (`grade`), in a world of its own (`rig_world`)."""
    with rig_world(seed, root, **shape) as world:
        graded = grade(world)
    computed = None not in tuple(graded[name] for name in SCORERS)
    return {"seed": seed, "computed": computed, **graded,
            "difference": (graded["projected"] - graded["null"]) if computed else None}


# ---- beside it, deciding nothing: the held-out claims the fit saw no label for (`--unseen`) --------------------------
def unseen(world) -> dict:
    """The null and the scorer with its projection, graded by the harness on the held-out claims no training
    label names: the fit's own claims are what it is told to leave out, so the held-out set is still read by the
    harness alone (CL-0's G2)."""
    from backend.learn import components
    from scripts import cl_evaluate
    db = world.db
    found = components.read_for_fit(db)
    candidate = components.fit_examples(found)
    seen = {e.claim_id for e in found.examples}
    graded = cl_evaluate.evaluate(db, components.harness_scorer(candidate.scorer, candidate.projection),
                                  excluding=seen)
    counts = graded["counts"]
    computed = graded["component"] is not None and graded["null"] != cl_evaluate.NOT_COMPUTED
    return {"held_out_claims": counts["held_out_claims_in_all"], "unseen_claims": counts["held_out_claims"],
            "gain": graded["component"] - graded["null"] if computed else None}


def measure_unseen(seed: int, root: "Path | None" = None, **shape) -> dict:
    with rig_world(seed, root, **shape) as world:
        return {"seed": seed, **unseen(world)}


def summarise_unseen(rows: list) -> dict:
    computed = [r for r in rows if r["gain"] is not None]
    gain = None if not computed else round(_mean([r["gain"] for r in computed]), 4)
    error = _standard_error([r["gain"] for r in computed])
    error = None if error is None else round(error, 4)
    return {"worlds": len(rows), "computed": len(computed), "gain": gain, "standard_error": error,
            "lower_bound": None if gain is None or error is None else round(gain - 2 * error, 4),
            "higher_in": sum(1 for r in computed if r["gain"] > 0),
            "null_higher_in": sum(1 for r in computed if r["gain"] < 0),
            "share_unseen": None if not rows else round(_mean([r["unseen_claims"] / r["held_out_claims"]
                                                               for r in rows if r["held_out_claims"]]), 3)}


def unseen_line(r: dict) -> str:
    gain = "not computed (no pair)" if r["gain"] is None else f"{r['gain']:+.4f}"
    return (f"world {r['seed']:2d}: held-out claims {r['held_out_claims']}, unseen by the fit {r['unseen_claims']}; "
            f"the scorer with its projection less the null on them {gain}")


def unseen_summary_lines(s: dict) -> list:
    if not s["computed"]:
        return [f"no world of {s['worlds']} has a pair among its unseen held-out claims"]
    return [f"BESIDE THE MEASUREMENT, DECIDING NOTHING: on the held-out claims no training label names (a share of "
            f"{s['share_unseen']} of the held-out claims, over {s['worlds']} worlds), over the {s['computed']} worlds "
            f"whose unseen claims hold a pair: {s['gain']:+.4f} (standard error {s['standard_error']}; the mean less "
            f"two standard errors {s['lower_bound']:+.4f}); higher in {s['higher_in']} worlds, the null in "
            f"{s['null_higher_in']}"]


def _mean(values: list) -> "float | None":
    return (sum(values) / len(values)) if values else None


def _standard_error(values: list) -> "float | None":
    """The standard error of the mean of `values`; None under two of them."""
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    return (sum((value - mean) ** 2 for value in values) / (len(values) - 1) / len(values)) ** 0.5


def summarise(worlds: list) -> dict:
    computed = [w for w in worlds if w["computed"]]
    rounded = lambda value: None if value is None else round(value, 4)      # noqa: E731
    # The figures that decide are the figures printed and recorded: the mean and its standard error at four
    # decimals, and the bound made of those two.
    difference = rounded(_mean([w["difference"] for w in computed]))
    error = rounded(_standard_error([w["difference"] for w in computed]))
    bound = None if difference is None or error is None else round(difference - 2 * error, 4)
    void = len(computed) < MIN_COMPUTED
    return {"worlds": len(worlds), "computed": len(computed), "void": void, "margin": MARGIN, "rule": RULE,
            **{name: rounded(_mean([w[name] for w in computed])) for name in SCORERS + ("ceiling",)},
            "standard_errors": {name: rounded(_standard_error([w[name] for w in computed]))
                                for name in SCORERS + ("ceiling",)},
            "difference": difference, "standard_error": error, "lower_bound": bound,
            "projected_better_in": sum(1 for w in computed if w["difference"] > 0),
            "null_better_in": sum(1 for w in computed if w["difference"] < 0),
            "scorer_less_null": rounded(_mean([w["scorer"] - w["null"] for w in computed])),
            "counts_less_null": rounded(_mean([w["counts"] - w["null"] for w in computed])),
            "training_labels": rounded(_mean([w["training_labels"] for w in computed])),
            "held_out_labels": rounded(_mean([w["held_out_labels"] for w in computed])),
            "pairs": rounded(_mean([w["pairs"] for w in computed])),
            "promotable": bool(not void and bound is not None and bound > MARGIN)}


def world_line(w: dict) -> str:
    if not w["computed"]:
        return f"world {w['seed']:2d}: not computed (the held-out set holds {w['pairs']} pairs)"
    return (f"world {w['seed']:2d}: pairs {w['pairs']:5d}  null {w['null']:.4f}  counts {w['counts']:.4f}  "
            f"scorer {w['scorer']:.4f}  with projection {w['projected']:.4f}  ceiling {w['ceiling']:.4f}  "
            f"difference {w['difference']:+.4f}")


def summary_lines(s: dict) -> list:
    if not s["computed"]:
        return [f"no world of {s['worlds']} has a held-out set with a pair: the measurement is void",
                "promotable on the rig: no"]
    e = s["standard_errors"]

    def figure(name: str) -> str:
        return f"{s[name]:.4f} ({'not computed' if e[name] is None else f'{e[name]:.4f}'})"
    out = [f"worlds: {s['worlds']}, with a held-out set that holds a pair: {s['computed']}"
           + ("  (VOID: under the minimum)" if s["void"] else ""),
           f"mean labels a world: {s['training_labels']} a fit may read, {s['held_out_labels']} held out "
           f"({s['pairs']} pairs)",
           f"held-out score, mean (standard error): the prominence null {figure('null')}; CL-1's counts "
           f"{figure('counts')}; the fitted scorer with no projection {figure('scorer')}; with its projection "
           f"{figure('projected')}; a scorer that knew each claim's truth {figure('ceiling')}",
           f"with its projection less the null, mean: {s['difference']:+.4f}  (standard error "
           + ("not computed" if s["standard_error"] is None else f"{s['standard_error']:.4f}")
           + "; the mean less two standard errors: "
           + ("not computed" if s["lower_bound"] is None else f"{s['lower_bound']:+.4f}")
           + f"; the margin is {s['margin']}); the higher in {s['projected_better_in']} worlds, the null in "
           f"{s['null_better_in']}",
           f"beside it, deciding nothing: the scorer with no projection less the null {s['scorer_less_null']:+.4f}; "
           f"the counts less the null {s['counts_less_null']:+.4f}",
           f"promotable on the rig: {'yes' if s['promotable'] else 'no'}"]
    return out


def parse_worlds(text: str) -> list:
    first, _, last = text.partition("-")
    return list(range(int(first), int(last or first) + 1))


def main() -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--worlds", default=f"{FIRST_WORLD}-{LAST_WORLD}",
                    help="the seeds to run, as FIRST-LAST (the measurement is 1-60; fewer is a check, not a figure)")
    ap.add_argument("--json", action="store_true", help="print the figures as one JSON document after the lines")
    ap.add_argument("--unseen", action="store_true",
                    help="beside the measurement, deciding nothing: grade on the held-out claims no training label names")
    args = ap.parse_args()
    print("store: temporary fixtures made here (the ranking rig's worlds); no instance is opened", flush=True)
    seeds = parse_worlds(args.worlds)
    registered = seeds == list(range(FIRST_WORLD, LAST_WORLD + 1))
    if args.unseen:
        rows = []
        for seed in seeds:
            rows.append(measure_unseen(seed))
            print(unseen_line(rows[-1]), flush=True)
        summary = summarise_unseen(rows)
        for line in unseen_summary_lines(summary):
            print(line)
        from backend.learn import fit
        recorded = getattr(fit, "UNSEEN", None)
        if registered and recorded is not None:
            same = all(recorded[key] == summary[key] for key in summary if key in recorded)
            print("the recorded figures (backend/learn/fit.py, UNSEEN): "
                  + ("this run matches them" if same else "THIS RUN DOES NOT MATCH THEM"))
        if args.json:
            print(json.dumps({"summary": summary, "worlds": rows}, indent=1, sort_keys=True))
        return 0
    worlds = []
    for seed in seeds:
        worlds.append(measure(seed))
        print(world_line(worlds[-1]), flush=True)
    summary = summarise(worlds)
    if not registered:
        print(f"NOT THE MEASUREMENT: {len(seeds)} worlds, where the pre-registered run is worlds "
              f"{FIRST_WORLD} to {LAST_WORLD}")
    for line in summary_lines(summary):
        print(line)
    from backend.learn import fit
    recorded = getattr(fit, "MEASURED", None)
    if registered and recorded is not None:
        same = all(recorded[key] == summary[key] for key in summary if key in recorded)
        print("the recorded measurement (backend/learn/fit.py, MEASURED): "
              + ("this run matches it" if same else "THIS RUN DOES NOT MATCH IT"))
    if args.json:
        print(json.dumps({"summary": summary, "worlds": worlds}, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
