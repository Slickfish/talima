"""CL-3: where a fit meets a store, and how an artefact enters one (run/specs/CL-3.md, Q2 to Q5).

THE EXAMPLES. A fit reads `training_labels()` and nothing else of the ledger: the labels about a claim, less the
held-out acts. A label by claim weighs 1 and one by record 1/k (CL-1's rule). A claim's features are what its row
holds from its admission (the stored weight, the age) and its vector, where the store has one. No count the
ranker's own output feeds is read: not how many records rest on a claim, not its fire count. (The stored weight
is the highest any admission gave the claim, a re-extraction from an answer included, so the loop feeds it as it
feeds the prominence null: fit.py says so.)

A FIT WRITES NOTHING. `fit_candidate` reads and returns two artefacts in memory. The store is read on the
caller's thread and the arithmetic may then run on another (`read_for_fit`, `fit_examples`).

AN ARTEFACT ENTERS THE STORE BY `install_steps` ALONE, which the confirm route drives through `install_async`:
a confirmed act, permitted under the freeze (decision 2). `install` runs the same steps on the caller's thread, for
scripts and tests. It is refused, by name, when the bytes do not hash to what the request says; when an act it was
fitted on is held out, or is no act of the ledger; when its label count or digest does not recompute; WHEN IT IS
NOT THE LEDGER'S FIT (every training act the ledger holds, seed 0); when the ledger does not verify; when a scorer
names a projection that is not installed; when the version exists; WHEN THIS STORE DOES NOT REPRODUCE IT; and when
THE PROMOTION RULE fails: on the held-out labels, by the evaluation
harness's own function, a scorer must read more than `PROMOTION_MARGIN` over the scorer in force, or over the
prominence null when none is. A projection orders nothing until a scorer names it, so its install runs every
check but that one, and says so.

REPRODUCED, NOT TRUSTED (the verifier's M2). What an artefact says of itself (the acts, their count and digest)
is checked against the ledger, and that alone let a scorer fitted on the held-out labels be installed under the
names of training acts, and graded on the very exam it had read. So a sent artefact is fitted again here, on the
labels of the acts it names, with its own seed, from the rows and vectors as the store holds them now, and it is
installed only when the bytes are the same (`not_reproduced` otherwise, recorded). And the store decides what an
artefact is fitted on: every training act the ledger holds, with seed 0 (`not_the_ledger_fit`, recorded; delta
check 1), since a subset of the acts, or a seed, chosen by its held-out grade is a search over the exam that a
re-fit reproduces faithfully. A store whose rows or vectors moved since the fit (a weight raised by an admission,
a vector the index added) refuses an honest artefact too: fit again, on this instance's machine. The idle fit's own candidate was fitted in this process from the training labels alone, and is not
fitted twice. The re-fit is seconds, and grows with the square of the labelled claims, so the confirm route runs
it on a worker thread (`install_async`); `install` is the same steps on the caller's thread.

THE HARNESS IS NOT THIS PACKAGE'S. The promotion rule calls `scripts/cl_evaluate.py`, loaded when an install is
measured: a grader that shared a component's code would be grading itself (the `audit_pairs.py` rule), so the
held-out labels are read there and nowhere here.

IN FORCE is the latest scorer act: an uninstall (`kind` none) ends it; a restore puts an earlier scorer back
under a new name, without the promotion rule, and its row says so. A restore copies a row's bytes, so the row it
copies, and the projection's it names, must still recompute (`restore_unverified`; the verifier's M3). A
projection is in force through the scorer that names it. `Ranker` is what the retriever is handed: it reads what
is in force and scores the rows it is given; a failure there is counted and declared, and the turn's order is
then the one it had.

NO ACTOR IS READ, and no claim's text: an artefact is numbers, ids and closed names (`fit.text_problems`).
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import time
from dataclasses import dataclass
from typing import Callable, Iterable, Optional

import numpy as np

from backend.kb import learned_order
from backend.kb.recalibration import ComponentRefused, component_row_problem
from backend.learn import fit
from backend.learn import labels as ledger
from backend.store import Database, is_row

logger = logging.getLogger(__name__)

FIT_SETTING = "NEXUS_LEARNED_FIT"
PROMOTION_MARGIN = 0.02                 # fixed by the spec, before any fit
DAY = 86400.0
VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@+-]{0,63}$")
PROMOTED, RESTORED = "promoted", "skipped: a restore"
PROJECTION_ORDERS_NOTHING = "not applicable: a projection orders nothing until a scorer names it"
AN_UNINSTALL = "not applicable: an uninstall"
ROUTE, CONFIRM_ROUTE = "/governance/components", "/governance/components/confirm"
# AT's line: a well-formed request for a governed act that the instance would not perform is recorded. The other
# refusals were never valid (a shape, a reference nothing resolves) or are the store's state, and are declared.
RECORDED = ("held_out_leak", "label_digest_mismatch", "not_the_ledger_fit", "version_reused", "not_reproduced",
            "not_promoted")
STORE_SEED = 0                          # the one seed a fit is installed from: the idle fit's, and cl_fit.py's default
STATUS = {"bad_request": 422, "reason_required": 422, "not_an_artefact": 422, "version_mismatch": 422,
          "hash_mismatch": 422, "unknown_act": 422, "projection_not_installed": 422, "restore_unknown": 404,
          "restores_a_projection": 422, "restores_an_uninstall": 422, "no_candidate": 404}


def fit_enabled() -> bool:
    return (os.environ.get(FIT_SETTING) or "").strip().lower() == "on"


def _value(row, name: str, index: int):
    return row[name] if is_row(row) else row[index]


def _chunks(ids: list):
    for start in range(0, len(ids), ledger.MAX_IDS_IN_STATEMENT):
        yield ids[start:start + ledger.MAX_IDS_IN_STATEMENT]


# ---- what a claim's row and vector give ----------------------------------------------------------------------------
def rows_of(db: Database, claim_ids: Iterable[int]) -> dict:
    """claim id -> (stored weight, created at), for the claims that are rows of the store, archived or not."""
    out: dict = {}
    for some in _chunks(sorted({int(i) for i in claim_ids})):
        marks = ", ".join("?" for _ in some)
        for row in db.execute(f"SELECT id AS id, weight AS weight, created_at AS created_at FROM triples "
                              f"WHERE id IN ({marks})", some).fetchall():
            out[int(_value(row, "id", 0))] = (float(_value(row, "weight", 1)),
                                              float(_value(row, "created_at", 2) or 0.0))
    return out


def vectors_of(db: Database, claim_ids: Iterable[int]) -> dict:
    """claim id -> its vector, for the claims the store holds one of (of this dimension)."""
    out: dict = {}
    if not db.has_table("triple_embeddings"):
        return out
    for some in _chunks(sorted({int(i) for i in claim_ids})):
        marks = ", ".join("?" for _ in some)
        for row in db.execute(f"SELECT triple_id AS triple_id, dim AS dim, vec AS vec FROM triple_embeddings "
                              f"WHERE triple_id IN ({marks})", some).fetchall():
            if int(_value(row, "dim", 1)) == fit.DIM:
                out[int(_value(row, "triple_id", 0))] = np.frombuffer(
                    bytes(_value(row, "vec", 2)), dtype="<f4", count=fit.DIM).astype(np.float64)
    return out


def features_of(stored_weight: float, created_at: float, as_of: float) -> tuple:
    """`fit.ROW_FEATURES`, in order: the stored weight, and the log of one more than the age in days."""
    return (float(stored_weight), math.log1p(max(0.0, float(as_of) - float(created_at)) / DAY))


# ---- the examples --------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Examples:
    examples: tuple
    labels: fit.LabelSet
    as_of: float                        # the instant of the last label read: what a claim's age is measured to


def label_set(labels: list) -> fit.LabelSet:
    """What an artefact says of the labels it was fitted on. The digest is over the sorted `act|claim|verdict`
    lines, so it moves when a label is added, taken away or changed, and not otherwise."""
    lines = sorted(f"{l.act_id}|{l.claim_id}|{l.label}" for l in labels)
    return fit.LabelSet(act_ids=tuple(sorted({l.act_id for l in labels})), count=len(labels),
                        digest=hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest(),
                        split_seed=ledger.SPLIT_SEED)


def examples(db: Database, acts: "Iterable[str] | None" = None) -> Examples:
    """The labelled claims a fit may read, by claim id: each with its weights, its row's features and its vector.
    With `acts`, the labels of those acts alone: what an artefact says it was fitted on, read to fit it again."""
    training = ledger.training_labels(db)
    if acts is not None:
        named = set(acts)
        training = [l for l in training if l.act_id in named]
    spread = ledger.fan_out(db, {l.act_id for l in training if l.via == ledger.BY_RECORD})
    weight: dict = {}
    for l in training:
        share = 1.0 / max(1, spread.get(l.act_id, 1)) if l.via == ledger.BY_RECORD else 1.0
        weight.setdefault(l.claim_id, [0.0, 0.0])[0 if l.label == ledger.CONFIRMED else 1] += share
    as_of = max((l.ts for l in training), default=0.0)
    rows, vectors = rows_of(db, weight), vectors_of(db, weight)
    made = tuple(fit.Example(claim_id=claim, vector=vectors.get(claim),
                             features=features_of(*rows[claim], as_of),
                             confirmed=weight[claim][0], refuted=weight[claim][1])
                 for claim in sorted(weight) if claim in rows)
    return Examples(examples=made, labels=label_set(training), as_of=as_of)


# ---- the fit -------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Candidate:
    scorer: dict
    projection: "dict | None"
    labels: fit.LabelSet
    as_of: float
    no_projection: str = ""             # why there is none, when there is none


def _unverified(verified: dict) -> ComponentRefused:
    def named(problem: dict) -> str:
        said = ", ".join(f"{key} {problem[key]}" for key in ("act_id", "claim_id", "table") if key in problem)
        return f"{problem['problem']} ({said})"
    problems = verified["problems"]
    shown = "; ".join(named(p) for p in problems[:3]) + ("; ..." if len(problems) > 3 else "")
    return ComponentRefused("ledger_unverified", f"{len(problems)} problem(s) in the label ledger: {shown}. "
                                                 f"Nothing is fitted on or installed over a ledger that does "
                                                 f"not verify")


def read_for_fit(db: Database, *, governance: "dict | None" = None) -> Examples:
    """What a fit reads of the store, read here and now: refused when the ledger does not verify, or holds under
    the minimum. `governance` is the governance verifier's result, where the caller has one: with it, an act
    whose row no longer recomputes is named too."""
    verified = ledger.verify_labels(db, governance=governance)
    if not verified["ok"]:
        raise _unverified(verified)
    found = examples(db)
    if found.labels.count < ledger.MIN_USABLE:
        raise ComponentRefused("too_few_labels", f"{found.labels.count} training labels, under "
                                                 f"{ledger.MIN_USABLE}: nothing was fitted")
    return found


def fit_examples(found: Examples, *, seed: int = 0,
                 should_stop: "Optional[Callable[[], bool]]" = None) -> Candidate:
    """The two artefacts, from examples already read: no store is touched here."""
    digest = found.labels.digest[:12]
    projection, why = None, ""
    try:
        projection = fit.fit_projection(found.examples, seed=seed, should_stop=should_stop)
    except fit.TooFewLabels as e:
        why = f"no projection: {e}"
    try:
        scorer = fit.fit_scorer(found.examples, projection, seed=seed, should_stop=should_stop)
    except fit.TooFewLabels as e:
        raise ComponentRefused("too_few_labels", str(e)) from e
    p_art = None if projection is None else fit.projection_artefact(
        f"p-{digest}", projection, found.examples, seed=seed, labels=found.labels)
    s_art = fit.scorer_artefact(f"s-{digest}", scorer, found.examples, seed=seed, labels=found.labels,
                                projection_version=None if p_art is None else p_art["version"])
    return Candidate(scorer=s_art, projection=p_art, labels=found.labels, as_of=found.as_of, no_projection=why)


def fit_candidate(db: Database, *, seed: int = 0, should_stop: "Optional[Callable[[], bool]]" = None,
                  governance: "dict | None" = None) -> Candidate:
    return fit_examples(read_for_fit(db, governance=governance), seed=seed, should_stop=should_stop)


# ---- a scorer over a store -----------------------------------------------------------------------------------------
def score_claims(db: Database, claim_ids: Iterable[int], scorer: dict, projection: "dict | None", *,
                 now: float) -> dict:
    """claim id -> usefulness, from the two artefacts, for the claims that are rows of the store."""
    rows = rows_of(db, claim_ids)
    vectors = vectors_of(db, rows) if projection is not None else {}
    made = [fit.Example(claim, vectors.get(claim), features_of(*rows[claim], now), 0.0, 0.0) for claim in sorted(rows)]
    return fit.scores(made, fit.scorer_of(scorer), None if projection is None else fit.projection_of(projection))


def harness_scorer(scorer: dict, projection: "dict | None", *, now: "float | None" = None):
    """The scorer in the evaluation harness's order: `scorer(claim_ids, db) -> {claim id: score}`."""
    def scored(claim_ids, db) -> dict:
        return score_claims(db, claim_ids, scorer, projection, now=time.time() if now is None else now)
    return scored


