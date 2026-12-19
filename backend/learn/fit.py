"""CL-3: the two fits (run/specs/CL-3.md, Q1 and Q2; run/specs/CL.md, rules 1, 2, 6 and 8).

Two small components, fitted by gradient descent on confirmed labels and on nothing else:

  THE PROJECTION   a K x 768 matrix over a claim's vector. A pairwise contrastive loss: the claims of confirmed
                   answers are the positives, the claims of corrected ones the negatives, and each row is the
                   direction along which a positive stands above a negative (the logistic of the pair's projected
                   difference), fitted on what the earlier rows left. What it keeps of a vector is what tells a
                   confirmed claim from a refuted one. (The first form written drew same-verdict pairs together
                   and pushed the others a margin apart; on development worlds its four rows fell onto one noisy
                   direction: run/specs/CL-3.md, the addendum.)
  THE SCORER       a weight for each projected coordinate and for two things a claim's row holds from its
                   admission (its stored weight, its age). A pairwise logistic loss over (confirmed claim, refuted
                   claim) pairs, which is the measure the evaluation harness grades by.

WHAT A LABEL WEIGHS is CL-1's rule: an act is one unit of evidence, so a label by claim weighs 1 and a label by
record 1/k. An example carries the weights, summed: `confirmed` and `refuted`.

NO COUNT THE RANKER'S OWN OUTPUT FEEDS. Not how many records rest on a claim and not its fire count: a claim
ranked higher earns more of both, and a scorer that read them would learn its own echo (the loop CL-0 measured).
The stored weight is not free of the loop either (the verifier's M8): it is the highest weight any admission gave
the claim, a re-extraction from an answer included, and an answer is shaped by what was retrieved. So the loop
feeds it as it feeds the prominence null, which reads it too; the scorer reads it beside the null, not instead of
the loop. And no label of the claim itself: the scorer is for the claims nobody has labelled.

AN ARTEFACT IS NUMBERS, IDS AND CLOSED NAMES (rule 6). `text_problems` names a key its kind does not have and any
string longer than an id; a claim's text has nowhere to be. Its identity is the sha256 of its canonical bytes.

DETERMINISM. Full batch, a fixed number of steps, a start drawn from the seed: the same examples and seed give the
same bytes on one machine. The fits use the machine's linear algebra, so another processor may move a last digit:
an artefact is its own bytes, whoever made them.

THIS MODULE READS NO STORE. It is given examples; `backend/learn/components.py` makes them from the ledger's
training labels, and is where a fit meets a store.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

DIM = 768
K = 4
MIN_EXAMPLES = 100                  # labelled claims: under this a fit is noise, and is refused
MAX_STRING = 64                     # an id, a version, a closed name; never a sentence
PROJECTION_STEPS, PROJECTION_RATE = 400, 0.5      # a row: the scorer's own steps and rate
SCORER_STEPS, SCORER_RATE, RIDGE = 400, 0.5, 1e-3
ROW_FEATURES = ("stored_weight", "age_days_log")
DECIMALS = 6
MIN_SPREAD = 1e-3                   # under this a feature's spread is no scale to divide by
PROJECTION, SCORER = "projection", "scorer"
ARTEFACT_KEYS = {
    PROJECTION: ("kind", "version", "k", "dim", "seed", "matrix", "examples", "fitted_on", "label_count",
                 "label_digest", "split_seed"),
    SCORER: ("kind", "version", "seed", "features", "weights", "mean", "std", "projection_version", "examples",
             "fitted_on", "label_count", "label_digest", "split_seed"),
    # CL-5 — the plausibility model (backend/learn/plausibility.py): vectors under claim references, never names
    "plausibility": ("kind", "version", "dim", "seed", "entities", "relations", "examples", "fitted_on",
                     "label_count", "label_digest", "split_seed"),
}


# ---- the measurement (run/specs/CL-3.md, Q8: pre-registered before the rig existed, run once) ---------------------
# `scripts/cl_rank_rig.py`, worlds 1 to 60, on the build 6b0e79d5, 7 December 2026: 60 seeded worlds of 400 claims
# whose vectors vary 16 coordinates, graded on each world's held-out labels by the evaluation harness. The rule: the
# mean of (the scorer with its projection less the prominence null) less two standard errors exceeds 0.02. It does:
# +0.1058 less 2 x 0.0095 = +0.0868. Recorded as run; a run of worlds 1 to 60 says whether it matches, and
# tests/test_cl3_rig.py re-runs two worlds to the digit. A rig's figures: an instance's vectors vary 768
# coordinates, and on an instance the promotion rule at install, on its own held-out labels, decides.
MEASURED = {
    "script": "scripts/cl_rank_rig.py", "date": "2026-12-07", "build": "6b0e79d5",
    "worlds": 60, "computed": 60, "void": False, "margin": 0.02,
    "rule": ("over the worlds whose held-out set holds a pair, the mean of (the fitted scorer with its projection less "
             "the prominence null) and its standard error; promotable on the rig if the mean less two standard errors "
             "exceeds 0.02; under 30 such worlds the measurement is void"),
    "null": 0.5999, "counts": 0.6379, "scorer": 0.5999, "projected": 0.7057, "ceiling": 0.8246,
    "standard_errors": {"null": 0.0079, "counts": 0.0076, "scorer": 0.0079, "projected": 0.0068, "ceiling": 0.0027},
    "difference": 0.1058, "standard_error": 0.0095, "lower_bound": 0.0868,
    "projected_better_in": 57, "null_better_in": 3, "scorer_less_null": 0.0, "counts_less_null": 0.0381,
    "training_labels": 701.75, "held_out_labels": 178.25, "pairs": 3005.9667, "promotable": True,
}
# Beside it, deciding nothing (the verifier's M9), computed after the registered run: the split is by act, so a
# claim reviewed in a training act and in a held-out act is in both sets, and 82.7% of the held-out claims carried
# a training label. On the held-out claims no training label names, over the 57 worlds whose unseen claims hold a
# pair, the gain is +0.0477 with standard error 0.0233: a bound of +0.0011, under the margin. First the verifier's
# probe on d3c7e399; then `scripts/cl_rank_rig.py --unseen`, worlds 1 to 60, on the build c5dc78f8, which matched it
# figure for figure; tests/test_cl3_rig.py re-runs its worlds 1 and 2 to the digit.
UNSEEN = {
    "script": "scripts/cl_rank_rig.py --unseen", "date": "2026-12-08", "build": "c5dc78f8",
    "worlds": 60, "computed": 57, "gain": 0.0477, "standard_error": 0.0233, "lower_bound": 0.0011,
    "higher_in": 35, "null_higher_in": 17, "share_unseen": 0.173,
    "decides": "nothing: the registered verdict stands as registered",
}


class TooFewLabels(ValueError):
    """`<n> labelled claims, under <minimum>`, or no claim of one verdict or of the other: nothing was fitted."""


class FitInterrupted(RuntimeError):
    """`stopped at step <n> of <steps>`: the fit was told to yield (a turn began); nothing was produced."""


@dataclass(frozen=True)
class Example:
    claim_id: int
    vector: "np.ndarray | None"     # the claim's vector, or None where it has none
    features: tuple                 # ROW_FEATURES, in order
    confirmed: float                # the weight of the labels that confirm it (a fit's labels only)
    refuted: float


@dataclass(frozen=True)
class LabelSet:
    """What an artefact says of the labels it was fitted on: the acts, their count and digest, the split's seed."""
    act_ids: tuple = ()
    count: int = 0
    digest: str = ""
    split_seed: str = ""


