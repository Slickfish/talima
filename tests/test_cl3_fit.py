"""CL-3: the two fits, on drawn data that is not the rig's (run/specs/CL-3.md, Q1, Q2).

WHAT IS HELD
    The projection: on vectors whose truth turns on a hidden direction, the fitted map sends confirmed and
        refuted claims apart (a direction of the projected space orders them far better than chance), and on
        vectors with no such direction it finds none.
    The scorer: its pairwise order accuracy on examples it never saw is well over chance and over its null (the
        stored weight alone), with the projection and without; with only the stored weight to go on it is the
        null's order.
    The same examples give the same bytes: an artefact is a function of its examples and its seed.
    A fit under the minimum is refused by name, and one told to stop between steps stops by name.
    An artefact holds numbers, ids and closed names: no string in it is longer than an id, and no claim's text
        can be in it (rule 6), by a planted example whose text is long.
    A label by record weighs less than one by claim (1/k), in the loss.
    The artefact's hash is the hash of its canonical bytes, and any change to a weight moves it.
WHAT IS NOT HELD
    That a fit made on another processor has the same last digit: the fits use the machine's linear algebra
    (the artefact is its own bytes, whoever made them). The store, the ledger and the install: test_cl3_*.py.
"""
from __future__ import annotations

import hashlib
import json
import math
import random

import numpy as np
import pytest

from backend.learn import fit

DIM = fit.DIM


def drawn(seed: int, n: int = 600, *, signal: float = 2.0, weight_signal: float = 0.8, by_record: float = 0.0):
    """`n` examples of a drawn world: a vector with 16 drawn coordinates, a stored weight, an age, and a truth
    that turns on a hidden direction of the vector and on the weight. `by_record`: the share of the labels that
    are a third of a label (an answer's approval spread over three claims)."""
    rng = random.Random(f"cl3-fit-test-{seed}")
    hidden = [rng.gauss(0.0, 1.0) for _ in range(16)]
    norm = math.sqrt(sum(h * h for h in hidden))
    hidden = [h / norm for h in hidden]
    out = []
    for i in range(n):
        v = [rng.gauss(0.0, 1.0) for _ in range(16)]
        q = rng.gauss(0.0, 1.0)
        logit = signal * sum(a * b for a, b in zip(hidden, v)) + weight_signal * q - 0.2
        true = rng.random() < 1.0 / (1.0 + math.exp(-logit))
        share = (1.0 / 3.0) if rng.random() < by_record else 1.0
        vector = np.zeros(DIM)
        vector[:16] = v
        out.append(fit.Example(claim_id=i + 1, vector=vector,
                               features=(min(0.95, max(0.05, 0.5 + 0.15 * q)), math.log1p(rng.random() * 30.0)),
                               confirmed=share if true else 0.0, refuted=0.0 if true else share))
    return out, hidden


def pairwise(scores: dict, examples) -> float:
    confirmed = [e.claim_id for e in examples if e.confirmed > 0]
    refuted = [e.claim_id for e in examples if e.refuted > 0]
    right = sum(1.0 if scores[a] > scores[b] else 0.5 if scores[a] == scores[b] else 0.0
                for a in confirmed for b in refuted)
    return right / (len(confirmed) * len(refuted))


def split(examples, at: int = 400):
    return examples[:at], examples[at:]


# ---- the projection --------------------------------------------------------------------------------------------
def test_the_projection_sends_confirmed_and_refuted_claims_apart_where_the_vectors_say_which():
    examples, hidden = drawn(1)
    train, unseen = split(examples)
    projection = fit.fit_projection(train, seed=0)
    assert projection.shape == (fit.K, DIM) and np.isfinite(projection).all()
    assert not projection[:, 16:].any(), "a coordinate no vector uses moves nothing"
    # the hidden direction is (nearly) in the span the map keeps
    rows = projection[:, :16]
    coefficients, *_ = np.linalg.lstsq(rows.T, np.array(hidden), rcond=None)
    kept = rows.T @ coefficients
    cosine = float(kept @ np.array(hidden) / (np.linalg.norm(kept) * np.linalg.norm(hidden)))
    assert cosine > 0.85, cosine
    scorer = fit.fit_scorer(train, projection, seed=0)
    assert pairwise(fit.scores(unseen, scorer, projection), unseen) > 0.80


