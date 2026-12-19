"""CL-5: claim plausibility from the store's own structure (run/specs/CL-5.md; run/specs/CL.md, rules 1, 2, 6, 8).

THE MODEL is TransE: each name a subject or an object takes is a vector, each relation a translation, and a claim
(s, r, o) scores `-||e_s + w_r - e_o||`: higher means more plausible. It is fitted by full-batch gradient descent,
a fixed number of steps from a start drawn from the seed, so the same claims and seed give the same bytes. The
loss is a margin ranking loss: each positive against a corruption of its subject or its object (drawn from the
seed among the names the claims use), and each claim a person refuted pushed past the margin; each claim's term
weighed by its labels (a label by record weighs 1/k, CL-1's rule).

THE POPULATION (rule 1) is the claims a confirmed act labelled: positives where the confirmed weight in the
training labels exceeds the refuted, explicit negatives where the reverse. No claim is in it for being extracted,
or for being a seed. Under `MIN_POSITIVES` nothing is fitted, and the count is said.

NO NAME IN AN ARTEFACT (rule 6). A name is claim text. The artefact keys each vector by a claim reference instead,
`c<claim id>.<s|r|o>`: the smallest claim of the population in which the name stood, and the role it stood in. A
reader resolves the keys to names by reading those claims' rows (claims are never deleted, Law 4) and holds the
map in memory alone.

A REPORT, NEVER A GATE. Nothing here refuses a claim or moves a weight: the scores and the candidates flag for a
person (`backend/learn/components.py` installs, the loop and the idle cycle report).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from backend.learn import fit as _fit

KIND = "plausibility"
SETTING = "NEXUS_PLAUSIBILITY_REPORT"
FIT_SETTING = "NEXUS_PLAUSIBILITY_FIT"
DIM = 16
STEPS, RATE, MARGIN = 300, 0.05, 1.0
MIN_POSITIVES = 100
MAX_CANDIDATES = 20
ROLES = ("s", "r", "o")

# ---- the measurement (run/specs/CL-5.md, Q7 and its addendum: pre-registered before the rig existed, run once) ---
# `scripts/cl_plausibility_rig.py`, worlds 1 to 40, on the build 0d65a7d2, 8 December 2026: 40 seeded worlds of 600
# claims whose truth is a type structure, graded on each world's held-out labels by the evaluation harness. The rule:
# the mean of (the model less the prominence null) less two standard errors exceeds 0.02. It does: +0.6266 less
# 2 x 0.0130 = +0.6006, the model higher in all 40 worlds. Beside it, deciding nothing: the null read 0.3668 where the
# spec expected 0.5; the near-duplicate offer listed none of the 189 planted pairs; the reversed list found 198 of
# 200. tests/test_cl5_rig.py re-runs two worlds to the digit. A rig's figures: an instance's confirmed claims may
# hold no structure the model can learn, and there the promotion rule at install decides.
MEASURED = {
    "script": "scripts/cl_plausibility_rig.py", "date": "2026-12-08", "build": "0d65a7d2",
    "worlds": 40, "computed": 40, "void": False, "margin": 0.02,
    "rule": ("over the worlds whose held-out set holds a pair, the mean of (the plausibility model less the prominence "
             "null) and its standard error; informative on the rig if the mean less two standard errors exceeds 0.02; "
             "under 20 such worlds the measurement is void"),
    "null": 0.3668, "counts": 0.5, "model": 0.9933,
    "standard_errors": {"null": 0.0124, "counts": 0.0, "model": 0.0021},
    "difference": 0.6266, "standard_error": 0.013, "lower_bound": 0.6006,
    "model_better_in": 40, "null_better_in": 0, "counts_less_null": 0.1332,
    "positives": 158.0, "training_labels": 288.7, "held_out_labels": 71.3, "pairs": 1260.4,
    "duplicates_found": 0, "reverses_found": 198, "planted_duplicates": 189, "planted_reverses": 200,
    "informative": True,
}


def enabled() -> bool:
    return (os.environ.get(SETTING) or "").strip().lower() == "on"


def fit_enabled() -> bool:
    return (os.environ.get(FIT_SETTING) or "").strip().lower() == "on"


class TooFewPositives(ValueError):
    """`<n> positives, under <minimum>`: nothing was fitted."""


class FitInterrupted(RuntimeError):
    """`stopped at step <n> of <steps>`: told to yield (a turn began); nothing was produced."""


@dataclass(frozen=True)
class Claim:
    id: int
    subject: str
    relation: str
    object: str
    confirmed: float            # the weight of the training labels that confirm it
    refuted: float


def key_for(claim: Claim, role: str) -> str:
    return f"c{int(claim.id)}.{role}"


def keys(claims) -> dict:
    """{"entities": {name: key}, "relations": {name: key}}: each name's key is the smallest claim it stood in."""
    entities: dict = {}
    relations: dict = {}
    for c in sorted(claims, key=lambda c: c.id):
        for name, role in ((c.subject, "s"), (c.object, "o")):
            entities.setdefault(name, key_for(c, role))
        relations.setdefault(c.relation, key_for(c, "r"))
    return {"entities": entities, "relations": relations}