def _labelled(examples) -> list:
    return [e for e in examples if e.confirmed > 0.0 or e.refuted > 0.0]


def _enough(labelled: list) -> None:
    if len(labelled) < MIN_EXAMPLES:
        raise TooFewLabels(f"{len(labelled)} labelled claims, under {MIN_EXAMPLES}: nothing was fitted")


def _yield(should_stop: "Optional[Callable[[], bool]]", step: int, steps: int) -> None:
    if should_stop is not None and should_stop():
        raise FitInterrupted(f"stopped at step {step} of {steps}")


def fit_projection(examples, *, seed: int = 0, should_stop: "Optional[Callable[[], bool]]" = None) -> np.ndarray:
    """The K x DIM matrix. Fitted on the labelled examples that have a vector, row by row: each row is the
    direction along which the claims of confirmed answers stand above the claims of corrected ones (the logistic
    of each such pair's projected difference, weighed by the two labels), fitted on what the earlier rows left."""
    labelled = [e for e in _labelled(examples) if e.vector is not None]
    _enough(labelled)
    x = np.vstack([np.asarray(e.vector, dtype=np.float64) for e in labelled])
    confirmed = np.array([e.confirmed for e in labelled])
    refuted = np.array([e.refuted for e in labelled])
    pairs = np.outer(confirmed, refuted)                # weight of (i confirmed, j refuted)
    total = float(pairs.sum())
    if total <= 0.0:
        raise TooFewLabels("no claim of one verdict or of the other: there is no pair to contrast, nothing was fitted")
    used = np.any(x != x[0], axis=0)                    # a coordinate every vector agrees on tells nothing apart
    centre = x.mean(axis=0)
    spread = float(np.sqrt(np.mean(np.sum((x - centre) ** 2, axis=1)))) or 1.0
    rest = (x - centre) / spread
    rng = np.random.default_rng(seed)
    rows = []
    for row in range(K):
        weights = np.zeros(DIM)
        weights[used] = rng.standard_normal(int(used.sum())) * 0.01
        for step in range(PROJECTION_STEPS):
            _yield(should_stop, row * PROJECTION_STEPS + step, K * PROJECTION_STEPS)
            score = rest @ weights
            margin = score[:, None] - score[None, :]
            wrong = pairs / (1.0 + np.exp(np.clip(margin, -50.0, 50.0)))      # pairs * sigmoid(-(s_i - s_j))
            gradient = -(wrong.sum(axis=1) @ rest - wrong.sum(axis=0) @ rest) / total + 2.0 * RIDGE * weights
            gradient[~used] = 0.0
            weights -= PROJECTION_RATE * gradient
        rows.append(weights)
        norm = float(np.linalg.norm(weights))
        if norm > 0.0:                                  # the next row is fitted on what this one left
            unit = weights / norm
            rest = rest - np.outer(rest @ unit, unit)
    return np.vstack(rows) / spread