def measure(db: Database, scorer: dict, projection: "dict | None") -> dict:
    """The harness's result for this scorer on the held-out labels, beside its null: the harness's own function,
    loaded here (see the module's words)."""
    try:
        from scripts import cl_evaluate
    except ImportError as e:
        raise ComponentRefused("harness_unavailable", f"the evaluation harness cannot be loaded ({e}): an "
                                                      f"install that cannot be measured is not made") from e
    return cl_evaluate.evaluate(db, harness_scorer(scorer, projection))


# ---- what an artefact must be --------------------------------------------------------------------------------------
def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _numbers(value, length: "int | None" = None) -> bool:
    return isinstance(value, list) and all(_number(v) for v in value) and (length is None or len(value) == length)


def shape_problems(artefact) -> list:
    """What makes this no artefact a store could apply: a key or a text it cannot hold (`fit.text_problems`),
    then a value of the wrong shape."""
    if not isinstance(artefact, dict):
        return ["not a JSON object"]
    problems = fit.text_problems(artefact)
    if problems:
        return problems
    kind = artefact["kind"]
    if kind == "plausibility":                  # CL-5: references, never names
        from backend.learn import plausibility as _pl
        problems = _pl.artefact_problems(artefact)
        if problems:
            return problems
    if not isinstance(artefact["version"], str) or not VERSION.match(artefact["version"]):
        problems.append("its version is not a name of 1 to 64 letters, digits and . _ : @ + -")
    if not (isinstance(artefact["fitted_on"], list) and all(isinstance(a, str) for a in artefact["fitted_on"])
            and artefact["fitted_on"] == sorted(set(artefact["fitted_on"]))):
        problems.append("fitted_on is not a sorted list of distinct act ids")
    for key in ("label_count", "seed", "examples"):        # a short text passes the text rule: not here (M4)
        value = artefact[key]
        if not (isinstance(value, int) and not isinstance(value, bool) and value >= 0):
            problems.append(f"{key} is not a whole number")
    if not (isinstance(artefact["label_digest"], str) and re.fullmatch(r"[0-9a-f]{64}", artefact["label_digest"])):
        problems.append("label_digest is not a sha256")
    if artefact["split_seed"] != ledger.SPLIT_SEED:
        problems.append("its split seed is not this ledger's")
    if kind == "plausibility":
        pass
    elif kind == fit.PROJECTION:
        k, dim, matrix = artefact["k"], artefact["dim"], artefact["matrix"]
        if not (isinstance(k, int) and 1 <= k <= 64 and dim == fit.DIM and isinstance(matrix, list)
                and len(matrix) == k and all(_numbers(row, fit.DIM) for row in matrix)):
            problems.append(f"its matrix is not k rows of {fit.DIM} numbers")
    else:
        names = artefact["features"]
        if not (isinstance(names, list) and names and all(isinstance(n, str) for n in names)
                and names[-len(fit.ROW_FEATURES):] == list(fit.ROW_FEATURES)
                and names[:-len(fit.ROW_FEATURES)] == [f"projected_{n}" for n in range(len(names) - len(fit.ROW_FEATURES))]):
            problems.append("its features are not the projected coordinates followed by the row's")
        elif not all(_numbers(artefact[key], len(names)) for key in ("weights", "mean", "std")) \
                or not all(v > 0 for v in artefact["std"]):
            problems.append("its weights, means and spreads are not a number for each feature")
        elif (artefact["projection_version"] is None) != (len(names) == len(fit.ROW_FEATURES)):
            problems.append("it names a projection and has no projected feature, or the reverse")
        if artefact["projection_version"] is not None and not isinstance(artefact["projection_version"], str):
            problems.append("its projection version is not a name")
    return problems


