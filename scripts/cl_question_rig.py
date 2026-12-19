"""CL-2: the question rig (run/specs/CL-2.md, Q6; run/specs/CL.md, CL-2's exit and economy rule 9).

    python scripts/cl_question_rig.py [--worlds 1-40] [--json]

Does asking in the ranked order gather labels that matter more than asking at random? Pre-registered in the spec
before this file existed, and run once: the figures stand in `backend/learn/questions.py` (`MEASURED`) and the
order that ships is the one the rule gives.

A WORLD (tests/fixtures/cl_worlds.py; a function of its seed, the same on every machine): 120 claims, each true
with probability 0.8; 300 records, each resting on 3 claims drawn so that a few claims carry most answers; 40 of
the records reviewed by an outcome through the real route, `confirming` when every claim it rested on is true.

THE EXAM is fixed before a question is asked: the held-out labels as they stand then, graded by the evaluation
harness's own function (`scripts/cl_evaluate.py`, `until=`). Both arms sit the same exam.

THE TWO ARMS start from the same store (asserted: the same ledger, act for act) and spend the same budget: 20
questions, five a day for four days, each answered truthfully by claim through the offer's own body and the real
route. One arm asks in the ranked order, the other in an order of the seed, over the same claims, through the
same pass (`questions.due`), with its cap and its window. Act ids are drawn from the seed, so the n-th answer of
either arm falls on the same side of the held-out split.

THE COMPONENT GRADED is CL-1's posterior mean over the labels a fit may read (`evidence.training_means`).

THE RULE. Over the worlds whose exam holds a pair: the mean of (ranked arm's score less random arm's). Ranked
ships if that mean exceeds 0.01; otherwise the random order ships. Under 20 worlds with a pair, the measurement is
void and the random order ships. Printed beside it and deciding nothing: each arm's rise over the starting score,
the standard error of the difference, and the harness's reading of each arm's own final store (whose held-out
set that arm's own answers joined).

WHAT IT SHOWED, AND WHAT IT DID NOT. The registered run (worlds 1 to 40) gave +0.0585, over the margin. Worlds 41
to 200, run afterwards and registered nowhere, gave +0.0052 (standard error 0.0102): the registered difference
did not reproduce. `--worlds 41-200` runs that replication again and says whether it matches the record.

No instance is opened: every store is a temporary fixture made here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                    # noqa: E402
from scripts._env import load_env                                # noqa: E402

FIRST_WORLD, LAST_WORLD = 1, 40
MARGIN = 0.01
MIN_COMPUTED = 20
DAYS = 4
SETTINGS_PREFIX = "NEXUS_"
RULE = ("over the worlds whose exam holds a pair, the mean of (ranked arm's score less random arm's score); "
        f"ranked ships if it exceeds {MARGIN}; under {MIN_COMPUTED} such worlds the measurement is void; "
        "otherwise the random order ships")


def ledger_digest(db) -> str:
    """The ledger, act for act: two stores with the same digest hold the same labels from the same acts."""
    from backend.learn import labels as ledger
    text = repr([(l.claim_id, l.label, l.act_id, l.kind, l.via) for l in ledger.training_labels(db)])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def arm(root: Path, seed: int, order: str) -> dict:
    """One arm of one world: the starting score, the questions asked, the score after, on the fixed exam."""
    from backend.learn import evidence, questions
    from scripts import cl_evaluate
    from tests.fixtures import cl_worlds
    with cl_worlds.world(root, seed) as world:
        live, db = world.live, world.live.services.store.conn
        start = cl_evaluate.evaluate(db, evidence.training_means, until=world.started)
        out = {"order": order, "store": ledger_digest(db), "start": start["component"],
               "pairs": start["counts"]["pairs"], "asked": [], "answers": {"right": 0, "wrong": 0}}
        asker = questions.Asker()
        for _day in range(DAYS):
            now = time.time()
            for offer in questions.due(live.services.store, live.services.lineage, asker, now=now,
                                       cap=cl_worlds.PER_DAY, order=order, seed=f"world-{seed}"):
                asker.note(offer["belief_id"], now)
                answer = "right" if world.true(offer["belief_id"]) else "wrong"
                resp = live.post(offer["endpoint"], offer["answers"][answer])
                if resp.status_code != 200:
                    raise RuntimeError(f"world {seed}, {order}: the route refused an answer: {resp.text}")
                out["asked"].append(offer["belief_id"])
                out["answers"][answer] += 1
            live.next_day()
        out["after"] = cl_evaluate.evaluate(db, evidence.training_means, until=world.started)["component"]
        out["own_store"] = cl_evaluate.evaluate(db, evidence.training_means)["component"]
    return out


def measure(seed: int, root: "Path | None" = None) -> dict:
    """One world, both arms, each in its own folder under `root` (a temporary one, removed afterwards, when the
    caller gives none); every `NEXUS_*` setting at its default."""
    from backend.learn import questions
    from tests.fixtures import cl_worlds
    saved = {name: value for name, value in os.environ.items() if name.startswith(SETTINGS_PREFIX)}
    made = root is None
    root = Path(tempfile.mkdtemp(prefix="cl-questions-")) if made else Path(root)
    try:
        for name in saved:                      # the figures are the rig's, not a .env's
            del os.environ[name]
        os.environ["NEXUS_API_TOKEN"] = "cl-question-rig"
        os.environ["NEXUS_CALIBRATION_LOG"] = str(root / "calibration.jsonl")
        arms = {}
        for order in (questions.RANKED, questions.RANDOM):
            (root / order).mkdir()
            arms[order] = arm(root / order, seed, order)
    finally:
        for name in [n for n in os.environ if n.startswith(SETTINGS_PREFIX)]:
            del os.environ[name]
        os.environ.update(saved)
        if made:
            shutil.rmtree(root, ignore_errors=True)
    ranked, random_ = arms[questions.RANKED], arms[questions.RANDOM]
    if ranked["store"] != random_["store"] or ranked["start"] != random_["start"]:
        raise RuntimeError(f"world {seed}: the two arms did not start from the same store")
    for one in (ranked, random_):
        if len(one["asked"]) != cl_worlds.BUDGET or len(set(one["asked"])) != cl_worlds.BUDGET:
            raise RuntimeError(f"world {seed}, {one['order']}: {len(one['asked'])} questions asked, not the budget")
    computed = None not in (ranked["start"], ranked["after"], random_["after"])
    return {"seed": seed, "pairs": ranked["pairs"], "computed": computed, "start": ranked["start"],
            "ranked": ranked["after"], "random": random_["after"],
            "difference": (ranked["after"] - random_["after"]) if computed else None,
            "own_store": {"ranked": ranked["own_store"], "random": random_["own_store"]},
            "shared_questions": len(set(ranked["asked"]) & set(random_["asked"])),
            "answers": {"ranked": ranked["answers"], "random": random_["answers"]}}


def _mean(values: list) -> "float | None":
    return (sum(values) / len(values)) if values else None


def _standard_error(values: list) -> "float | None":
    """The standard error of the mean of `values`; None under two of them."""
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    return (sum((value - mean) ** 2 for value in values) / (len(values) - 1) / len(values)) ** 0.5


def summarise(worlds: list) -> dict:
    from backend.learn import questions
    computed = [w for w in worlds if w["computed"]]
    both_own = [w for w in worlds if None not in (w["own_store"]["ranked"], w["own_store"]["random"])]
    rounded = lambda value: None if value is None else round(value, 4)      # noqa: E731
    # The figure that decides is the figure that is printed and recorded: the mean at four decimals. A mean of
    # forty differences of exactly the margin is 0.010000000000000002 in floating point, and that is not "over".
    difference = rounded(_mean([w["difference"] for w in computed]))
    void = len(computed) < MIN_COMPUTED
    ships = questions.RANKED if (not void and difference is not None and difference > MARGIN) else questions.RANDOM
    return {"worlds": len(worlds), "computed": len(computed), "void": void, "margin": MARGIN, "rule": RULE,
            "start": rounded(_mean([w["start"] for w in computed])),
            "ranked": rounded(_mean([w["ranked"] for w in computed])),
            "random": rounded(_mean([w["random"] for w in computed])),
            "difference": difference,
            "standard_error": rounded(_standard_error([w["difference"] for w in computed])),
            "ranked_better_in": sum(1 for w in computed if w["difference"] > 0),
            "random_better_in": sum(1 for w in computed if w["difference"] < 0),
            "own_store": {"worlds": len(both_own),
                          "ranked": rounded(_mean([w["own_store"]["ranked"] for w in both_own])),
                          "random": rounded(_mean([w["own_store"]["random"] for w in both_own]))},
            "ships": ships}


def world_line(w: dict) -> str:
    if not w["computed"]:
        return f"world {w['seed']:2d}: not computed (the exam holds {w['pairs']} pairs)"
    return (f"world {w['seed']:2d}: pairs {w['pairs']:4d}  start {w['start']:.4f}  ranked {w['ranked']:.4f}  "
            f"random {w['random']:.4f}  difference {w['difference']:+.4f}  "
            f"(questions in both arms: {w['shared_questions']})")


def summary_lines(s: dict) -> list:
    if not s["computed"]:
        return [f"no world of {s['worlds']} has an exam with a pair: the measurement is void",
                f"the order that ships: {s['ships']}"]
    out = [f"worlds: {s['worlds']}, with an exam that holds a pair: {s['computed']}"
           + ("  (VOID: under the minimum)" if s["void"] else ""),
           f"the held-out score on the fixed exam, mean: start {s['start']:.4f}; after 20 questions in the ranked "
           f"order {s['ranked']:.4f} (rise {s['ranked'] - s['start']:+.4f}); in the random order {s['random']:.4f} "
           f"(rise {s['random'] - s['start']:+.4f})",
           f"ranked less random, mean: {s['difference']:+.4f}  (standard error "
           + ("not computed" if s["standard_error"] is None else f"{s['standard_error']:.4f}")
           + f"; the margin is {s['margin']}); ranked the higher in {s['ranked_better_in']} worlds, random in "
           f"{s['random_better_in']}"]
    own = s["own_store"]
    if own["worlds"]:
        out.append(f"beside it, deciding nothing: the harness on each arm's own final store, mean over "
                   f"{own['worlds']} worlds: ranked {own['ranked']:.4f}, random {own['random']:.4f}")
    out.append(f"the order that ships: {s['ships']}")
    return out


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
    print("store: temporary fixtures made here (the question rig's worlds); no instance is opened", flush=True)
    seeds = parse_worlds(args.worlds)
    worlds = []
    for seed in seeds:
        worlds.append(measure(seed))
        print(world_line(worlds[-1]), flush=True)
    summary = summarise(worlds)
    if seeds != list(range(FIRST_WORLD, LAST_WORLD + 1)):
        print(f"NOT THE MEASUREMENT: {len(seeds)} worlds, where the pre-registered run is worlds "
              f"{FIRST_WORLD} to {LAST_WORLD}")
    for line in summary_lines(summary):
        print(line)
    from backend.learn import questions
    if seeds == list(range(FIRST_WORLD, LAST_WORLD + 1)):
        recorded = {key: value for key, value in questions.MEASURED.items() if key not in ("script", "date")}
        print("the recorded measurement (backend/learn/questions.py, MEASURED): "
              + ("this run matches it" if recorded == summary else "THIS RUN DOES NOT MATCH IT"))
    elif args.worlds == questions.REPLICATION["seeds"]:
        recorded = questions.REPLICATION
        same = all(recorded[key] == summary[key] for key in ("computed", "start", "ranked", "random", "difference",
                                                             "standard_error", "ranked_better_in",
                                                             "random_better_in"))
        print("the recorded replication (backend/learn/questions.py, REPLICATION; not the registered run): "
              + ("this run matches it" if same else "THIS RUN DOES NOT MATCH IT"))
    if args.json:
        print(json.dumps({"summary": summary, "worlds": worlds}, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