def _split(claims) -> tuple:
    positives = [c for c in claims if c.confirmed > c.refuted]
    negatives = [c for c in claims if c.refuted > c.confirmed]
    return positives, negatives


def fit(claims, *, seed: int = 0, should_stop: "Optional[Callable[[], bool]]" = None) -> dict:
    """The model: {"dim", "seed", "vectors": {"entities": {name: [..]}, "relations": {name: [..]}}, "keys", "examples"}.
    Fitted on the claims given, which are the population (the caller's to choose: rule 1)."""
    positives, negatives = _split(claims)
    if len(positives) < MIN_POSITIVES:
        raise TooFewPositives(f"{len(positives)} positives, under {MIN_POSITIVES}: nothing was fitted")
    used = positives + negatives
    index = keys(used)
    names = sorted(index["entities"], key=lambda n: index["entities"][n])
    relations = sorted(index["relations"], key=lambda n: index["relations"][n])
    at = {n: i for i, n in enumerate(names)}
    rel_at = {n: i for i, n in enumerate(relations)}
    rng = np.random.default_rng(seed)
    entity = rng.standard_normal((len(names), DIM))
    entity /= np.linalg.norm(entity, axis=1, keepdims=True)
    relation = rng.standard_normal((len(relations), DIM)) * 0.1
    ps = np.array([at[c.subject] for c in positives])
    pr = np.array([rel_at[c.relation] for c in positives])
    po = np.array([at[c.object] for c in positives])
    pw = np.array([c.confirmed for c in positives])
    ns = np.array([at[c.subject] for c in negatives], dtype=int)
    nr = np.array([rel_at[c.relation] for c in negatives], dtype=int)
    no = np.array([at[c.object] for c in negatives], dtype=int)
    nw = np.array([c.refuted for c in negatives])
    total = float(pw.sum() + nw.sum()) or 1.0
    for step in range(STEPS):
        if should_stop is not None and should_stop():
            raise FitInterrupted(f"stopped at step {step} of {STEPS}")
        side = rng.random(len(positives)) < 0.5
        other = rng.integers(0, len(names), len(positives))
        cs = np.where(side, other, ps)
        co = np.where(side, po, other)
        g_entity = np.zeros_like(entity)
        g_relation = np.zeros_like(relation)
        good = entity[ps] + relation[pr] - entity[po]
        bad = entity[cs] + relation[pr] - entity[co]
        d_good = np.linalg.norm(good, axis=1) + 1e-12
        d_bad = np.linalg.norm(bad, axis=1) + 1e-12
        active = (MARGIN + d_good - d_bad) > 0.0
        u_good = (good / d_good[:, None]) * (pw * active)[:, None]
        u_bad = (bad / d_bad[:, None]) * (pw * active)[:, None]
        np.add.at(g_entity, ps, u_good)
        np.add.at(g_entity, po, -u_good)
        np.add.at(g_relation, pr, u_good - u_bad)
        np.add.at(g_entity, cs, -u_bad)
        np.add.at(g_entity, co, u_bad)
        if len(negatives):
            wrong = entity[ns] + relation[nr] - entity[no]
            d_wrong = np.linalg.norm(wrong, axis=1) + 1e-12
            push = (MARGIN - d_wrong) > 0.0
            u_wrong = (wrong / d_wrong[:, None]) * (nw * push)[:, None]
            np.add.at(g_entity, ns, -u_wrong)
            np.add.at(g_entity, no, u_wrong)
            np.add.at(g_relation, nr, -u_wrong)
        entity -= RATE * g_entity / total * len(names)
        relation -= RATE * g_relation / total * len(relations)
        entity /= np.maximum(np.linalg.norm(entity, axis=1, keepdims=True), 1e-12)
    return {"dim": DIM, "seed": int(seed), "examples": len(used), "keys": index,
            "vectors": {"entities": {n: [float(v) for v in entity[at[n]]] for n in names},
                        "relations": {n: [float(v) for v in relation[rel_at[n]]] for n in relations}}}


