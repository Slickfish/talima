"""CL-3: what a learned scorer may move in retrieval's order (run/specs/CL-3.md, Q5, Q6).

WHAT IS HELD
    The deal: a row is dealt only inside its RUN, the consecutive rows around it that are scored claims of its own
        (tier, evidence class), by usefulness, ties by the order they had. Whatever the scores, two rows of
        different groups keep their order: a model's claim is not dealt past a person's assertion that outranked
        it (W.1's line, kept; the verifier's M1 found the first deal, among every position a group held, crossing
        it), on the rows themselves and through a store and the retriever.
    A substrate row, and a row the scorer gave no score, keep their positions and end a run.
    Whatever the scores are (drawn a thousand ways), no two rows of different groups change order, each row stays
        inside its run, and each run is in usefulness order.
    The switch: `NEXUS_LEARNED_RANKING` is off unless it says `on`, and off the retriever makes no call into the
        component it was given, whatever is installed (a component that raises on any call proves it).
    The retriever with a component and the switch on returns `Hits` naming what dealt the order; `rt.score`, the
        record's `weight_at_injection`, is the row's real prominence still.
    With no component given, or one that applied nothing, `retrieve` returns what it returned before.
WHAT IS NOT HELD
    Which scores are good ones (test_cl3_fit.py, the rig), and the store behind a component (test_cl3_components.py).
"""
from __future__ import annotations

import random
from dataclasses import dataclass

import pytest

from backend.kb import learned_order
from backend.kb.granularity import Granularity
from backend.kb.retriever import Hits, TripleRetriever
from backend.kb.tiered_store import TripleStore


@dataclass(frozen=True)
class Row:
    id: int
    tier: int
    source: str
    relation: str = "requires"


@dataclass(frozen=True)
class Scored:
    triple: Row
    score: float = 0.5


def rows(*spec):
    return [Scored(Row(*s)) for s in spec]


def ids(scored) -> list:
    return [rt.triple.id for rt in scored]


# ---- the deal --------------------------------------------------------------------------------------------------
def test_rows_are_dealt_only_inside_a_run_of_scored_rows_of_their_own_tier_and_class():
    """The verifier's M1: dealt among every position its group held, row 2 went below a wikidata row it stood
    above. A run is consecutive: a row of another group ends it, and nothing passes that row."""
    before = rows((1, 0, "human_assertion"), (2, 2, "extraction"), (3, 2, "wikidata"), (4, 2, "extraction"),
                  (5, 2, "extraction"), (6, 2, "extraction"), (7, 3, "extraction"))
    after = learned_order.deal(before, {1: 0.0, 2: 0.0, 3: 9.0, 4: 0.1, 5: 0.5, 6: 0.9, 7: 99.0})
    assert ids(after) == [1, 2, 3, 6, 5, 4, 7]


def test_a_models_claim_is_never_dealt_past_a_persons_assertion_that_outranked_it():
    before = rows((1, 1, "extraction"), (2, 1, "human_assertion"), (3, 1, "extraction"))
    assert ids(learned_order.deal(before, {1: 0.0, 2: 0.0, 3: 1.0})) == [1, 2, 3]
    assert ids(learned_order.deal(before, {1: 0.0, 3: 1.0})) == [1, 2, 3], "an unscored assertion holds the line too"


def test_no_score_moves_a_row_across_a_tier_or_a_class():
    before = rows((1, 0, "human_assertion"), (2, 0, "extraction"), (3, 1, "extraction"), (4, 1, "human_assertion"))
    after = learned_order.deal(before, {1: -1e9, 2: 1e9, 3: 1e9, 4: -1e9})
    assert ids(after) == [1, 2, 3, 4], "each group has one row: nothing can move"


def test_a_tie_keeps_the_order_the_rows_had():
    before = rows((7, 2, "extraction"), (3, 2, "extraction"), (9, 2, "extraction"))
    assert ids(learned_order.deal(before, {7: 0.5, 3: 0.5, 9: 0.5})) == [7, 3, 9]
    assert ids(learned_order.deal(before, {7: 0.5, 3: 0.5, 9: 0.6})) == [9, 7, 3]


def test_a_substrate_row_and_an_unscored_row_keep_their_positions_and_end_a_run():
    before = rows((1, 2, "extraction"), (2, 2, "extraction"), (3, 2, "extraction", "co_activated"),
                  (4, 2, "extraction"), (5, 2, "extraction"), (6, 2, "extraction"), (7, 2, "extraction"),
                  (8, 2, "extraction", "recurring_query_term"))
    after = learned_order.deal(before, {1: 0.1, 2: 0.9, 3: 99.0, 4: 0.2, 6: 0.3, 7: 0.8, 8: 99.0})  # 5: no score
    assert ids(after) == [2, 1, 3, 4, 5, 7, 6, 8]


