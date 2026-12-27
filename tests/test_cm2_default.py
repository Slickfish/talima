"""CM-2 — what a question is answered from, as it ships (run/specs/CM-2.md).

  D1   a claim read out of the model's own answer, that nobody confirmed, is given no place: at what ships, on a new store and on
       one an earlier release filled; a value that is not understood is the default, and is said.
  D2   an association worth 0.00 is given no place, and takes none in the search. A claim worth as little still has its place.
  D3   the words of questions asked before are associations too: together the two hold at most a fifth of the places.
  D4   what is over that share takes no place in the search either.
  D5   the record names the rules and counts what each left out; with the three rollbacks it carries nothing new; and the
       interceptor's record says the same.
  D6   what ships names no other default: the image, the compose file, the bundle, MCP mode.
  D7   the change is told where people look, with the line that puts it back.
  D8   the retrieval harness says that a claim was withheld, and not that its rank cut it.
  D9   the unfreeze scripts do not lay to learning what the change of default did.
  AS   the mark by which a test holds an earlier release's memory.

Everything runs on both stores but what says otherwise. The rollbacks' own proof is the pins of earlier releases, which hold them
(tests/test_cm_base_pins.py and the rest of `memory_as_of("1.4.0")`).
"""
from __future__ import annotations

import ast
import re
import shutil
import sys
import time

import pytest

from backend.kb import injection
from backend.kb.schema import SUBSTRATE_RELATIONS
from tests import _as_of
from tests._tracked import REPO, tracked_backend
from tests.fixtures import cm_rig
from tests.fixtures.ce_rig import RIG_CLOCK_BASE
from tests.test_cm1_pool import CLOSES, FALCON, Near, asked, store_of, told

OWN, STATED, OUTSIDE = cm_rig.OWN, cm_rig.STATED, cm_rig.OUTSIDE
LEARNED, ASKED = "hippocampus_consolidation", "procedural_promotion"
RENDER, ZERO, WORDS = "NEXUS_SELF_EXTRACTION_RENDER", "NEXUS_ASSOCIATIONS_AT_ZERO", "NEXUS_ASKED_WORDS"
SHARE = 4                       # a fifth of a question's twenty places
ROLLBACKS = {RENDER: "claim", ZERO: "show", WORDS: "uncapped"}
MEMORY = (*ROLLBACKS, "NEXUS_INJECTION_MIN_WEIGHT")


@pytest.fixture(autouse=True)
def _as_shipped(tmp_path, monkeypatch):
    """No setting of the memory's is named: conftest took away what a `.env` holds, and this says so."""
    for name in MEMORY:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NEXUS_API_TOKEN", "cm2-token")
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "calibration.jsonl"))


def rows(turn) -> list:
    return [(r.subject, r.relation, r.object) for r in turn.injected]


def substrate(hits) -> list:
    return [rt for rt in hits if rt.triple.relation in SUBSTRATE_RELATIONS]


def stated(n: int, about: str = "caffeine") -> list:
    return [(about, "has_effect", f"effect {i:02d}", 0.95, 1, STATED, 0) for i in range(n)]


def learned(n: int, age: float = 0, word: str = "caffeine") -> list:
    return [(word, "co_activated", f"thing {age}-{i:02d}", 0.5, 2, LEARNED, age) for i in range(n)]


def words_asked(n: int, word: str = "caffeine") -> list:
    return [("procedural", "recurring_query_term", f"{word} {i:02d}", 0.7, 2, ASKED, 0) for i in range(n)]


# ---------------------------------------------------------------- D1

def test_d1_a_question_is_answered_from_what_was_stated(tmp_path):
    with cm_rig.session(tmp_path) as live:
        first, second = (cm_rig.turn(live, n, q)[0] for n, q in enumerate((cm_rig.KESTREL, cm_rig.HARBOUR), 1))
    assert rows(first) == [FALCON] and rows(second) == [CLOSES], "and neither of the two hundred answers of its own"


def test_d1_a_store_that_an_earlier_release_filled_changes_with_the_code(tmp_path):
    with cm_rig.session(tmp_path) as live:
        with _as_of.held("1.4.0"):
            before, _ = cm_rig.turn(live, 1, cm_rig.KESTREL)
        after, _ = cm_rig.turn(live, 2, cm_rig.KESTREL)
    assert {r.source for r in before.injected} == {OWN} and len(before.injected) == 20 and rows(after) == [FALCON]


