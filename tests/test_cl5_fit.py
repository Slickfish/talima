"""CL-5: the plausibility model's fit, on drawn data that is not the rig's (run/specs/CL-5.md, Q1 to Q3).

WHAT IS HELD
    On claims whose truth is a structure (entities in groups, each relation a map between groups), a model fitted
        on confirmed and refuted claims scores claims it never saw: true above false, far better than chance; on
        claims with no structure it finds none.
    A claim with a name the model never saw is not scored (None), never given a number.
    A label by record weighs a third of one by claim, in the loss.
    The same claims and seed give the same bytes; another seed gives others.
    Under the minimum of positives the fit is refused, with the count; a fit told to stop stops between steps.
    The artefact holds vectors under claim references (`c<id>.<s|r|o>`), never a name: no string in it is longer
        than an id, and a planted name is named by `text_problems`.
    The reverse of a true claim scores below the claim; a name's two spellings that share every claim lie nearer
        than two members of one group.
WHAT IS NOT HELD
    The store, the install and the report (test_cl5_report.py); what the scores are worth on the rig.
"""
from __future__ import annotations

import json
import random

import numpy as np
import pytest

from backend.learn import fit as cl3_fit
from backend.learn import plausibility as pl


def world(seed: int, *, entities: int = 60, types: int = 6, relations: int = 4, claims: int = 600,
          true_p: float = 0.7, structure: bool = True, functional: bool = False):
    """Claims of a drawn world: (claim, true). With `structure`, each relation has a domain type and a range type
    (an earlier and a later type in an order drawn from the seed, so no relation's types form a cycle): a claim's
    subject is of the domain, and it is true when its object is of the range (with `functional`, when it is the one
    member of the range the relation pairs the subject with). Without, truth is a coin."""
    rng = random.Random(f"cl5-fit-test-{seed}")
    kind = [n % types for n in range(entities)]
    order = sorted(range(types), key=lambda _t: rng.random())
    pairs = sorted({(a, b) for a in range(types) for b in range(a + 1, types)}, key=lambda _p: rng.random())
    typed = [(order[a], order[b]) for a, b in pairs[:relations]]
    paired = []
    for domain, range_type in typed:
        members = [e for e in range(entities) if kind[e] == range_type]
        keys = [rng.random() for _ in members]
        image = [members[i] for i in sorted(range(len(members)), key=lambda i: keys[i])]
        paired.append(dict(zip([e for e in range(entities) if kind[e] == domain], image)))
    seen, out = set(), []
    while len(out) < claims:
        r = int(rng.random() * relations)
        domain, rng_type = typed[r]
        subjects = [e for e in range(entities) if kind[e] == domain] if structure else list(range(entities))
        s = subjects[int(rng.random() * len(subjects))]
        true = rng.random() < true_p
        if functional:
            pool = [paired[r][s]] if true else [e for e in range(entities) if e != paired[r][s] and e != s]
        elif structure:
            pool = [e for e in range(entities) if (kind[e] == rng_type) == true and e != s]
        else:
            pool = [e for e in range(entities) if e != s]
        o = pool[int(rng.random() * len(pool))]
        if (s, r, o) in seen:
            continue
        seen.add((s, r, o))
        truth = true if structure else rng.random() < true_p
        out.append((pl.Claim(id=len(out) + 1, subject=f"entity {s}", relation=f"relation {r}", object=f"entity {o}",
                             confirmed=1.0 if truth else 0.0, refuted=0.0 if truth else 1.0), truth))
    return out


def split(rows, at: int = 480):
    return [c for c, _t in rows[:at]], rows[at:]


def pairwise(model, unseen) -> float:
    scores = {c.id: pl.score(model, c.subject, c.relation, c.object) for c, _t in unseen}
    true = [c.id for c, t in unseen if t]
    false = [c.id for c, t in unseen if not t]
    right = sum(1.0 if scores[a] > scores[b] else 0.5 if scores[a] == scores[b] else 0.0 for a in true for b in false)
    return right / (len(true) * len(false))


