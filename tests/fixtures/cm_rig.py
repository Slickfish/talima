"""CM: a crowded store (run/specs/CM.md), on CL's rig (tests/fixtures/cl_rig.py: its clock, its session, its turn).

WHAT IT IS FOR. The settings this track touches change nothing that can be seen on a small, clean store. This one is made
so that each of them would show:
  two crowds    100 rows read out of earlier answers for the word `kestrel`, stored at 0.90 with one outside row behind them
                at 0.80, and 100 for the word `harbour`, stored at 0.97 with one row a person stated behind them at 0.95 in
                the same tier. The search cuts what a word finds to its share of 80, so with every row allowed neither of
                the two better rows is found: B-60's two cases.
  associations  seven for `caffeine` and `sleep`, five of them 60 days old and at prominence 0.00, and few claims beside
                them, so that four of the seven are given places and two of those four are worth nothing.
  asked words   seven rows made of the words of questions asked before (`recurring_query_term`), which no share cap holds.
  two channels  a row the words of a question cannot find and the semantic index can; and a sibling that only a relation
                trail reaches. Both channels are off unless a caller switches them on.
  a web search  one question whose search a person confirms, answered by `RESULTS`.

The store, the answers and the results are made up. Nothing here was read from an instance.
"""
from __future__ import annotations

from pathlib import Path

from tests import _as_of
from tests.fixtures import cl_rig
from tests.fixtures.ce_rig import RIG_CLOCK_BASE, RigClock

CROWD = 100
OWN, STATED, OUTSIDE = "extraction", "human_assertion", "wikidata"

# Every setting this track touches, at what v1.4.0 did. A rule this track adds has its rollback added here, with the rule:
# the pins are the base's bytes, and this is what gives them back.
V140 = {
    **_as_of.rollbacks("1.4.0"),
    "NEXUS_INJECTION_MIN_WEIGHT": "0",
}

# (subject, relation, object, weight, tier, source), by age (cl_rig.AGES).
SEED = {
    "old": [
        ("caffeine", "co_activated", "sleep", 0.5, 2, "hippocampus_consolidation"),
        ("caffeine", "co_activated", "tea", 0.5, 2, "hippocampus_consolidation"),
        ("recovery", "co_activated", "caffeine", 0.5, 2, "hippocampus_consolidation"),
        ("sleep", "co_activated", "recovery", 0.5, 2, "hippocampus_consolidation"),
        ("sleep", "co_activated", "stress", 0.5, 2, "hippocampus_consolidation"),
        ("caffeine", "is_a", "stimulant", 0.6, 2, OWN),
    ],
    "mid": [
        ("sleep", "co_activated", "evening", 0.5, 2, "hippocampus_consolidation"),
        ("caffeine", "co_activated", "focus", 0.5, 2, "hippocampus_consolidation"),
        *[("procedural", "recurring_query_term", word, 0.7, 2, "procedural_promotion")
          for word in ("caffeine", "sleep", "recovery", "caffeine pills", "sleep quality", "recovery week", "help")],
    ],
    "fresh": [
        *[("kestrel", "has_part", f"part {n:03d}", 0.90, 2, OWN) for n in range(CROWD)],
        ("kestrel", "is_a", "small falcon", 0.80, 2, OUTSIDE),
        *[("harbour", "has_berth", f"berth {n:03d}", 0.97, 1, OWN) for n in range(CROWD)],
        ("harbour", "closes_at", "nine in the evening", 0.95, 1, STATED),
        ("caffeine", "delays", "sleep", 0.95, 1, STATED),
        ("beetroot", "improves", "endurance", 0.95, 1, STATED),
        ("beetroot", "raises", "nitric oxide", 0.80, 2, OUTSIDE),       # only a trail from `improves` reaches it
        ("tea", "improves", "focus", 0.80, 2, OUTSIDE),
        ("tea", "raises", "focus", 0.80, 2, OUTSIDE),                   # what makes the two relations one trail
        ("qtc interval", "shortened_by", "exercise", 0.95, 1, STATED),  # no word of it is in the question it answers
    ],
}

KESTREL, HARBOUR, CAFFEINE = "what is the kestrel?", "when does the harbour close?", "does caffeine help sleep and recovery?"
HEART, LATEST = "what improves endurance and the heart?", "what is the latest on caffeine?"
QUESTIONS = (KESTREL, HARBOUR, CAFFEINE, HEART, LATEST, KESTREL)
SEARCHED = frozenset({LATEST})