# ---- the install ---------------------------------------------------------------------------------------------------
def _projection_for(recal, scorer: dict) -> "dict | None":
    """The installed projection a scorer names, as its artefact; None when it names none."""
    name = scorer.get("projection_version")
    if name is None:
        return None
    row = recal.component(name)
    if row is None or row["kind"] != fit.PROJECTION or not row["artefact"]:
        raise ComponentRefused("projection_not_installed", f"the scorer names projection {name!r}, which is not "
                                                           f"installed: install the projection first")
    projection = json.loads(row["artefact"])
    if projection["k"] != len(scorer["features"]) - len(fit.ROW_FEATURES):
        raise ComponentRefused("projection_not_installed", f"projection {name!r} has {projection['k']} "
                                                           f"coordinates and the scorer was fitted on another count")
    return projection


def in_force_artefacts(recal) -> "tuple | None":
    """(the scorer row in force, its artefact, its projection's artefact or None), or None when none is."""
    row = recal.scorer_in_force()
    if row is None:
        return None
    scorer = json.loads(row["artefact"])
    return row, scorer, _projection_for(recal, scorer)


# ---- the re-fit: an artefact is installed only when this store reproduces it (the verifier's M2) --------------
@dataclass(frozen=True)
class Reproduction:
    """What fitting a sent artefact again reads, read on the caller's thread: the artefact, the examples of the
    acts it names (for a plausibility model, its population of those acts), and the installed projection a scorer
    names (None for a projection, a plausibility model, or a scorer naming none)."""
    artefact: dict
    found: "Examples | PlausibilityPopulation"
    projection: "dict | None"


def _not_reproduced(work: Reproduction, why: str) -> ComponentRefused:
    a, labels = work.artefact, work.found.labels
    return ComponentRefused("not_reproduced", f"fitted again here on the {labels.count} labels of the "
                                              f"{len(labels.act_ids)} acts it names, with its seed {a['seed']}, "
                                              f"{why}: an artefact is installed only when this store reproduces "
                                              f"it, byte for byte. If the store's rows or vectors moved since the "
                                              f"fit, fit again")