def test_each_row_is_a_direction_along_which_a_confirmed_claim_stands_above_a_corrected_one():
    """What the module says a row is, sign included: on claims it never saw, the first row's coordinate orders the
    confirmed above the refuted (a row fitted the other way keeps the span and reverses the order)."""
    examples, _hidden = drawn(1)
    train, unseen = split(examples)
    projection = fit.fit_projection(train, seed=0)
    first_row = {e.claim_id: float(projection[0] @ e.vector) for e in unseen}
    assert pairwise(first_row, unseen) > 0.75, pairwise(first_row, unseen)
    assert np.abs(projection).max() < 50.0, "a fit that descends its loss keeps its weights bounded"


def test_the_projection_finds_no_direction_where_there_is_none():
    examples, _hidden = drawn(2, signal=0.0, weight_signal=0.0)
    train, unseen = split(examples)
    projection = fit.fit_projection(train, seed=0)
    scorer = fit.fit_scorer(train, projection, seed=0)
    assert 0.40 < pairwise(fit.scores(unseen, scorer, projection), unseen) < 0.60, "chance, on claims never seen"


# ---- the scorer ------------------------------------------------------------------------------------------------
def test_the_scorer_orders_unseen_claims_over_chance_and_over_the_stored_weight_alone():
    examples, _hidden = drawn(3)
    train, unseen = split(examples)
    null = pairwise({e.claim_id: e.features[0] for e in unseen}, unseen)
    projection = fit.fit_projection(train, seed=0)
    with_projection = pairwise(fit.scores(unseen, fit.fit_scorer(train, projection, seed=0), projection), unseen)
    without = pairwise(fit.scores(unseen, fit.fit_scorer(train, None, seed=0), None), unseen)
    assert 0.55 < null < 0.75, null
    assert with_projection > null + 0.10 and with_projection > 0.80, (with_projection, null)
    assert abs(without - null) < 0.03, "with no vector to read, the scorer has the stored weight and the age"
    assert with_projection > without + 0.10


def test_a_label_by_record_weighs_a_third_of_one_by_claim_in_the_fit():
    """Two examples at one point, one confirmed by claim and one refuted by a record of three: the fit leans to
    the confirmed (weight 1 against 1/3), where equal weights would leave it flat."""
    base, _hidden = drawn(4, n=200)
    vector = np.zeros(DIM)
    vector[0] = 3.0
    planted = []
    for n in range(40):
        planted.append(fit.Example(claim_id=10_000 + n, vector=vector.copy(), features=(0.5, 1.0),
                                   confirmed=1.0, refuted=0.0))
        planted.append(fit.Example(claim_id=20_000 + n, vector=vector.copy(), features=(0.5, 1.0),
                                   confirmed=0.0, refuted=1.0 / 3.0))
    away = fit.Example(claim_id=30_000, vector=np.zeros(DIM), features=(0.5, 1.0), confirmed=0.0, refuted=0.0)
    here = fit.Example(claim_id=30_001, vector=vector.copy(), features=(0.5, 1.0), confirmed=0.0, refuted=0.0)
    projection = fit.fit_projection(planted + base, seed=0)
    scorer = fit.fit_scorer(planted + base, projection, seed=0)
    leaning = fit.scores([here, away], scorer, projection)
    equal = [fit.Example(e.claim_id, e.vector, e.features, e.confirmed, 1.0 if e.refuted else 0.0) for e in planted]
    projection_equal = fit.fit_projection(equal + base, seed=0)
    flat = fit.scores([here, away], fit.fit_scorer(equal + base, projection_equal, seed=0), projection_equal)
    assert leaning[30_001] - leaning[30_000] > (flat[30_001] - flat[30_000]) + 0.2


