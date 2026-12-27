"""UI-0 B4 (Amendment 14; run/specs/UI-0.md) — a view is bound to one level.

A GET over several records or claims refuses when they carry more than one level, "not declared" counting as its own,
and names the levels; `classification=` asks for one. What shows the association graph cannot be split, because
nothing records which turn a word came from: it is shown while every turn carried one level, and not at all after.

The guard is derived from the route table: every GET is driven on a store with three levels, each with words nothing
else holds, and none may answer with more than one level's.

    D1   no GET answers with two levels' words or record ids, whatever it is; planted routes that do are named
    D2   a list with no level asked for is refused, and the refusal names the levels and holds nothing else
    D3   asked for a level, a list holds that level's alone and names the others; a list that ignores it is named
    D4   what shows the association graph is refused, or says it withheld the names, while the turns carry several
    D5   where nothing is marked, every view is what it was, with its level beside it
    D6   the whole set is judged, never the page
    D7   an unknown level is refused by name, with the seven a view takes
    D8   the graph's level: a turn still running, a marked claim it is shown, one marked since, a failure, a restart
    D9   a claim's own marking hides it from a lower view of its recall; an association row goes with the graph's level
    D10  a pair of claims takes the higher marking of the two, and an act the level of what it was about
    D11  a turn's stream shows no graph while the turns carry several levels, and no card above its own level
    D12  MCP's recall and as-of are bound the same way
    D13  a credential of a marked record says its marking, asked for or not
    D14  below the highest level a turn has carried, the association graph brings a prompt no word and no pairing
    D15  the integrity check over the whole record is the one exception, and names its records by id alone
    D16  the deploy verifier reads an instance's records of every level, one level at a time
    D17  a cycle's status quotes nothing while the turns carry several levels, whatever a refusal or an error said
    D18  an answer that holds a marked level's words says the level, whoever asks and by whatever method
    D19  a turn that left no record counts for good: in a later prompt, in the views and after a restart
    D20  the documents state each of these contracts' version as the code has it
    D21  a source marked after an answer takes the answer's record with it, in every view; SQL and a plain reading agree
    D22  what an unmarked turn is told does not depend on which words turns above it put together, nor on which they used
    D23  what a build from before the markings wrote is at its sources' level once this build opens the store
    D24  rows that turns above it made take no place from an unmarked turn's own claims, in any of the three channels, and
         how the graph is lit is no offer to search and picks no model (what remains is listed in docs/CONTRACTS.md)
    D25  beside a name, a prompt says the class of a claim its turn may be shown, never of one marked above it
"""
from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import re
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi.routing import APIRoute

from backend import one_level
from backend.cortex.edges import SynapticEdge
from backend.kb.granularity import Granularity
from backend.loop.agentic_loop import run_turn
from backend.loop.state import NexusLoopState
from tests.fixtures import cl_rig
from tests.test_mcp2_build import _call, _mcp_env, _runtime  # noqa: F401 (_mcp_env is autouse: MCP's settings)

ND = "not declared"
#: Per level: words nothing else in the store holds, in the claim, the question and the answer alike.
WORDS = {ND: ("quillon", "lamp", "green"), "OFFICIAL": ("brastor", "gate", "steel"), "SECRET": ("vemplic", "mast", "copper")}
HELD = ["OFFICIAL", "SECRET", ND]                     # as a refusal names them: lowest first, nothing declared last
VALID = ["UNOFFICIAL", "OFFICIAL", "OFFICIAL: Sensitive", "PROTECTED", "SECRET", "TOP SECRET", ND]
LATER = "2099-01-01T00:00:00+00:00"

#: The lists: a GET over several records or claims, and the parameters it needs. Each takes `classification=`.
LISTS = {"/lineage/recent": {}, "/belief/{belief_id}/recall": {}, "/kb/as-of": {"date": LATER}, "/events/recent": {},
         "/kb/dedup/pending": {}, "/search/pending": {}, "/work-units/events": {}, "/belief/{belief_id}/provenance": {},
         "/lineage/search": {}, "/outcome/questions": {},
         "/work-units/ledger": {}}
#: What shows the association graph: refused whole, for nothing can split it.
GRAPH = ("/graph/snapshot", "/memory/column", "/curiosity/recent")
#: A status that carries a few such words: served, the words withheld by name. {path: (where, the key that says so)}
STATUS = {"/kairos/status": ("last_cycle", "curiosity_top"), "/kb/index/pending": (None, "sample_unindexed"),
          "/chain/status": ("latest_block.fingerprint", "top_hub_nodes"),
          "/kb/trails": (None, "structurally_unconfirmed"),
          "/cortex/stats": ("relation_trails", "structurally_unconfirmed")}


class Stub(cl_rig.Stub):
    """Answers with the words of the level the question names, and nothing of another's. `requests` is every call."""

    async def stream_chat(self, model, messages, num_ctx):
        self.requests.append([dict(m) for m in messages])
        words = next((w for w in WORDS.values() if w[0] in messages[-1]["content"]), None)
        # it cites the claim every level's turn is shown, so an act on each record is an act on that one claim
        yield f"The {words[0]} {words[1]} was {words[2]} at hobbern yard, at grid twelve." if words else "Nothing is held."


def _post(live, path: str, **body):
    resp = live.client.post(path, headers=live.bearer, json=body)
    assert resp.status_code == 200, (path, resp.text)
    return resp


def _get(live, path: str, **params):
    return live.client.get(path, headers=live.bearer, params=params)


def _claim(live, sentence: str, level: str = ND) -> int:
    marks = {} if level == ND else {"classification": level}
    return _post(live, "/kb/assert/confirm", sentence=sentence, confirmed=True, **marks).json()["beliefs"][0]["belief_id"]


def _chat(live, message: str, level: str = ND, **more):
    resp = _post(live, "/chat", message=message, **({} if level == ND else {"classification": level}), **more)
    frames = cl_rig._frames(resp)
    done = [data for event, data in frames if event == "done"][-1]
    return live.services.lineage.get(done["lineage_id"]), frames


def _question(level: str) -> str:
    return f"what was the {WORDS[level][0]} {WORDS[level][1]} at hobbern yard?"


def _pair(live, a: int, b: int):
    from backend.kb.deduplicator import DuplicateCandidate
    side = lambda i: live.services.store._triple_to_dict(live.services.store.get_by_id(i))    # noqa: E731
    return DuplicateCandidate(side(a), side(b), 0.95, "a", "near-identical")


def fill(live, *, sealed: bool = True, levels=tuple(WORDS)) -> dict:
    """A turn at each of `levels` over claims at each, and everything the console's lists read of them."""
    svc = live.services
    words = {lvl: WORDS[lvl] for lvl in levels}
    shared = _claim(live, "hobbern yard is at grid twelve")
    claims = {lvl: _claim(live, f"{w} {thing} was {value}", lvl) for lvl, (w, thing, value) in words.items()}
    twins = {lvl: _claim(live, f"{w} {thing} was {value} grey", lvl) for lvl, (w, thing, value) in words.items()}
    records = {}
    for lvl, (word, _thing, _value) in words.items():       # rising: a session's history carries its marking
        records[lvl], _ = _chat(live, _question(lvl), work_unit=f"unit-{word}", accountable="someone",
                                decision_boundary="close", actor_id="someone")
        _post(live, "/outcome/confirm", event_type="review", decision="approved", direction="neutral",
              references={"lineage_id": records[lvl].lineage_id}, notes=f"the {word} answer holds", confirmed=True,
              actor_id="someone")
        _post(live, "/search/confirm", query=_question(lvl), confirmed=True)
    assert [one_level.named(r.classification) for r in records.values()] == list(levels)
    assert all(next(i for i in r.injected if i["belief_id"] == shared)["cited"] for r in records.values())
    svc.store.add(subject="vemplic", relation="co_activated", object="hobbern yard", weight=0.9, tier=1,
                  granularity=Granularity.SESSION, source="hippocampus_consolidation")
    if sealed:
        assert live.client.post("/kairos/cycle", headers=live.bearer).status_code == 200
    for word, _thing, _value in words.values():             # a trail is laid between the relations of a turn's claims
        svc.trails.conn.execute(
            "INSERT INTO relation_trails (rel_a, rel_b, event_count, recurrence_count, last_counted_at, first_seen_ts, "
            "last_seen_ts) VALUES (?, 'was', 9, 9, 0, 0, 0)", (f"{word}_by",))
    svc.trails.conn.commit()
    svc.last_dedup_candidates[:] = [_pair(live, claims[lvl], twins[lvl]) for lvl in levels]
    for word, _thing, _value in words.values():             # a seed of each word, with the word in its address, as before 1.5.0 (CM-6)
        _seeded(svc, word)
    for lvl in levels:                                      # a question about a claim of each, that nobody answered (UF-1)
        svc.kairos.label_asker.note(claims[lvl], time.time())
    return {"shared": shared, "claims": claims, "records": records}


def _seeded(svc, word: str) -> None:
    from backend.memory import actions
    row = {"action_id": f"seed-of-{len(svc.lineage.actions_of_no_turn(99))}", "kind": "seed_conceptnet", "evidence_class": "runtime", "method": "GET",
           "target": f"https://api.conceptnet.io/c/en/{word}", "request_hash": "0" * 64, "credentials_json": "[]", "lineage_id": None,
           "trigger_route": "/kb/seed/conceptnet", **actions.identity_fields(None), "identity_mechanism": None, "signature_key_id": None,
           "signature": None, "requested_at": time.time(), "state": "requested"}
    svc.lineage.action_requested(row)


@pytest.fixture(scope="module")
def mixed(tmp_path_factory):
    with cl_rig.session(tmp_path_factory.mktemp("levels"), stub=Stub()) as live:
        yield _with(live, fill(live))


def _with(live, held: dict):
    return SimpleNamespace(client=live.client, services=live.services, bearer=live.bearer, held=held)


def markers(live) -> dict:
    """{level: what only that level's turn or claims hold}: its word, its record's id and the hashes of its text.
    `record_hash` is left out on purpose: a sealed block lists every record's, and it says only that one is sealed."""
    return {lvl: {WORDS[lvl][0], r.lineage_id, r.query_hash, r.response_hash} for lvl, r in live.held["records"].items()}


def _shown_of(x):
    """`x` without the names a record's own block showed (`context`): they are that record's, at its level (B3's C17),
    and a SECRET turn is rightly shown a name an unmarked claim holds."""
    if isinstance(x, dict):
        return {k: _shown_of(v) for k, v in x.items() if not (k == "context" and "record_hash" in x)}
    return [_shown_of(v) for v in x] if isinstance(x, list) else x


def levels_in(live, text: str) -> list:
    try:
        text = json.dumps(_shown_of(json.loads(text)))
    except ValueError:
        pass                                                                # a page, not JSON: read as it is
    return [lvl for lvl, held in markers(live).items() if any(m in text for m in held)]


def drive(live) -> dict:
    """{path: its responses} for every GET in the route table, with no level asked for. A path that takes a record's
    or a claim's id is driven once per level, and with the claim every turn was shown."""
    held, out = live.held, {}
    ids = [{"lineage_id": record.lineage_id, "belief_id": held["claims"][lvl]} for lvl, record in held["records"].items()]
    ids.append({**ids[0], "belief_id": held["shared"]})
    for route in live.client.app.routes:
        if not isinstance(route, APIRoute) or "GET" not in route.methods:
            continue
        needed = {p.alias: "x" for p in route.dependant.query_params if p.field_info.is_required()}
        paths = {re.sub(r"\{(\w+)\}", lambda m: str(one.get(m.group(1), "x")), route.path) for one in ids}
        out[route.path] = [_get(live, p, **{**needed, **LISTS.get(route.path, {})}) for p in sorted(paths)]
    return out


#: One record's own answer. It holds what that record was shown, as a document holds paragraphs marked below it, at the
#: one level it says, `marking_in_force`: nothing in it may be marked above that. Never a list.
ONE_RECORD = {"/lineage/{lineage_id}", "/lineage/{lineage_id}/request", "/lineage/{lineage_id}/answer"}


def uncovered(live, answer) -> list:
    """The levels one record's answer holds words of, that the level it says does not cover."""
    view = one_level.View(answer.json()["marking_in_force"])
    return [lvl for lvl in levels_in(live, answer.text) if not view.covers(lvl)]


def mixing(live) -> list:
    """The GET routes that answer with more than one level's words or records, and one record's with words above its own."""
    return [path for path, answers in drive(live).items()
            if any(r.status_code < 400 and (uncovered(live, r) if path in ONE_RECORD else len(levels_in(live, r.text)) > 1)
                   for r in answers)]