def reproduce(work: Reproduction, should_stop: "Optional[Callable[[], bool]]" = None) -> None:
    """Fit again what `work.artefact` says it is, as `fit_examples` fits it, and compare the bytes. No store is
    touched here: the arithmetic may run on any thread. A scorer naming a projection is fitted, as it was, on the
    projection before its rounding, so the projection is fitted again too, and must be the installed one."""
    a, labels = work.artefact, work.found.labels
    seed = a["seed"]
    try:
        if a["kind"] == pl.KIND:                                # CL-5: the plausibility model, by its own fit
            made = pl.artefact(a["version"], pl.fit(work.found.claims, seed=seed, should_stop=should_stop),
                               work.found.claims, labels=labels)
        elif a["kind"] == fit.PROJECTION:
            examples = work.found.examples
            made = fit.projection_artefact(a["version"], fit.fit_projection(examples, seed=seed, should_stop=should_stop),
                                           examples, seed=seed, labels=labels)
        else:
            examples = work.found.examples
            raw = None
            if a["projection_version"] is not None:
                raw = fit.fit_projection(examples, seed=seed, should_stop=should_stop)
                again = fit.projection_artefact(a["projection_version"], raw, examples, seed=seed, labels=labels)
                if fit.canonical(again) != fit.canonical(work.projection):
                    raise _not_reproduced(work, f"the projection it names, {a['projection_version']!r}, is not "
                                                f"the one its acts and seed give")
            made = fit.scorer_artefact(a["version"], fit.fit_scorer(examples, raw, seed=seed, should_stop=should_stop),
                                       examples, projection_version=a["projection_version"], seed=seed,
                                       labels=labels)
    except (fit.TooFewLabels, pl.TooFewPositives) as e:
        raise _not_reproduced(work, f"nothing could be fitted ({e})") from e
    if fit.canonical(made) != fit.canonical(a):
        differ = sorted(key for key in a if made.get(key) != a[key])
        raise _not_reproduced(work, f"it gives other bytes (they differ in {', '.join(differ)})")


def _resume(steps) -> dict:
    try:
        steps.send(None)
    except StopIteration as done:
        return done.value
    raise RuntimeError("an install yields once")


def install(db: Database, recal, **request) -> dict:
    """One component act (`install_steps`, whose keywords it takes), with the re-fit on this thread. The row
    written, or `ComponentRefused` having written nothing. The caller has Law 3's confirmation."""
    steps = install_steps(db, recal, **request)
    try:
        work = next(steps)
    except StopIteration as done:
        return done.value
    reproduce(work)
    return _resume(steps)


async def install_async(db: Database, recal, **request) -> dict:
    """`install`, with the re-fit on a worker thread: run on the event loop it would hold every turn for as long
    as a fit takes (run/specs/CL.md, rule 8). The store is read and written on the caller's thread only."""
    import asyncio
    steps = install_steps(db, recal, **request)
    try:
        work = next(steps)
    except StopIteration as done:
        return done.value
    await asyncio.to_thread(reproduce, work)
    return _resume(steps)


def install_steps(db: Database, recal, *, version: str, reason: str, actor=None, scope: str = "default",
                  artefact: "dict | None" = None, artefact_hash: str = "", restores: str = "",
                  uninstall: bool = False, chain=None, fitted_here: bool = False):
    """One component act, in steps: an artefact installed, an earlier scorer restored, or everything taken out of
    force. It yields once, a `Reproduction`, when a sent artefact is to be fitted again: the caller runs
    `reproduce` on it, on whatever thread it likes, and resumes it. It returns the row written. `fitted_here` is
    for the idle fit's own candidate, which this process fitted from the training labels alone, and nothing else."""
    ways = (artefact is not None) + bool(restores) + bool(uninstall)
    if ways != 1:
        raise ComponentRefused("bad_request", "one of an artefact, `restores` or `uninstall` is given, and one only")
    if not isinstance(version, str) or not VERSION.match(version):
        raise ComponentRefused("bad_request", "the version is a name of 1 to 64 letters, digits and . _ : @ + -")
    if not (reason or "").strip():
        raise ComponentRefused("reason_required", "a component installed, restored or taken out with no stated "
                                                  "reason is what a change-control board exists to prevent")
    if uninstall:
        return recal.record_component(version=version, kind="none", reason=reason, promotion=AN_UNINSTALL,
                                      actor=actor, scope=scope)
    if restores:
        target = recal.component(restores)
        if target is None:
            raise ComponentRefused("restore_unknown", f"no component act is named {restores!r}")
        if target["kind"] == fit.PROJECTION:
            raise ComponentRefused("restores_a_projection", "a projection is in force through the scorer that "
                                                            "names it: restore the scorer")
        if target["kind"] not in (fit.SCORER, "plausibility"):
            raise ComponentRefused("restores_an_uninstall", f"{restores!r} took everything out of force: to do "
                                                            f"that again, uninstall")
        rows = [target]
        if component_row_problem(target) is None:
            named = json.loads(target["artefact"]).get("projection_version")
            rows += [row for row in ([recal.component(named)] if named is not None else []) if row is not None]
        for row in rows:
            problem = component_row_problem(row)
            if problem is not None:
                raise ComponentRefused("restore_unverified", f"the row of {row['version']!r} no longer "
                                                             f"recomputes ({problem}): a restore copies its bytes, "
                                                             f"and they are not put back in force")
        if target["kind"] == fit.SCORER:
            _projection_for(recal, json.loads(target["artefact"]))
        return recal.record_component(
            version=version, kind=target["kind"], reason=reason, promotion=RESTORED, actor=actor, scope=scope,
            artefact_text=target["artefact"], artefact_hash=target["artefact_hash"], restores=restores,
            label_count=target["label_count"], label_digest=target["label_digest"])

    problems = shape_problems(artefact)
    if problems:
        raise ComponentRefused("not_an_artefact", problems[0])
    if artefact["version"] != version:
        raise ComponentRefused("version_mismatch", f"the request names {version!r} and the artefact "
                                                   f"{artefact['version']!r}: an artefact is installed under its own name")
    computed = fit.artefact_hash(artefact)
    if computed != artefact_hash:
        raise ComponentRefused("hash_mismatch", f"the artefact's bytes hash to {computed}, not to the "
                                                f"`artefact_hash` the request gives")
    verified = ledger.verify_labels(db, governance=recal.verify_governance_records(chain))
    if not verified["ok"]:
        raise _unverified(verified)
    training = ledger.training_labels(db)
    fitted_on = set(artefact["fitted_on"])
    leaked = sorted(a for a in fitted_on if ledger.held_out(a))
    if leaked:
        raise ComponentRefused("held_out_leak", f"{len(leaked)} of the acts it was fitted on are held out, the "
                                                f"first {leaked[0]}: a component that read the held-out set "
                                                f"cannot be graded on it")
    unknown = sorted(fitted_on - {l.act_id for l in training})
    if unknown:
        raise ComponentRefused("unknown_act", f"{len(unknown)} of the acts it names are no act of this ledger, "
                                              f"the first {unknown[0]}")
    mine = label_set([l for l in training if l.act_id in fitted_on])
    if (mine.count, mine.digest) != (artefact["label_count"], artefact["label_digest"]):
        raise ComponentRefused("label_digest_mismatch",
                               f"the labels of the acts it names are {mine.count} with digest {mine.digest[:12]}, "
                               f"not the {artefact['label_count']} with digest {artefact['label_digest'][:12]} it "
                               f"says it was fitted on")
    every = {l.act_id for l in training}
    if fitted_on != every or artefact["seed"] != STORE_SEED:
        why = (f"it names {len(fitted_on)} of the {len(every)} training acts the ledger holds" if fitted_on != every
               else f"it was fitted with seed {artefact['seed']}, not {STORE_SEED}")
        raise ComponentRefused("not_the_ledger_fit", f"{why}: the store decides what an artefact is fitted on, every "
                                                     f"training act it holds and seed {STORE_SEED}, so that no fit "
                                                     f"is chosen by its grade on the held-out labels. Fit again on "
                                                     f"the ledger as it is")
    if recal.component(version) is not None:
        raise ComponentRefused("version_reused", f"component version {version!r} already exists; a version "
                                                 f"names one decision")
    projection = _projection_for(recal, artefact) if artefact["kind"] == fit.SCORER else None
    if not fitted_here:
        found = (plausibility_population(db, artefact["fitted_on"]) if artefact["kind"] == "plausibility"
                 else examples(db, artefact["fitted_on"]))
        yield Reproduction(artefact=artefact, found=found, projection=projection)
    text = fit.canonical(artefact).decode("ascii")
    if artefact["kind"] == fit.PROJECTION:
        return recal.record_component(
            version=version, kind=fit.PROJECTION, reason=reason, promotion=PROJECTION_ORDERS_NOTHING, actor=actor,
            scope=scope, artefact_text=text, artefact_hash=computed, label_count=mine.count,
            label_digest=mine.digest)
    if artefact["kind"] == "plausibility":
        return _install_plausibility(db, recal, artefact, text, computed, mine, version=version, reason=reason,
                                     actor=actor, scope=scope)
    measured = measure(db, artefact, projection)
    if measured.get("component") is None:
        raise ComponentRefused("promotion_not_computed", f"{measured.get('reason', 'the held-out set holds no pair')}"
                                                         f": a scorer that cannot be measured is not installed")
    standing = in_force_artefacts(recal)
    baseline, against = measured["null"], "the null"
    if standing is not None:
        baseline = measure(db, standing[1], standing[2])["component"]
        against = f"the scorer in force ({standing[0]['version']})"
    gain = round(measured["component"] - baseline, 6)
    if not gain > PROMOTION_MARGIN:
        raise ComponentRefused("not_promoted", f"on the held-out labels it reads {measured['component']:.4f} "
                                               f"against {baseline:.4f} for {against}: {gain:+.4f}, which is not "
                                               f"more than the margin of {PROMOTION_MARGIN}")
    return recal.record_component(
        version=version, kind=fit.SCORER, reason=reason, promotion=PROMOTED, actor=actor, scope=scope,
        artefact_text=text, artefact_hash=computed, label_count=mine.count, label_digest=mine.digest,
        held_out_score=measured["component"], baseline_score=baseline, null_score=measured["null"],
        margin=PROMOTION_MARGIN)


