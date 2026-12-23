"""CL-1: what people have said of one claim, counted (run/specs/CL-1.md; run/specs/CL.md, CL-1).

Each claim carries its confirmations and refutations, derived from the label ledger on every read and stored
nowhere, and a confidence that says how little one label is: the posterior Beta under a uniform prior, as its mean
and its equal-tailed 90% interval.

WHAT A LABEL WEIGHS. An act is one unit of evidence. A label by claim weighs 1: a person named the claim. A label by
record weighs 1/k, where k is the number of claims that act labelled: a person who approved an answer did not check
each of the k claims it rested on. The plain counts are given beside the weights.

NEVER CHECKED. A claim with no label about it has no confidence: `state` is `never checked` and `confidence` is
None. Not the prior's 0.5, which would read as a measurement. An archival is about retrieval and checks nothing.

A COUNT SHOWN TO A PERSON, NOT A RANK AND NOT A FIT. `evidence_for` reads every label, the held-out acts too, so
nothing may be fitted on it; and the retriever, the loop and the stores import nothing of it
(tests/test_cl1_evidence.py names every importer; CL-2's question ranking is one: it reads the interval's width
to choose what to ask a person, and orders no retrieval). Whether the counts should move a rank is CL-3's
measured question. No actor is read.

THE COUNTS AS A COMPONENT. `training_means` is the same posterior's mean over the labels a fit may read, the
held-out acts never: a scorer for the evaluation harness, which is what CL-2's rig grades and the first thing
a learned scorer has to beat.
"""
from __future__ import annotations

import functools
import math
from dataclasses import dataclass
from typing import Iterable

from backend.learn import labels as ledger
from backend.store import Database

LEVEL = 0.9                                  # the interval's mass, equal-tailed
PRIOR = (1.0, 1.0)                           # Beta(1, 1): before any label, every confidence is as likely as another
CHECKED, NEVER_CHECKED = "checked", "never checked"
RULE = ("counts of what people have said of the claim, read from the confirmed acts now; a label by a record "
        "that rested on the claim weighs 1/k, k the claims that act labelled; confidence is the mean and the "
        "equal-tailed 90% interval of Beta(1 + confirmed weight, 1 + refuted weight); a claim with no label has "
        "none, and an archival is neither; an act at a higher level than the one shown is not counted")


def _continued_fraction(a: float, b: float, x: float) -> float:
    """The incomplete beta function's continued fraction, by the modified Lentz method."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 500):
        m2 = 2 * m
        for term in (m * (b - m) * x / ((qam + m2) * (a + m2)),
                     -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + term * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + term / c
            c = c if abs(c) > tiny else tiny
            delta = d * c
            h *= delta
        if abs(delta - 1.0) < 3e-15:
            break
    return h


def beta_cdf(x: float, a: float, b: float) -> float:
    """P(X <= x) for X ~ Beta(a, b): the regularised incomplete beta function."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _continued_fraction(a, b, x) / a
    return 1.0 - front * _continued_fraction(b, a, 1.0 - x) / b


def beta_quantile(p: float, a: float, b: float) -> float:
    """The x at which Beta(a, b)'s distribution function reaches p, by bisection."""
    low, high = 0.0, 1.0
    for _ in range(100):
        mid = (low + high) / 2.0
        if beta_cdf(mid, a, b) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


@functools.lru_cache(maxsize=8192)
def interval(a: float, b: float) -> tuple:
    """(low, high): the equal-tailed interval of Beta(a, b) at `LEVEL`. Kept by its exact arguments: a quantile
    is two hundred evaluations of the distribution function, and many claims carry the same weights (every claim
    one answer's approval was spread over, every claim with one label of its own)."""
    tail = (1.0 - LEVEL) / 2.0
    return beta_quantile(tail, a, b), beta_quantile(1.0 - tail, a, b)


def confidence(confirmed: float, refuted: float) -> "dict | None":
    """The posterior's mean and interval for these weights of evidence; None where there is none."""
    if confirmed <= 0.0 and refuted <= 0.0:
        return None
    a, b = PRIOR[0] + confirmed, PRIOR[1] + refuted
    low, high = interval(a, b)
    return {"mean": round(a / (a + b), 4), "low": round(low, 4), "high": round(high, 4), "level": LEVEL}