def runs_of(before, scores) -> list:
    """The test's own reading of a run: consecutive positions whose rows are scored, are claims, and share a
    (tier, class)."""
    out, previous = [], None
    for position, rt in enumerate(before):
        group = ((rt.triple.tier, rt.triple.source)
                 if rt.triple.id in scores and rt.triple.relation == "requires" else None)
        if group is not None and group == previous:
            out[-1].append(position)
        elif group is not None:
            out.append([position])
        previous = group
    return out


def test_whatever_the_scores_no_two_rows_of_different_groups_change_order():
    rng = random.Random("cl3-order")
    sources = ("extraction", "human_assertion", "wikidata")
    moved = 0
    for _ in range(1000):
        before = [Scored(Row(i, rng.randrange(0, 4), rng.choice(sources),
                             "co_activated" if rng.random() < 0.1 else "requires")) for i in range(1, 31)]
        before.sort(key=lambda rt: (rt.triple.tier, rng.random()))
        scores = {rt.triple.id: rng.gauss(0.0, 1.0) for rt in before if rng.random() < 0.9}
        after = learned_order.deal(before, scores)
        assert sorted(ids(after)) == sorted(ids(before))
        where = {rt.triple.id: n for n, rt in enumerate(after)}

        def group(rt):
            return ((rt.triple.tier, rt.triple.source)
                    if rt.triple.id in scores and rt.triple.relation == "requires" else ("alone", rt.triple.id))
        for i, a in enumerate(before):
            for b in before[i + 1:]:
                if group(a) != group(b):
                    assert where[a.triple.id] < where[b.triple.id], "two rows of different groups changed order"
        for position, (was, now) in enumerate(zip(before, after)):
            if was.triple.relation == "co_activated" or was.triple.id not in scores:
                assert now is was, "a row that is not scored keeps its position"
        for run in runs_of(before, scores):
            assert sorted(where[before[p].triple.id] for p in run) == run, "a row stays inside its run"
            dealt = [scores[after[p].triple.id] for p in run]
            assert dealt == sorted(dealt, reverse=True), "inside a run: by usefulness, highest first"
            moved += [after[p].triple.id for p in run] != [before[p].triple.id for p in run]
    assert moved > 1000, "non-vacuity: runs were dealt"


def test_the_deal_returns_a_new_list_and_leaves_the_one_it_was_given():
    before = rows((1, 2, "extraction"), (2, 2, "extraction"))
    kept = list(before)
    after = learned_order.deal(before, {1: 0.1, 2: 0.9})
    assert before == kept and after is not before and ids(after) == [2, 1]
    assert learned_order.deal(before, {}) == kept


# ---- the switch -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("value, on", [(None, False), ("off", False), ("", False), ("On", True), (" on ", True),
                                       ("yes", False), ("1", False)])
def test_the_switch_is_off_unless_it_says_on(monkeypatch, value, on):
    if value is None:
        monkeypatch.delenv(learned_order.SETTING, raising=False)
    else:
        monkeypatch.setenv(learned_order.SETTING, value)
    assert learned_order.enabled() is on
    assert learned_order.SETTING == "NEXUS_LEARNED_RANKING"


# ---- the retriever ----------------------------------------------------------------------------------------------
class Raises:
    """A component that must not be asked."""

    def usefulness(self, triples, now):
        raise AssertionError("the component was called")


class Reverses:
    """A component that scores each claim by its id, lowest first: the reverse of what a fresh store orders."""

    def __init__(self, applied=None):
        self.asked = 0
        self.applied = {"scorer": "s-test"} if applied is None else applied

    def usefulness(self, triples, now):
        self.asked += 1
        return {t.id: -float(t.id) for t in triples}, self.applied


def a_store(tmp_path):
    store = TripleStore(tmp_path / "kb.db")
    made = {}
    for name, source, weight in (("alpha", "extraction", 0.9), ("beta", "extraction", 0.7),
                                 ("gamma", "extraction", 0.5), ("delta", "human_assertion", 0.6)):
        made[name] = store.add(subject=f"bridge {name}", relation="requires", object=f"inspection {name}",
                               weight=weight, tier=2, granularity=Granularity.TOPIC, source=source)
    return store, made


@pytest.mark.memory_as_of("1.4.0")
def test_off_the_retriever_makes_no_call_into_the_component(tmp_path, monkeypatch):
    store, _made = a_store(tmp_path)
    try:
        plain = TripleRetriever(store).retrieve("bridge inspection")
        monkeypatch.delenv(learned_order.SETTING, raising=False)
        got = TripleRetriever(store, components=Raises()).retrieve("bridge inspection")
        assert ids(got) == ids(plain) and not isinstance(got, Hits)
        monkeypatch.setenv("NEXUS_LEARNED_RANKING", "off")       # the rollback's own literal
        assert ids(TripleRetriever(store, components=Raises()).retrieve("bridge inspection")) == ids(plain)
        monkeypatch.setenv(learned_order.SETTING, "on")
        with pytest.raises(AssertionError, match="the component was called"):
            TripleRetriever(store, components=Raises()).retrieve("bridge inspection")
    finally:
        store.close()