def _install_plausibility(db, recal, artefact, text, computed, mine, *, version, reason, actor, scope) -> dict:
    """CL-5: the promotion rule for a plausibility model, by the harness's own function on the held-out labels,
    against the plausibility model in force or the prominence null."""
    measured = measure_plausibility(db, artefact)
    if measured.get("component") is None:
        raise ComponentRefused("promotion_not_computed", f"{measured.get('reason', 'the held-out set holds no pair')}"
                                                         f": a model that cannot be measured is not installed")
    standing = recal.kind_in_force("plausibility")
    baseline, against = measured["null"], "the null"
    if standing is not None:
        baseline = measure_plausibility(db, json.loads(standing["artefact"]))["component"]
        against = f"the plausibility model in force ({standing['version']})"
    gain = round(measured["component"] - baseline, 6)
    if not gain > PROMOTION_MARGIN:
        raise ComponentRefused("not_promoted", f"on the held-out labels it reads {measured['component']:.4f} "
                                               f"against {baseline:.4f} for {against}: {gain:+.4f}, which is not "
                                               f"more than the margin of {PROMOTION_MARGIN}")
    return recal.record_component(
        version=version, kind="plausibility", reason=reason, promotion=PROMOTED, actor=actor, scope=scope,
        artefact_text=text, artefact_hash=computed, label_count=mine.count, label_digest=mine.digest,
        held_out_score=measured["component"], baseline_score=baseline, null_score=measured["null"],
        margin=PROMOTION_MARGIN)


# ---- in force: what the retriever is handed -------------------------------------------------------------------------
class Ranker:
    """Reads the scorer in force and scores the rows it is given. Asked by the retriever behind
    `NEXUS_LEARNED_RANKING` alone; never raises into a turn."""

    def __init__(self, recal, db: Database):
        self.recal, self.db = recal, db
        self._key, self._loaded = None, None
        self.asked = self.applied = self.vector_reads = self.failures = 0
        self.last_error = ""

    def _load(self):
        row = self.recal.scorer_in_force()
        key = None if row is None else (row["version"], row["record_hash"])
        if key != self._key:
            self._key, self._loaded = key, None
            if row is not None:
                scorer = json.loads(row["artefact"])
                projection = _projection_for(self.recal, scorer)
                names = {"scorer": row["version"]}
                if projection is not None:
                    names["projection"] = scorer["projection_version"]
                self._loaded = (names, fit.scorer_of(scorer),
                                None if projection is None else fit.projection_of(projection))
        return self._loaded

    def in_force(self) -> "dict | None":
        """{"scorer": version, "projection": version} of what is in force, or None."""
        try:
            loaded = self._load()
        except Exception as e:
            self._failed(e)
            return None
        return None if loaded is None else dict(loaded[0])

    def _failed(self, e: Exception) -> None:
        self._key = None
        self.failures += 1
        self.last_error = f"{type(e).__name__}: {e}"
        logger.warning("the learned scorer was not applied: %s", self.last_error)

    def usefulness(self, triples, now: float) -> tuple:
        """({claim id: usefulness}, what was applied or None). With nothing in force nothing is read."""
        self.asked += 1
        try:
            loaded = self._load()
            if loaded is None:
                return {}, None
            names, scorer, projection = loaded
            rows = [t for t in triples if t.id is not None]
            vectors: dict = {}
            if projection is not None and rows:
                vectors = vectors_of(self.db, [t.id for t in rows])
                self.vector_reads += 1
            made = [fit.Example(t.id, vectors.get(t.id), features_of(t.weight, t.created_at, now), 0.0, 0.0)
                    for t in rows]
            scores = fit.scores(made, scorer, projection)
        except Exception as e:
            self._failed(e)
            return {}, None
        self.applied += 1
        return scores, dict(names)