def test_d1_no_name_is_told_that_only_its_own_answers_hold(tmp_path):
    """CM-B3. The graph of an instance that lived under 1.4.0 holds the words of its own answers, and lights them. A name stands
    beside its strength where a claim that may be given holds it."""
    stub = cm_rig.Stub()
    with cm_rig.session(tmp_path, stub=stub) as live:
        with _as_of.held("1.4.0"):
            cm_rig.turn(live, 1, cm_rig.KESTREL)
        def a_minute_later(n: int) -> None:                          # what lit a name rests half a second before it lights it again
            time.time.base += 60.0
            cm_rig.turn(live, n, cm_rig.KESTREL)
        for n in (2, 3):
            a_minute_later(n)
        part = next(t for t in live.services.store.all() if t.object == "part 007")
        assert live.client.post("/outcome/confirm", headers=live.bearer, json={
            "event_type": "review", "decision": "approved", "direction": "confirming", "references": {"belief_ids": [part.id]},
            "magnitude": 0.0, "confirmed": True}).status_code == 200
        a_minute_later(4)
    told = [set(told_names(request[0]["content"])) for request in stub.requests]
    assert {"kestrel", "part 000"} <= told[0], "the graph holds them, and as 1.4.0 they were told"
    assert told[1] | told[2] == {"kestrel", "small falcon"}
    assert told[3] == {"kestrel", "small falcon", "part 007"}, "and of the parts the one that a person confirmed"


@pytest.mark.parametrize("relation", ["co-activated", "co_activated", "recurring_query_term"])
def test_d1_what_its_own_answer_said_is_its_own_claim_in_an_associations_words_too(tmp_path, monkeypatch, relation):
    """The prompt shows the model such lines, and an answer can repeat one. Nothing that learning wrote says it."""
    store = store_of(tmp_path, [(*FALCON, 0.8, 1, OUTSIDE, 0), ("kestrel", relation, "ownghost", 0.9, 1, OWN, 0), *learned(1, word="kestrel")])
    hits = asked(store, cm_rig.KESTREL)
    assert [h.triple.object for h in hits] == [FALCON[2], "thing 0-00"] and hits.withheld["unconfirmed"] == 1
    assert store.surface_classes(["ownghost", "thing 0-00"], why=hits.rule.why) == {"thing 0-00": "consolidation"}
    monkeypatch.setenv(RENDER, "association")
    assert "ownghost" in [h.triple.object for h in asked(store, cm_rig.KESTREL)], "it stands among the associations there, as before (CL-0)"


def told_names(system: str) -> list:
    from backend.loop.prompt_render import CORTEX_HEADER
    section = system.split(CORTEX_HEADER + "\n", 1)
    return [line.split(" (act=")[0].strip() for line in section[1].split("\n\n", 1)[0].splitlines()] if len(section) == 2 else []


def test_d1_the_default_and_a_value_that_is_not_understood(monkeypatch):
    for raw, in_force, understood in ((None, "omit", True), ("", "omit", True), (" ", "omit", True), ("everything", "omit", False),
                                      ("claim", "claim", True), (" Association ", "association", True), ("OMIT", "omit", True)):
        monkeypatch.delenv(RENDER, raising=False) if raw is None else monkeypatch.setenv(RENDER, raw)
        said = injection.declaration()["self_extraction"]
        assert (injection.self_extraction_render(), said["in_force"], said["understood"]) == (in_force, in_force, understood), raw


@pytest.mark.parametrize("setting, key, default, rollback", [(ZERO, "associations_at_zero", "hide", "show"), (WORDS, "asked_words", "capped", "uncapped")])
def test_d1_each_new_rule_has_its_own_setting_and_says_how_it_was_read(monkeypatch, setting, key, default, rollback):
    for raw, in_force, understood in ((None, default, True), ("", default, True), ("yes", default, False), (rollback, rollback, True),
                                      (f" {rollback.upper()} ", rollback, True), (default, default, True)):
        monkeypatch.delenv(setting, raising=False) if raw is None else monkeypatch.setenv(setting, raw)
        said = injection.declaration()[key]
        assert (said["setting"], said["in_force"], said["understood"], said["values"]) == (setting, in_force, understood, [default, rollback]), raw


# ---------------------------------------------------------------- D2