@pytest.fixture(scope="module")
def fitted():
    rows = world(1001)
    train, unseen = split(rows)
    return pl.fit(train, seed=0), train, unseen


def test_a_model_fitted_on_a_structure_scores_unseen_claims_true_above_false(fitted):
    model, _train, unseen = fitted
    assert pairwise(model, unseen) > 0.80, pairwise(model, unseen)


def test_with_no_structure_it_finds_none():
    """Truth a coin: on 720 claims it never saw (a standard error near 0.025), the model reads chance."""
    rows = world(1002, structure=False, claims=1200)
    train, unseen = split(rows)
    assert 0.42 < pairwise(pl.fit(train, seed=0), unseen) < 0.58


def test_a_name_the_model_never_saw_is_not_scored(fitted):
    model, train, _unseen = fitted
    c = train[0]
    assert pl.score(model, c.subject, c.relation, c.object) is not None
    assert pl.score(model, "a name nobody used", c.relation, c.object) is None
    assert pl.score(model, c.subject, "a relation nobody used", c.object) is None
    assert pl.score(model, c.subject, c.relation, "another unknown") is None


def test_a_claims_weight_reaches_the_loss():
    """A label by record weighs a third of one by claim (the population's rule, test_cl5_report.py); here, that a
    claim's weight multiplies its term in the loss. Thirty claims that look true are refuted by a person: weighed
    fully they are pushed further down than weighed a third."""
    rows = world(1003)
    train, _unseen = split(rows)
    exceptions = [c for c in train if c.confirmed > c.refuted][:30]

    def refuting(weight):
        return [pl.Claim(c.id, c.subject, c.relation, c.object, 0.0, weight) if c in exceptions else c for c in train]
    full, third = pl.fit(refuting(1.0), seed=0), pl.fit(refuting(1.0 / 3.0), seed=0)

    def mean(model):
        return sum(pl.score(model, c.subject, c.relation, c.object) for c in exceptions) / len(exceptions)
    assert mean(full) < mean(third), (mean(full), mean(third))


def test_the_same_claims_give_the_same_bytes(fitted):
    model, train, _unseen = fitted
    again = pl.fit(list(train), seed=0)
    one = cl3_fit.canonical(pl.artefact("pl-test", model, train))
    assert one == cl3_fit.canonical(pl.artefact("pl-test", again, train))
    other = pl.fit(train, seed=1)
    assert cl3_fit.canonical(pl.artefact("pl-test", other, train)) != one


def test_the_minimum_is_a_hundred_positives_exactly():
    rows = world(1006, claims=400)
    positives = [c for c, t in rows if c.confirmed > c.refuted]
    negatives = [c for c, t in rows if c.refuted > c.confirmed][:40]
    with pytest.raises(pl.TooFewPositives, match=f"99 positives, under {pl.MIN_POSITIVES}"):
        pl.fit(positives[:99] + negatives, seed=0)
    assert pl.fit(positives[:100] + negatives, seed=0)["examples"] == 140


def test_under_the_minimum_the_fit_is_refused_with_its_count_and_a_stop_is_obeyed():
    rows = world(1004, claims=120)
    train, _unseen = split(rows, at=120)
    positives = sum(1 for c in train if c.confirmed > c.refuted)
    assert positives < pl.MIN_POSITIVES
    with pytest.raises(pl.TooFewPositives, match=f"{positives} positives, under {pl.MIN_POSITIVES}"):
        pl.fit(train, seed=0)
    rows = world(1005)
    train, _unseen = split(rows)
    asked = {"n": 0}

    def after_three():
        asked["n"] += 1
        return asked["n"] > 3
    with pytest.raises(pl.FitInterrupted, match="stopped at step 3 of"):
        pl.fit(train, seed=0, should_stop=after_three)


