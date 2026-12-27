"""CM-1 (run/specs/CM-1.md; B-60): a row that a setting leaves out takes no place in what is searched.

WHAT IS HELD
    P1  By the words, through `POST /chat` under `omit`: behind a hundred own-answer rows at 0.90 the outside row at 0.80 is
        found, and behind a hundred at 0.97 the stated row at 0.95 in the same tier (tests/fixtures/cm_rig.py).
    P2  By the semantic index, and P3 by a relation trail: own-answer rows nearer to the question, or earlier among the
        siblings, take none of the quota's places.
    P4  Under a floor: a hundred outside rows that have faded to 0.00 do not stand before a fresh one.
    P5  `withheld` counts every live row that holds a word of the question and is left out, once, by reason: compared with a
        count made here from the store's rows, with its own table of classes and decay, over every class, five ages, confirmed
        and refuted claims, archived rows, one word and several, `omit`, a floor and both. The record says what it counts.
    P6  Where a setting leaves rows out, the cut goes by the final order (M1): of sixty facts stated one a day, the twenty
        newest are given, and not twenty of the oldest forty.
    P7  With both settings at their defaults a retrieval makes the statements it made at `a799c4d`, one by one.
    P8  With everything left out the result is empty and says how many were, and by what; the record says it too. A question with
        no word to search by was not searched, and its count is null.
    P9  An own-answer claim a person confirmed is found behind a hundred that nobody did; one that was refuted is not.
    P10 (M1b, M1c) A fact that the question names is given, however many others share its subject: each of eighty facts, asked for
        by its own word; through `POST /chat`, among a hundred; and in a long question, where few rows hold the word that names it.
    P11 Every retrieval is what an account of it written here says, over stores made at random: which rows are given and in what
        order, what is left out and why, under `omit`, a floor, both, and `association` with a floor, by the words and by an
        index, with recalibrations, associations and a turn below another's level. The account shares no code with the search.
    P12 The floor holds in the semantic index and among a trail's siblings too. What a channel alone found has no turn, and is never
        given a place for being near the question. NOT HELD, ring-fenced (BACKLOG CM-B8): that it is given one where it stands
        among the first twenty and the words fill every place.
    P13 An own answer that the index alone finds is shown as unconfirmed under `association`, whatever the question holds.
    P14 Nor have the model's own answers a turn, or a word that was asked before, where nothing leaves them out: that they repeat
        the question's words takes no place from what a person stated.
    P15 With a learned order on, a word's best rows are the first by that order.
    P16 The one fact that a question names is given behind sixty answers of the model's own, and behind each of its words asked before.
    Witnesses: a search that leaves out after the cut, planted in place of this one, fails P1; one that counts what the pool
        held fails P5.
WHAT IS NOT HELD
    How long it takes: measured once and recorded (RUN_LOG.md). What stands in the cortex section.
"""
from __future__ import annotations

import random

import pytest

from backend.kb import injection
from backend.kb.granularity import Granularity
from backend.kb.retriever import TripleRetriever, extract_terms
from backend.kb.tiered_store import Shown, TripleStore
from tests._toy_embed import toy_embed
from tests.fixtures import cl_rig, cm_rig
from tests.fixtures.ce_rig import RIG_CLOCK_BASE, RigClock

DAY = 86400.0
TOKEN = "cm1-pool-token"
FALCON, CLOSES = ("kestrel", "is_a", "small falcon"), ("harbour", "closes_at", "nine in the evening")
OWN, STATED, OUTSIDE = cm_rig.OWN, cm_rig.STATED, cm_rig.OUTSIDE


@pytest.fixture(autouse=True)
def _settings(tmp_path, monkeypatch):
    for name, value in {**cm_rig.V140, "NEXUS_API_TOKEN": TOKEN, "NEXUS_LEARNING": "frozen",
                        "NEXUS_CALIBRATION_LOG": str(tmp_path / "calibration.jsonl")}.items():
        monkeypatch.setenv(name, value)


def omit(monkeypatch) -> None:
    monkeypatch.setenv(injection.RENDER_SETTING, "omit")


def store_of(root, rows, *, now: float = RIG_CLOCK_BASE) -> TripleStore:
    """A store of (subject, relation, object, weight, tier, source, days old), each written under its own clock."""
    store = TripleStore(root / "kb.db")
    for age in sorted({row[-1] for row in rows}, reverse=True):
        with RigClock(base=now - age * DAY).installed():
            for s, r, o, w, t, src, _age in (row for row in rows if row[-1] == age):
                store.add(subject=s, relation=r, object=o, weight=w, tier=t, granularity=Granularity.TOPIC, source=src)
    return store


def told(hits) -> list:
    return [(rt.triple.subject, rt.triple.relation, rt.triple.object) for rt in hits]