def test_d2_an_association_worth_nothing_is_given_no_place(tmp_path, monkeypatch):
    faded = ("caffeine", "was_studied_in", "1903", 0.004, 2, OUTSIDE, 0)              # a claim as faint, which keeps its place
    store = store_of(tmp_path, [*stated(3), *learned(6, age=90), faded])
    hits = asked(store, "what does caffeine do?")
    assert substrate(hits) == [] and len(hits) == 4 and (faded[0], faded[1], faded[2]) in told(hits)
    assert hits.withheld["at_zero"] == 6
    monkeypatch.setenv("NEXUS_ASSOCIATIONS_AT_ZERO", "show")
    shown = asked(store, "what does caffeine do?")
    assert len(substrate(shown)) == SHARE and all(rt.score < 0.005 for rt in substrate(shown)), "as before, with its own rollback"
    assert "at_zero" not in shown.withheld


def test_d2_it_goes_by_what_the_console_prints(tmp_path):
    """`0.00` is what is under 0.005: an association just above it has its place, and is printed as 0.01."""
    from backend.kb.tiered_store import weight_now
    from tests.fixtures.ce_rig import RigClock
    from backend.kb.granularity import Granularity
    from backend.kb.tiered_store import TripleStore, decay_rate_for_source
    at = RIG_CLOCK_BASE + 60.0
    store = TripleStore(tmp_path / "kb.db")
    for name, worth in (("cocoa beans", 0.0049), ("tea leaves", 0.0051)):
        with RigClock(base=RIG_CLOCK_BASE - 2 * 86400.0).installed():
            lost = 1.0 - weight_now(1.0, RIG_CLOCK_BASE - 2 * 86400.0, decay_rate_for_source(LEARNED), at)
            store.add(subject="caffeine", relation="co_activated", object=name, weight=worth + lost, tier=2,
                      granularity=Granularity.TOPIC, source=LEARNED)
    assert [row[2] for row in told(asked(store, "caffeine"))] == ["tea leaves"]


def test_d2_it_takes_no_place_in_the_search(tmp_path, monkeypatch):
    """Eighty of them, stored higher than what was stated, fill the search as v1.4.0 cut it."""
    rows_ = [*[("caffeine", "co_activated", f"thing {i:02d}", 0.99, 1, LEARNED, 200) for i in range(90)], *stated(3)]
    store = store_of(tmp_path, rows_)
    assert len(asked(store, "what does caffeine do?")) == 3
    for name, value in _as_of.rollbacks("1.4.0").items():
        monkeypatch.setenv(name, value)
    assert substrate(asked(store, "what does caffeine do?")) != [], "the crowd is there to be left out"


# ---------------------------------------------------------------- D3, D4

def test_d3_words_asked_before_come_under_the_associations_share(tmp_path, monkeypatch):
    store = store_of(tmp_path, [*stated(3), *learned(10), *words_asked(10)])
    hits = asked(store, "what does caffeine do?")
    assert len(hits) == 3 + SHARE and len(substrate(hits)) == SHARE
    monkeypatch.setenv("NEXUS_ASKED_WORDS", "uncapped")
    before = asked(store, "what does caffeine do?")
    kinds = [rt.triple.relation for rt in substrate(before)]
    assert (kinds.count("recurring_query_term"), kinds.count("co_activated")) == (10, SHARE), "as before, with its own rollback"


def test_d3_nor_do_those_that_the_index_alone_found_go_over_it(tmp_path, monkeypatch):
    """With `NEXUS_SEMANTIC_INDEX_EXCLUDE` empty the index holds associations too, and what it finds joins what the words found."""
    monkeypatch.setenv("NEXUS_SEMANTIC_SLOTS", "12")
    far = words_asked(12, word="espresso")
    store = store_of(tmp_path, [*stated(3), *learned(2), *far])
    near = Near(store, [row.id for row in store.all() if row.object.startswith("espresso")])
    hits = asked(store, "what does caffeine do?", semantic=near, query_embedding=[0.0])
    assert len(substrate(hits)) == SHARE and len(hits) == 3 + SHARE
    monkeypatch.setenv(WORDS, "uncapped")
    assert len(substrate(asked(store, "what does caffeine do?", semantic=near, query_embedding=[0.0]))) == 12 + 2