def test_the_artefact_holds_references_never_names(fitted):
    model, train, _unseen = fitted
    art = pl.artefact("pl-2026-12-08", model, train)
    assert art["kind"] == pl.KIND and set(art) == set(cl3_fit.ARTEFACT_KEYS[pl.KIND])
    assert cl3_fit.text_problems(art) == []
    keys = list(art["entities"]) + list(art["relations"])
    assert keys and all(k.startswith("c") and k[-2:] in (".s", ".o", ".r") for k in keys)
    names = {c.subject for c in train} | {c.object for c in train} | {c.relation for c in train}
    body = cl3_fit.canonical(art).decode("ascii")
    assert not [n for n in names if json.dumps(n) in body], "no name is in the artefact"
    by_ref = {c.id: c for c in train}
    for key in list(art["entities"])[:10]:
        claim, role = int(key[1:-2]), key[-1]
        assert key == pl.key_for(by_ref[claim], role)
    planted = {**art, "entities": {**art["entities"], "entity 7": [0.0] * pl.DIM}}
    assert cl3_fit.text_problems(planted) == [], "a short name passes the length rule"
    assert pl.artefact_problems(planted) == ["an entity key that is no claim reference: 'entity 7'"]
    assert pl.artefact_problems(art) == []
    assert len(art["entities"]["c1.s" if "c1.s" in art["entities"] else keys[0]]) == pl.DIM


def test_a_vector_of_another_length_is_no_artefact(fitted):
    model, train, _unseen = fitted
    art = pl.artefact("pl-test", model, train)
    assert pl.artefact_problems(art) == []
    ref = sorted(art["entities"])[0]
    short = {**art, "entities": {**art["entities"], ref: art["entities"][ref][:-1]}}
    assert pl.artefact_problems(short) == [f"the vector under {ref} is not {pl.DIM} numbers"]


def test_a_key_is_the_smallest_claim_a_name_stood_in(fitted):
    _model, train, _unseen = fitted
    index = pl.keys(train)
    for name, key in list(index["entities"].items())[:20]:
        first = min(c.id for c in train if name in (c.subject, c.object))
        claim = next(c for c in train if c.id == first)
        assert key == f"c{first}." + ("s" if claim.subject == name else "o")
    for name, key in index["relations"].items():
        assert key == f"c{min(c.id for c in train if c.relation == name)}.r"


def test_the_reverse_of_a_true_claim_scores_below_it(fitted):
    model, train, _unseen = fitted
    true = [c for c in train if c.confirmed > c.refuted][:60]
    below = sum(1 for c in true if pl.score(model, c.object, c.relation, c.subject)
                < pl.score(model, c.subject, c.relation, c.object))
    assert below >= 50, below


def test_two_spellings_that_share_every_claim_lie_nearer_than_two_members_of_a_type():
    """Where each entity has neighbours of its own (a relation pairs each subject with one object), a name's two
    spellings that share every claim lie nearer than the name and any member of its type. (Where a type's members
    are interchangeable, nothing tells a spelling from a sibling: the rig's recall says how often it is told.)"""
    rows = world(1006, entities=120, types=4, relations=6, claims=500, true_p=0.4, functional=True)
    train, _unseen = split(rows, at=400)
    name = next(c.subject for c in train if c.confirmed > c.refuted)
    twin = [pl.Claim(10_000 + c.id, *[(name.upper() if x == name else x) for x in (c.subject, c.relation, c.object)],
                     c.confirmed, c.refuted) for c in train if name in (c.subject, c.object)]
    assert len(twin) >= 3
    model = pl.fit(train + twin, seed=0)
    e = model["vectors"]["entities"]
    index = int(name.split()[-1])
    siblings = [float(np.linalg.norm(np.array(e[name]) - np.array(e[f"entity {n}"])))
                for n in range(120) if n % 4 == index % 4 and n != index and f"entity {n}" in e]
    twins = float(np.linalg.norm(np.array(e[name]) - np.array(e[name.upper()])))
    assert len(siblings) > 10 and twins < min(siblings), (twins, sorted(siblings)[:3])