def _ask(live, path: str, **params):
    return _get(live, path.format(belief_id=live.held["shared"]), **{**LISTS.get(path, {}), **params})


def not_bound(live, lists) -> list:
    """The lists that do not hold to a level they are asked for: what each shows of another, or that it shows nothing."""
    out = []
    for path in lists:
        for level in HELD:
            resp = _ask(live, path, classification=level)
            shown = levels_in(live, resp.text) if resp.status_code == 200 else [f"status {resp.status_code}"]
            if shown != [level]:
                out.append((path, level, shown))
    return out


# ---------------------------------------------------------------- D1

def test_d1_no_get_answers_with_more_than_one_level(mixed):
    driven = drive(mixed)
    refused = sorted(path for path, answers in driven.items() if any(r.status_code == 409 for r in answers))
    print(f"\nD1 {len(driven)} GET routes driven, {sum(map(len, driven.values()))} answers; refused: {refused}")
    assert set(LISTS) | set(GRAPH) | set(STATUS) <= set(driven), "a route these tests name is gone"
    assert mixing(mixed) == []


@pytest.mark.parametrize("name,view", [
    ("records", lambda s: [r.to_dict() for r in s.lineage.recent(10)]),
    ("claims", lambda s: {"held": [f"{t.subject} {t.relation} {t.object}" for t in s.store.all()]}),
    ("a count with an example", lambda s: {"n": s.store.count(), "eg": sorted(t.subject for t in s.store.all())}),
    ("ids alone", lambda s: {"unsealed": [r.lineage_id for r in s.lineage.recent(10)]}),
])
def test_d1_witness_a_planted_route_that_mixes_is_named(mixed, name, view):
    routes = mixed.client.app.router.routes
    before = list(routes)
    try:
        @mixed.client.app.get("/planted/view", name=name)
        async def planted():
            return view(mixed.services)
        assert mixing(mixed) == ["/planted/view"]
    finally:
        routes[:] = before
    assert mixing(mixed) == []


def test_d1_one_records_answer_may_hold_what_its_level_covers_and_nothing_above(tmp_path):
    """The rule of the one kind of route `mixing` reads differently, and its witness: the same answer, saying a level
    below what it holds, is named."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        for level in ("OFFICIAL", "SECRET"):
            _claim(live, "{} {} was {}".format(*WORDS[level]), level)
        both, _ = _chat(live, f"{_question('OFFICIAL')} and {_question('SECRET')}")
        live = _with(live, {"records": {"SECRET": both}})
        words = SimpleNamespace(held={"records": dict.fromkeys(WORDS, both)})
        answer = _get(live, f"/lineage/{both.lineage_id}")
        assert answer.json()["marking_in_force"] == both.classification == "SECRET"
        shown = [lvl for lvl in ("OFFICIAL", "SECRET") if WORDS[lvl][0] in answer.text]
        assert shown == ["OFFICIAL", "SECRET"], "a SECRET record lists its OFFICIAL source"
        assert uncovered(words, answer) == []
        lower = SimpleNamespace(text=answer.text, json=lambda: {**answer.json(), "marking_in_force": "OFFICIAL"})
        assert "SECRET" in uncovered(words, lower)


def unanswered(reads) -> list:
    """The reads of the store's content (W16's list) that no table above says how to bind to a level."""
    return sorted(set(reads) - set(LISTS) - set(GRAPH) - set(STATUS))


def test_d1_every_read_of_the_stores_content_is_answered_for():
    """D1 sees what the fixture fills. W16 keeps the list of the reads that return store content whole, by planting a
    marker in every channel, so a new one is named here even where this fixture leaves it empty."""
    from tests.test_auth_coverage import STORE_CONTENT_READS
    assert unanswered(STORE_CONTENT_READS) == []


def test_d1_witness_a_content_read_nothing_answers_for_is_named():
    from tests.test_auth_coverage import STORE_CONTENT_READS
    assert unanswered((*STORE_CONTENT_READS, "/kb/notes")) == ["/kb/notes"]


# ---------------------------------------------------------------- D2, D3

@pytest.mark.parametrize("path", sorted(LISTS))
def test_d2_a_list_over_several_levels_is_refused_and_the_levels_are_named(mixed, path):
    resp = _ask(mixed, path)
    assert resp.status_code == 409, resp.text[:300]
    body = resp.json()
    assert body["refused"] == "mixed_classification" and body["levels"] == HELD
    assert sorted(body) == ["hint", "levels", "refused"] and "classification=" in body["hint"]


@pytest.mark.parametrize("path", sorted(LISTS))
def test_d3_a_list_asked_for_a_level_holds_that_level_alone(mixed, path):
    assert not_bound(mixed, [path]) == []
    for level in HELD:
        body = _ask(mixed, path, classification=level).json()
        assert body["classification"] == level and body["other_levels"] == [lvl for lvl in HELD if lvl != level]
    empty = _ask(mixed, path, classification="TOP SECRET")
    assert empty.status_code == 200 and levels_in(mixed, empty.text) == [], "a level nothing carries is an empty view"
    assert empty.json()["classification"] == "TOP SECRET" and empty.json()["other_levels"] == HELD


def test_d3_witness_a_list_that_ignores_the_level_or_pages_before_it_filters_is_named(mixed):
    routes = mixed.client.app.router.routes
    before = list(routes)
    records = mixed.services.lineage.recent
    try:
        @mixed.client.app.get("/planted/ignores")
        async def ignores(classification: str = ""):
            return [r.to_dict() for r in records(10)]

        @mixed.client.app.get("/planted/pages")
        async def pages(classification: str = ""):
            return [r.to_dict() for r in records(1) if (r.classification or ND) == classification]
        named = not_bound(mixed, ["/planted/ignores", "/planted/pages"])
        assert {(p, lvl) for p, lvl, _ in named} == {
            *(("/planted/ignores", lvl) for lvl in HELD), ("/planted/pages", ND), ("/planted/pages", "OFFICIAL")}
    finally:
        routes[:] = before


def test_d3_every_event_of_a_recorded_turn_is_at_the_turns_level_from_its_first(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        for level in HELD:
            live.services.state = NexusLoopState()
            _, frames = _chat(live, _question(level), level)
            seen = _get(live, "/events/recent", classification=level).json()
            assert [e["event"] for e in seen["events"]] == [event for event, _ in frames], "all the reader was sent"


# ---------------------------------------------------------------- D4

@pytest.mark.parametrize("path", GRAPH)
def test_d4_what_shows_the_association_graph_is_refused(mixed, path):
    resp = _get(mixed, path)
    assert resp.status_code == 409, resp.text[:300]
    body = resp.json()
    assert body["refused"] == "mixed_classification" and body["levels"] == HELD
    assert "association graph" in body["hint"] and "classification=" not in body["hint"], "it offers no way to split it"


@pytest.mark.parametrize("path", sorted(STATUS))
def test_d4_a_status_is_served_and_says_which_words_it_withheld(mixed, path):
    where, key = STATUS[path]
    resp = _get(mixed, path)
    assert resp.status_code == 200 and levels_in(mixed, resp.text) == []
    at = resp.json()
    for step in (where or "").split("."):
        at = at[step] if step else at
    assert at[key] is None and at[f"{key}_withheld"] == "mixed_classification"


def test_d4_the_cycles_own_answer_withholds_what_its_status_withholds(mixed):
    body = mixed.client.post("/kairos/cycle?force_snapshot=false", headers=mixed.bearer).json()
    assert body["curiosity_surfaced"] and body["curiosity_top"] is None
    assert body["curiosity_top_withheld"] == "mixed_classification"


def test_d4_nor_does_the_answer_to_a_trail_backfill_name_a_relation_of_another_level(mixed):
    said = mixed.client.post("/kb/trails/backfill/confirm?confirmed=true", headers=mixed.bearer)
    assert said.status_code == 200 and levels_in(mixed, said.text) == []
    assert said.json()["status"]["structurally_unconfirmed_withheld"] == "mixed_classification"
    assert said.json()["status"]["recorded_pairs"] >= len(WORDS), "the count is said"


# ---------------------------------------------------------------- D5

def test_d5_where_nothing_is_marked_every_view_is_what_it_was(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        shared = _claim(live, "hobbern yard is at grid twelve")
        _claim(live, "quillon lamp was green")
        for _ in range(2):
            _chat(live, _question(ND), work_unit="unit-quillon", accountable="someone", decision_boundary="close")
        _post(live, "/search/confirm", query=_question(ND), confirmed=True)
        live.client.post("/kairos/cycle", headers=live.bearer)
        plain = _with(live, {"shared": shared})
        for path in LISTS:
            for asked in ({}, {"classification": ND}):
                resp = _ask(plain, path, **asked)
                assert resp.status_code == 200, (path, resp.text[:300])
                body = resp.json()
                assert (body["classification"], body["other_levels"]) == (ND, []), path
                assert not [k for k in body if "withheld" in k], (path, sorted(body))
        assert _get(live, "/lineage/recent").json()["total"] == 2
        assert _get(live, "/events/recent").json()["events"][-1]["event"] == "done"
        assert sorted(_get(live, "/events/recent").json()["events"][0]) == ["data", "event", "timestamp"]
        assert len(_get(live, "/work-units/events").json()["events"]) == 1
        assert _get(live, "/search/pending").json()["pending"] == [_question(ND)]
        graph = _get(live, "/graph/snapshot").json()
        assert graph["nodes"] and graph["metadata"]["classification"] == ND
        assert _get(live, "/memory/column").json()["classification"] == ND
        assert _get(live, "/curiosity/recent").json()["classification"] == ND
        status = _get(live, "/kairos/status").json()["last_cycle"]
        assert status["curiosity_top"] and "curiosity_top_withheld" not in status
        chain = _get(live, "/chain/status").json()
        block = chain["latest_block"]["fingerprint"]
        assert block["top_hub_nodes"] and "top_hub_nodes_withheld" not in block
        trails = _get(live, "/kb/trails").json()
        for name, said in {"cycle": status, "chain": chain, "trails": trails,
                           "stats": _get(live, "/cortex/stats").json()["relation_trails"]}.items():
            assert "classification" not in said, f"{name}: a status says a level only when it is a marking"
        assert _get(live, "/kb/index/pending").json()["sample_unindexed"]


# ---------------------------------------------------------------- D6, D7

def test_d6_the_whole_set_is_judged_never_the_page(mixed):
    """One row fits one level: a page of one record would answer, and the next page would be at another level."""
    for path in ("/lineage/recent", "/belief/{belief_id}/recall", "/kb/as-of", "/work-units/events"):
        assert _ask(mixed, path, limit=1).status_code == 409, path
        body = _ask(mixed, path, limit=1, classification="SECRET").json()
        rows = body.get("records", body.get("claims", body.get("events")))
        assert len(rows) == 1 and body["total"] >= 1, path
    recall = _ask(mixed, "/belief/{belief_id}/recall", classification="OFFICIAL").json()
    assert recall["total"] == len(recall["records"]) == 1
    assert _ask(mixed, "/lineage/recent", classification=ND).json()["total"] == 1
    # the events after a moment are one part of the ring; the ring is what is judged
    assert _ask(mixed, "/events/recent", since=4e9).status_code == 409


@pytest.mark.parametrize("path", sorted(LISTS) + ["/kb/index/pending"])
def test_d7_an_unknown_level_is_refused_with_the_seven_a_view_takes(mixed, path):
    for bad in ("Secret", "NOT DECLARED", "none"):
        resp = _ask(mixed, path, classification=bad)
        assert resp.status_code == 422, (path, resp.text[:300])
        assert resp.json() == {"error": "unknown_classification", "classification": bad, "valid": VALID}


def test_d7_the_index_sample_is_shown_at_the_level_asked_for(mixed):
    for level in HELD:
        body = _get(mixed, "/kb/index/pending", classification=level).json()
        marks = mixed.services.store.marks_in_force(s["triple_id"] for s in body["sample_unindexed"])
        assert body["sample_unindexed"] and {marks.get(s["triple_id"], {}).get("classification") or ND
                                             for s in body["sample_unindexed"]} == {level}
        assert levels_in(mixed, json.dumps(body["sample_unindexed"])) in ([level], [])    # the seed fills ND's ten
        assert body["classification"] == level and body["other_levels"] == [lvl for lvl in HELD if lvl != level]


# ---------------------------------------------------------------- D8

def test_d8_the_graph_is_shown_while_every_turn_carried_one_level(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _claim(live, "vemplic mast was copper", "SECRET")
        _claim(live, "brastor gate was steel", "OFFICIAL")               # a lower source inside a SECRET turn is at SECRET
        _chat(live, "what was the vemplic mast at the brastor gate?", "SECRET")
        graph = _get(live, "/graph/snapshot")
        assert graph.status_code == 200 and graph.json()["metadata"]["classification"] == "SECRET"
        # a claim nobody has asked about is not in the graph, whatever its marking
        for level in ("TOP SECRET", "TOP SECRET", "OFFICIAL"):               # nor when it is marked again, no higher
            _claim(live, "tollan pier was granite", level)
            assert _get(live, "/graph/snapshot").status_code == 200


class Watched(Stub):
    """While the model answers a question that holds `word`, another reader asks what is shown: `seen`."""

    def __init__(self, word: str) -> None:
        super().__init__()
        self.word, self.live, self.seen = word, None, {}

    def look(self) -> None:
        from fastapi.testclient import TestClient
        other = TestClient(self.live.client.app)
        for name, path in (("graph", "/graph/snapshot"), ("events", "/events/recent")):
            self.seen[name] = other.get(path, headers=self.live.bearer)

    async def stream_chat(self, model, messages, num_ctx):
        if self.word in messages[-1]["content"]:
            await asyncio.to_thread(self.look)
        async for piece in super().stream_chat(model, messages, num_ctx):
            yield piece


def test_d8_a_marked_claim_a_turn_is_shown_counts_before_any_record_says_so(tmp_path):
    stub = Watched("mast")
    with cl_rig.session(tmp_path, stub=stub) as live:
        stub.live = live
        _claim(live, "quillon lamp was green")
        _chat(live, _question(ND))
        _claim(live, "vemplic mast was copper", "SECRET")
        assert _get(live, "/graph/snapshot").status_code == 200
        record, _ = _chat(live, "where is the mast?")                        # it declares nothing
        assert stub.seen["graph"].status_code == 409 and stub.seen["graph"].json()["levels"] == ["SECRET", ND]
        assert record.classification == "SECRET"


def test_d8_a_claim_marked_after_a_turn_was_shown_it_counts_from_then(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        bid = _claim(live, "vemplic mast was copper")
        _chat(live, _question("SECRET"))
        assert "vemplic" in _get(live, "/graph/snapshot").text
        assert _claim(live, "vemplic mast was copper", "SECRET") == bid
        assert _get(live, "/graph/snapshot").json()["levels"] == ["SECRET", ND]
        live.services.state = NexusLoopState()
        record, frames = _chat(live, "what was at hobbern yard?")
        assert record.classification is None and not GRAPH_FRAMES & {event for event, _ in frames}


def test_d8_it_counts_when_the_turn_that_was_shown_it_left_no_record(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _chat(live, _question(ND))
        _claim(live, "vemplic mast was copper")
        lineage = live.services.lineage
        recorded, lineage.record_turn = lineage.record_turn, lambda **k: (_ for _ in ()).throw(OSError("the disk is full"))
        try:
            live.client.post("/chat", headers=live.bearer, json={"message": _question("SECRET")})
        finally:
            lineage.record_turn = recorded
        assert "vemplic" in _get(live, "/graph/snapshot").text and lineage.count() == 1
        _claim(live, "vemplic mast was copper", "SECRET")
        assert _get(live, "/graph/snapshot").json()["levels"] == ["SECRET", ND], "no record says that a turn was shown it"


def test_d8_a_store_that_holds_claims_and_no_records_takes_a_later_mark(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_REFERENCE_GATEWAY", "off")            # its claims are of a source no policy names (CM-6)
    from backend.classification import SourceMarks
    from backend.kb.tiered_store import TripleStore
    store = TripleStore(tmp_path / "alone.db")
    claim = dict(subject="vemplic mast", relation="was", object="copper", weight=0.5, tier=1,
                 granularity=Granularity.TOPIC, source="operator_assertion:alone")
    bid = store.add(**claim)
    assert store.add(**claim, marks=SourceMarks(route="test", classification="SECRET")) == bid
    assert store.marks_in_force([bid])[bid]["classification"] == "SECRET" and store.turn_levels() == ["SECRET"]


def test_d8_a_turn_counts_from_its_first_word_and_a_failed_one_still_counts(tmp_path):
    stub = Watched("vemplic")
    with cl_rig.session(tmp_path, stub=stub) as live:
        stub.live = live
        _chat(live, _question(ND))
        assert _get(live, "/graph/snapshot").status_code == 200
        lineage = live.services.lineage
        recorded, lineage.record_turn = lineage.record_turn, lambda **k: (_ for _ in ()).throw(OSError("the disk is full"))
        try:
            resp = live.client.post("/chat", headers=live.bearer,
                                    json={"message": _question("SECRET"), "classification": "SECRET"})
        finally:
            lineage.record_turn = recorded
        assert "event: record_failed" in resp.text and "event: done" not in resp.text
        assert stub.seen["graph"].status_code == 409, "the SECRET question's words were in the graph while its turn ran"
        during = stub.seen["events"].json()
        assert "vemplic" not in json.dumps(during) and during["withheld_events"] >= 1
        # the turn left no record, and its words are still in the graph
        assert live.services.lineage.count() == 1
        assert _get(live, "/graph/snapshot").json()["levels"] == ["SECRET", ND]
        events = _get(live, "/events/recent").json()
        assert "vemplic" not in json.dumps(events["events"]) and events["withheld_events"] >= 1


def test_d8_a_restart_changes_no_answer(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _chat(live, _question(ND))
        _chat(live, _question("SECRET"), "SECRET")
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        assert _get(live, "/graph/snapshot").status_code == 409
        assert _get(live, "/lineage/recent").status_code == 409
        assert _get(live, "/events/recent").json()["events"] == [], "the ring is the process's: empty, and at one level"


# ---------------------------------------------------------------- D9, D10

def test_d9_a_claims_own_marking_hides_it_from_a_lower_view_of_its_recall(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        bid = _claim(live, "vemplic mast was copper")
        _chat(live, _question("SECRET"))                                    # shown before anyone marked it
        assert _claim(live, "vemplic mast was copper", "SECRET") == bid
        live.services.state = NexusLoopState()
        _chat(live, _question("SECRET"))                                    # and shown since
        high = _get(live, f"/belief/{bid}/recall").json()
        assert (high["classification"], high["other_levels"], high["total"]) == ("SECRET", [], 2), "both rest on it"
        assert high["claim"]["subject"] == "vemplic mast" and "claim_withheld" not in high
        body = _get(live, f"/belief/{bid}/recall", classification=ND).json()
        assert body["classification"] == ND and body["total"] == 0 and body["resolved"] is True
        assert body["claim"] is None and body["claim_withheld"] == "SECRET"
        from tests.test_advice_recall import RECALL_RESPONSE_KEYS_V3
        assert set(body) == RECALL_RESPONSE_KEYS_V3 | {"claim_withheld"}, "what the contract says a lower view adds"
        assert "vemplic" not in json.dumps(body)


def test_d9_an_association_row_goes_with_the_graphs_level_or_is_withheld_and_counted(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        def as_of(**asked):
            return _get(live, "/kb/as-of", date=LATER, **asked).json()
        _claim(live, "hobbern yard is at grid twelve")
        _chat(live, "where is hobbern yard?")
        row = live.services.store.add(subject="vemplic", relation="co_activated", object="hobbern yard", weight=0.9,
                                      tier=1, granularity=Granularity.SESSION, source="hippocampus_consolidation")
        whole = as_of()
        assert row in [c["belief_id"] for c in whole["claims"]] and whole["classification"] == ND
        assert "withheld_associations" not in whole
        # one SECRET question later nothing can say which turn the row's words came from
        _chat(live, "where is the vemplic?", "SECRET")
        part = as_of(classification=ND)
        assert row not in [c["belief_id"] for c in part["claims"]] and part["withheld_associations"] >= 1
        assert part["total"] == len(part["claims"]) >= 1
        recall = _get(live, f"/belief/{row}/recall", classification="SECRET").json()
        assert recall["claim"] is None and recall["claim_withheld"] == "mixed_classification"


def test_d10_a_pair_of_claims_takes_the_higher_marking_of_the_two(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        low, high = _claim(live, "brastor gate was steel", "OFFICIAL"), _claim(live, "vemplic mast was copper", "SECRET")
        plain = _claim(live, "quillon lamp was green")
        live.services.last_dedup_candidates[:] = [_pair(live, low, high), _pair(live, plain, plain)]
        assert _get(live, "/kb/dedup/pending").json()["levels"] == ["SECRET", ND]
        secret = _get(live, "/kb/dedup/pending", classification="SECRET").json()["candidates"]
        assert [(c["triple_a"]["id"], c["triple_b"]["id"]) for c in secret] == [(low, high)]
        assert _get(live, "/kb/dedup/pending", classification="OFFICIAL").json()["candidates"] == []


def test_d10a_a_claim_marked_twice_is_held_at_the_higher_marking(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        for level in ("SECRET", "OFFICIAL"):                             # the later, lower one takes nothing down
            _claim(live, "vemplic mast was copper", level)
        held = _get(live, "/kb/as-of", date=LATER, subject="vemplic mast").json()
        assert held["classification"] == "SECRET" and held["other_levels"] == [] and held["total"] == 1


def test_d10a_the_store_reads_each_of_the_six_levels_as_the_vocabulary_ranks_it(tmp_path):
    """The as-of statements hold the levels as text. What they count is what was marked, whatever filter is asked for,
    and the highest of two marks is the vocabulary's."""
    from backend.classification import LEVELS, SourceMarks
    from backend.kb.as_of import groups_held
    from backend.kb.tiered_store import TripleStore
    store = TripleStore(tmp_path / "kb.db")

    def add(subject, source="human_assertion", relation="was", **marks):
        return store.add(subject=subject, relation=relation, object="granite", weight=0.9, tier=1, source=source,
                         granularity=Granularity.TOPIC, marks=SourceMarks(route="test", **marks) if marks else None)
    for n, level in enumerate(LEVELS):
        add(f"pier {n}", classification=level)
        for lower in LEVELS[:n]:
            add(f"pier {n}", classification=lower)
    add("pier nobody marked", source="extraction")
    add("pier zero", relation="co_activated", source="hippocampus_consolidation")

    def held(**asked) -> set:
        return {(g["marked"], g["association"], g["n"]) for g in groups_held(store.conn, 4e9, **asked)}
    assert held() == {*((level, False, 1) for level in LEVELS), (None, False, 1), (None, True, 1)}
    assert held(subject="pier 4") == {("SECRET", False, 1)} and held(relation="co_activated") == {(None, True, 1)}
    assert held(source="extraction") == {(None, False, 1)} and held(source="extraction", subject="pier 4") == set()