# ---- determinism, refusals --------------------------------------------------------------------------------------
def test_the_same_examples_give_the_same_bytes_and_another_seed_or_label_gives_others():
    examples, _hidden = drawn(5, n=240)

    def made(these, seed=0):
        projection = fit.fit_projection(these, seed=seed)
        scorer = fit.fit_scorer(these, projection, seed=seed)
        return fit.canonical(fit.projection_artefact("p-test", projection, these)), \
            fit.canonical(fit.scorer_artefact("s-test", scorer, these, projection_version="p-test"))
    one, again = made(examples), made(list(examples))
    assert one == again
    assert made(examples, seed=1)[0] != one[0]
    flipped = [fit.Example(e.claim_id, e.vector, e.features, e.refuted, e.confirmed) if e.claim_id == 7 else e
               for e in examples]
    assert made(flipped) != one


def test_a_fit_under_the_minimum_is_refused_by_name():
    examples, _hidden = drawn(6, n=fit.MIN_EXAMPLES - 1)
    with pytest.raises(fit.TooFewLabels, match=f"{fit.MIN_EXAMPLES - 1} labelled claims, under {fit.MIN_EXAMPLES}"):
        fit.fit_projection(examples, seed=0)
    with pytest.raises(fit.TooFewLabels):
        fit.fit_scorer(examples, None, seed=0)
    one_verdict = [fit.Example(e.claim_id, e.vector, e.features, 1.0, 0.0) for e in drawn(6, n=300)[0]]
    with pytest.raises(fit.TooFewLabels, match="no claim of one verdict or of the other"):
        fit.fit_scorer(one_verdict, None, seed=0)


def test_a_fit_told_to_stop_stops_between_steps_and_says_so():
    examples, _hidden = drawn(7)
    asked = {"n": 0}

    def after_three() -> bool:
        asked["n"] += 1
        return asked["n"] > 3
    with pytest.raises(fit.FitInterrupted, match="stopped at step 3 of"):
        fit.fit_projection(examples, seed=0, should_stop=after_three)
    asked["n"] = 0
    with pytest.raises(fit.FitInterrupted):
        fit.fit_scorer(examples, None, seed=0, should_stop=after_three)
    assert len(fit.fit_scorer(examples, None, seed=0, should_stop=lambda: False)["weights"]) == len(fit.ROW_FEATURES)


# ---- the artefact ------------------------------------------------------------------------------------------------
def strings_in(value) -> list:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in [k] + strings_in(v)]
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in strings_in(v)]
    return []


def test_an_artefact_holds_numbers_ids_and_closed_names_and_no_text():
    examples, _hidden = drawn(8)
    projection = fit.fit_projection(examples, seed=0)
    scorer = fit.fit_scorer(examples, projection, seed=0)
    labels = fit.LabelSet(act_ids=("act-b", "act-a"), count=600, digest="d" * 64, split_seed="cl-split-1")
    for artefact in (fit.projection_artefact("p-2026-12-07", projection, examples, labels=labels),
                     fit.scorer_artefact("s-2026-12-07", scorer, examples, projection_version="p-2026-12-07",
                                         labels=labels)):
        assert set(artefact) == set(fit.ARTEFACT_KEYS[artefact["kind"]]), sorted(artefact)
        assert fit.text_problems(artefact) == []
        assert max(len(s) for s in strings_in(artefact)) <= fit.MAX_STRING
        assert artefact["fitted_on"] == ["act-a", "act-b"] and artefact["label_count"] == 600
        assert json.loads(fit.canonical(artefact).decode("utf-8")) == artefact
        assert fit.artefact_hash(artefact) == hashlib.sha256(fit.canonical(artefact)).hexdigest()
    carrying = {**fit.scorer_artefact("s", scorer, examples, projection_version=None, labels=labels),
                "note": "mean placebo-corrected QTc change at 600mg supratherapeutic dose was 11.4ms in the cohort"}
    problems = fit.text_problems(carrying)
    assert len(problems) == 2 and "a key the kind does not have: note" in problems[0] and "longer than" in problems[1]
    long_id = {**fit.scorer_artefact("s", scorer, examples, projection_version=None, labels=labels)}
    long_id["fitted_on"] = ["the bridge reopened on Monday after the inspection found no fault in the bearings"]
    assert any("longer than" in p for p in fit.text_problems(long_id))