def score(model: dict, subject: str, relation: str, obj: str) -> "float | None":
    """`-||e_s + w_r - e_o||`, or None when the model never saw one of the three names."""
    entities, relations = model["vectors"]["entities"], model["vectors"]["relations"]
    if subject not in entities or obj not in entities or relation not in relations:
        return None
    gap = np.asarray(entities[subject]) + np.asarray(relations[relation]) - np.asarray(entities[obj])
    return -float(np.linalg.norm(gap))


# ---- the artefact (rules 2 and 6) ------------------------------------------------------------------------------
def artefact(version: str, model: dict, claims, *, labels: "_fit.LabelSet | None" = None) -> dict:
    """Canonical JSON of numbers, references and closed names: each vector under its claim reference."""
    index = model["keys"]
    labels = labels or _fit.LabelSet()
    return {"kind": KIND, "version": str(version), "dim": int(model["dim"]), "seed": int(model["seed"]),
            "entities": {index["entities"][n]: _fit._numbers(v) for n, v in model["vectors"]["entities"].items()},
            "relations": {index["relations"][n]: _fit._numbers(v) for n, v in model["vectors"]["relations"].items()},
            "examples": int(model["examples"]), "fitted_on": sorted(str(a) for a in labels.act_ids),
            "label_count": int(labels.count), "label_digest": str(labels.digest),
            "split_seed": str(labels.split_seed)}


def model_of(art: dict, names: dict) -> dict:
    """The model an artefact holds, its references resolved: `names` maps each reference to the name it stands for
    (a reader's store read). A reference with no name is left out: the model does not know that name."""
    vectors = {"entities": {}, "relations": {}}
    for part in ("entities", "relations"):
        for ref, vec in art[part].items():
            if ref in names:
                vectors[part][names[ref]] = [float(v) for v in vec]
    return {"dim": art["dim"], "seed": art["seed"], "examples": art["examples"], "keys": {}, "vectors": vectors}


def parse_reference(ref: str) -> "tuple | None":
    """(claim id, role) of `c<id>.<s|r|o>`, or None for anything else."""
    if not isinstance(ref, str) or len(ref) < 4 or ref[0] != "c" or ref[-2] != "." or ref[-1] not in ROLES:
        return None
    digits = ref[1:-2]
    return (int(digits), ref[-1]) if digits.isdigit() and digits == str(int(digits)) else None


def artefact_problems(art: dict) -> list:
    """What makes this no plausibility artefact a store could apply: the general rules (`fit.text_problems`),
    then a key that is no claim reference of the right role, or a vector that is not `dim` numbers."""
    problems = _fit.text_problems(art)
    if problems or art.get("kind") != KIND:
        return problems or [f"not a {KIND} artefact"]
    dim = art["dim"]
    if not isinstance(dim, int) or isinstance(dim, bool) or not 1 <= dim <= 256:
        return ["its dimension is not a whole number from 1 to 256"]
    for part, roles in (("entities", ("s", "o")), ("relations", ("r",))):
        if not isinstance(art[part], dict):
            return [f"its {part} are not a map"]
        for ref, vec in art[part].items():
            parsed = parse_reference(ref)
            if parsed is None or parsed[1] not in roles:
                problems.append(f"{'an entity' if part == 'entities' else 'a relation'} key that is no claim "
                                f"reference: {ref!r}")
            elif not (isinstance(vec, list) and len(vec) == dim
                      and all(isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v) for v in vec)):
                problems.append(f"the vector under {ref} is not {dim} numbers")
    return problems