def declaration(ranker: "Ranker | None", recal, fitter=None) -> dict:
    """What `/cortex/stats.learned_components` says: the switch, what is in force, what the ranker did since
    start, the acts recorded, and the idle fit's state."""
    history = recal.component_history() if recal is not None else []
    return {
        "setting": learned_order.SETTING, "enabled": learned_order.enabled(),
        "in_force": ranker.in_force() if ranker is not None else None,
        "since_start": None if ranker is None else {
            "asked": ranker.asked, "applied": ranker.applied, "failures": ranker.failures,
            "last_error": ranker.last_error},
        "acts": len(history), "installed": [row["version"] for row in history if row["kind"] != "none"],
        "promotion_margin": PROMOTION_MARGIN, "route": ROUTE,
        "fit": {"setting": FIT_SETTING, "enabled": fit_enabled(),
                **(fitter.declaration() if fitter is not None else {"candidate": None})},
        "note": ("nothing is installed by default and nothing is applied unless the switch is on; installing is a "
                 "confirmed act; a turn's record names the components that dealt its retrieval's order"),
    }


# ---- the idle cycle's fit -------------------------------------------------------------------------------------------
class Fitter:
    """At most one candidate, in memory, refitted when the training labels have moved. Writes nothing. A fit
    that fails is counted and declared, never raised (run/specs/CL.md, rule 8)."""

    def __init__(self):
        self.candidate: "Candidate | None" = None
        self.digest = None                      # the label digest the last attempt was made on
        self.fits = self.failures = self.interrupted = 0
        self.last_error = self.last_outcome = ""
        self.fitted_at: "float | None" = None

    def read(self, db: Database, governance=None) -> "Examples | None":
        """The examples to fit on, read on the caller's thread; None when the labels have not moved since the
        last attempt. `governance` is the governance verifier's result, or a function that gives it, called only
        when there is something to fit. Raises `ComponentRefused` (declared by `cycle`)."""
        digest = label_set(ledger.training_labels(db)).digest
        if digest == self.digest:
            return None
        return read_for_fit(db, governance=governance() if callable(governance) else governance)

    async def cycle(self, db: Database, *, governance=None,
                    should_stop: "Optional[Callable[[], bool]]" = None) -> str:
        """One idle cycle's part: `unchanged`, `fitted`, `interrupted`, or `refused: <rule>` / `failed: <error>`."""
        import asyncio
        try:
            found = self.read(db, governance)
            if found is None:
                self.last_outcome = "unchanged"
                return self.last_outcome
            self.candidate = await asyncio.to_thread(fit_examples, found, should_stop=should_stop)
            self.digest, self.fitted_at = found.labels.digest, time.time()
            self.fits += 1
            self.last_outcome = "fitted"
        except fit.FitInterrupted as e:
            self.interrupted += 1
            self.last_outcome = "interrupted"
            self.last_error = str(e)
        except ComponentRefused as e:
            self.failures += 1
            self.digest = label_set(ledger.training_labels(db)).digest if e.rule == "too_few_labels" else self.digest
            self.last_outcome, self.last_error = f"refused: {e.rule}", e.detail
        except Exception as e:
            self.failures += 1
            self.last_outcome = self.last_error = f"failed: {type(e).__name__}: {e}"
            logger.warning("the idle fit failed: %s", self.last_error)
        return self.last_outcome

    def declaration(self) -> dict:
        c = self.candidate
        return {"candidate": None if c is None else {
                    "scorer": c.scorer["version"], "scorer_hash": fit.artefact_hash(c.scorer),
                    "projection": None if c.projection is None else c.projection["version"],
                    "projection_hash": None if c.projection is None else fit.artefact_hash(c.projection),
                    "no_projection": c.no_projection, "label_count": c.labels.count,
                    "label_digest": c.labels.digest, "fitted_at": self.fitted_at},
                "fits": self.fits, "failures": self.failures, "interrupted": self.interrupted,
                "last_outcome": self.last_outcome, "last_error": self.last_error}


# ---- CL-5: the plausibility model over a store (run/specs/CL-5.md) ----------------------------------------------
# The fit itself is backend/learn/plausibility.py and reads no store. Here: its population from the training labels
# (rule 1), its candidate, the reader that resolves its claim references to names, and its three reports.
from backend.kb.deduplicator import DuplicateCandidate      # noqa: E402
from backend.kb.schema import SUBSTRATE_RELATIONS          # noqa: E402
from backend.learn import plausibility as pl                # noqa: E402


@dataclass(frozen=True)
class PlausibilityPopulation:
    claims: tuple                       # pl.Claim, by id
    labels: fit.LabelSet
    positives: int
    negatives: int


@dataclass(frozen=True)
class PlausibilityCandidate:
    artefact: dict
    labels: fit.LabelSet
    positives: int


@dataclass
class PlausibleDuplicate(DuplicateCandidate):
    """A near-duplicate pair the plausibility model offers for the deduplicator's review (Law 3 decides)."""
    source: str = pl.KIND