def test_d3_none_where_the_claims_fill_the_places(tmp_path):
    store = store_of(tmp_path, [*stated(30), *learned(10), *words_asked(10)])
    assert substrate(asked(store, "what does caffeine do?")) == []


def test_d4_what_is_over_the_share_takes_no_place_from_a_claim(tmp_path):
    """Two hundred words asked before, each stored above what was stated, in the better tier."""
    crowd = [("procedural", "recurring_query_term", f"caffeine {i:03d}", 0.99, 0, ASKED, 0) for i in range(200)]
    store = store_of(tmp_path, [*crowd, *stated(12)])
    hits = asked(store, "what does caffeine do?")
    assert len(hits) == 12 + SHARE and [row for row in told(hits) if row[1] == "has_effect"] != [] and len(substrate(hits)) == SHARE


# ---------------------------------------------------------------- D5

def left_out_by_hand(rows_then, words, now: float) -> dict:
    """What a question with these words leaves out as shipped, told by reading every live row and asking nothing of the rule."""
    from backend.kb.tiered_store import classify, decay_rate_for_source, weight_now
    out = {"under_floor": 0, "at_zero": 0, "unconfirmed": 0}
    for row in rows_then:
        if row.archived or not any(w in f"{row.subject}\n{row.object}".lower() for w in words):
            continue
        worth = weight_now(row.weight, row.last_fired, decay_rate_for_source(row.source), now)
        if row.relation in SUBSTRATE_RELATIONS and worth < 0.005:
            out["at_zero"] += 1
        elif classify(row.source) == "extraction":
            out["unconfirmed"] += 1
    return out


def test_d5_the_record_names_the_rules_and_counts_what_each_left_out(tmp_path):
    with cm_rig.session(tmp_path) as live:
        before = live.services.store.all()              # the turn reads its own answer into the store after its search
        turn, lineage_id = cm_rig.turn(live, 1, cm_rig.CAFFEINE)
        record = live.services.lineage.get(lineage_id)
        by_hand = left_out_by_hand(before, ("caffeine", "help", "sleep", "recovery"), record.ts)
        assert live.services.lineage.verify_record(lineage_id)["record_intact"] is True
    context = record.context
    assert context["self_extraction"] == "omit" and context["associations"] == {"at_zero": "hide", "asked_words": "capped"}
    assert context["withheld"] == by_hand and by_hand["at_zero"] >= 4 and by_hand["unconfirmed"] >= 1 and context["withheld_of"] == "matches"
    kinds = [r.relation for r in turn.injected if r.relation in SUBSTRATE_RELATIONS]
    assert 0 < len(kinds) <= SHARE and turn.zero_prominence == 0


def test_d5_a_record_counts_no_claim_marked_above_its_level(tmp_path):
    """How many claims of a higher level hold a question's word is that level's: they are given to nobody, and so bring no record to it."""
    from backend.classification import SourceMarks
    from backend.kb.granularity import Granularity
    store = store_of(tmp_path, [("kestrel", "has_part", f"open {n}", 0.8, 1, OWN, 0) for n in range(2)])
    for level, n in (("SECRET", 3), ("OFFICIAL", 1)):
        for i in range(n):
            store.add(subject="kestrel", relation="has_part", object=f"{level.lower()} {i}", weight=0.8, tier=1, granularity=Granularity.TOPIC,
                      source=OWN, marks=SourceMarks(classification=level, route="test"))
    left = lambda **more: (lambda hits: (hits.withheld["unconfirmed"], hits.withheld_up_to))(asked(store, cm_rig.KESTREL, **more))    # noqa: E731
    assert [left(), left(carried="UNOFFICIAL"), left(carried="OFFICIAL")] == [(2, "not declared"), (2, "UNOFFICIAL"), (3, "OFFICIAL")]
    assert left(carried="SECRET") == (6, None), "nothing here is above it, so the count is whole and no level is named"
    store.add(subject=FALCON[0], relation=FALCON[1], object=FALCON[2], weight=0.8, tier=1, granularity=Granularity.TOPIC, source=OUTSIDE,
              marks=SourceMarks(classification="SECRET", route="test"))
    assert left() == (6, None), "a source at that level brings the count to it"
    store.add(subject="kestrel", relation="has_part", object="top secret 0", weight=0.8, tier=1, granularity=Granularity.TOPIC,
              source=OWN, marks=SourceMarks(classification="TOP SECRET", route="test"))
    assert left() == (6, "SECRET"), "and is named by it, and not by what was asked at"