def _raw(examples, projection: "np.ndarray | None") -> tuple:
    """(one row a claim: its projected coordinates, none where there is no projection, then its row's features;
    which claims have a vector)."""
    have = np.array([e.vector is not None for e in examples], dtype=bool)
    rows = np.array([[float(f) for f in e.features] for e in examples], dtype=np.float64)
    rows = rows.reshape(len(examples), len(ROW_FEATURES))
    if projection is None:
        return rows, have
    vectors = np.zeros((len(examples), projection.shape[1]))
    for n, e in enumerate(examples):
        if e.vector is not None:
            vectors[n] = np.asarray(e.vector, dtype=np.float64)
    return np.hstack([vectors @ projection.T, rows]), have


def _standardised(raw: np.ndarray, have: np.ndarray, mean, std, projected: int) -> np.ndarray:
    """Each feature less its mean, over its spread. A claim with no vector sits at the mean of the projected
    coordinates (zero, here): it is scored on what its row holds and on nothing invented for it."""
    phi = (raw - np.asarray(mean, dtype=np.float64)) / np.asarray(std, dtype=np.float64)
    if projected:
        phi[~have, :projected] = 0.0
    return phi


def feature_names(projection: "np.ndarray | None") -> list:
    return ([f"projected_{n}" for n in range(projection.shape[0])] if projection is not None else []) \
        + list(ROW_FEATURES)


def fit_scorer(examples, projection: "np.ndarray | None", *, seed: int = 0,
               should_stop: "Optional[Callable[[], bool]]" = None) -> dict:
    """{"features", "weights", "mean", "std"}: a claim's score is the weights over its standardised features."""
    labelled = _labelled(examples)
    _enough(labelled)
    confirmed = np.array([e.confirmed for e in labelled])
    refuted = np.array([e.refuted for e in labelled])
    pairs = np.outer(confirmed, refuted)                # weight of (i confirmed, j refuted)
    total = float(pairs.sum())
    if total <= 0.0:
        raise TooFewLabels("no claim of one verdict or of the other: there is no pair to order, nothing was fitted")
    raw, have = _raw(labelled, projection)
    projected = 0 if projection is None else int(projection.shape[0])
    mean, std = raw.mean(axis=0), raw.std(axis=0)
    if projected and have.any():                        # the projected coordinates: over the claims that have one
        mean[:projected], std[:projected] = raw[have, :projected].mean(axis=0), raw[have, :projected].std(axis=0)
    # A feature with next to no spread over the labelled claims (every claim admitted the same day) tells them
    # apart by nothing: it is left unscaled. And the fit standardises by the numbers the artefact will hold.
    std = np.where(std >= MIN_SPREAD, std, 1.0)
    mean, std = np.round(mean, DECIMALS), np.round(std, DECIMALS)
    phi = _standardised(raw, have, mean, std, projected)
    rng = np.random.default_rng(seed)
    weights = rng.standard_normal(phi.shape[1]) * 0.01
    for step in range(SCORER_STEPS):
        _yield(should_stop, step, SCORER_STEPS)
        score = phi @ weights
        margin = score[:, None] - score[None, :]
        wrong = pairs / (1.0 + np.exp(np.clip(margin, -50.0, 50.0)))      # pairs * sigmoid(-(s_i - s_j))
        gradient = -(wrong.sum(axis=1) @ phi - wrong.sum(axis=0) @ phi) / total + 2.0 * RIDGE * weights
        weights -= SCORER_RATE * gradient
    return {"features": feature_names(projection), "weights": weights, "mean": mean, "std": std}