def asked(store, question: str, **more):
    with RigClock(base=RIG_CLOCK_BASE + 60.0).installed():
        return TripleRetriever(store, **{k: more.pop(k) for k in ("semantic", "trails") if k in more}).retrieve(question, **more)


# ---------------------------------------------------------------- P1

def test_p1_neither_crowd_hides_the_row_that_answers_the_question(tmp_path, monkeypatch):
    omit(monkeypatch)
    with cm_rig.session(tmp_path) as live:
        first, second = (cm_rig.turn(live, n, q)[0] for n, q in enumerate((cm_rig.KESTREL, cm_rig.HARBOUR), 1))
    assert [(r.subject, r.relation, r.object) for r in first.injected] == [FALCON]
    assert [(r.subject, r.relation, r.object) for r in second.injected] == [CLOSES]


# ---------------------------------------------------------------- P2, P3

def nearer_to_the_heart(store):
    """The index over the store's rows, filled as the idle cycle fills it."""
    import asyncio

    from backend.kb.semantic_index import SemanticIndex, index_pending

    class Embeds:
        async def get_embedding(self, text):
            return toy_embed(text)
    index = SemanticIndex(store)
    asyncio.run(index_pending(index, Embeds(), limit=100))
    return index


def test_p2_own_answers_nearer_in_the_index_take_no_place(tmp_path, monkeypatch):
    omit(monkeypatch)
    monkeypatch.setenv("NEXUS_SEMANTIC_SLOTS", "3")
    crowd = [("cardiac heart qt", "is", f"arrhythmia {n}", 0.9, 1, OWN, 0) for n in range(8)]
    store = store_of(tmp_path, [*crowd, ("qtc interval", "shortened_by", "exercise", 0.9, 1, STATED, 0)])
    index, question = nearer_to_the_heart(store), "zzzz ecg?"
    nearest = [store.get_by_id(i).source for i, _sim in index.search(toy_embed(question), k=3)]
    assert nearest == [OWN] * 3, "non-vacuity: the three nearest rows are the model's own answers"
    hits = asked(store, question, semantic=index, query_embedding=toy_embed(question))
    assert told(hits) == [("qtc interval", "shortened_by", "exercise")]


TEA = [("tea", "improves", "focus", 0.8, 2, OUTSIDE, 0), ("tea", "raises", "focus", 0.8, 2, OUTSIDE, 0)]


def a_trail(tmp_path):
    """The trails of a store that holds `TEA`: what `improves` a thing and what `raises` it are one worn path."""
    from backend.kb.trails import TrailStore
    trails = TrailStore(tmp_path / "kb.db")
    trails.conn.execute("INSERT INTO relation_trails (rel_a, rel_b, event_count, recurrence_count, last_counted_at, first_seen_ts, "
                        "last_seen_ts) VALUES ('improves', 'raises', 3, 2, 1.0, 1.0, 1.0)")
    trails.conn.commit()
    assert trails.active_map() == {"improves": {"raises"}, "raises": {"improves"}}, "non-vacuity: the trail is open"
    return trails


def test_p3_own_answers_among_a_trails_siblings_take_no_place(tmp_path, monkeypatch):
    omit(monkeypatch)
    monkeypatch.setenv("NEXUS_TRAIL_SLOTS", "3")
    crowd = [("beetroot", "raises", f"appetite {n}", 0.9, 1, OWN, 0) for n in range(8)]
    store = store_of(tmp_path, [*crowd, ("beetroot", "improves", "endurance", 0.9, 1, STATED, 0),
                                ("beetroot", "raises", "nitric oxide", 0.8, 2, OUTSIDE, 0), *TEA])
    hits = asked(store, "what helps endurance?", trails=a_trail(tmp_path))
    assert told(hits) == [("beetroot", "improves", "endurance"), ("beetroot", "raises", "nitric oxide")]


# ---------------------------------------------------------------- P4, P6

def test_p4_rows_that_have_faded_under_the_floor_do_not_stand_before_a_fresh_one(tmp_path, monkeypatch):
    monkeypatch.setenv(injection.FLOOR_SETTING, "0.01")
    faded = [("kestrel", "seen_at", f"site {n:03d}", 0.95, 2, OUTSIDE, 200) for n in range(100)]
    hits = asked(store_of(tmp_path, [*faded, (*FALCON, 0.80, 2, OUTSIDE, 0)]), cm_rig.KESTREL)
    assert told(hits) == [FALCON] and hits.withheld == {"under_floor": 100, "unconfirmed": 0}