def plausibility_population(db: Database, acts=None) -> PlausibilityPopulation:
    """The claims a confirmed act labelled, from the training labels alone, each with its weights (a label by record
    weighs 1/k) and its row's three names. No claim is in it for its source. With `acts`, the labels of those acts
    alone: what an artefact says it was fitted on, read to fit it again (CL-3's M2, kept for this kind)."""
    training = ledger.training_labels(db)
    if acts is not None:
        named = set(acts)
        training = [l for l in training if l.act_id in named]
    spread = ledger.fan_out(db, {l.act_id for l in training if l.via == ledger.BY_RECORD})
    weight: dict = {}
    for l in training:
        share = 1.0 / max(1, spread.get(l.act_id, 1)) if l.via == ledger.BY_RECORD else 1.0
        weight.setdefault(l.claim_id, [0.0, 0.0])[0 if l.label == ledger.CONFIRMED else 1] += share
    names = names_of(db, weight)
    claims = tuple(pl.Claim(claim, *names[claim], weight[claim][0], weight[claim][1])
                   for claim in sorted(weight) if claim in names)
    return PlausibilityPopulation(claims=claims, labels=label_set(training),
                                  positives=sum(1 for c in claims if c.confirmed > c.refuted),
                                  negatives=sum(1 for c in claims if c.refuted > c.confirmed))


def names_of(db: Database, claim_ids) -> dict:
    """claim id -> (subject, relation, object), for the claims that are rows of the store."""
    out: dict = {}
    for some in _chunks(sorted({int(i) for i in claim_ids})):
        marks = ", ".join("?" for _ in some)
        for row in db.execute(f"SELECT id AS id, subject AS subject, relation AS relation, object AS object "
                              f"FROM triples WHERE id IN ({marks})", some).fetchall():
            out[int(_value(row, "id", 0))] = (str(_value(row, "subject", 1)), str(_value(row, "relation", 2)),
                                              str(_value(row, "object", 3)))
    return out


def fit_plausibility_candidate(db: Database, *, seed: int = 0, should_stop=None,
                               governance: "dict | None" = None) -> PlausibilityCandidate:
    """The plausibility model's artefact, fitted on the population. Writes nothing. Refused by name: a ledger that
    does not verify; under `pl.MIN_POSITIVES` positives."""
    verified = ledger.verify_labels(db, governance=governance)
    if not verified["ok"]:
        raise _unverified(verified)
    found = plausibility_population(db)
    try:
        model = pl.fit(found.claims, seed=seed, should_stop=should_stop)
    except pl.TooFewPositives as e:
        raise ComponentRefused("too_few_labels", str(e)) from e
    art = pl.artefact(f"pl-{found.labels.digest[:12]}", model, found.claims, labels=found.labels)
    return PlausibilityCandidate(artefact=art, labels=found.labels, positives=found.positives)


def reference_names(db: Database, art: dict) -> dict:
    """reference -> the name it stands for, read from the referenced claim's own row."""
    parsed = {ref: pl.parse_reference(ref) for part in ("entities", "relations") for ref in art[part]}
    rows = names_of(db, {p[0] for p in parsed.values() if p is not None})
    out = {}
    for ref, p in parsed.items():
        if p is not None and p[0] in rows:
            out[ref] = rows[p[0]][{"s": 0, "r": 1, "o": 2}[p[1]]]
    return out