def test_d5_the_record_names_the_level_that_its_count_goes_up_to(tmp_path):
    """A record can come to stand above it: a source is marked after the answer, or a name that was shown brings it there."""
    from backend.classification import SourceMarks
    from backend.kb.granularity import Granularity
    with cm_rig.session(tmp_path) as live:
        contexts = [live.services.lineage.get(cm_rig.turn(live, 1, cm_rig.KESTREL)[1]).context]
        live.services.store.add(subject="osprey", relation="is_a", object="fish hawk", weight=0.8, tier=1, granularity=Granularity.TOPIC, source=OUTSIDE,
                                marks=SourceMarks(classification="SECRET", route="test"))
        contexts.append(live.services.lineage.get(cm_rig.turn(live, 2, cm_rig.KESTREL)[1]).context)
    assert "withheld_up_to" not in contexts[0] and contexts[1]["withheld_up_to"] == "not declared"
    assert contexts[0]["withheld"]["unconfirmed"] == 100 and contexts[1]["withheld"]["unconfirmed"] == 101, "and what the first answer said"


def test_d5_a_count_over_every_level_is_no_flag_below_one():
    """What 1.4.0 counted under `omit` it counted over every level, and its record does not say of what."""
    from backend import traces
    flags = lambda context, higher: [f["flag"] for f in traces.flags_of([], 0.0, None, {}, None, context, higher=higher)]      # noqa: E731
    old, new = {"withheld": {"unconfirmed": 3}}, {"withheld": {"unconfirmed": 3}, "withheld_of": "matches"}
    assert flags(old, higher=False) == flags(new, higher=False) == flags(new, higher=True) == ["all_left_out"] and flags(old, higher=True) == []


@pytest.mark.parametrize("setting, value, says", [
    (RENDER, "claim", {"associations": {"at_zero": "hide", "asked_words": "capped"}}),
    (ZERO, "show", {"self_extraction": "omit", "associations": {"asked_words": "capped"}}),
    (WORDS, "uncapped", {"self_extraction": "omit", "associations": {"at_zero": "hide"}}),
])
def test_d5_each_rollback_takes_its_own_words_off_the_record(monkeypatch, setting, value, says):
    monkeypatch.setenv(setting, value)
    keys = injection.context_keys({"under_floor": 0, "at_zero": 0, "unconfirmed": 0}, frozenset())
    assert {k: v for k, v in keys.items() if k in ("self_extraction", "associations")} == says and "withheld" in keys


def test_d5_with_the_three_rollbacks_nothing_is_read_and_nothing_is_said(tmp_path, monkeypatch):
    for name, value in _as_of.rollbacks("1.4.0").items():
        monkeypatch.setenv(name, value)
    store = store_of(tmp_path, [*stated(3), *learned(3, age=90), *words_asked(6)])
    assert injection.rule(store) is None and injection.context_keys(None, frozenset()) == {}
    hits = asked(store, "what does caffeine do?")
    assert type(hits) is list and len(hits) == 12


# ---------------------------------------------------------------- D6



SHIPS = {"the image": ("deploy/Dockerfile", "docker-compose.yml", "deploy/cloud-init.yaml", "deploy/compose.identity-sim.yml"),
         "the bundle": ("backend/mcp/bundle/manifest.json", "backend/mcp/bundle/entry.py", "scripts/build_bundle.py"),
         "MCP mode": ("backend/mcp/__main__.py", "backend/mcp/mcp_server.py"),
         "the console": ("start.py", "backend/server.py")}


def named_in(texts: dict) -> list:
    """The files that name one of the memory's settings: in an environment block, an ENV line, a manifest or code."""
    return sorted({(path, name) for path, text in texts.items() for name in MEMORY if name in text})


@pytest.mark.parametrize("way", SHIPS)
def test_d6_no_way_of_running_it_names_another_default(way):
    """None names a setting of the memory's at all, so each takes the one the code has."""
    texts = {name: (REPO / name).read_text(encoding="utf-8") for name in SHIPS[way]}
    assert named_in(texts) == []
    assert named_in({**texts, "planted.yml": "environment:\n  NEXUS_ASKED_WORDS: uncapped\n"}) == [("planted.yml", WORDS)]