def test_p6_the_cut_goes_by_what_a_row_is_worth_now_where_rows_are_left_out(tmp_path, monkeypatch):
    omit(monkeypatch)
    store = store_of(tmp_path, [("engine", "has_part", f"part {n:02d}", 0.95, 1, STATED, 60 - n) for n in range(60)])
    hits = asked(store, "which power engine?")                               # two words, so forty places each
    assert told(hits) == [("engine", "has_part", f"part {n:02d}") for n in range(59, 39, -1)], "the newest first"


# ---------------------------------------------------------------- P5

# Written out here, not read from the code: the classes, what each loses a day, and which are the model's own answers.
CLAIM = lambda t: t.relation not in ("co_activated", "recurring_query_term")                               # noqa: E731
A_DAY = {STATED: 0.001, OUTSIDE: 0.005, "conceptnet": 0.005, "offline_fixture": 0.010, "procedural_promotion": 0.020,
         "hippocampus_consolidation": 0.035, OWN: 0.050}
SETTINGS = [{"render": "omit"}, {"floor": 0.05}, {"render": "omit", "floor": 0.05}, {"render": "omit", "floor": 0.5}, {"render": "association", "floor": 0.05}]
ASKED = {"alder?": ("alder",), "alder and birch?": ("alder", "birch"), "alder, birch and cedar near the wood?": (
    "alder", "birch", "cedar", "near", "wood"), "zzzz?": ("zzzz",)}
# Every source at five ages, on one word, on another, and on both; words asked before; and an answer that said an association again.
POPULATION = [(s, "co_activated" if source == "hippocampus_consolidation" else "is", f"{o} {source} {age}", 0.9, 1 + age % 3, source, age)
              for source in A_DAY for age in (0, 5, 16, 100, 250)
              for s, o in (("alder", "tree"), ("birch", "tree"), ("the alder", "birch copse"), ("cedar", "chest"))]
POPULATION += [("procedural", "recurring_query_term", f"alder {n}", 0.7, 2, "procedural_promotion", 0) for n in range(3)]
POPULATION += [("alder", "co_activated", f"said {n}", 0.7, 2, OWN, 0) for n in range(2)]          # an answer that repeated the words of one


def write(rows):
    """A seeder for the rig's session."""
    def seeder(kb, base):
        store = store_of(kb.parent, rows, now=base)
        last = max(t.id for t in store.all())
        store.close()
        return last
    return seeder


def session(root, rows):
    return cl_rig.session(root, stub=cm_rig.Stub(), seeder=write(rows))


def outcome(live, claim: int, direction: str) -> None:
    said = live.client.post("/outcome/confirm", headers=live.bearer, json={
        "event_type": "review", "decision": "checked", "direction": direction, "references": {"belief_ids": [claim]},
        "magnitude": 0.0, "confirmed": True})
    assert said.status_code == 200, said.text


def expected(rows, words, confirmed: set, now: float, render: str = "claim", floor: float = 0.0) -> dict:
    """What a setting leaves out of these rows, counted here: each live row that holds a word, once, by the first reason."""
    counts = {"under_floor": 0, "unconfirmed": 0}
    for t in rows:
        if t.archived or not any(w in t.subject.lower() or w in t.object.lower() for w in words):
            continue
        worth = max(0.0, t.weight - A_DAY[t.source] * max(0.0, (now - t.last_fired) / DAY))
        if worth < floor:
            counts["under_floor"] += 1
        elif render == "omit" and t.source == OWN and t.id not in confirmed:
            counts["unconfirmed"] += 1
    return counts


def test_p5_what_is_left_out_is_counted_whole_and_once(tmp_path, monkeypatch):
    with session(tmp_path, POPULATION) as live:
        store = live.services.store
        own = [t.id for t in store.all() if t.source == OWN and CLAIM(t) and "alder" in t.subject]
        confirmed, refuted, gone = set(own[:2]), own[2], own[3]
        for claim in (*confirmed, refuted):
            outcome(live, claim, "confirming")
        outcome(live, refuted, "contradicting")
        store.archive_ids([gone], reason="asked to")
        seen = set()
        for settings in SETTINGS:
            monkeypatch.setenv(injection.RENDER_SETTING, settings.get("render", "claim"))
            monkeypatch.setenv(injection.FLOOR_SETTING, str(settings.get("floor", 0)))
            for question, words in ASKED.items():
                hits = live.services.retriever.retrieve(question)
                want = expected(store.all(), words, confirmed, RIG_CLOCK_BASE, **settings)
                assert hits.withheld == want, (settings, question)
                seen.add((settings.get("render"), settings.get("floor"), *want.values()))
    print(f"\nP5: {len(seen)} settings and counts, among them {sorted(seen, key=str)[:4]}")
    assert len({counts[2:] for counts in seen}) >= 8, "non-vacuity: the counts differ"