ANSWERS = {
    KESTREL: ("The kestrel hovers over open fields.", [("kestrel", "hovers_over", "open fields")]),
    HARBOUR: ("The harbour closes in the evening.", [("harbour", "closes_in", "evening")]),
    CAFFEINE: ("Caffeine delays sleep, so an early cup is better.", [("caffeine", "delays", "sleep")]),
    HEART: ("Beetroot improves endurance.", [("beetroot", "improves", "endurance")]),
    LATEST: ("A new review says that caffeine late in the day delays sleep.", [("caffeine", "delays", "sleep onset")]),
}

RESULTS = [
    {"title": "Caffeine and sleep: a review", "url": "https://reviews.example.org/caffeine", "engine": "example",
     "content": "Caffeine taken within six hours of bedtime delays sleep."},
    {"title": "How much coffee is too much?", "url": "https://food.example.net/coffee", "engine": "example",
     "content": "Most adults keep under four cups a day."},
]


class Stub(cl_rig.Stub):
    """CL's stub on this rig's answers, with an embedder that can tell two concepts apart (tests/_toy_embed.py)."""

    def __init__(self):
        super().__init__(ANSWERS)

    async def get_embedding(self, text):
        from tests._toy_embed import toy_embed
        return toy_embed(text)


def seed(kb: Path, base: float = RIG_CLOCK_BASE) -> int:
    from backend.kb.granularity import Granularity
    from backend.kb.tiered_store import TripleStore
    last = 0
    for age, rows in SEED.items():
        with RigClock(base=base - cl_rig.AGES[age]).installed():
            store = TripleStore(kb)
            for s, r, o, w, t, src in rows:
                last = max(last, store.add(subject=s, relation=r, object=o, weight=w, tier=t,
                                           granularity=Granularity.TOPIC, source=src))
            store.close()
    return last


def session(root: Path, **more):
    return cl_rig.session(root, stub=more.pop("stub", None) or Stub(), seeder=seed, **more)


def answered_search(monkeypatch) -> list:
    """The search engine, answered from `RESULTS`; returns the list of the words it was asked."""
    from backend.tools import search
    asked = []

    async def fetch_json(url, params, **_more):
        asked.append(params["q"])
        return {"results": [dict(r) for r in RESULTS]}
    monkeypatch.setattr(search, "fetch_json", fetch_json)
    return asked


def switch_channels_on(live, monkeypatch, semantic: int = 5, trail: int = 5) -> None:
    """The semantic and the trail channel, five places each unless a caller says otherwise: the index filled by its own
    route, the trail as three co-citations on two days would have left it."""
    monkeypatch.setenv("NEXUS_SEMANTIC_SLOTS", str(semantic))
    monkeypatch.setenv("NEXUS_TRAIL_SLOTS", str(trail))
    filled = live.client.post("/kb/index/confirm", headers=live.bearer, json={"confirmed": True, "limit": 1000})
    assert filled.status_code == 200, filled.text
    conn = live.services.trails.conn
    conn.execute("INSERT INTO relation_trails (rel_a, rel_b, event_count, recurrence_count, last_counted_at, first_seen_ts, "
                 "last_seen_ts) VALUES (?, ?, 3, 2, ?, ?, ?)", ("improves", "raises", *[RIG_CLOCK_BASE - 7200.0] * 3))
    conn.commit()


def turn(live, n: int, question: str, *, names_the_words: bool = False) -> tuple:
    """One turn, its web search confirmed first where it is a question that has one. `names_the_words`: as 1.5.0's console
    asks for it, whose turn names the words to search for (`search`), changed or not."""
    if question not in SEARCHED:
        return cl_rig.turn(live, n, question)
    said = live.client.post("/search/confirm", headers=live.bearer, json={"query": question, "confirmed": True, **({"with_search": True} if names_the_words else {})})
    assert said.status_code == 200, said.text
    return cl_rig.turn(live, n, question, **({"search": question} if names_the_words else {}))


def given(turned) -> dict:
    """What a turn was given, by what kind of row it is: the counts that say whether the pin holds what it is for."""
    counts: dict = {}
    for row in turned.injected:
        kind = row.relation if row.relation in ("co_activated", "recurring_query_term") else row.evidence_class
        counts[kind] = counts.get(kind, 0) + 1
    counts["associations at 0.00"] = sum(row.relation == "co_activated" and row.prominence < 0.005 for row in turned.injected)
    return dict(sorted(counts.items()))