def readers_of(sources: dict) -> set:
    """The modules that hold the name of one of the memory's settings as a string of their own, and not in a comment or a docstring."""
    return {path for path, text in sources.items()
            if any(isinstance(node, ast.Constant) and node.value in MEMORY for node in ast.walk(ast.parse(text)))}


def test_d6_one_place_reads_the_settings():
    sources = {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked_backend()}
    assert readers_of(sources) == {"backend/kb/injection.py"}, "a second reader could hold a second default"
    planted = "import os\n\ndef shown():\n    return os.getenv('NEXUS_ASKED_WORDS', 'uncapped')\n"
    assert readers_of({**sources, "backend/planted.py": planted}) == {"backend/kb/injection.py", "backend/planted.py"}


def test_d6_through_mcp_a_client_is_given_what_was_stated(tmp_path):
    """The bundle is this server, frozen into one file: its entry is `backend/mcp/bundle/entry.py`."""
    from backend.kb.granularity import Granularity
    from backend.mcp.mcp_server import build_server
    from tests.test_mcp2_build import _call, _runtime
    rt = _runtime(tmp_path)
    for n in range(30):
        rt.services.store.add(subject="kestrel", relation="has_part", object=f"part {n:03d}", weight=0.9, tier=2,
                              granularity=Granularity.TOPIC, source=OWN)
    rt.services.store.add(subject="kestrel", relation="is_a", object="small falcon", weight=0.8, tier=2,
                          granularity=Granularity.TOPIC, source=OUTSIDE)
    server = build_server(rt, with_lifespan=False)
    said = _call(server, "nexus_retrieve", question=cm_rig.KESTREL)["block"]
    assert "small falcon" in said and "part 0" not in said
    with _as_of.held("1.4.0"):
        assert "part 0" in _call(server, "nexus_retrieve", question=cm_rig.KESTREL)["block"]


def test_d5_the_interceptors_record_says_the_same_and_tells_a_withheld_memory_from_an_empty_one(tmp_path, monkeypatch):
    """UI-B17's third part: its record had the block's hash, and not what was left out of it."""
    import json
    from backend.kb.granularity import Granularity
    from tests.test_w10c_interceptor import ANTHROPIC, Rig, ask, run

    async def exchanged(root, seeded):
        async with Rig(root, NEXUS_INTERCEPT_INJECT="on") as rig:
            for s, r, o, source in seeded:
                rig.inner._inject.services.store.add(subject=s, relation=r, object=o, weight=0.8, tier=2, granularity=Granularity.TOPIC,
                                                     source=source)
            body = json.dumps(ask(ANTHROPIC, stream=True, messages=[{"role": "user", "content": cm_rig.KESTREL}])).encode()
            assert (await rig.post(ANTHROPIC, body))[0] == 200
            return rig.records()[0], rig.stub.requests[0]["body"] == body
    monkeypatch.setenv("NEXUS_INTERCEPT_INJECT", "on")
    own = [("kestrel", "has_part", f"part {n}", OWN) for n in range(3)]
    both, _ = run(exchanged(tmp_path / "both", [*own, (*FALCON, OUTSIDE)]))
    assert len(both.injected) == 1 and both.context["withheld"]["unconfirmed"] == 3 and both.context["self_extraction"] == "omit"
    kept_out, untouched = run(exchanged(tmp_path / "own", own))
    empty, _ = run(exchanged(tmp_path / "none", []))
    assert untouched and not kept_out.injected
    assert kept_out.capture_notes["injection"] == ("injection: nothing was added; what memory holds on this was left out: "
                                                   "3 unconfirmed statements from earlier answers")
    assert empty.capture_notes["injection"] == "injection: retrieval found nothing; nothing was added"