@dataclass(frozen=True)
class Evidence:
    claim_id: int
    by_claim: dict                 # {"confirmed": n, "refuted": n}: acts that named the claim
    by_record: dict                # the same, for acts that named a record that rested on it
    weight: dict                   # {"confirmed": w, "refuted": w}: what those labels weigh (the rule above)
    archivals: int
    last_label_at: "float | None"

    @property
    def confidence(self) -> "dict | None":
        """Computed when it is read, from the weights: a reader of many claims pays for the ones it shows."""
        return confidence(self.weight["confirmed"], self.weight["refuted"])

    @property
    def confirmations(self) -> int:
        return self.by_claim["confirmed"] + self.by_record["confirmed"]

    @property
    def refutations(self) -> int:
        return self.by_claim["refuted"] + self.by_record["refuted"]

    @property
    def state(self) -> str:
        return CHECKED if (self.confirmations or self.refutations) else NEVER_CHECKED

    def to_dict(self) -> dict:
        return {"state": self.state, "confirmations": self.confirmations, "refutations": self.refutations,
                "by_claim": dict(self.by_claim), "by_record": dict(self.by_record),
                "weight": {name: round(value, 4) for name, value in self.weight.items()},
                "archivals": self.archivals, "last_label_at": self.last_label_at,
                "confidence": self.confidence, "rule": RULE}


def evidence_for(conn: Database, claim_ids: Iterable[int], untold: frozenset = frozenset()) -> dict:
    """claim id -> its `Evidence`, for every id asked for, labelled or not. One read of the ledger for them all.
    `untold` is the acts that are not counted, by id (UI-1): the ones above the level the counts are shown at."""
    ids = sorted({int(i) for i in claim_ids})
    if not ids:
        return {}
    mine = [label for label in ledger.labels(conn, claim_ids=ids) if label.act_id not in untold]
    spread = ledger.fan_out(conn, {label.act_id for label in mine if label.via == ledger.BY_RECORD})
    of: dict = {}
    for label in mine:
        of.setdefault(label.claim_id, []).append(label)
    out = {}
    for claim in ids:
        by_claim, by_record = {"confirmed": 0, "refuted": 0}, {"confirmed": 0, "refuted": 0}
        weight, archivals, last = {"confirmed": 0.0, "refuted": 0.0}, 0, None
        for label in of.get(claim, ()):
            if label.label not in ledger.ABOUT_THE_CLAIM:
                archivals += 1
                continue
            verdict = "confirmed" if label.label == ledger.CONFIRMED else "refuted"
            if label.via == ledger.BY_RECORD:
                by_record[verdict] += 1
                weight[verdict] += 1.0 / max(1, spread.get(label.act_id, 1))
            else:
                by_claim[verdict] += 1
                weight[verdict] += 1.0
            last = label.ts if last is None else max(last, label.ts)
        out[claim] = Evidence(claim_id=claim, by_claim=by_claim, by_record=by_record, weight=weight,
                              archivals=archivals, last_label_at=last)
    return out


def training_means(claim_ids: Iterable[int], conn: Database) -> dict:
    """claim id -> the posterior mean over the labels a fit may read; the prior's mean, 0.5, for a claim with
    none. In the harness's scorer order (`scripts/cl_evaluate.py --scorer backend.learn.evidence:training_means`).
    The weights are `evidence_for`'s; the held-out acts are never read."""
    ids = sorted({int(i) for i in claim_ids})
    weight = {claim: [0.0, 0.0] for claim in ids}
    if ids:
        mine = ledger.training_labels(conn, claim_ids=ids)
        spread = ledger.fan_out(conn, {label.act_id for label in mine if label.via == ledger.BY_RECORD})
        for label in mine:
            share = 1.0 / max(1, spread.get(label.act_id, 1)) if label.via == ledger.BY_RECORD else 1.0
            weight[label.claim_id][0 if label.label == ledger.CONFIRMED else 1] += share
    return {claim: (PRIOR[0] + confirmed) / (PRIOR[0] + PRIOR[1] + confirmed + refuted)
            for claim, (confirmed, refuted) in weight.items()}