def scores(examples, scorer: dict, projection: "np.ndarray | None") -> dict:
    """claim id -> score, for any claims (labelled or not), from a scorer and the projection it was fitted with.
    Every claim given is scored: one with no vector on its row's features alone."""
    if not examples:
        return {}
    raw, have = _raw(examples, projection)
    phi = _standardised(raw, have, scorer["mean"], scorer["std"], 0 if projection is None else projection.shape[0])
    out = phi @ np.asarray(scorer["weights"], dtype=np.float64)
    return {e.claim_id: float(s) for e, s in zip(examples, out)}


# ---- artefacts ---------------------------------------------------------------------------------------------------
def _numbers(values) -> list:
    return [round(float(v), DECIMALS) + 0.0 for v in values]


def _labels(labels: "LabelSet | None") -> dict:
    labels = labels or LabelSet()
    return {"fitted_on": sorted(str(a) for a in labels.act_ids), "label_count": int(labels.count),
            "label_digest": str(labels.digest), "split_seed": str(labels.split_seed)}


def projection_artefact(version: str, projection: np.ndarray, examples, *, seed: int = 0,
                        labels: "LabelSet | None" = None) -> dict:
    return {"kind": PROJECTION, "version": str(version), "k": int(projection.shape[0]),
            "dim": int(projection.shape[1]), "seed": int(seed), "matrix": [_numbers(row) for row in projection],
            "examples": len([e for e in _labelled(examples) if e.vector is not None]), **_labels(labels)}


def scorer_artefact(version: str, scorer: dict, examples, *, projection_version: "str | None", seed: int = 0,
                    labels: "LabelSet | None" = None) -> dict:
    return {"kind": SCORER, "version": str(version), "seed": int(seed), "features": list(scorer["features"]),
            "weights": _numbers(scorer["weights"]), "mean": _numbers(scorer["mean"]), "std": _numbers(scorer["std"]),
            "projection_version": projection_version, "examples": len(_labelled(examples)), **_labels(labels)}


def projection_of(artefact: dict) -> np.ndarray:
    return np.array(artefact["matrix"], dtype=np.float64)


def scorer_of(artefact: dict) -> dict:
    return {"features": list(artefact["features"]), "weights": np.array(artefact["weights"], dtype=np.float64),
            "mean": np.array(artefact["mean"], dtype=np.float64), "std": np.array(artefact["std"], dtype=np.float64)}


def canonical(artefact: dict) -> bytes:
    """The bytes an artefact is: its JSON with sorted keys and no spaces, in ASCII."""
    return json.dumps(artefact, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def artefact_hash(artefact: dict) -> str:
    return hashlib.sha256(canonical(artefact)).hexdigest()


def _strings(value, path: str = ""):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, inner in value.items():
            yield f"{path}.{key}" if path else str(key), str(key)
            yield from _strings(inner, f"{path}.{key}" if path else str(key))
    elif isinstance(value, (list, tuple)):
        for inner in value:
            yield from _strings(inner, path)


def text_problems(artefact: dict) -> list:
    """What makes this not an artefact of numbers, ids and closed names: a key its kind does not have (first),
    then any string longer than an id. A claim's text has nowhere to be."""
    kind = artefact.get("kind")
    wanted = ARTEFACT_KEYS.get(kind)
    if wanted is None:
        return [f"a kind that is not one: {str(kind)[:MAX_STRING]!r}"]
    problems = [f"a key the kind does not have: {str(key)[:MAX_STRING]}" for key in sorted(set(artefact) - set(wanted))]
    problems += [f"a key the kind must have: {key}" for key in wanted if key not in artefact]
    for path, text in _strings(artefact):
        if len(text) > MAX_STRING:
            problems.append(f"a string longer than {MAX_STRING} characters at {path[:MAX_STRING]}: an artefact "
                            f"holds ids and names, never text")
    return problems