@pytest.mark.parametrize("memory", ["as shipped", "1.4.0"])
def test_d5_no_exchange_carries_a_turns_word_on_a_forecast(tmp_path, monkeypatch, memory):
    """An exchange has a forecast at no level (CONTRACTS), and once some turn has carried a level a lower turn's record says why it has none."""
    import json
    from backend.classification import SourceMarks
    from backend.kb.granularity import Granularity
    from tests.test_w10c_interceptor import ANTHROPIC, Rig, ask, run

    async def exchanged():
        async with Rig(tmp_path, NEXUS_INTERCEPT_INJECT="on") as rig:
            for (s, r, o), level in ((FALCON, "SECRET"), (CLOSES, None)):
                rig.inner._inject.services.store.add(
                    subject=s, relation=r, object=o, weight=0.9, tier=1, granularity=Granularity.TOPIC, source=OUTSIDE,
                    marks=SourceMarks(classification=level, route="test") if level else None)
            for question in (cm_rig.KESTREL, cm_rig.HARBOUR):
                body = json.dumps(ask(ANTHROPIC, stream=True, messages=[{"role": "user", "content": question}])).encode()
                assert (await rig.post(ANTHROPIC, body))[0] == 200
            return {len(r.injected) and r.classification: r for r in rig.records()}
    monkeypatch.setenv("NEXUS_INTERCEPT_INJECT", "on")
    for name, value in (_as_of.rollbacks("1.4.0") if memory == "1.4.0" else {}).items():
        monkeypatch.setenv(name, value)
    records = run(exchanged())
    assert set(records) == {"SECRET", None}, "the second is below the first"
    held = [set(r.context) for r in records.values()]
    assert not any("forecast_withheld" in keys for keys in held)
    if memory == "1.4.0":
        assert held == [{"render", "hash", "activation"}] * 2


# ---------------------------------------------------------------- D7

PLACES = (".env.example", "docs/CONTRACTS.md", "README.md", "docs/OPERATOR_RUNBOOK.md", "CHANGELOG.md")


def untold(texts: dict) -> list:
    """The places that do not name each setting with the value that puts the older behaviour back."""
    return [(place, f"{name}={value}") for place, text in texts.items() for name, value in ROLLBACKS.items()
            if f"{name}={value}" not in text]


def test_d7_each_rollback_is_told_where_people_look():
    texts = {place: (REPO / place).read_text(encoding="utf-8") for place in PLACES}
    assert untold(texts) == []
    without = {**texts, "README.md": texts["README.md"].replace(f"{RENDER}=claim", f"{RENDER}=...")}
    assert untold(without) == [("README.md", f"{RENDER}=claim")]


def test_d7_the_example_file_sets_what_ships():
    lines = [line.strip() for line in (REPO / ".env.example").read_text(encoding="utf-8").splitlines()]
    assert {f"{RENDER}=omit", f"{ZERO}=hide", f"{WORDS}=capped"} <= set(lines)
    assert not [line for line in lines if line in {f"{n}={v}" for n, v in ROLLBACKS.items()}], "no rollback is switched on in it"


# ---------------------------------------------------------------- D8

def test_d8_the_harness_says_that_a_setting_withheld_the_claim():
    from scripts import measure_retrieval as harness

    class Index:
        def search(self, _qv, *, k, min_similarity=None):
            return [(1, 0.90), (2, 0.80), (3, 0.70)][:k]

        def surface_for(self, claim):
            return {1: "kestrel has_part part 1", 2: "kestrel is_a small falcon", 3: "kestrel is_a falcon of the fields"}[claim]
    ask = lambda expect, held: harness._diagnose(Index(), [0.0], expect, slots=10, threshold=0.3, n_rows=3,         # noqa: E731
                                                 left_out=lambda claim: "unconfirmed" if claim in held else None)
    assert (ask(["small falcon"], {2})["binding"], ask(["small falcon"], {2})["rank"]) == ("withheld", 2)
    one = harness._diagnose(Index(), [0.0], ["fields"], slots=1, threshold=0.3, n_rows=3, left_out=lambda claim: "unconfirmed" if claim < 3 else None)
    assert (one["binding"], one["rank"]) == ("rank", 3), "what is withheld takes no slot from it, and more slots would not help"
    assert ask(["falcon"], {2})["binding"] == "rank" and ask(["falcon"], {2})["rank"] == 3, "another row holds it, and may be given"
    assert ask(["falcon"], {2, 3})["binding"] == "withheld" and ask(["small falcon"], set())["binding"] == "rank"
    assert ask(["osprey"], {1, 2, 3})["binding"] == "not_indexed"


# ---------------------------------------------------------------- D9: what is compared across the change