def test_any_change_to_a_weight_moves_the_hash():
    examples, _hidden = drawn(9)
    scorer = fit.fit_scorer(examples, None, seed=0)
    artefact = fit.scorer_artefact("s", scorer, examples, projection_version=None)
    moved = json.loads(json.dumps(artefact))
    moved["weights"][0] = round(moved["weights"][0] + 1e-6, 6)
    assert fit.artefact_hash(moved) != fit.artefact_hash(artefact)
    assert fit.artefact_hash(json.loads(json.dumps(artefact))) == fit.artefact_hash(artefact)


def test_a_feature_with_no_spread_is_left_unscaled_and_the_artefact_can_be_applied():
    """Every claim admitted within a second of one another: the age's spread rounds to nothing at the artefact's
    precision. It is not a scale: the artefact's spreads are all usable and its scores are numbers."""
    examples, _hidden = drawn(12, n=240)
    same_day = [fit.Example(e.claim_id, e.vector, (e.features[0], 3.0 + 1e-9 * e.claim_id), e.confirmed, e.refuted)
                for e in examples]
    scorer = fit.fit_scorer(same_day, None, seed=0)
    artefact = fit.scorer_artefact("s", scorer, same_day, projection_version=None)
    assert all(v > 0 for v in artefact["std"]) and artefact["std"][1] == 1.0
    got = fit.scores(same_day, fit.scorer_of(artefact), None)
    assert all(math.isfinite(v) for v in got.values()) and pairwise(got, same_day) > 0.55


def test_scores_come_from_the_artefact_alone_and_agree_with_the_fit():
    """What is installed is the artefact: the scores a store computes from its rounded numbers order the claims
    as the fit's own did."""
    examples, _hidden = drawn(10)
    train, unseen = split(examples)
    projection = fit.fit_projection(train, seed=0)
    scorer = fit.fit_scorer(train, projection, seed=0)
    p_art = fit.projection_artefact("p", projection, train)
    s_art = fit.scorer_artefact("s", scorer, train, projection_version="p")
    from_artefacts = fit.scores(unseen, fit.scorer_of(s_art), fit.projection_of(p_art))
    direct = fit.scores(unseen, scorer, projection)
    assert max(abs(from_artefacts[c] - direct[c]) for c in direct) < 1e-3
    assert abs(pairwise(from_artefacts, unseen) - pairwise(direct, unseen)) < 0.005


def test_a_claim_with_no_vector_is_scored_on_its_row_alone():
    """Mean imputation: with no vector a claim sits at the labelled claims' mean of every projected coordinate,
    so two such claims differ by their rows only, and a fit some of whose examples have no vector is no worse on
    the claims that have one."""
    examples, _hidden = drawn(11)
    train, unseen = split(examples)
    without = [fit.Example(e.claim_id, None, e.features, e.confirmed, e.refuted) if n % 4 == 0 else e
               for n, e in enumerate(train)]
    projection = fit.fit_projection(without, seed=0)
    scorer = fit.fit_scorer(without, projection, seed=0)
    assert pairwise(fit.scores(unseen, scorer, projection), unseen) > 0.78
    bare = [fit.Example(e.claim_id, None, e.features, 0.0, 0.0) for e in unseen[:40]]
    got = fit.scores(bare, scorer, projection)
    assert set(got) == {e.claim_id for e in bare}, "every claim given is scored"
    row_only = np.asarray(scorer["weights"])[fit.K:]
    for e in bare:
        row = (np.asarray(e.features) - np.asarray(scorer["mean"])[fit.K:]) / np.asarray(scorer["std"])[fit.K:]
        assert got[e.claim_id] == pytest.approx(float(row @ row_only), abs=1e-9)
    moved = fit.Example(bare[0].claim_id, np.ones(DIM), bare[0].features, 0.0, 0.0)
    assert fit.scores([moved], scorer, projection)[moved.claim_id] != pytest.approx(got[moved.claim_id], abs=1e-6)