def test_d10b_a_units_act_takes_the_highest_level_of_the_records_it_names(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        first, _ = _chat(live, _question(ND), work_unit="unit-7", accountable="someone")
        second, _ = _chat(live, _question("SECRET"), "SECRET", work_unit="unit-7", accountable="someone",
                          decision_boundary="close", actor_id="someone")
        body = _get(live, "/work-units/events").json()
        (close,) = body["events"]
        assert close["lineage_ids"] == [first.lineage_id, second.lineage_id], close
        assert body["classification"] == "SECRET" and body["other_levels"] == []
        assert _get(live, "/work-units/events", classification=ND).json()["events"] == []


def test_d10c_what_the_ledgers_check_finds_is_said_at_the_level_of_the_unit(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        for lvl, (word, *_rest) in WORDS.items():
            _chat(live, _question(lvl), lvl, work_unit=f"unit-{word}", accountable="someone", decision_boundary="close",
                  actor_id="someone")
        live.services.work_units.conn.execute("UPDATE work_unit SET closed_at = NULL")
        live.services.work_units.conn.commit()
        for lvl, (word, *_rest) in WORDS.items():
            said = _get(live, "/work-units/events", classification=lvl).json()["consistency"]
            assert said["verdict"] == "inconsistent", "that something is wrong is said at every level"
            assert [p["work_unit_id"] for p in said["problems"]] == [f"unit-{word}"] and said["problems_withheld"] == 2


def test_d10d_an_act_takes_the_level_of_what_it_was_about(tmp_path):
    """The note a person wrote is about the record they acted on, or about every claim they named."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        low, high = _claim(live, "hobbern yard is at grid twelve"), _claim(live, "vemplic mast was copper", "SECRET")
        record, _ = _chat(live, _question("SECRET"), "SECRET")

        def act(note, **about):
            _post(live, "/outcome/confirm", event_type="review", decision="approved", direction="neutral", references=about,
                  notes=note, confirmed=True, actor_id="someone")

        def told(**asked) -> tuple:
            body = _get(live, f"/belief/{low}/provenance", **asked).json()
            return [s["outcome"]["notes"] for s in body["steps"] + body["refused"]], body.get("withheld_acts", 0)
        assert _get(live, f"/belief/{low}/provenance").json()["classification"] == ND
        assert _get(live, f"/belief/{high}/provenance").json()["classification"] == "SECRET", "with no act, its own marking"
        act("of the yard alone", belief_ids=[low])
        act("of the two", belief_ids=[low, high])
        act("of the answer", lineage_id=record.lineage_id)
        act("of the yard in the answer", belief_ids=[low], lineage_id=record.lineage_id)
        assert _get(live, f"/belief/{low}/provenance").json()["levels"] == ["SECRET", ND]
        assert told(classification=ND) == (["of the yard alone"], 0)
        assert sorted(told(classification="SECRET")[0]) == ["of the answer", "of the two", "of the yard in the answer"]
        live.services.lineage.conn.execute("DELETE FROM lineage_records WHERE lineage_id = ?", (record.lineage_id,))
        live.services.lineage.conn.commit()
        assert told(classification="SECRET") == (["of the two"], 2), "a record that is not here says no level"


def test_d10e_an_act_on_a_claim_marked_since_is_at_that_marking(tmp_path):
    """The note was written when nothing was marked, and it is about what the claim says."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        bid = _claim(live, "vemplic mast was copper")
        record, _ = _chat(live, _question("SECRET"))
        _post(live, "/outcome/confirm", event_type="review", decision="right", direction="neutral", confirmed=True,
              references={"lineage_id": record.lineage_id}, notes="the vemplic is copper, I saw it", actor_id="someone")
        assert _get(live, f"/belief/{bid}/provenance").json()["classification"] == ND
        _claim(live, "vemplic mast was copper", "SECRET")
        assert _get(live, f"/belief/{bid}/provenance").json()["classification"] == "SECRET"


def test_d9c_a_source_marked_since_raises_the_level_its_records_own_view_says(tmp_path):
    """The record keeps the level it was sealed at. What its view shows now holds the words of a claim marked since, and
    the view says the level those are at."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        bid = _claim(live, "vemplic mast was copper")
        record, _ = _chat(live, _question("SECRET"))

        def view(rec=record) -> dict:
            return _get(live, f"/lineage/{rec.lineage_id}").json()
        assert (view()["classification"], view()["marking_in_force"]) == (None, ND)
        declared, _ = _chat(live, "zzzz qqqq?", "PROTECTED")
        assert not declared.injected and view(declared)["marking_in_force"] == "PROTECTED", "what the request declared"
        assert _claim(live, "vemplic mast was copper", "SECRET") == bid
        after = view()
        assert after["classification"] is None and after["verify"]["record_intact"] is True, "what was sealed did not change"
        assert after["marking_in_force"] == "SECRET" and "vemplic" in json.dumps(after["injected"])


# ---------------------------------------------------------------- D11

GRAPH_FRAMES = {"graph_activating", "prediction_generated", "prediction_error", "curiosity_surfaced"}


def test_d11_a_turns_stream_shows_no_graph_while_the_turns_carry_several_levels(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _claim(live, "hobbern yard is at grid twelve")
        _, frames = _chat(live, _question(ND))
        live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
        _, frames = _chat(live, _question(ND))
        assert GRAPH_FRAMES <= {event for event, _ in frames}, "the fixture must send each of them"
        live.services.state = NexusLoopState()
        _, frames = _chat(live, _question("SECRET"), "SECRET")
        assert not GRAPH_FRAMES & {event for event, _ in frames}, "from the turn that brings the second level in"
        live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
        live.services.state = NexusLoopState()
        record, frames = _chat(live, "where is hobbern yard?")
        assert record.classification is None
        assert "vemplic" not in json.dumps(frames), "a lower turn's stream names nothing of the SECRET one"
        said = _get(live, "/cortex/stats").json()["classification"]
        assert said["levels"] == ["SECRET", ND] and said["graph_shown"] is False and said["frames_withheld"] >= 2


def test_d11_on_a_marked_instance_a_turn_at_its_level_is_shown_the_graph_and_one_below_is_not(tmp_path):
    """The other order: the marking came first, and the turn that nobody marked is the second level. Its own level is
    known only when it is assembled, after the first of these frames."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _claim(live, "hobbern yard is at grid twelve")
        _chat(live, _question("SECRET"), "SECRET")
        live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
        record, frames = _chat(live, _question("SECRET"))              # declared by nobody: the history carries it
        assert record.classification == "SECRET" and GRAPH_FRAMES <= {event for event, _ in frames}
        live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
        live.services.state = NexusLoopState()
        record, frames = _chat(live, "where is hobbern yard?")
        assert record.classification is None and not GRAPH_FRAMES & {event for event, _ in frames}
        assert "vemplic" not in json.dumps(frames)


def test_d11_a_card_about_a_claim_is_offered_to_no_turn_below_the_claims_marking(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        claims = {lvl: _claim(live, f"{w} {thing} was {value}", lvl) for lvl, (w, thing, value) in WORDS.items()}
        card = lambda lvl: {"event": "kb_pressure_alert", "type": "label_question", "action": "proposed",    # noqa: E731
                            "domain": "kb", "belief_id": claims[lvl], "subject": WORDS[lvl][0]}

        def offered(level):
            live.services.state = NexusLoopState()
            live.services.pending_alerts[:] = [card(lvl) for lvl in WORDS]
            _, frames = _chat(live, "is anything held?", level)
            shown = sorted(d["belief_id"] for e, d in frames if e == "kb_pressure_alert" and d.get("type") == "label_question")
            waiting = [p["belief_id"] for p in live.services.pending_alerts]
            assert sorted([*shown, *waiting]) == sorted(claims.values()), "a card not shown waits for a turn at its level"
            return shown
        assert offered(ND) == [claims[ND]]
        assert offered("OFFICIAL") == sorted([claims[ND], claims["OFFICIAL"]])
        assert offered("SECRET") == sorted(claims.values()), "a turn may be shown what is marked at its level or below"


# ---------------------------------------------------------------- D12, D13

def test_d12_mcps_recall_and_as_of_are_bound_the_same_way(tmp_path):
    from mcp.server.mcpserver.exceptions import ToolError

    from backend.mcp.mcp_server import build_server
    runtime = _runtime(tmp_path)
    rt = build_server(runtime, with_lifespan=False)
    try:
        ids = {}
        for level in (ND, "SECRET"):
            word, thing, value = WORDS[level]
            marks = {} if level == ND else {"classification": level}
            ids[level] = _call(rt, "nexus_assert_confirm", sentence=f"{word} {thing} was {value}", confirmed=True,
                               **marks)["beliefs"][0]["belief_id"]
        shared = _call(rt, "nexus_assert_confirm", sentence="hobbern yard is at grid twelve",
                       confirmed=True)["beliefs"][0]["belief_id"]
        for level in (ND, "SECRET"):
            marks = {} if level == ND else {"classification": level}
            got = _call(rt, "nexus_retrieve", question=_question(level), **marks)
            _call(rt, "nexus_record", retrieval_id=got["retrieval_id"], answer=f"The {WORDS[level][0]} was seen.")

        def ask(tool, **args):
            return json.loads(asyncio.run(rt.call_tool(tool, args)).model_dump()["content"][0]["text"])
        for tool, args in (("nexus_recall", {"belief_id": shared}), ("nexus_asof", {"date": LATER})):
            with pytest.raises(ToolError, match="mixed_classification.*SECRET, not declared"):
                ask(tool, **args)
            with pytest.raises(ToolError, match="unknown_classification"):
                ask(tool, **args, classification="Secret")
            for level, other in ((ND, "SECRET"), ("SECRET", ND)):
                body = ask(tool, **args, classification=level)
                assert body["classification"] == level and body["other_levels"] == [other]
                assert WORDS[other][0] not in json.dumps(body)
                assert body["contract_version"] == {"nexus_recall": 4, "nexus_asof": 3}[tool]
    finally:
        runtime.services.store.close()


def test_d13_a_credential_of_a_marked_record_says_its_marking(mixed):
    records = mixed.held["records"]
    for level, asked in (("SECRET", {}), ("SECRET", {"disclose": "query_hash"}), ("OFFICIAL", {"disclose": "classification"})):
        body = _get(mixed, f"/lineage/{records[level].lineage_id}/credential", **asked)
        assert body.status_code == 200, body.text[:300]
        assert body.json()["disclosed"]["classification"]["value"] == level
    plain = _get(mixed, f"/lineage/{records[ND].lineage_id}/credential").json()
    assert plain["disclosed"] == {} and "classification" not in plain["commitments"]


def test_d13b_a_disposed_records_credential_says_it_too(tmp_path):
    from backend.memory.credentials import build_credential
    from tests.test_ui0_classification import _items, _sealed
    lineage, chain, rec = _sealed(tmp_path, classification="SECRET", injected=_items())
    lineage.tombstone(rec.lineage_id, chain=chain, reason="a request for erasure",
                      actor={"id": "steward-1", "role": "steward", "source": "test"})
    said = build_credential(lineage, chain, rec.lineage_id, key_path=tmp_path / "instance.key")
    assert said["disclosed"]["classification"]["value"] == "SECRET" and "query_hash" not in said["disclosed"]


# ---------------------------------------------------------------- D14

def _associate(live, subject: str, object_: str) -> int:
    return live.services.store.add(subject=subject, relation="co_activated", object=object_, weight=0.9, tier=1,
                                   granularity=Granularity.SESSION, source="hippocampus_consolidation")


@pytest.mark.parametrize("render", ["narrow", "legacy"])
def test_d14_below_the_highest_level_the_graph_brings_a_prompt_no_word_and_no_pairing(tmp_path, monkeypatch, render):
    """`vemplic` was in a SECRET question and in no claim; `tollan pier` and `hobbern yard` are in claims nobody
    marked, and only a SECRET turn put the two together. The association graph keeps both, the idle cycle writes them
    into association rows, and a later turn's retrieval finds the rows. Nothing says which turn either came from."""
    monkeypatch.setenv("NEXUS_PROMPT_RENDER", render)
    stub = Stub()
    with cl_rig.session(tmp_path, stub=stub) as live:
        _claim(live, "hobbern yard is at grid twelve")
        _claim(live, "tollan pier was granite")
        rows = {_associate(live, "vemplic", "hobbern yard"), _associate(live, "tollan pier", "hobbern yard")}

        def asked(level=ND):
            live.services.state = NexusLoopState()
            record, frames = _chat(live, "where is hobbern yard?", level)
            sent = json.dumps([r for r in stub.requests if r[-1]["content"] == "where is hobbern yard?"][-1])
            shown = rows & {i["belief_id"] for i in record.injected}
            assert ("vemplic" in sent) == ("tollan" in sent) == ("vemplic" in json.dumps(frames)) == bool(shown)
            return shown, record
        shown, record = asked()
        assert shown == rows and "associations_withheld" not in record.context, "one level: nothing is left out"
        assert _chat(live, "where is the vemplic?", "SECRET")[0].classification == "SECRET"
        for level in (ND, "OFFICIAL"):
            shown, record = asked(level)
            assert not shown and record.classification == one_level.level_of(level), "the two rows are not shown"
            assert record.context["associations_withheld"] >= 2
        shown, record = asked("SECRET")
        assert shown == rows and "associations_withheld" not in record.context, "at the highest level they may be"
        assert live.services.lineage.verify_record(record.lineage_id)["record_intact"]
        # the session goes on: its history carries the marking, so this turn is at that level before it retrieves
        record, _frames = _chat(live, "where is hobbern yard?")
        assert record.classification == "SECRET" and rows <= {i["belief_id"] for i in record.injected}
        assert "associations_withheld" not in record.context


@pytest.mark.parametrize("render", ["narrow", "legacy"])
def test_d14a_nor_a_name_that_only_the_graph_lit(tmp_path, monkeypatch, render):
    """The block names the concepts the graph activated. A name of an unmarked claim is no secret; that a question about
    another name lit it is a pairing, and only a SECRET turn made it."""
    monkeypatch.setenv("NEXUS_PROMPT_RENDER", render)
    stub = Stub()
    with cl_rig.session(tmp_path, stub=stub) as live:
        _claim(live, "hobbern yard is at grid twelve")
        _claim(live, "tollan pier was granite")

        def names(level=ND):
            live.services.state = NexusLoopState()
            for a, b in (("tollan pier", "hobbern yard"), ("hobbern yard", "tollan pier")):
                live.services.hippocampus.add_edge(SynapticEdge(a, b, weight=0.9, last_fired=time.time() - 60))
            record, _frames = _chat(live, "where is hobbern yard?", level)
            sent = [r for r in stub.requests if r[-1]["content"] == "where is hobbern yard?"][-1][0]["content"]
            assert "hobbern yard" in sent and "grid twelve" in sent, "what the question found is shown as before"
            return "tollan pier" in sent, record.context.get("associations_withheld", 0)
        assert names() == (True, 0)
        _chat(live, "where is the vemplic?", "SECRET")
        lit, left_out = names()
        assert not lit and left_out >= 1
        assert names("SECRET") == (True, 0)


def test_d14b_nor_does_a_node_of_the_graph_under_the_older_render(tmp_path, monkeypatch):
    """`NEXUS_PROMPT_RENDER=legacy` shows the graph's most active nodes, claims or not: here no association row is
    stored at all, and the word is only in the running process."""
    monkeypatch.setenv("NEXUS_PROMPT_RENDER", "legacy")
    stub = Stub()
    with cl_rig.session(tmp_path, stub=stub) as live:
        _claim(live, "hobbern yard is at grid twelve")

        def shown(level=ND):
            live.services.state = NexusLoopState()
            for a, b in (("vemplic", "hobbern yard"), ("hobbern yard", "vemplic")):      # fired a minute ago, each time
                live.services.hippocampus.add_edge(SynapticEdge(a, b, weight=0.9, last_fired=time.time() - 60))
            record, _frames = _chat(live, "where is hobbern yard?", level)
            sent = [r for r in stub.requests if r[-1]["content"] == "where is hobbern yard?"][-1][0]["content"]
            assert "[CORTEX" in sent and "hobbern yard" in sent, sent[-600:]
            assert "  yard [" in sent, "a word of the question's own is never left out"
            return "vemplic" in sent, record.context.get("associations_withheld", 0)
        assert shown() == (True, 0), "one level: the older render shows what it always showed"
        _chat(live, "where is the vemplic?", "SECRET")
        seen, left_out = shown()
        assert not seen and left_out >= 1
        assert shown("SECRET") == (True, 0)


def test_d14c_nor_through_the_interceptor_which_can_declare_no_level(tmp_path):
    from backend.classification import SourceMarks
    from tests.test_w10c_interceptor import ANTHROPIC, Rig, ask, run

    async def go():
        async with Rig(tmp_path / "root", NEXUS_INTERCEPT_INJECT="on") as rig:
            services, seen = rig.inner._inject.services, []
            row = dict(weight=0.9, tier=1, granularity=Granularity.TOPIC)
            services.store.add(subject="hobbern yard", relation="is_at", object="grid twelve", source="human_assertion", **row)
            told = services.store.add(subject="hobbern yard", relation="co_activated", object="vemplic",
                                      source="hippocampus_consolidation", **row)
            services.store.add(subject="tollan pier", relation="was", object="granite", source="human_assertion", **row,
                               marks=SourceMarks(classification="SECRET", route="test"))
            for question in ("where is hobbern yard?", "what was tollan pier?", "where is hobbern yard?"):
                await rig.post(ANTHROPIC, ask(ANTHROPIC, stream=False, messages=[{"role": "user", "content": question}]))
                record = max((r for r in rig.records() if r.record_scope == "intercepted"), key=lambda r: r.ts)
                seen.append((record.classification, told in [i["belief_id"] for i in record.injected],
                             (record.context or {}).get("associations_withheld", 0) > 0))
            return seen
    assert run(go()) == [(None, True, False), ("SECRET", False, False), (None, False, True)]


# ---------------------------------------------------------------- D15, D16

def test_d15_the_check_over_the_whole_record_is_the_one_exception_and_names_records_by_id_alone(tmp_path):
    """An integrity check of part of the record would prove less, so `/lineage/verify` covers every level. Of a record
    that waits for its seal, or fails, it gives the id and nothing the record holds."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        live = _with(live, fill(live, sealed=False))
        held = live.held
        text = _get(live, "/lineage/verify").text
        assert all(r.lineage_id in text for r in held["records"].values()), text[:400]
        assert mixing(live) == ["/lineage/verify"], "no other answer names records of several levels, by id or otherwise"
        said = {WORDS[lvl][0] for lvl in WORDS} | {h for r in held["records"].values() for h in (r.query_hash, r.response_hash)}
        assert not [s for s in (*said, *VALID) if s in text]


def test_d16_the_deploy_verifier_reads_every_level_of_an_instance(mixed):
    """V13 looks for another tester's record in an instance's own list: a level it did not read is one it cannot
    answer for."""
    from scripts.verify_deploy import recent_records

    class Console:
        def json(self, method, path, body=None, **_more):
            resp = mixed.client.request(method, path, headers=mixed.bearer)
            return resp.status_code, resp.json()
    status, records = recent_records(Console())
    assert status == 200 and {r["lineage_id"] for r in records} == {r.lineage_id for r in mixed.services.lineage.recent(200)}

    class Refusing(Console):
        def json(self, method, path, body=None, **more):
            return (409, {"refused": "store_locked"}) if "classification" not in path else super().json(method, path, body, **more)
    assert recent_records(Refusing()) == (409, []), "a refusal that names no level is not read as an empty list"


# ---------------------------------------------------------------- D17

def quoting(live, planted: str = "vemplic") -> dict:
    """{a field of a cycle's result: the two answers that show it, status and cycle} for each field that can hold text."""
    from backend.memory.kairos import KairosCycleResult
    out = {}

    async def cycled(**_kw):
        return live.services.kairos.last_cycle
    live.services.kairos.run_one_cycle = cycled
    for f in dataclasses.fields(KairosCycleResult):
        held = [v for kind, v in (("str", planted), ("list", [planted]), ("dict", {planted: 1})) if kind in str(f.type)]
        if held:
            live.services.kairos.last_cycle = KairosCycleResult(**{f.name: held[0]})
            out[f.name] = [_get(live, "/kairos/status").text, _post(live, "/kairos/cycle").text]
    return out


def test_d17_no_text_of_a_cycle_that_can_quote_a_claim_is_shown_over_several_levels(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _chat(live, _question(ND))
        assert all("vemplic" in text for texts in quoting(live).values() for text in texts), "one level: all is shown"
        _chat(live, _question("SECRET"), "SECRET")
        said = quoting(live)
        shown = {name for name, texts in said.items() if any("vemplic" in text for text in texts)}
        assert shown == set(one_level.CYCLE_SAYS), "what may be shown is a closed list, each with its reason"
        for name in set(said) - shown:
            assert all(f'"{name}_withheld":"mixed_classification"' in text for text in said[name]), name
    assert all(one_level.CYCLE_SAYS.values())


def test_d17_the_first_claim_a_cycle_refused_is_not_quoted(tmp_path):
    """The gate's refusal quotes the term it refused, and the cycle's result carries the first."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _claim(live, "vemplic mast was copper plated by the northern crew under a grey tarpaulin at night", "SECRET")
        _chat(live, _question(ND))
        _chat(live, _question("SECRET"), "SECRET")
        graph = live.services.hippocampus
        for edge in list(graph.edges()):
            graph.add_edge(dataclasses.replace(edge, uses=9, episodes=9))
        body = _post(live, "/kairos/cycle").json()
        assert "northern crew" in live.services.kairos.last_cycle.refusal_first_reason, "the fixture is refused for it"
        assert body["consolidation_refused"] >= 1 and body["refusal_by_reason"], "the counts and the rule are still said"
        for text in (json.dumps(body), _get(live, "/kairos/status").text):
            assert "northern crew" not in text and "refusal_first_reason_withheld" in text


# ---------------------------------------------------------------- D18

#: What each route that is no GET is driven with, by a caller who names no level. One that asks the network, or
#: installs something, is driven unconfirmed: its refusal is the answer it gives here.
ACTS = {
    "/kb/seed/offline": {}, "/kb/seed/conceptnet": {"concepts": ["x"]}, "/kb/seed/wikidata": {"concepts": ["x"]},
    "/kb/trails/backfill/confirm": {}, "/kb/index/confirm": {"confirmed": True, "limit": 5}, "/kairos/cycle": {},
    "/commit": {"content": "a note", "confirmed": True}, "/search/execute": {"query": "the weather?", "confirmed": False},
    "/kb/dedup/confirm": {"subject_a": "a", "relation_a": "b", "object_a": "c", "subject_b": "d", "relation_b": "e",
                          "object_b": "f", "keep": "a", "confirmed": True},
    "/outcome/confirm": {"event_type": "review", "decision": "x", "direction": "neutral", "references": {"belief_ids": [1]},
                         "confirmed": True},
    "/kb/assert/confirm": {"sentence": "The dose was 600mg.", "confirmed": True}, "/kb/assert/shape": {"sentence": "The dose was 600mg."},
    "/kb/outside/find": {"word": "mercury", "confirmed": False}, "/kb/outside/statements": {"look": "none", "item": "Q1", "confirmed": False},
    "/kb/outside/keep": {"look": "none", "keep": [0], "confirmed": False}, "/search/engine": {},
    "/search/confirm": {"query": "what is the weather today?", "confirmed": True},
    "/model/override": {"model": "code", "lock": False}, "/governance/envelope/confirm": {},
    "/governance/components/confirm": {}, "/governance/revocations/confirm": {}, "/console/session": {},
    "/chat": {"message": "is anything held?"},
}


def acts(live) -> dict:
    """{path: its answers} for every route that is no GET, driven with `ACTS`."""
    out = {}
    for route in list(live.client.app.routes):
        for method in sorted(set(getattr(route, "methods", None) or ()) - {"GET", "HEAD", "OPTIONS"}):
            assert route.path in ACTS, f"{method} {route.path} is answered for by nothing here: add what drives it"
            out.setdefault(route.path, []).append(live.client.request(method, route.path, headers=live.bearer,
                                                                      json=ACTS[route.path]))
    return out


def says(x) -> set:
    """Every level an answer says something in it is at."""
    if isinstance(x, dict):
        own = {v for k, v in x.items() if k in ("classification", "marking_in_force") and isinstance(v, str)}
        return own | {v for k, v in x.items() if k == "levels" for v in v} | set().union(*map(says, x.values()), set())
    return set().union(*map(says, x), set()) if isinstance(x, list) else set()


def unsaid(live) -> list:
    """The routes that answer with a marked level's words and do not say it. A turn's stream names its record, whose
    classification is the stream's."""
    out = []
    for path, answers in {**drive(live), **acts(live)}.items():
        for resp in answers:
            marked = {lvl for lvl in levels_in(live, resp.text) if lvl != ND}
            kind = resp.headers.get("content-type", "").split(";")[0]
            said = says(resp.json()) if kind == "application/json" else {
                live.services.lineage.get(data["lineage_id"]).classification
                for event, data in cl_rig._frames(resp) if event == "done"} if kind == "text/event-stream" else set()
            if not marked <= said:
                out.append(path)
    return sorted(set(out))


def test_d18_an_answer_that_holds_a_marked_levels_words_says_the_level(tmp_path):
    """Every turn here was SECRET, so nothing is refused, and a reader who named no level is shown SECRET words."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        live = _with(live, fill(live, levels=("SECRET",)))
        assert unsaid(live) == ["/lineage/{lineage_id}/proof"], "of one record, asked for by id"
        assert not [r for r in drive(live)["/lineage/{lineage_id}/proof"] if "vemplic" in r.text], "and it holds no word"

        @live.client.app.get("/planted/view")
        async def planted():
            return {"busiest": sorted(live.services.hippocampus.nodes)}
        assert unsaid(live) == ["/lineage/{lineage_id}/proof", "/planted/view"]


def test_d18_the_answer_to_a_consent_names_the_questions_of_that_ones_level_alone(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        secret, plain = _question("SECRET"), "what is the weather today?"
        _chat(live, secret, "SECRET")

        def confirm(query, confirmed=True):
            body = _post(live, "/search/confirm", query=query, confirmed=confirmed).json()
            return body["status"], body["pending"], body["classification"], body["other_levels"]
        assert confirm(secret) == ("consent_granted", [secret], "SECRET", [])
        assert confirm(plain) == ("consent_granted", [plain], ND, ["SECRET"]), "asked by no turn, and marked by nobody"
        assert confirm(plain, False) == ("consent_revoked", [], ND, ["SECRET"])
        assert confirm(secret, False) == ("consent_revoked", [], "SECRET", [])


# ---------------------------------------------------------------- D19

class Failing(Stub):
    """A model server that is down until it is told otherwise."""
    down = True

    async def stream_chat(self, model, messages, num_ctx):
        if self.down:
            raise httpx.ConnectError("All connection attempts failed")
        async for piece in super().stream_chat(model, messages, num_ctx):
            yield piece


@pytest.mark.parametrize("failure", ["the store cannot be read", "the model is down", "the record cannot be written"])
def test_d19_a_turn_that_left_no_record_counts_for_good(tmp_path, monkeypatch, failure):
    """Its question is counted and its words are in the graph before anything is answered. Five of one kind make a
    row of the store, which any question can find; and a restart forgets what only the process knew."""
    stub = Failing()
    with cl_rig.session(tmp_path, stub=stub) as live:
        stub.down = failure == "the model is down"
        lineage = live.services.lineage

        def broken(*_a, **_k):
            raise OSError("the disk cannot be read or written")
        with monkeypatch.context() as patch:
            if failure == "the store cannot be read":
                patch.setattr(live.services.retriever, "retrieve", broken)
            if failure == "the record cannot be written":
                patch.setattr(lineage, "record_turn", broken)
            for _ in range(5):
                live.services.state = NexusLoopState()
                with contextlib.suppress(httpx.ConnectError, OSError):       # the test client raises what the server logs
                    live.client.post("/chat", headers=live.bearer,
                                     json={"message": _question("SECRET"), "classification": "SECRET"})
        stub.down = False
        assert lineage.count() == 0
        _post(live, "/kairos/cycle")
        assert "vemplic" in {t.object for t in live.services.store.all()}, "the fixture writes the question's words"
        live.services.state = NexusLoopState()
        record, frames = _chat(live, "what is the procedural step for a new starter?")
        sent = json.dumps([r for r in stub.requests if "new starter" in r[-1]["content"]][-1])
        assert "vemplic" not in sent + json.dumps(frames) and record.classification is None
        assert record.context["associations_withheld"] >= 2, "and the record says that something was left out"
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        assert _get(live, "/graph/snapshot").json()["levels"] == ["SECRET", ND]
        body = _get(live, "/kb/as-of", date=LATER).json()
        assert "vemplic" not in json.dumps(body) and body["withheld_associations"] >= 2


def test_d19_a_turn_whose_client_went_away_counts_from_its_first_word(tmp_path):
    """The words of the claims a turn is shown are in the graph before its first frame leaves. The request declared
    nothing and was never answered: only the claim is marked."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _claim(live, "vemplic mast was copper", "SECRET")
        services = live.services

        async def leave():
            turn = run_turn(services.state, _question("SECRET"), retriever=services.retriever, lineage=services.lineage,
                            hippocampus=services.hippocampus, provider=services.provider, kernel=services.kernel)
            async for _frame, _state in one_level.turn_frames(services, None, turn):
                break
            await turn.aclose()
        asyncio.run(leave())
        assert services.lineage.count() == 0 and "vemplic mast" in services.hippocampus.nodes
        assert _get(live, "/graph/snapshot").json()["metadata"]["classification"] == "SECRET"


def test_d19_and_so_does_one_that_nobody_marked(tmp_path):
    """The graph then holds its words beside a SECRET turn's: two levels, though one record says one."""
    stub = Failing()
    with cl_rig.session(tmp_path, stub=stub) as live:
        with contextlib.suppress(httpx.ConnectError):
            live.client.post("/chat", headers=live.bearer, json={"message": _question(ND)})
        stub.down = False
        _chat(live, _question("SECRET"), "SECRET")
        assert _get(live, "/graph/snapshot").json()["levels"] == ["SECRET", ND]


def test_d19_the_records_of_an_older_instance_count_too(tmp_path):
    """Its turns were recorded before the store kept a level, and the graph holds their words."""
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _chat(live, _question(ND))
        live.services.store.conn.execute("DELETE FROM turn_levels")
        live.services.store.conn.commit()
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _chat(live, _question("SECRET"), "SECRET")
        assert live.services.store.turn_levels() == ["SECRET"]
        assert _get(live, "/graph/snapshot").json()["levels"] == ["SECRET", ND]


def test_d19_nor_is_a_retrieval_no_client_recorded_forgotten(tmp_path):
    from backend.mcp.mcp_server import build_server
    runtime = _runtime(tmp_path)
    rt = build_server(runtime, with_lifespan=False)
    try:
        store = runtime.services.store
        _call(rt, "nexus_assert_confirm", sentence="hobbern yard is at grid twelve", confirmed=True)
        store.add(subject="vemplic", relation="co_activated", object="hobbern yard", weight=0.9, tier=1,
                  granularity=Granularity.SESSION, source="hippocampus_consolidation")
        assert "vemplic" in json.dumps(_call(rt, "nexus_retrieve", question="where is hobbern yard?"))
        _call(rt, "nexus_retrieve", question=_question("SECRET"), classification="SECRET")          # and never recorded
        assert "vemplic" not in json.dumps(_call(rt, "nexus_retrieve", question="where is hobbern yard?"))
        assert runtime.services.lineage.count() == 0
    finally:
        runtime.services.store.close()


def test_d19_a_level_kept_in_a_pass_that_was_undone_is_kept_again(tmp_path):
    """One transaction for a whole pass takes back what was written in it, and the store may not think it kept."""
    from backend.kb.tiered_store import TripleStore
    store = TripleStore(tmp_path / "kb.db")
    with pytest.raises(OSError), store.deferred_pass():
        store.turn_at("SECRET")
        raise OSError("the pass could not be finished")
    assert store.turn_levels() == []
    store.turn_at("SECRET")
    store.turn_at("SECRET")
    store.turn_at(None)
    again = TripleStore(tmp_path / "kb.db")                # another connection: what it reads was committed
    assert sorted(again.turn_levels(), key=str) == [None, "SECRET"]


# ---------------------------------------------------------------- D20

#: Where a document states the version of the recall's or as-of's contract. A new statement is added here.
STATED = {("CLAUDE.md", "recall"), ("docs/CONTRACTS.md", "recall"), ("docs/CONTRACTS.md", "as-of"),
          ("docs/INTEGRATION_REFERENCE.md", "recall"), ("docs/INTEGRATION_REFERENCE.md", "as-of"),
          ("docs/INTEGRATION_REFERENCE.html", "recall"), ("docs/INTEGRATION_REFERENCE.html", "as-of"),
          ("scripts/uat_simulate.py", "recall")}


def versions_stated(name: str, text: str) -> list:
    """(the document, the contract, the version) for each `contract version N` whose nearest contract named before it,
    in its own paragraph, is the recall or as-of."""
    out, contracts = [], r"recall|as-of|AS-1b|\bdone\b|record_failed"
    for paragraph in re.split(r"\n\s*\n|\n(?=#)", re.sub(r"<[^>]+>|[`*]", "", text)):
        words = " ".join(paragraph.split())
        for m in re.finditer(r"contract[_ ]version[ :]+(\d+)", words):
            named = re.findall(contracts, words[:m.start()], re.IGNORECASE)
            about = {"recall": "recall", "as-of": "as-of", "as-1b": "as-of"}.get(named[-1].lower() if named else "")
            if about:
                out.append((name, about, int(m.group(1))))
    return out


def test_d20_the_documents_state_each_contracts_version_as_the_code_has_it():
    from pathlib import Path

    from backend.kb.as_of import CONTRACT_VERSION as AS_OF
    from backend.memory.lineage import RECALL_CONTRACT_VERSION
    root, now = Path(__file__).resolve().parent.parent, {"recall": RECALL_CONTRACT_VERSION, "as-of": AS_OF}
    said = [s for name in sorted({name for name, _ in STATED}) if (root / name).is_file()
            for s in versions_stated(name, (root / name).read_text(encoding="utf-8"))]
    assert [s for s in said if s[2] != now[s[1]]] == []
    assert {s[:2] for s in said} == {s for s in STATED if (root / s[0]).is_file()}, "each statement is found where it was"


def test_d20_witness_a_statement_left_behind_is_named():
    planted = "Every answer that rested on it: `GET /belief/{id}/recall`, paginated.\nIt is **contract version 1**.\n\n"
    assert versions_stated("a page", planted + "`done` is contract version 9.") == [("a page", "recall", 1)]
    assert versions_stated("a page", "<p>As-of: what was held.</p> <code>contract_version: 7</code>") == [("a page", "as-of", 7)]


# ---------------------------------------------------------------- D21

def test_d21_a_source_marked_since_takes_the_records_it_was_shown_in_with_it_in_every_view(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        bid, _ = _claim(live, "vemplic mast was copper"), _claim(live, "quillon lamp was green")
        about = {"decision_boundary": "close", "accountable": "someone", "actor_id": "someone"}
        record, _ = _chat(live, _question("SECRET"), work_unit="unit-1", **about)
        live.services.state = NexusLoopState()
        other, _ = _chat(live, "what of the quillon lamp?", work_unit="unit-2", **about)
        acts = [_post(live, "/outcome/confirm", event_type="review", decision="approved", direction="neutral",
                      confirmed=True, references={"lineage_id": rec.lineage_id}, notes="it holds",
                      actor_id="someone").json()["event_id"] for rec in (record, other)]
        for asked in (_question("SECRET"), "what of the quillon lamp?"):
            _post(live, "/search/confirm", query=asked, confirmed=True)
        records = {"/lineage/recent": {}, "/events/recent": {}, "/search/pending": {}, "/work-units/events": {},
                   f"/belief/{bid}/recall": {}, f"/belief/{bid}/provenance": {}}
        mine = {record.lineage_id, "vemplic", "unit-1", acts[0]}

        def of_mine(path, **asked) -> list:
            answer = _get(live, path, **asked)
            assert answer.status_code == 200, (path, asked, answer.text[:200])
            return sorted(m for m in mine if m in answer.text)
        assert all(of_mine(path) for path in records), "the fixture must put the record in each"
        assert all(_get(live, path).json()["classification"] == ND for path in records)
        assert _claim(live, "vemplic mast was copper", "SECRET") == bid
        assert {path: of_mine(path, classification=ND) for path in records} == {path: [] for path in records}
        assert all(of_mine(path, classification="SECRET") for path in records)
        for path in list(records)[:4]:
            answer = _get(live, path)
            assert answer.status_code == 409 and answer.json()["levels"] == ["SECRET", ND], (path, answer.text[:200])
        listed = _get(live, "/lineage/recent", classification="SECRET").json()
        assert [r["lineage_id"] for r in listed["records"]] == [record.lineage_id] and listed["total"] == 1
        assert listed["records"][0]["classification"] is None, "what was sealed is said as it was"
        assert listed["records"][0]["marking_in_force"] == "SECRET", "beside the level it is at"
        assert _get(live, f"/lineage/{record.lineage_id}").json()["marking_in_force"] == "SECRET"


def test_d21_a_source_marked_while_the_model_was_answering_counts_from_the_records_first_moment(tmp_path):
    class Marks(Stub):
        async def stream_chat(self, model, messages, num_ctx):
            async for piece in super().stream_chat(model, messages, num_ctx):
                assert live.services.store.add(
                    subject="vemplic mast", relation="was", object="copper", weight=0.9, tier=1, source="human_assertion",
                    granularity=Granularity.TOPIC, marks=one_level_marks("SECRET")) == bid
                yield piece
    with cl_rig.session(tmp_path, stub=Marks()) as live:
        bid = _claim(live, "vemplic mast was copper")
        record, _ = _chat(live, _question("SECRET"))
        assert bid in [i["belief_id"] for i in record.injected] and record.classification is None, "shown before it was marked"
        listed = _get(live, "/lineage/recent").json()
        assert (listed["classification"], listed["other_levels"], listed["total"]) == ("SECRET", [], 1)
        assert [r["marking_in_force"] for r in listed["records"]] == ["SECRET"]
        assert _get(live, "/lineage/recent", classification=ND).json()["records"] == []


def one_level_marks(level: str):
    from backend.classification import SourceMarks
    return SourceMarks(route="test", classification=level)


@pytest.mark.parametrize("seed", range(4))
def test_d21_the_statements_and_a_plain_reading_put_each_record_at_the_same_level(tmp_path, seed):
    """`one_level.in_force` reads one record's sources and their marks; the lists do it in SQL over the whole store."""
    import random
    from backend.classification import LEVELS
    from tests.test_ls_learning_state import FIXTURE_TURN
    rng = random.Random(seed)
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        svc, records = live.services, []

        def claim(n, level=None):
            return svc.store.add(subject=f"claim {n}", relation="is_at", object="grid twelve", weight=0.9, tier=1,
                                 granularity=Granularity.TOPIC, source="human_assertion",
                                 marks=one_level_marks(level) if level else None)
        for step in range(90):
            n = rng.randrange(12)
            if rng.random() < 0.45:
                claim(n, rng.choice([None, *LEVELS]))
                continue
            shown = sorted({claim(rng.randrange(12)) for _ in range(rng.randrange(4))})
            marks = svc.store.marks_in_force(shown) if rng.random() < 0.7 else {}        # or marked while the turn ran
            sealed = one_level.highest([m.get("classification") for m in marks.values()] + [rng.choice([None, None, *LEVELS])])
            records.append(svc.lineage.record_turn(**{
                **FIXTURE_TURN, "query": f"question {step % 7}", "classification": sealed,
                "injected": [{"belief_id": b, "weight_at_injection": 0.9, "tier_at_injection": 1, "cited": True,
                              **marks.get(b, {})} for b in shown]}))
        plain = {r.lineage_id: one_level.in_force(svc, r) for r in records}
        moved = sum(plain[r.lineage_id] != one_level.named(r.classification) for r in records)
        assert moved >= 5 and len(set(plain.values())) >= 4, "the fixture must move some, and hold several levels"
        named = one_level.named
        assert {i: named(v) for i, v in svc.lineage.levels_of(plain).items()} == plain
        assert set(map(named, svc.lineage.levels())) == set(plain.values())
        newest = sorted(records, key=lambda r: r.ts, reverse=True)
        for level in one_level.VALID:
            want = [r.lineage_id for r in newest if plain[r.lineage_id] == level]
            assert sorted(r.lineage_id for r in svc.lineage.recent(500, level=level)) == sorted(want), level
            assert svc.lineage.count(level=level) == len(want)
        for bid in {i["belief_id"] for r in records for i in r.injected}:
            mine = [r for r in records if bid in [i["belief_id"] for i in r.injected]]
            assert set(map(named, svc.lineage.levels_injecting(bid))) == {plain[r.lineage_id] for r in mine}
            for level in one_level.VALID:
                rows, total = svc.lineage.records_injecting(bid, level=level)
                want = sorted(r.lineage_id for r in mine if plain[r.lineage_id] == level)
                assert sorted(r["lineage_id"] for r in rows) == want and total == len(want)
        for asked, levels in svc.lineage.levels_asked(f"question {n}" for n in range(8)).items():
            want = {plain[r.lineage_id] for r in records if r.query_hash == _sha(asked)}
            assert set(map(named, levels)) == want and want, asked
        svc.lineage.conn.execute("DELETE FROM records_raised")                     # D23: an open works out the same again
        svc.lineage.conn.commit()
        lost = {i: named(v) for i, v in svc.lineage.levels_of(plain).items()}
        assert svc.lineage.raise_at_open() == sum(lost[i] != plain[i] for i in plain) >= 5
        assert {i: named(v) for i, v in svc.lineage.levels_of(plain).items()} == plain
        assert svc.lineage.raise_at_open() == 0, "and once"


# ---------------------------------------------------------------- D22

def _sha(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _told(live, stub, question: str) -> dict:
    """An unmarked turn in a new conversation: what the model was sent, what the reader was, and what is on record."""
    live.services.state = NexusLoopState()
    record, frames = _chat(live, question)
    listed = _get(live, "/lineage/recent", classification=ND).json()["records"]
    told = {"request": stub.requests[-2:], "frames": frames, "page": _get(live, f"/lineage/{record.lineage_id}").json(),
            "listed": next(r for r in listed if r["lineage_id"] == record.lineage_id)}
    text = re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|(?<!\.)\b[0-9a-f]{16,64}\b", "<id>", json.dumps(told))
    return json.loads(re.sub(r"\b1[0-9]{9}\.[0-9]+", "0.0", text))


def _differ(one, two, at: tuple = ()) -> list:
    """`(where, one, two)` for each place two answers differ."""
    if isinstance(one, dict) and isinstance(two, dict):
        return [d for k in sorted({*one, *two}) for d in _differ(one.get(k), two.get(k), (*at, k))]
    if isinstance(one, list) and isinstance(two, list) and len(one) == len(two):
        event = one[:1] if len(one) == 2 and isinstance(one[0], str) else []          # a frame: its name, not its place
        return [d for n, pair in enumerate(zip(one, two)) for d in _differ(*pair, (*at, *(event or [n])))]
    return [] if one == two else [(at, one, two)]


def _a_count(where: tuple, one, two) -> bool:
    """A count is over every level, as the contract says: what the learning step moved, and how much was left out."""
    return ("hebbian_update" in where or where[-1] == "associations_withheld") and all(
        v is None or type(v) is int for v in (one, two))


#: What the turns above asked, in two instances that differ in that alone, and how long before the unmarked turn.
APART = {"paired": (("hobbern is a yard", "tollan is a pier"), 6, 60.0,
                    {"together": ("is hobbern flooded by tollan?", "who runs the pier tonight?"),
                     "apart": ("is hobbern flooded tonight?", "who runs the pier by tollan?")}),
         "named": (("hobbern is a yard", "tollan is a pier"), 1, 60.0,
                   {"together": ("was hobbern flooded?",), "apart": ("was tollan flooded?",)}),
         "used of one name": (("hobbern was painted", "hobbern was fenced"), 1, 30 * 86400.0,
                              {"together": ("was hobbern painted?",), "apart": ("was hobbern fenced?",)})}


@pytest.mark.parametrize("render", ["narrow", "legacy"])
@pytest.mark.parametrize("words", APART)
def test_d22_the_prompt_of_an_unmarked_turn_says_nothing_of_the_words_a_turn_above_it_used(tmp_path, monkeypatch, words, render):
    """How strongly a name is lit is a number in the prompt, and it is made by every turn that lit it."""
    monkeypatch.setenv("NEXUS_PROMPT_RENDER", render)
    held, times, gap, arms = APART[words]
    sent = {}
    for above in ("SECRET", ND):
        for how, questions in arms.items():
            stub = Stub()
            with cl_rig.session(tmp_path / f"{above} {how}", stub=stub) as live:
                for said in held:
                    _claim(live, said)
                for asked in questions * times:
                    live.services.state = NexusLoopState()
                    _chat(live, asked, above)
                time.time.base += gap
                live.services.state = NexusLoopState()
                record, _ = _chat(live, "what is hobbern?")
                sent[above, how] = stub.requests[-2], record.context["activation"]
    assert sent["SECRET", "together"] == sent["SECRET", "apart"]
    assert "(act=" in sent["SECRET", "apart"][0][0]["content"], "it is still told its own words"
    if words != "paired":                               # at one level the numbers differ, or the line above says nothing
        assert sent[ND, "together"] != sent[ND, "apart"]


@pytest.mark.parametrize("above", ["SECRET", ND], ids=["above it", "at its level"])
def test_d22_an_unmarked_turn_is_told_nothing_of_which_words_a_turn_above_it_put_together(tmp_path, above):
    """Two instances whose other turns asked with the same words, and paired them differently. At one level the pairing
    is the instance's to use, and the answers must differ, or this says nothing."""
    held, times, gap, arms = APART["paired"]
    told = {}
    for how, questions in arms.items():
        stub = Stub()
        with cl_rig.session(tmp_path / how, stub=stub) as live:
            for said in held:
                _claim(live, said)
            for _ in range(times):
                for asked in questions:
                    live.services.state = NexusLoopState()
                    _chat(live, asked, above)
                time.time.base += gap
            told[how] = _told(live, stub, "what is hobbern?")
    found = [d for d in _differ(told["together"], told["apart"]) if not _a_count(*d)]
    if above == ND:
        assert any("citation_forecast" in where for where, _, _ in found), "what says the pairing is the forecast"
        assert told["together"]["page"]["forecast"] and "forecast_withheld" not in told["together"]["page"]["context"]
    else:
        assert found == [], found
        assert told["together"]["page"]["forecast"] is None and told["together"]["page"]["context"]["forecast_withheld"]


def test_d22_a_turn_at_the_highest_level_has_its_forecast_and_a_forecast_nobody_asked_for_is_not_withheld(tmp_path, monkeypatch):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _claim(live, "hobbern is a yard")
        _chat(live, "who runs hobbern?", "SECRET")
        def forecast(level) -> tuple:
            live.services.state = NexusLoopState()
            record, frames = _chat(live, "what is hobbern?", level)
            told = [data for event, data in frames if event == "done"][-1]
            return bool(record.forecast), "citation_forecast" in told, (record.context or {}).get("forecast_withheld")
        assert forecast("SECRET") == (True, True, None)
        assert forecast("OFFICIAL") == (False, False, True) == forecast(ND)
        monkeypatch.setenv("NEXUS_CITATION_FORECAST", "off")
        assert forecast("SECRET") == forecast(ND) == (False, False, None), "none was to be formed"


# ---------------------------------------------------------------- D24

class Reads(Stub):
    """One answer says two things of hobbern, and they are read out of it into the store: claims nobody asserted, which
    the rows that other turns' words make can stand above."""
    ASKED, SAID = "tell me of the crates", "Hobbern was painted. Hobbern was flooded."

    async def stream_chat(self, model, messages, num_ctx):
        self.requests.append([dict(m) for m in messages])
        given = messages[-1]["content"]
        if given == self.ASKED:
            yield self.SAID
        elif self.SAID in given:
            yield json.dumps([{"subject": "hobbern", "relation": "was", "object": said, "confidence": 0.9} for said in ("painted", "flooded")])
        else:
            yield "Nothing is held."


def _words(n: int) -> list:
    """`n` words that nothing here holds, the same each time."""
    import random
    rng = random.Random(3)
    parts = ("ba", "do", "fe", "gu", "hi", "jo", "ka", "lu", "me", "ni", "po", "ra", "se", "tu", "vo", "wy")
    return ["".join(rng.choice(parts) for _ in range(3)) + "n" for _ in range(n)]


@pytest.mark.memory_as_of("1.4.0")
@pytest.mark.parametrize("above", ["SECRET", ND], ids=["above it", "at its level"])
def test_d24_the_rows_that_turns_above_it_made_take_no_place_from_a_turns_own_claims(tmp_path, above):
    """Nine days' turns named hobbern in one instance and tollan in the other, beside the same fourteen words, seven at a
    time, and the pier's wall in both; the idle cycle wrote what they said together as rows: fourteen on hobbern, above two
    claims that an answer had left. At one level the rows are the instance's to use, and there they do take a claim's place,
    or this says nothing."""
    told, beside = {}, _words(14)
    for named in ("hobbern", "tollan"):
        stub = Reads()
        with cl_rig.session(tmp_path / named, stub=stub) as live:
            _claim(live, "tollan is a pier")
            _claim(live, "hobbern is a yard")
            live.services.state = NexusLoopState()
            _chat(live, Reads.ASKED)
            for _ in range(9):
                for asked in (f"is {named} {' '.join(beside[:7])}?", f"is {named} {' '.join(beside[7:])}?", "is the pier by the wall?"):
                    live.services.state = NexusLoopState()
                    _chat(live, asked, above)
                time.time.base += 13 * 3600.0
            _post(live, "/kairos/cycle")
            live.services.state = NexusLoopState()
            _chat(live, "good morning")                                        # takes the cycle's own frames away
            told[named] = _told(live, stub, "was hobbern yard painted near the pier wall?")
    prompt, found = told["hobbern"]["request"][0][0]["content"], [d for d in _differ(*told.values()) if not _a_count(*d)]
    if above == ND:
        assert "(hobbern was flooded)" not in prompt and "(hobbern was flooded)" in told["tollan"]["request"][0][0]["content"]
        return
    assert "(hobbern was painted)" in prompt and "(hobbern was flooded)" in prompt
    assert found == [], found
    left_out = [told[named]["page"]["context"]["associations_withheld"] for named in ("hobbern", "tollan")]
    assert left_out[0] > left_out[1] > 0, ("the rows are there, and counted", left_out)


@pytest.mark.parametrize("above", ["SECRET", ND], ids=["above it", "at its level"])
def test_d24_an_offer_to_search_says_nothing_of_how_the_graph_is_lit_to_a_turn_below(tmp_path, monkeypatch, above):
    """Six turns named hobbern in one instance and tollan in the other, each beside seven words of its own; then twelve
    days and a restart. The graph round the word that was named is wide and faint (a mean of 0.39, against 0.98 round the
    other), and a faint one is an offer: under 0.15 as shipped, which takes twenty turns, and under 0.7 here."""
    monkeypatch.setattr("backend.tools.search.GAP_DENSITY_THRESHOLD", 0.7)
    told, words = {}, _words(42)
    for named in ("hobbern", "tollan"):
        with cl_rig.session(tmp_path / named, stub=Stub()) as live:
            _claim(live, "hobbern is a yard")
            _claim(live, "tollan is a pier")
            for n in range(6):
                live.services.state = NexusLoopState()
                _chat(live, f"was {named} {' '.join(words[7 * n:7 * n + 7])}?", above)
                time.time.base += 60.0
            now = time.time.base + 12 * 86400.0
        stub = Stub()
        with cl_rig.session(tmp_path / named, stub=stub) as live:                                  # the restart
            time.time.base = now
            _chat(live, "good morning")
            told[named] = _told(live, stub, "what is hobbern?")
    offered = {named: [d["reasons"] for e, d in one["frames"] if e == "kb_pressure_alert"] for named, one in told.items()}
    if above == ND:
        assert [r.split(":")[0] for r in offered["hobbern"][0]] == ["low_gap_density"] and offered["tollan"] == []
        return
    assert offered == {"hobbern": [], "tollan": []}
    found = [d for d in _differ(*told.values()) if not _a_count(*d)]
    assert found == [], found


class Installed(Stub):
    """Every model the router can choose is here, so what it chose is what answers."""

    async def list_models(self):
        from backend.router.model_registry import default_registry
        return [p.name for p in default_registry.all()]


@pytest.mark.parametrize("above", ["SECRET", ND], ids=["above it", "at its level"])
@pytest.mark.parametrize("words", ["python django fastapi javascript syntax compile variable",
                                   "patient diagnosis clinical therapy symptom medication infection"], ids=["code", "health"])
def test_d24_which_model_answers_says_nothing_of_the_words_turns_above_it_used(tmp_path, words, above):
    """The router reads which kind of word is lit most. Three turns named hobbern in one instance and tollan in the
    other, beside words of code or of health; then a question about hobbern that holds neither. At one level the words
    are the instance's to use, and there they do pick the model, or this says nothing."""
    told = {}
    for named in ("hobbern", "tollan"):
        stub = Installed()
        with cl_rig.session(tmp_path / named, stub=stub) as live:
            asyncio.run(live.services.kernel.registry.sync_pulled_state(stub))
            _claim(live, "hobbern is a yard")
            _claim(live, "tollan is a pier")
            for _ in range(3):
                live.services.state = NexusLoopState()
                _chat(live, f"is {named} {words}?", above)
                time.time.base += 60.0
            live.services.state = NexusLoopState()
            _chat(live, "good morning")
            told[named] = _told(live, stub, "what is hobbern?")
    routed = [[d["capability"] for e, d in one["frames"] if e == "model_routed"] for one in told.values()]
    if above == ND:
        assert routed[0] != routed[1], "at its level the words round hobbern pick the model"
        return
    assert routed == [["general_reasoning"]] * 2
    found = [d for d in _differ(*told.values()) if not _a_count(*d)]
    assert found == [], found


@pytest.mark.parametrize("above", ["SECRET", ND], ids=["above it", "at its level"])
@pytest.mark.parametrize("channel", ["semantic", "trail"])
def test_d24_nor_does_one_through_the_two_channels_that_are_off_as_shipped(tmp_path, monkeypatch, channel, above):
    """Each has one place to give. The association row is the nearer to the question, and the first by its relation's
    name: it has the place where it may be shown, and below the highest level the claim has. A relation the operator
    keeps out of the index has it in neither."""
    from backend.kb.retriever import TripleRetriever
    from backend.kb.semantic_index import SemanticIndex
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        kept_out, claim = _claim(live, "hobbern is a yard"), _claim(live, "hobbern was painted")
        row, store = _associate(live, "hobbern", "tollan"), live.services.store
        _chat(live, "good morning", above)
        monkeypatch.setenv("NEXUS_SEMANTIC_SLOTS", "1")
        monkeypatch.setenv("NEXUS_SEMANTIC_INDEX_EXCLUDE", "is_a")
        monkeypatch.setenv("NEXUS_TRAIL_SLOTS", "1")
        if channel == "semantic":
            index = SemanticIndex(store, dim=2)
            index.upsert(kept_out, "kept out", (1.0, 0.0), model="by hand")
            index.upsert(row, "the row", (1.0, 0.01), model="by hand")
            index.upsert(claim, "the claim", (0.9, 0.1), model="by hand")
            got = TripleRetriever(store, semantic=index).retrieve("where are the crates?", query_embedding=(1.0, 0.0))
        else:
            trails = SimpleNamespace(active_map=lambda: {"is_a": {"co_activated", "was"}})
            got = TripleRetriever(store, trails=trails).retrieve("where is the yard?")
        assert [h.triple.id for h in got if h.triple.id in (row, claim)] == [row if above == ND else claim]


def test_d24_what_was_left_out_is_counted_when_nothing_is_left(tmp_path):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        _associate(live, "vemplic", "hobbern")
        _chat(live, "good morning", "SECRET")
        live.services.state = NexusLoopState()
        record, _ = _chat(live, "where is the vemplic?")
        assert record.injected == () and record.context["associations_withheld"] == 1


# ---------------------------------------------------------------- D25

def _read_out(live, subject: str, object_: str) -> int:
    """A claim of the kind an answer leaves behind."""
    return live.services.store.add(subject=subject, relation="is_at", object=object_, weight=0.8, tier=2,
                                   granularity=Granularity.TURN, source="extraction")


@pytest.mark.memory_as_of("1.4.0")
@pytest.mark.parametrize("above", ["SECRET", ND], ids=["above it", "at its level"])
def test_d25_the_class_beside_a_name_is_that_of_a_claim_its_turn_may_be_shown(tmp_path, above):
    """A person stated something of one of two names. The prompt names both, each with the best class of the claims that
    hold it: `asserted` for the one the statement is about, to a turn that may be told of the statement."""
    told = {}
    for named in ("hobbern yard", "tollan pier"):
        stub = Stub()
        with cl_rig.session(tmp_path / named, stub=stub) as live:
            _read_out(live, "hobbern yard", "grid twelve")
            _read_out(live, "tollan pier", "grid ninety")
            _claim(live, f"{named} was painted", above)
            live.services.state = NexusLoopState()
            _chat(live, "good morning")
            told[named] = _told(live, stub, "what is at grid twelve and at grid ninety?")
    prompts = [one["request"][0][0]["content"] for one in told.values()]
    if above == ND:
        assert "hobbern yard (act=" in prompts[0] and "src=asserted" in prompts[0] and prompts[0] != prompts[1]
        return
    assert all("hobbern yard (act=" in p and "tollan pier (act=" in p and "src=asserted" not in p for p in prompts)
    found = [d for d in _differ(*told.values()) if not _a_count(*d)]
    assert found == [], found


@pytest.mark.memory_as_of("1.4.0")
def test_d25_nor_through_mcp(tmp_path):
    from backend.mcp.mcp_server import build_server
    blocks = {}
    for named in ("hobbern yard", "tollan pier"):
        runtime = _runtime(tmp_path / named)
        try:
            live = SimpleNamespace(services=runtime.services)
            _read_out(live, "hobbern yard", "grid twelve")
            _read_out(live, "tollan pier", "grid ninety")
            rt = build_server(runtime, with_lifespan=False)
            _call(rt, "nexus_assert_confirm", sentence=f"{named} was painted", confirmed=True, classification="SECRET")
            blocks[named] = _call(rt, "nexus_retrieve", question="what is at grid twelve and at grid ninety?")["block"]
        finally:
            runtime.services.store.close()
    assert "hobbern yard (act=" in blocks["hobbern yard"] and blocks["hobbern yard"] == blocks["tollan pier"]


def test_d25_a_name_is_shown_and_classed_by_the_claims_at_or_below_its_turn(tmp_path):
    """The rule itself: the best class among the live claims no higher than the turn, or than the lowest claim that
    holds the name, which is the level the name then brings its record to."""
    from backend.classification import SourceMarks
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        store = live.services.store
        def add(name, relation, object_, source, level=None):
            store.add(subject=name, relation=relation, object=object_, weight=0.8, tier=2, granularity=Granularity.TURN,
                      source=source, marks=SourceMarks(classification=level, route="test") if level else None)
        for name, claims in {"quillon": (("extraction", None), ("human_assertion", "SECRET")),
                             "vemplic": (("extraction", "SECRET"), ("human_assertion", "TOP SECRET")),
                             "brastor": (("extraction", None), ("wikidata", "OFFICIAL"), ("human_assertion", "SECRET"))}.items():
            for n, (source, level) in enumerate(claims):
                add(name, "is_at", f"grid {name} {n}", source, level)
        add("tollan", "is_at", "grid tollan", "extraction")
        assert store.archive("tollan", "is_at", "grid tollan") == 1
        add("tollan", "was", "painted", "human_assertion", "SECRET")
        names = ["quillon", "vemplic", "brastor", "tollan"]
        assert store.surface_classes(names) == {"quillon": "asserted", "vemplic": "asserted", "brastor": "asserted", "tollan": "asserted"}
        assert store.surface_classes(names, level=None) == {"quillon": "extraction", "vemplic": "extraction", "brastor": "extraction"}
        assert store.surface_classes(names, level="OFFICIAL") == {"quillon": "extraction", "vemplic": "extraction", "brastor": "external"}
        assert store.surface_classes(names, level="SECRET") == {"quillon": "asserted", "vemplic": "extraction", "brastor": "asserted",
                                                                "tollan": "asserted"}


# ---------------------------------------------------------------- D23

@contextlib.contextmanager
def _a_build_before_the_markings(monkeypatch):
    """What is written meanwhile is written as such a build writes it: it keeps no level, reads no mark and raises
    nothing. A store it opened is this build's again afterwards, and nothing refuses either."""
    from backend.kb.tiered_store import TripleStore
    from backend.memory.lineage import LineageStore
    with monkeypatch.context() as older:
        older.setattr(TripleStore, "turn_at", lambda self, level: None)
        older.setattr(TripleStore, "marks_in_force", lambda self, belief_ids: {})
        older.setattr(TripleStore, "marking_of_names", lambda self, names, **more: None)
        older.setattr(LineageStore, "_raise_if_marked", lambda self, lineage_id, sealed: None)
        yield


def test_d23_a_record_an_older_build_wrote_is_at_its_sources_level_once_this_one_opens_the_store(tmp_path, monkeypatch):
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        plain = [_chat(live, "where is hobbern yard?")[0].lineage_id]
        bid = _claim(live, "vemplic mast was copper", "SECRET")
    with cl_rig.session(tmp_path, stub=Stub()) as live, _a_build_before_the_markings(monkeypatch):
        late, _ = _chat(live, _question("SECRET"))
        assert bid in [i["belief_id"] for i in late.injected] and late.classification is None, "shown, and no one knew"
        assert "SECRET" not in live.services.store.turn_levels()
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        assert _get(live, f"/lineage/{late.lineage_id}").json()["marking_in_force"] == "SECRET"
        refused = _get(live, "/lineage/recent")
        assert refused.status_code == 409 and refused.json()["levels"] == ["SECRET", ND]
        below = _get(live, "/lineage/recent", classification=ND)
        assert [r["lineage_id"] for r in below.json()["records"]] == plain and "vemplic" not in below.text
        above = _get(live, "/lineage/recent", classification="SECRET").json()["records"]
        assert [(r["lineage_id"], r["classification"], r["marking_in_force"]) for r in above] == [(late.lineage_id, None, "SECRET")]
        assert _get(live, "/graph/snapshot").status_code == 409, "its words are in the graph"
        live.services.state = NexusLoopState()
        record, _ = _chat(live, "where is hobbern yard?")
        assert record.classification is None and record.context["forecast_withheld"] is True, "and a turn is below it"
        assert _get(live, "/lineage/verify").json()["layers"]["row"]["failures"] == [], "nothing sealed is touched"


def test_d23_a_store_with_nothing_marked_is_opened_without_reading_its_records_or_writing_a_level(tmp_path, monkeypatch):
    """The open looks for a mark first: on nearly every instance there is none, and that is all it reads."""
    with cl_rig.session(tmp_path, stub=Stub()) as live, _a_build_before_the_markings(monkeypatch):
        _chat(live, "where is hobbern yard?")
    with cl_rig.session(tmp_path, stub=Stub()) as live:
        assert live.services.store.turn_levels() == [] and live.services.lineage.levels() == [None]
        asked, conn = [], live.services.lineage.conn

        class Watched:
            def execute(self, sql, *more):
                asked.append(sql)
                return conn.execute(sql, *more)
        live.services.lineage.conn = Watched()
        try:
            assert live.services.lineage.raise_at_open() == 0 and len(asked) == 1 and "source_marks" in asked[0]
        finally:
            live.services.lineage.conn = conn