def lived_through_the_change(tmp_path, monkeypatch):
    """Three turns as 1.4.0 gave them, three as it ships, all frozen; then two live ones."""
    with cm_rig.session(tmp_path) as live:
        for n, question in enumerate((cm_rig.KESTREL, cm_rig.HARBOUR, cm_rig.CAFFEINE), 1):
            with _as_of.held("1.4.0"):
                cm_rig.turn(live, n, question)
            cm_rig.turn(live, n + 3, question)
        monkeypatch.setenv("NEXUS_LEARNING", "live")
        for n in (7, 8):
            cm_rig.turn(live, n, cm_rig.KESTREL)
        live.services.store.conn.commit()
        (tmp_path / "stopped").mkdir()
        shutil.copyfile(tmp_path / "kb.db", tmp_path / "stopped" / "kb.db")          # the scripts refuse a store that is in use
    return tmp_path / "stopped" / "kb.db"


@pytest.mark.sqlite_only("the scripts are run on the SQLite file")
def test_d9_a_time_before_that_was_given_its_sources_in_two_ways_is_no_baseline(tmp_path, monkeypatch):
    """A fall in what a turn is shown is then the new default's, and the scripts would lay it to learning."""
    from tests import _proc
    db = lived_through_the_change(tmp_path, monkeypatch)
    run = lambda name: _proc.run([sys.executable, str(REPO / "scripts" / f"{name}.py"), "--db", str(db)], capture_output=True, text=True,   # noqa: E731
                                 encoding="utf-8", errors="replace", timeout=120, cwd=tmp_path).stdout
    decision, after = run("unfreeze_decision"), run("unfreeze_after")
    assert "the baseline was not drawn from memory in one way: 3 turn(s) under claim and 5 turn(s) under omit" in decision
    assert "stand level with another in tier and prominence, which is the order a search reads them in." in decision
    assert "What was shown and used does not compare: before, 3 turn(s) under claim and 3 turn(s) under omit; after, 2 turn(s) under omit" in after
    assert "claims shown fell" not in after
    import sqlite3
    with sqlite3.connect(db) as conn:
        kept = conn.execute("SELECT COUNT(*) FROM triples WHERE archived = 0 AND relation NOT IN (?, ?)", SUBSTRATE_RELATIONS).fetchone()[0]
    for said in (decision, after):
        may, held = re.search(r"of (\d+) live claims that a question may be given.*\. This store holds (\d+)\.", said).groups()
        assert int(may) < int(held) == kept


# ---------------------------------------------------------------- M2: the measurement, as run/specs/CM-2.md tells it

@pytest.mark.parametrize("crowded, before, now, stated", [
    (False, {"injected": 67, "zero": 35, "cited": 17, "own": 55, "extraction": 51}, {"injected": 16, "zero": 0, "cited": 5, "own": 4, "extraction": 0}, 12),
    (True, {"injected": 83, "zero": 7, "cited": 4, "own": 80}, {"injected": 13, "zero": 0, "cited": 3, "own": 7, "extraction": 0}, 3)], ids=["the CL rig", "a crowded store"])
def test_m2_what_the_change_leaves_out_and_that_nothing_stated_is(crowded, before, now, stated):
    from scripts import cl_loop_measure as measure
    then, ships = (measure.measure("frozen", settings, crowded=crowded) for _name, settings in (measure.BEFORE, measure.SHIPPED))
    of = lambda found, like: {key: found["totals"][key] for key in like}                                    # noqa: E731
    assert of(then, before) == before and of(ships, now) == now
    assert measure.lost(ships, then) == {"stated": stated, "lost": 0, "uncited": 0}


# ---------------------------------------------------------------- AS: the mark

@pytest.mark.memory_as_of("1.4.0")
def test_as_a_marked_test_runs_under_the_release_it_names(tmp_path):
    # the module's own fixture took the settings away after the mark had set them: it is asked for again here
    with _as_of.held("1.4.0"):
        assert injection.rule(store_of(tmp_path, stated(1))) is None and injection.self_extraction_render() == "claim"


def test_as_the_mark_gives_back_what_was_there(monkeypatch):
    import os
    monkeypatch.setenv(RENDER, "association")
    with _as_of.held("1.4.0"):
        assert {name: os.environ[name] for name in ROLLBACKS} == ROLLBACKS and ROLLBACKS.items() <= _as_of.AS_OF["1.4.0"].items()
    assert os.environ[RENDER] == "association" and ZERO not in os.environ and WORDS not in os.environ


def test_as_a_release_nobody_wrote_down_is_refused():
    with pytest.raises(ValueError, match="no such release"):
        _as_of.rollbacks("1.3.9")