def test_p5_the_record_says_how_many_and_of_what(tmp_path, monkeypatch):
    omit(monkeypatch)
    with cm_rig.session(tmp_path) as live:
        records = [live.services.lineage.get(cm_rig.turn(live, n, q)[1]) for n, q in enumerate((cm_rig.KESTREL, cm_rig.HEART), 1)]
    assert [r.context["withheld"] for r in records] == [{"under_floor": 0, "unconfirmed": 100}, {"under_floor": 0, "unconfirmed": 0}]
    assert [r.context["withheld_of"] for r in records] == ["matches", "matches"]


# ---------------------------------------------------------------- P7

THE_WORDS = ("SELECT * FROM triples WHERE archived = 0 AND (LOWER(subject) LIKE ? OR LOWER(object) LIKE ?) "
             "ORDER BY tier ASC, weight DESC, id ASC LIMIT ?")
AS_IT_WAS = [THE_WORDS] * 3 + ["SELECT level FROM turn_levels"]


def statements(call) -> list:
    """Every statement a store is given while `call` runs, its spaces made one (the store interface's own hook)."""
    from backend.store import add_trace, remove_trace
    given = []

    def note(sql, *_more):
        given.append(" ".join(str(sql).split()))
    add_trace(note)
    try:
        call()
    finally:
        remove_trace(note)
    return given


def test_p7_with_nothing_left_out_a_retrieval_makes_the_statements_it_made(tmp_path, monkeypatch):
    store = store_of(tmp_path, [("engine", "has_part", "wheel", 0.9, 1, STATED, 0), ("engine", "has_part", "belt", 0.9, 1, OWN, 0)])
    retriever = TripleRetriever(store)
    assert statements(lambda: retriever.retrieve("which power engine?")) == AS_IT_WAS
    omit(monkeypatch)
    assert statements(lambda: retriever.retrieve("which power engine?")) != AS_IT_WAS, "non-vacuity: a rule asks otherwise"


# ---------------------------------------------------------------- P8, P9

def test_p8_with_everything_left_out_the_result_says_so(tmp_path, monkeypatch):
    omit(monkeypatch)
    only_own = [("engine", "has_part", f"part {n}", 0.9, 1, OWN, 0) for n in range(14)]
    with session(tmp_path, only_own) as live:
        hits = live.services.retriever.retrieve("which engine?")
        assert list(hits) == [] and hits.withheld == {"under_floor": 0, "unconfirmed": 14}
        turned, lineage_id = cm_rig.turn(live, 1, "which engine?")
        context = live.services.lineage.get(lineage_id).context
        assert turned.injected == () and context["withheld"]["unconfirmed"] == 14
        assert live.services.retriever.retrieve("zzzz?").withheld == {"under_floor": 0, "unconfirmed": 0}, "an empty store is another thing"


def test_p8_where_nothing_was_searched_no_number_is_given(monkeypatch):
    """A turn with no retriever, as a harness runs one: its record names the setting and gives no count, and not a zero."""
    from backend.loop.agentic_loop import assemble_context
    omit(monkeypatch)
    context = assemble_context("which engine?", retriever=None, hippocampus=None).injection
    assert context == {"self_extraction": "omit", "withheld": None, "withheld_of": "matches"}


@pytest.mark.parametrize("question", ["Who are you?", "What is it?", "What was 2026?"])
def test_p8_a_question_with_no_word_to_search_by_has_no_count(tmp_path, monkeypatch, question):
    omit(monkeypatch)
    with session(tmp_path, [("engine", "has_part", "belt", 0.9, 1, OWN, 0)]) as live:
        assert getattr(live.services.retriever.retrieve(question), "withheld", None) is None
        assert live.services.lineage.get(cm_rig.turn(live, 1, question)[1]).context["withheld"] is None


def test_p9_a_claim_somebody_confirmed_is_found_behind_a_hundred_that_nobody_did(tmp_path, monkeypatch):
    crowd = [("kestrel", "has_part", f"part {n:03d}", 0.95, 1, OWN, 0) for n in range(100)]
    with session(tmp_path, [*crowd, ("kestrel", "hovers_over", "fields", 0.6, 2, OWN, 0), ("kestrel", "eats", "gravel", 0.6, 2, OWN, 0)]) as live:
        mine = {t.object: t.id for t in live.services.store.all()}
        outcome(live, mine["fields"], "confirming")
        outcome(live, mine["gravel"], "confirming")
        outcome(live, mine["gravel"], "contradicting")
        omit(monkeypatch)
        hits = live.services.retriever.retrieve(cm_rig.KESTREL)
        assert told(hits) == [("kestrel", "hovers_over", "fields")] and hits.withheld["unconfirmed"] == 101


# ---------------------------------------------------------------- P10