@pytest.mark.memory_as_of("1.4.0")
def test_on_the_component_deals_the_order_inside_a_class_and_the_hits_name_it(tmp_path, monkeypatch):
    store, made = a_store(tmp_path)
    try:
        plain = TripleRetriever(store).retrieve("bridge inspection")
        extraction = [made["alpha"], made["beta"], made["gamma"]]
        assert [i for i in ids(plain) if i in extraction] == extraction, "the base: by prominence"
        monkeypatch.setenv(learned_order.SETTING, "on")
        component = Reverses()
        got = TripleRetriever(store, components=component).retrieve("bridge inspection")
        assert isinstance(got, Hits) and got.learned == {"scorer": "s-test"} and component.asked == 1
        assert [i for i in ids(got) if i in extraction] == extraction, "lowest id first is the order they had"
        component = Reverses()
        component.usefulness = lambda triples, now: ({t.id: float(t.id) for t in triples}, {"scorer": "s-up"})
        got = TripleRetriever(store, components=component).retrieve("bridge inspection")
        assert [i for i in ids(got) if i in extraction] == extraction[::-1]
        assert ids(got).index(made["delta"]) == ids(plain).index(made["delta"]), "the other class kept its place"
        by_id = {rt.triple.id: rt.score for rt in plain}
        assert all(rt.score == pytest.approx(by_id[rt.triple.id], abs=1e-4) for rt in got), \
            "the record's weight_at_injection is the row's prominence, not a usefulness"
        assert got.withheld is None and got.unconfirmed == frozenset()
    finally:
        store.close()


@pytest.mark.memory_as_of("1.4.0")
def test_on_a_store_a_preferred_model_claim_stays_below_the_assertion_that_outranked_it(tmp_path, monkeypatch):
    """The verifier's probe, as a test: two extracted claims either side of a person's assertion."""
    store = TripleStore(tmp_path / "kb.db")
    try:
        made = {}
        for name, source, weight in (("e1", "extraction", 0.98), ("h", "human_assertion", 0.55),
                                     ("e2", "extraction", 0.75)):
            made[name] = store.add(subject=f"bridge {name}", relation="requires", object=f"inspection {name}",
                                   weight=weight, tier=1, granularity=Granularity.TOPIC, source=source)
        plain = ids(TripleRetriever(store).retrieve("bridge inspection"))
        assert plain.index(made["e1"]) < plain.index(made["h"]) < plain.index(made["e2"]), "the probe's base"
        component = Reverses()
        component.usefulness = lambda triples, now: ({t.id: float(t.id == made["e2"]) for t in triples},
                                                     {"scorer": "s-probe"})
        monkeypatch.setenv(learned_order.SETTING, "on")
        got = ids(TripleRetriever(store, components=component).retrieve("bridge inspection"))
        assert got.index(made["h"]) < got.index(made["e2"]) and got == plain
    finally:
        store.close()


@pytest.mark.memory_as_of("1.4.0")
@pytest.mark.parametrize("named", [None, {}])
def test_scores_that_name_no_component_move_nothing(tmp_path, monkeypatch, named):
    """Rule 3: the record names what dealt the order. A component that hands back scores and names nothing has
    dealt nothing the record could name, so nothing moves and the return is the plain list."""
    store, made = a_store(tmp_path)
    try:
        plain = TripleRetriever(store).retrieve("bridge inspection")
        monkeypatch.setenv(learned_order.SETTING, "on")
        component = Reverses()
        component.usefulness = lambda triples, now: ({t.id: float(t.id) for t in triples}, named)
        got = TripleRetriever(store, components=component).retrieve("bridge inspection")
        assert ids(got) == ids(plain) and not isinstance(got, Hits)
        extraction = [made["alpha"], made["beta"], made["gamma"]]
        assert [i for i in ids(got) if i in extraction] == extraction, "the scores would have reversed these"
    finally:
        store.close()


@pytest.mark.memory_as_of("1.4.0")
def test_a_component_that_applied_nothing_leaves_the_return_as_it_was(tmp_path, monkeypatch):
    store, _made = a_store(tmp_path)
    try:
        plain = TripleRetriever(store).retrieve("bridge inspection")
        monkeypatch.setenv(learned_order.SETTING, "on")
        component = Reverses(applied={})
        component.usefulness = lambda triples, now: ({}, None)
        got = TripleRetriever(store, components=component).retrieve("bridge inspection")
        assert ids(got) == ids(plain) and not isinstance(got, Hits)
        assert TripleRetriever(store).components is None
    finally:
        store.close()