def plausibility_scorer(art: dict):
    """The harness's order: `scorer(claim_ids, db) -> {id: score}`. A claim the model cannot score gets the median
    of those it can, so it ties (run/specs/CL-5.md, Q4)."""
    def scored(claim_ids, db) -> dict:
        model = pl.model_of(art, reference_names(db, art))
        names = names_of(db, claim_ids)
        raw = {claim: pl.score(model, *names[claim]) for claim in names}
        known = sorted(v for v in raw.values() if v is not None)
        middle = known[len(known) // 2] if known else 0.0
        return {claim: (middle if value is None else value) for claim, value in raw.items()}
    return scored


def measure_plausibility(db: Database, art: dict) -> dict:
    try:
        from scripts import cl_evaluate
    except ImportError as e:
        raise ComponentRefused("harness_unavailable", f"the evaluation harness cannot be loaded ({e})") from e
    return cl_evaluate.evaluate(db, plausibility_scorer(art))


class PlausibilityReader:
    """The plausibility model in force, resolved to names, for the three reports. Asked behind
    `NEXUS_PLAUSIBILITY_REPORT` alone; never raises into a turn or a cycle, and never writes."""

    def __init__(self, recal, db: Database):
        self.recal, self.db = recal, db
        self._key, self._loaded = None, None
        self.failures = 0
        self.last_error = ""

    def _load(self):
        row = self.recal.kind_in_force(pl.KIND)
        key = None if row is None else (row["version"], row["record_hash"])
        if key != self._key:
            self._key, self._loaded = key, None
            if row is not None:
                art = json.loads(row["artefact"])
                self._loaded = ({pl.KIND: row["version"]}, pl.model_of(art, reference_names(self.db, art)))
        return self._loaded

    def _failed(self, e: Exception) -> None:
        self._key = None
        self.failures += 1
        self.last_error = f"{type(e).__name__}: {e}"
        logger.warning("the plausibility report was not made: %s", self.last_error)

    def in_force(self) -> "dict | None":
        try:
            loaded = self._load()
        except Exception as e:
            self._failed(e)
            return None
        return None if loaded is None else dict(loaded[0])

    def model(self) -> "dict | None":
        loaded = self._load()
        return None if loaded is None else loaded[1]

    def score(self, subject: str, relation: str, obj: str) -> "float | None":
        model = self.model()
        return None if model is None else pl.score(model, subject, relation, obj)

    def report(self, extracted) -> tuple:
        """(the scores of `extracted`, in order, or None; {kind: version} when one or more was scored, or None).
        Nothing when the switch is off or nothing is in force."""
        if not pl.enabled() or not extracted:
            return None, None
        try:
            loaded = self._load()
            if loaded is None:
                return None, None
            names, model = loaded
            scores = [pl.score(model, e.subject, e.relation, e.object) for e in extracted]
        except Exception as e:
            self._failed(e)
            return None, None
        return scores, (dict(names) if any(s is not None for s in scores) else None)

    def near_duplicates(self) -> list:
        """`near_duplicate_pairs` over the live claims, by the model in force; [] when the switch is off or nothing
        is in force."""
        if not pl.enabled():
            return []
        try:
            loaded = self._load()
            return [] if loaded is None else near_duplicate_pairs(loaded[1], live_claims(self.db),
                                                                  loaded[0][pl.KIND])
        except Exception as e:
            self._failed(e)
            return []

    def reversed(self) -> "list | None":
        """`reversed_claims` over the live claims, by the model in force; None when the switch is off or nothing is
        in force."""
        if not pl.enabled():
            return None
        try:
            loaded = self._load()
            return None if loaded is None else reversed_claims(loaded[1], live_claims(self.db))
        except Exception as e:
            self._failed(e)
            return None


def live_claims(db: Database) -> list:
    """The live claims a report reads, substrate rows aside: each as a dict with its id, names, weight and source.
    A report's read: nothing is fitted on it (rule 1)."""
    rows = db.execute("SELECT id AS id, subject AS subject, relation AS relation, object AS object, "
                      "weight AS weight, source AS source FROM triples WHERE archived = 0").fetchall()
    return [{"id": int(_value(r, "id", 0)), "subject": str(_value(r, "subject", 1)),
             "relation": str(_value(r, "relation", 2)), "object": str(_value(r, "object", 3)),
             "weight": float(_value(r, "weight", 4)), "source": str(_value(r, "source", 5))}
            for r in rows if str(_value(r, "relation", 2)) not in SUBSTRATE_RELATIONS]


def near_duplicate_pairs(model: dict, claims: list, version: str) -> list:
    """The pairs of claims with one relation and one end's name in common whose other ends differ and are both known
    to the model: the `pl.MAX_CANDIDATES` whose other ends lie nearest in its embedding, as review candidates."""
    vectors = model["vectors"]["entities"]
    groups: dict = {}
    for claim in claims:
        groups.setdefault(("s", claim["relation"], claim["subject"]), []).append((claim["object"], claim))
        groups.setdefault(("o", claim["relation"], claim["object"]), []).append((claim["subject"], claim))
    pairs = []
    for (end, _relation, _shared), members in groups.items():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                (x, a), (y, b) = members[i], members[j]
                if x != y and x in vectors and y in vectors:
                    gap = float(np.linalg.norm(np.asarray(vectors[x]) - np.asarray(vectors[y])))
                    first, second = (a, b) if a["id"] < b["id"] else (b, a)
                    pairs.append((round(gap, 9), first["id"], second["id"], first, second, end))
    pairs.sort(key=lambda p: p[:3])
    out, seen = [], set()
    for gap, ida, idb, a, b, end in pairs:
        if (ida, idb) in seen:
            continue
        seen.add((ida, idb))
        out.append(PlausibleDuplicate(
            triple_a=a, triple_b=b, similarity=round(1.0 / (1.0 + gap), 6), suggested_keep="a",
            reason=(f"plausibility model {version}: the claims share their relation and their "
                    f"{'subject' if end == 's' else 'object'}, and their other ends lie {gap:.3f} apart in its "
                    f"embedding (a flag for a person; nothing is archived unconfirmed)")))
        if len(out) >= pl.MAX_CANDIDATES:
            break
    return out


def reversed_claims(model: dict, claims: list) -> list:
    """The claims known to the model whose reverse (o, r, s) scores higher by more than the training margin: the
    `pl.MAX_CANDIDATES` with the largest gap, ties by claim id."""
    found = []
    for claim in claims:
        forward = pl.score(model, claim["subject"], claim["relation"], claim["object"])
        backward = pl.score(model, claim["object"], claim["relation"], claim["subject"])
        if forward is not None and backward is not None and backward - forward > pl.MARGIN:
            found.append((-(backward - forward), claim["id"], forward, backward))
    found.sort()
    return [{"belief_id": claim, "score": round(forward, 6), "reverse_score": round(backward, 6)}
            for _gap, claim, forward, backward in found[:pl.MAX_CANDIDATES]]


def plausibility_declaration(reader: "PlausibilityReader | None", recal, fitter=None) -> dict:
    row = recal.kind_in_force(pl.KIND) if recal is not None else None
    examples = json.loads(row["artefact"])["examples"] if row is not None else None
    return {"setting": pl.SETTING, "enabled": pl.enabled(),
            "in_force": reader.in_force() if reader is not None else None,
            "population": {"examples": examples, "label_count": None if row is None else row["label_count"],
                           "rule": "the claims a confirmed act labelled, from the training labels alone"},
            "failures": None if reader is None else reader.failures,
            "fit": {"setting": pl.FIT_SETTING, "enabled": pl.fit_enabled(),
                    **(fitter.declaration() if fitter is not None else {"candidate": None})},
            "note": ("a report only: it never refuses a claim and never moves a weight, it only flags for a "
                     "person; it learns the regularities of the claims people confirmed, and a store whose "
                     "confirmed claims hold the model's own mistakes teaches it those")}


class PlausibilityFitter:
    """The idle cycle's plausibility candidate: one, in memory, refitted when the training labels move. Writes
    nothing; a failure is counted and declared (rule 8)."""

    def __init__(self):
        self.candidate: "PlausibilityCandidate | None" = None
        self.digest = None
        self.fits = self.failures = self.interrupted = 0
        self.last_error = self.last_outcome = ""

    async def cycle(self, db: Database, *, governance=None, should_stop=None) -> str:
        import asyncio
        try:
            digest = label_set(ledger.training_labels(db)).digest
            if digest == self.digest:
                self.last_outcome = "unchanged"
                return self.last_outcome
            verified = ledger.verify_labels(db, governance=governance() if callable(governance) else governance)
            if not verified["ok"]:
                raise _unverified(verified)
            found = plausibility_population(db)
            model = await asyncio.to_thread(pl.fit, found.claims, should_stop=should_stop)
            art = pl.artefact(f"pl-{found.labels.digest[:12]}", model, found.claims, labels=found.labels)
            self.candidate = PlausibilityCandidate(artefact=art, labels=found.labels, positives=found.positives)
            self.digest, self.fits, self.last_outcome = digest, self.fits + 1, "fitted"
        except pl.FitInterrupted as e:
            self.interrupted += 1
            self.last_outcome, self.last_error = "interrupted", str(e)
        except pl.TooFewPositives as e:
            self.failures += 1
            self.digest = label_set(ledger.training_labels(db)).digest
            self.last_outcome, self.last_error = "refused: too_few_labels", str(e)
        except ComponentRefused as e:
            self.failures += 1
            self.last_outcome, self.last_error = f"refused: {e.rule}", e.detail
        except Exception as e:
            self.failures += 1
            self.last_outcome = self.last_error = f"failed: {type(e).__name__}: {e}"
            logger.warning("the idle plausibility fit failed: %s", self.last_error)
        return self.last_outcome

    def declaration(self) -> dict:
        c = self.candidate
        return {"candidate": None if c is None else {"version": c.artefact["version"],
                                                     "hash": fit.artefact_hash(c.artefact),
                                                     "positives": c.positives, "label_count": c.labels.count},
                "fits": self.fits, "failures": self.failures, "interrupted": self.interrupted,
                "last_outcome": self.last_outcome, "last_error": self.last_error}