def its_word(n: int) -> str:
    return "part" + "abcdefghij"[n // 10] + "abcdefghij"[n % 10]


def test_p10_a_fact_the_question_names_is_given_among_eighty_of_its_subject(tmp_path, monkeypatch):
    omit(monkeypatch)
    store = store_of(tmp_path, [("engine", "has_part", f"{its_word(n)} made of steel", 0.95, 1, STATED, 80 - n) for n in range(80)])
    missed = [its_word(n) for n in range(80) if not any(its_word(n) in o for _s, _r, o in told(asked(store, f"what is {its_word(n)} of the engine?")))]
    assert missed == []
    newest = told(asked(store, "what do we know of the engine?"))
    assert [o for _s, _r, o in newest] == [f"{its_word(n)} made of steel" for n in range(79, 59, -1)], "and unnamed, the newest"


def test_p10_through_a_turn(tmp_path, monkeypatch):
    omit(monkeypatch)
    facts = [("NEXUS", "has_part", f"module {n:03d}", 0.95, 1, STATED, 100 - n) for n in range(100)]
    facts[40] = ("NEXUS", "runs_on", "a GPU with 12 GB", 0.95, 1, STATED, 60)
    with session(tmp_path, facts) as live:
        turned, _lineage_id = cm_rig.turn(live, 1, "Which GPU does NEXUS run on?")
    assert len(turned.injected) == 20 and any(r.object == "a GPU with 12 GB" for r in turned.injected)


def test_p10_in_a_long_question_a_word_that_few_rows_hold_has_them_given(tmp_path, monkeypatch):
    omit(monkeypatch)
    diary = [(("nexus", "machine", "memory", "engine", "graph", "record", "seal")[n % 7], "note", f"entry {n}", 0.95, 1, STATED, 140 - n) for n in range(140)]
    card = [("graphics card", "has", "12 gigabytes of memory", 0.95, 1, STATED, 200), ("graphics card", "is", "an rtx 3060", 0.95, 1, STATED, 160),
            ("graphics card", "bought_in", "march", 0.95, 1, STATED, 150)]
    store = store_of(tmp_path, [*card, *diary])
    for question in ("How much memory does the graphics card of the nexus machine have?",
                     "Did the engine, the graph, the record or the seal of the nexus machine name a graphics thing?"):
        hits = asked(store, question)
        assert len(hits) == PLACES and [t for t in told(hits) if t[0] == "graphics card"] == [
            ("graphics card", "bought_in", "march"), ("graphics card", "is_a", "an rtx 3060"), ("graphics card", "has", "12 gigabytes of memory")], question


# ---------------------------------------------------------------- P11

SCALE = {STATED: 1.0, OUTSIDE: 1.0, "conceptnet": 1.0, "offline_fixture": 0.95, "procedural_promotion": 0.85,
         "hippocampus_consolidation": 0.75, OWN: 0.65}
WOOD = ("alder", "birch", "cedar", "elder", "hazel", "larch", "maple", "rowan", "willow")
NOWHERE = ("poplar", "walnut")            # asked for, and no row holds them
PLACES, APART = 20, 4


NEAR = ("basalt", "granite", "quartz")     # what the index alone finds: no question here holds one of them
SLOTS = 3


def told_by_the_account(rows, words, near, moved: dict, now: float, confirmed: set, render: str, floor: float, below: bool) -> tuple:
    """(the ids given, in order; what is left out, by reason), worked out here from every row, one at a time. `near`: the ids
    the index names, the nearest first."""
    found, apart, out = [], [], {"above": 0, "under_floor": 0, "unconfirmed": 0}
    indexed = {}
    for t in rows:
        held = [w for w in words if w in t.subject.lower() or w in t.object.lower()]
        if t.archived or not (held or t.id in near):
            continue
        worth = max(0.0, t.weight - A_DAY[t.source] * max(0.0, (now - t.last_fired) / DAY))
        why = ("above" if below and not CLAIM(t) else "under_floor" if worth < floor
               else "unconfirmed" if render == "omit" and t.source == OWN and t.id not in confirmed else None)
        if why:
            out[why] += bool(held)
            continue
        at = (t.tier, -round(min(1.0, max(0.0, worth * SCALE[t.source] + moved.get(t.id, 0.0))), 6), t.id)
        stated = CLAIM(t) and (t.source != OWN or t.id in confirmed)
        into, one = (apart, at) if t.relation == "co_activated" else (found, (at, held if stated else []))      # what nobody stated has no turn
        if held:
            into.append(one)
        else:
            indexed[t.id] = into, one
    for i in [i for i in near if i in indexed][:SLOTS]:
        into, one = indexed[i]
        into.append(one)
    found.sort(), apart.sort()
    if len(found) < PLACES - APART:
        return [at[2] for at in [at for at, _held in found] + apart[:APART]], out
    turns, dealt = sorted(([at for at, held in found if w in held] for w in words), key=len), []
    while len(dealt) < PLACES and any(set(ats) - set(dealt) for ats in turns):
        for ats in turns:                                   # each word in turn, the one that fewest of them hold first
            dealt += [at for at in ats if at not in dealt][:1] if len(dealt) < PLACES else []
    no_turn = [at for at, held in found if not held]
    return [at[2] for at in sorted(dealt + no_turn[:PLACES - len(dealt)])], out


class Near:
    """An index that names the same rows to every question."""

    def __init__(self, store, ids):
        self.store, self.ids = store, ids

    def search(self, _embedding, k, exclude_relations=(), why=None):
        shown = [t for t in map(self.store.get_by_id, self.ids) if not t.archived and t.relation not in exclude_relations and why(t) is None]
        return [(t.id, 0.9 - n / 1000) for n, t in enumerate(shown)][:k]


def at_random(rnd, root) -> list:
    """Rows of every class on nine woods, most of them on two, so that the places are too few."""
    crowd = rnd.sample(WOOD, 2)
    names = [(rnd.choice(crowd) if rnd.random() < 0.6 else rnd.choice(WOOD), rnd.choice(WOOD)) for _ in range(140)]
    names += [(rnd.choice(NEAR), "stone") for _ in range(16)]
    return [(subject, "co_activated" if source == "hippocampus_consolidation" else "recurring_query_term" if source == "procedural_promotion" else "is",
             f"{other} number {n}", rnd.choice([0.5, 0.7, 0.8, 0.95]), rnd.choice([0, 1, 1, 2, 2, 3]), source, rnd.choice([0, 1, 3, 9, 30, 120]))
            for n, (subject, other) in enumerate(names) for source in [rnd.choice([*A_DAY, OWN, OWN, OWN, STATED])]]


@pytest.mark.parametrize("seed", range(4))
def test_p11_a_retrieval_is_what_an_account_of_it_says(tmp_path, monkeypatch, seed):
    rnd = random.Random(seed)
    store = store_of(tmp_path, at_random(rnd, tmp_path))
    rows = store.all()
    own = [t.id for t in rows if t.source == OWN and CLAIM(t)]
    confirmed, moved = set(rnd.sample(own, 9)), {t.id: rnd.choice([-0.2, -0.05, 0.05, 0.2]) for t in rnd.sample(rows, 90)}
    store.archive_ids(rnd.sample([t.id for t in rows], 6), reason="asked to")
    monkeypatch.setattr(store, "adjustments", lambda: moved)
    monkeypatch.setattr("backend.learn.labels.confirmed_answers", lambda conn: confirmed)
    monkeypatch.setenv("NEXUS_SEMANTIC_SLOTS", str(SLOTS))
    near = [t.id for t in rows if t.subject in NEAR]
    rnd.shuffle(near)
    retriever, seen, cut, by_index = TripleRetriever(store, semantic=Near(store, near)), 0, 0, 0
    for below in (False, True):
        monkeypatch.setattr(retriever, "below", lambda carried, below=below: below)
        for settings in SETTINGS:
            monkeypatch.setenv(injection.RENDER_SETTING, settings.get("render", "claim"))
            monkeypatch.setenv(injection.FLOOR_SETTING, str(settings.get("floor", 0)))
            for n in (1, 2, 3, 5, 8):
                words = rnd.sample(WOOD + NOWHERE, n)
                with RigClock(base=RIG_CLOCK_BASE + 60.0).installed():
                    hits = retriever.retrieve(" ".join(words) + "?", query_embedding=[1.0])
                given, out = told_by_the_account(store.all(), words, near, moved, RIG_CLOCK_BASE + 60.0, confirmed,
                                                 settings.get("render", "claim"), settings.get("floor", 0.0), below)
                assert [rt.triple.id for rt in hits] == given, (seed, below, settings, words)
                assert (hits.held_back, hits.withheld) == (out.pop("above"), out), (seed, below, settings, words)
                seen, cut, by_index = seen + 1, cut + (len(given) == PLACES), by_index + (len(given) == PLACES and bool(set(near) & set(given)))
    print(f"\nP11 seed {seed}: {seen} retrievals, {cut} of them with more rows than places, {by_index} of those with a row the index alone found")
    assert cut >= 10 and by_index, "non-vacuity: the places were too few"


# ---------------------------------------------------------------- P12

def test_p12_the_floor_holds_in_the_index_and_among_a_trails_siblings(tmp_path, monkeypatch):
    monkeypatch.setenv(injection.FLOOR_SETTING, "0.05")
    monkeypatch.setenv("NEXUS_SEMANTIC_SLOTS", "2")
    monkeypatch.setenv("NEXUS_TRAIL_SLOTS", "2")
    faded = [("cardiac heart qt", "is", f"arrhythmia {n}", 0.9, 1, OUTSIDE, 200) for n in range(4)]
    faded += [("beetroot", "raises", f"appetite {n}", 0.9, 1, OUTSIDE, 200) for n in range(4)]
    store = store_of(tmp_path, [*faded, ("qtc interval", "shortened_by", "exercise", 0.9, 1, STATED, 0),
                                ("beetroot", "improves", "endurance", 0.9, 1, STATED, 0), ("beetroot", "raises", "nitric oxide", 0.8, 2, OUTSIDE, 0), *TEA])
    hits = asked(store, "endurance and ecg?", semantic=nearer_to_the_heart(store), trails=a_trail(tmp_path), query_embedding=toy_embed("ecg?"))
    assert set(told(hits)) == {("beetroot", "improves", "endurance"), ("beetroot", "raises", "nitric oxide"), ("qtc interval", "shortened_by", "exercise")}


FORTY = [("engine", "has_part", f"{its_word(n)} made of steel", 0.95, 1, STATED, 80 - n) for n in range(40, 80)]


@pytest.mark.parametrize("channel", ["the index", "a trail"])
@pytest.mark.parametrize("age, given", [pytest.param(0, 1, marks=pytest.mark.xfail(
    strict=True, reason="ring-fenced in CM-1 (BACKLOG CM-B8): with a channel on, what it alone found takes no place that a word fills")), (90, 0)])
def test_p12_what_a_channel_alone_found_is_given_a_place_where_it_stands_among_the_first(tmp_path, monkeypatch, channel, age, given):
    monkeypatch.setenv(injection.FLOOR_SETTING, "0.01")
    monkeypatch.setenv("NEXUS_SEMANTIC_SLOTS", "1")
    monkeypatch.setenv("NEXUS_TRAIL_SLOTS", "1")
    row = ("engine", "improves", "steel", 0.95, 1, STATED, 1), ("engine", "raises", "nitric oxide", 0.95, 1, STATED, age)
    alone = ("qtc interval", "shortened_by", "exercise", 0.95, 1, STATED, age)
    store = store_of(tmp_path, [*FORTY, *([alone] if channel == "the index" else [row[0], row[1], *TEA])])
    more = ({"semantic": nearer_to_the_heart(store), "query_embedding": toy_embed("ecg?")} if channel == "the index" else {"trails": a_trail(tmp_path)})
    hits = asked(store, "is the steel good for the ecg?", **more)
    its = [rt for rt in hits if rt.channel in ("semantic", "trail")]
    assert len(hits) == PLACES and len(its) == given and [told([rt])[0][:3] for rt in its] == [(alone if channel == "the index" else row[1])[:3]] * given
    ages = [80 - int("abcdefghij".index(o[4]) * 10 + "abcdefghij".index(o[5])) for s, r, o in told(hits) if r == "has_part"]
    assert ages == list(range(1, len(ages) + 1)), "and the place it took is the last one's"


def test_p12_ten_answers_near_the_question_take_no_place_from_what_was_stated(tmp_path, monkeypatch):
    monkeypatch.setenv(injection.FLOOR_SETTING, "0.01")
    monkeypatch.setenv("NEXUS_SEMANTIC_SLOTS", "10")
    store = store_of(tmp_path, [*FORTY, *(("cardiac heart qt", "is", f"arrhythmia {n}", 0.9, 3, OWN, 1) for n in range(10))])
    index = nearer_to_the_heart(store)
    assert [store.get_by_id(i).source for i, _sim in index.search(toy_embed("ecg?"), k=10)] == [OWN] * 10, "non-vacuity: the ten nearest rows"
    hits = asked(store, "is the engine good for the ecg?", semantic=index, query_embedding=toy_embed("ecg?"))
    assert [rt.triple.source for rt in hits] == [STATED] * PLACES


# ---------------------------------------------------------------- P13

@pytest.mark.parametrize("question", ["What was it?", "ecg?"])
def test_p13_an_own_answer_that_the_index_alone_found_is_shown_as_unconfirmed(tmp_path, monkeypatch, question):
    from backend.loop.agentic_loop import assemble_context
    monkeypatch.setenv(injection.RENDER_SETTING, "association")
    monkeypatch.setenv("NEXUS_SEMANTIC_SLOTS", "3")
    store = store_of(tmp_path, [("cardiac heart qt", "is", f"arrhythmia {n}", 0.9, 1, OWN, 0) for n in range(3)])
    context = assemble_context(question, TripleRetriever(store, semantic=nearer_to_the_heart(store)), query_embedding=toy_embed("ecg?"))
    assert len(context.injection["unconfirmed"]) == 3, "non-vacuity: the index found them"
    assert "UNCONFIRMED" in context.block and "KB CONTEXT" not in context.block, context.block[:300]


# ---------------------------------------------------------------- P14, P15

@pytest.mark.parametrize("render", ["claim", "association"])
def test_p14_answers_that_repeat_the_question_take_no_place_from_what_was_stated(tmp_path, monkeypatch, render):
    monkeypatch.setenv(injection.RENDER_SETTING, render)
    monkeypatch.setenv(injection.FLOOR_SETTING, "0.01")
    words = ("rattle", "valve", "stick", "gasket", "leak")
    echoes = [(word, "is", f"a guess {n}", 0.9, 3, OWN, 1) for word in words for n in range(10)]
    asked_before = [("procedural", "recurring_query_term", word, 0.7, 3, "procedural_promotion", 1) for word in words]
    store = store_of(tmp_path, [*echoes, *asked_before, *FORTY])
    question = "does the engine rattle when the valve stick or the gasket leak?"
    hits = asked(store, question)
    assert [rt.triple.source for rt in hits] == [STATED] * PLACES
    two = {t.id for t in store.all() if t.object == "a guess 7" and t.subject in ("valve", "leak")}
    monkeypatch.setattr("backend.learn.labels.confirmed_answers", lambda conn: two)                 # a person confirmed them
    hits = asked(store, question)
    assert len(two) == 2 and {rt.triple.id for rt in hits if rt.triple.source != STATED} == two, "and those are as good as stated"


def test_p15_a_words_best_rows_are_the_first_by_the_order_in_force(tmp_path, monkeypatch):
    class Learned:
        def usefulness(self, triples, now):
            return {t.id: -float(t.id) for t in triples}, {"retrieval": "v1"}                       # the oldest are the most useful
    omit(monkeypatch)
    monkeypatch.setenv("NEXUS_LEARNED_RANKING", "on")
    store = store_of(tmp_path, [(word, "has_part", f"part {n}", 0.95, 1, STATED, 60 - n) for word in ("alder", "birch") for n in range(30)])
    retriever = TripleRetriever(store)
    retriever.components = Learned()
    with RigClock(base=RIG_CLOCK_BASE + 60.0).installed():
        hits = retriever.retrieve("alder and birch?")
    assert hits.learned and sorted(told(hits)) == sorted((word, "has_part", f"part {n}") for word in ("alder", "birch") for n in range(10, 20)), (
        "of each word's best twenty, the ten that it puts first")


# ---------------------------------------------------------------- P16

@pytest.mark.parametrize("render, floor, behind", [("omit", 0, "each word asked before"), ("omit", 0.01, "each word asked before"),
                                                   ("claim", 0.01, "own answers"), ("association", 0.01, "own answers"), ("omit", 0, "own answers")])
def test_p16_the_fact_a_question_names_is_given_behind_what_has_no_turn(tmp_path, monkeypatch, render, floor, behind):
    monkeypatch.setenv(injection.RENDER_SETTING, render)
    monkeypatch.setenv(injection.FLOOR_SETTING, str(floor))
    question = "Does the graphics gpu inside the nexus machine draw power in training models?"
    words = extract_terms(question)
    fact = ("rtx 3060", "is", "gpu", 0.8, 2, OUTSIDE, 90)
    crowd = ([("nexus", "is", f"a guess {n}", 0.9, 1, OWN, 1) for n in range(60)] if behind == "own answers" else
             [("procedural", "recurring_query_term", word, 0.7, 1, "procedural_promotion", 1) for word in words])
    store = store_of(tmp_path, [fact, *crowd, *(("nexus", "note", f"stated {n}", 0.95, 1, STATED, n) for n in range(12))])
    assert len(words) == 8 and "gpu" in words, "non-vacuity"
    hits = asked(store, question)
    assert ("rtx 3060", "is_a", "gpu") in told(hits) and sum(rt.triple.source == STATED for rt in hits) == 12


# ---------------------------------------------------------------- the witnesses

def left_out_after_the_cut(self, terms, *, places, why, **_more):
    """The way it was, in the new search's place: the cut first, and then what the rule leaves out."""
    found = self.search_terms(terms, limit=places * 4)
    return Shown([t for t in found if why(t) is None], (tuple(t.id for t in found),),
                 {reason: [t.id for t in found if why(t) == reason] for reason in set(map(why, found)) - {None}})


@pytest.mark.parametrize("case", ["the crowds", "the count"])
def test_witness_a_search_that_leaves_out_after_the_cut_is_named(tmp_path, monkeypatch, case):
    monkeypatch.setattr(TripleStore, "search_shown", left_out_after_the_cut)
    with pytest.raises(AssertionError):
        if case == "the crowds":
            test_p1_neither_crowd_hides_the_row_that_answers_the_question(tmp_path, monkeypatch)
        else:
            test_p5_the_record_says_how_many_and_of_what(tmp_path, monkeypatch)
