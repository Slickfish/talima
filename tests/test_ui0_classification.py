"""UI-0 B3 (Amendment 14; run/specs/UI-0.md) — the marking on a record and on a source.

The levels are the PSPF's. A record takes the highest marking of what the model was shown: what the request declares,
the sources it injected, and the answers its history carries. A source keeps the grade and the marking it was admitted
with, and the record seals the ones the model was given, not today's.

    C1   the vocabulary is closed and ordered; nothing is defaulted; an unknown level is never read as one
    C2   every route that takes a classification refuses an unknown one by name, storing and recording nothing; the
         population is derived from the route table, and a planted route that skips the check is named
    C3   a record that states nothing is the record it was, byte for byte (a literal computed before B3)
    C4   the record's classification is the highest of the request's and the injected sources'; NULL when none is
    C5   a marking or a grade added, changed or taken away in a sealed record is named, in every direction
    C6   a source's classification is the highest ever declared and its reliability the latest supplied; saying
         nothing changes neither
    C7   a claim and its mark commit together or not at all
    C8   the grade in the record is the one the model was given, not today's
    C9   the history carries its marking, and a new session carries none
    C10  a claim read out of a marked answer keeps the marking when the session is gone
    C11  MCP: both doors take the marking, and the grade sealed is the one at retrieval
    C12  the interceptor's record carries what its injected sources carry
    C13  a tombstone keeps the marking: a disposed record never reads as undeclared
    C14  `operation` is a unit type the console knows; an unknown type is still the caller's
    C15  the marks, and the levels turns have carried, are append-only and have one writer; a planted writer in any
         other shape is named
    C16  the store itself refuses a level outside the vocabulary
    C17  a name the block showed, in a cortex line or an association, is marked as the least-marked claim holding it
"""
from __future__ import annotations

import ast
import json
import re
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import BaseModel

from backend.memory.lineage import LineageStore, _hash_payload_from_row, verify_sealed_lineage
from tests._tracked import REPO, tracked_backend
from tests.fixtures import cl_rig
from tests.fixtures.ce_rig import RigClock
from tests.test_mcp2_build import _call, _mcp_env, _runtime  # noqa: F401 (_mcp_env is autouse: MCP's settings)

LEVELS = ("UNOFFICIAL", "OFFICIAL", "OFFICIAL: Sensitive", "PROTECTED", "SECRET", "TOP SECRET")
#: Spellings a person might send. None is one of the six.
NOT_LEVELS = ("Secret", "secret", "OFFICIAL:Sensitive", "OFFICIAL Sensitive", "CONFIDENTIAL", "not declared", "TOP  SECRET")

SENTENCE = "relay station fuel was diesel"
QUESTION = "what was the relay station fuel?"

# The hash the code before B3 (943e35e) wrote for exactly this record, computed there before any B3 code existed.
PRE_B3_HASH = "e9cfe59706186663e17dde17b26be5df1b5efaf5e521861fa67141f116adfa55"


def _items(**extra) -> list:
    return [{"belief_id": 7, "weight_at_injection": 0.9, "tier_at_injection": 1, "cited": True, **extra},
            {"belief_id": 9, "weight_at_injection": 0.25, "tier_at_injection": 2, "cited": False}]


def _fixture_record(root: Path, **more):
    with RigClock().installed():
        store = LineageStore(root / "kb.db")
        return store, store.record_turn(**{**dict(
            lineage_id="ui0-fixture", query="what is nexus?", injected=_items(), contradictions=[],
            model_id="fixture-model", response_text="Nexus is a local AI system.", prompt_prefix="P",
            answer_text="Nexus is a local AI system.", work_unit_id="WU-1", accountable_identity="someone"), **more})


def _row(lineage, lineage_id: str) -> dict:
    return dict(lineage.conn.execute("SELECT * FROM lineage_records WHERE lineage_id = ?", (lineage_id,)).fetchone())


def _assert_source(live, sentence: str = SENTENCE, **marks):
    resp = live.client.post("/kb/assert/confirm", headers=live.bearer,
                            json={"sentence": sentence, "confirmed": True, **marks})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["stored"] >= 1, body
    return [b["belief_id"] for b in body["beliefs"] if "belief_id" in b], body


def _chat(live, message: str = QUESTION, **fields):
    resp = live.client.post("/chat", headers=live.bearer, json={"message": message, **fields})
    assert resp.status_code == 200, resp.text
    done = [data for event, data in cl_rig._frames(resp) if event == "done"][-1]
    return live.services.lineage.get(done["lineage_id"])


def _item(record, belief_id: int) -> dict:
    found = [i for i in record.injected if i["belief_id"] == belief_id]
    assert found, f"claim {belief_id} was not injected: {[i['belief_id'] for i in record.injected]}"
    return found[0]


def _counts(svc) -> dict:
    out = {"triples": svc.store.count()}
    for table in ("source_marks", "lineage_records", "refused_requests"):
        out[table] = svc.store.conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
    return out


# ---------------------------------------------------------------- C1

def test_c1_the_levels_are_closed_and_ordered_and_nothing_is_defaulted():
    from backend import classification as marking
    assert marking.LEVELS == LEVELS
    assert [marking.level(v) for v in (None, "", "   ")] == [None, None, None], "absent is not declared, never a level"
    assert marking.level(" SECRET ") == "SECRET"
    for value in (*NOT_LEVELS, 3, ["SECRET"], True):
        with pytest.raises(marking.UnknownClassification):
            marking.level(value)
        with pytest.raises(marking.UnknownClassification):
            marking.highest(["TOP SECRET", value])
    assert marking.highest([]) is None and marking.highest([None, None]) is None
    for i, low in enumerate(LEVELS):
        for high in LEVELS[i:]:
            assert marking.highest([low, None, high]) == marking.highest([high, low]) == high


# ---------------------------------------------------------------- C2

SAMPLES = {"message": "hello", "concepts": ["relay"], "sentence": SENTENCE, "confirmed": True, "look": "none", "keep": [1]}
QUERY_SAMPLES = {"date": "2099-01-01T00:00:00+00:00"}


def takes_classification(app) -> list:
    """(method, path, the query's sample or the body's) for every route of `app` that takes a `classification`; a
    query's sample is a tuple of pairs."""
    out = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        dep = route.dependant
        method = sorted(route.methods - {"HEAD"})[0]
        if any(p.name == "classification" for p in dep.query_params):
            needed = [p.alias for p in dep.query_params if p.field_info.is_required()]
            out.append((method, route.path, tuple((n, QUERY_SAMPLES[n]) for n in needed)))
        for param in dep.body_params:
            model = param.field_info.annotation
            if isinstance(model, type) and issubclass(model, BaseModel) and "classification" in model.model_fields:
                needed = [n for n, f in model.model_fields.items() if f.is_required()]
                unknown = [n for n in needed if n not in SAMPLES]
                assert not unknown, f"{route.path}: give a sample for {unknown}"
                sample = {n: SAMPLES[n] for n in model.model_fields if n in SAMPLES}
                out.append((method, route.path, sample))
    return out


def routes_that_accept_an_unknown_level(app, client, bearer) -> list:
    """The paths, of every route that takes a classification, that do not refuse an unknown one by name."""
    named = []
    for method, path, sample in takes_classification(app):
        url = re.sub(r"\{(\w+)(:\w+)?\}", "1", path)
        for bad in NOT_LEVELS:
            if method == "GET" and bad == "not declared":
                continue                     # a view may be asked for what nobody marked; it is still no level
            if isinstance(sample, tuple):
                resp = client.request(method, url, headers=bearer,
                                      params={**dict(sample), "classification": bad, "confirmed": "true"})
            else:
                resp = client.request(method, url, headers=bearer, json={**sample, "classification": bad})
            body = resp.json() if resp.headers["content-type"] == "application/json" else {}
            valid = [*LEVELS, "not declared"] if method == "GET" else list(LEVELS)
            if (resp.status_code != 422 or body.get("error") != "unknown_classification"
                    or body.get("valid") != valid or body.get("classification") != bad):
                named.append(path)
                break
    return named


def test_c2_every_route_that_takes_a_classification_refuses_an_unknown_one_by_name(tmp_path):
    with cl_rig.session(tmp_path) as live:
        app = live.client.app
        found = {path for _m, path, _s in takes_classification(app)}
        floor = {"/chat", "/kb/assert/confirm", "/kb/seed/conceptnet", "/kb/seed/wikidata", "/kb/seed/offline"}
        assert floor <= found, sorted(floor - found)
        before = _counts(live.services)
        assert routes_that_accept_an_unknown_level(app, live.client, live.bearer) == []
        assert _counts(live.services) == before, "a level outside the vocabulary is a client error: nothing is written"
        # Law 3 comes after: a known level without the confirmation is declined as every unconfirmed act is.
        resp = live.client.post("/kb/assert/confirm", headers=live.bearer,
                                json={"sentence": SENTENCE, "confirmed": False, "classification": "SECRET"})
        assert resp.status_code == 422 and resp.json()["recorded"] is True
        assert _counts(live.services)["source_marks"] == before["source_marks"]


class Filing(BaseModel):
    title: str = "x"
    classification: str = ""


def test_c2_witness_a_route_that_stores_the_level_unchecked_is_named():
    app, kept = FastAPI(), []

    @app.post("/filing/new")
    async def new_filing(req: Filing):
        kept.append(req.classification)
        return {"kept": len(kept)}

    @app.get("/filing/list")
    async def list_filings(classification: str = ""):
        return {"asked": classification}

    named = routes_that_accept_an_unknown_level(app, TestClient(app), {})
    assert sorted(named) == ["/filing/list", "/filing/new"] and kept


@pytest.mark.parametrize("field", ["classification", "reliability"])
def test_c2_a_field_past_the_cap_is_refused_by_name(tmp_path, field):
    with cl_rig.session(tmp_path) as live:
        before = _counts(live.services)
        resp = live.client.post("/kb/assert/confirm", headers=live.bearer,
                                json={"sentence": SENTENCE, "confirmed": True, field: "B" * 100_000})
        assert resp.status_code == 422 and resp.json()["error"] == f"{field}_too_long"
        assert _counts(live.services) == before


# ---------------------------------------------------------------- C3

def test_c3_a_record_that_states_nothing_is_the_record_it_was(tmp_path):
    lineage, rec = _fixture_record(tmp_path)
    assert rec.record_hash == PRE_B3_HASH
    assert rec.classification is None and rec.to_dict()["classification"] is None
    assert _row(lineage, rec.lineage_id)["classification"] is None
    assert "classification" not in LineageStore.hashed_body(rec.to_dict())
    assert [sorted(i) for i in rec.injected] == [["belief_id", "cited", "tier_at_injection", "weight_at_injection"]] * 2
    stated, other = _fixture_record(_empty(tmp_path, "stated"), classification="OFFICIAL")
    assert other.record_hash != PRE_B3_HASH, "the witness: a stated level is in the hash"


def _empty(root: Path, name: str) -> Path:
    (root / name).mkdir()
    return root / name


# ---------------------------------------------------------------- C4

@pytest.mark.parametrize("asked,source,expected", [
    ("OFFICIAL", "SECRET", "SECRET"),
    ("SECRET", "OFFICIAL", "SECRET"),
    (None, "PROTECTED", "PROTECTED"),
    ("OFFICIAL: Sensitive", None, "OFFICIAL: Sensitive"),
    ("UNOFFICIAL", None, "UNOFFICIAL"),
    (None, None, None),
])
def test_c4_the_record_takes_the_highest_marking_of_what_was_shown(tmp_path, asked, source, expected):
    extra = {"classification": source} if source else {}
    lineage, rec = _fixture_record(tmp_path, injected=_items(**extra), classification=asked)
    again = lineage.get(rec.lineage_id)
    assert rec.classification == again.classification == _row(lineage, rec.lineage_id)["classification"] == expected
    assert LineageStore.hashed_body(again.to_dict()).get("classification") == expected
    assert lineage.verify_record(rec.lineage_id)["record_intact"]


def test_c4_a_level_outside_the_vocabulary_writes_no_record(tmp_path):
    from backend.classification import UnknownClassification
    for n, more in enumerate(({"classification": "Secret"}, {"injected": _items(classification="Secret")})):
        root = _empty(tmp_path, str(n))
        with pytest.raises(UnknownClassification):
            _fixture_record(root, **more)
        assert LineageStore(root / "kb.db").conn.execute(
            "SELECT COUNT(*) AS n FROM lineage_records").fetchone()["n"] == 0


# ---------------------------------------------------------------- C5

def _sealed(root: Path, **more):
    from backend.memory.chain import NexusArchiveChain
    from backend.memory.seal import seal_governance
    lineage, rec = _fixture_record(root, **more)
    chain = NexusArchiveChain(root / "archive.db")
    assert seal_governance(chain, lineage) is not None and _row(lineage, rec.lineage_id)["sealed_block"] is not None
    assert verify_sealed_lineage(lineage, chain)["verdict"] == "intact"
    return lineage, chain, rec


EDITS = {
    "the level lowered":           ("SECRET", {}, "classification", "OFFICIAL"),
    "the level taken away":        ("SECRET", {}, "classification", None),
    "a level put on afterwards":   (None, {}, "classification", "UNOFFICIAL"),
    "a grade changed":             (None, {"reliability": "E5"}, "injected_json", {"reliability": "A1"}),
    "a grade taken away":          (None, {"reliability": "E5"}, "injected_json", {"reliability": None}),
    "a grade put on afterwards":   (None, {}, "injected_json", {"reliability": "A1"}),
    "a source's level taken away": (None, {"classification": "SECRET"}, "injected_json", {"classification": None}),
}


@pytest.mark.parametrize("edit", sorted(EDITS))
def test_c5_a_marking_or_a_grade_changed_in_a_sealed_record_is_named(tmp_path, edit):
    asked, marks, column, value = EDITS[edit]
    lineage, chain, rec = _sealed(tmp_path, classification=asked, injected=_items(**marks))
    if column == "injected_json":
        items = json.loads(_row(lineage, rec.lineage_id)["injected_json"])
        for key, new in value.items():
            items[0].pop(key, None)
            if new is not None:
                items[0][key] = new
        value = json.dumps(items, sort_keys=True)
    lineage.conn.execute(f"UPDATE lineage_records SET {column} = ? WHERE lineage_id = ?", (value, rec.lineage_id))
    lineage.conn.commit()
    verdict = verify_sealed_lineage(lineage, chain)
    assert verdict["verdict"] != "intact" and not lineage.verify_record(rec.lineage_id)["record_intact"], edit


# ---------------------------------------------------------------- C6

def test_c6_a_source_is_marked_at_the_highest_ever_declared_and_graded_as_last_supplied(tmp_path):
    with cl_rig.session(tmp_path) as live:
        store = live.services.store
        plain, body = _assert_source(live)
        assert store.marks_in_force(plain) == {} and "marks" not in body
        ids, body = _assert_source(live, classification="PROTECTED", reliability=" B2 ")
        assert ids == plain, "the same claim, re-asserted"
        assert body["marks"] == {"classification": "PROTECTED", "reliability": "B2", "claims": len(ids)}
        assert store.marks_in_force(ids) == {i: {"classification": "PROTECTED", "reliability": "B2"} for i in ids}
        _assert_source(live)                                                   # says nothing: changes nothing
        _assert_source(live, classification="OFFICIAL")                        # lower: does not lower it
        assert store.marks_in_force(ids)[ids[0]] == {"classification": "PROTECTED", "reliability": "B2"}
        _assert_source(live, classification="TOP SECRET")                      # higher: raises it
        _assert_source(live, reliability="C4")                                 # graded again: the latest
        assert store.marks_in_force(ids)[ids[0]] == {"classification": "TOP SECRET", "reliability": "C4"}
        rows = store.conn.execute("SELECT * FROM source_marks WHERE triple_id = ? ORDER BY id", (ids[0],)).fetchall()
        assert [(r["classification"], r["reliability"], r["route"], r["lineage_id"]) for r in rows] == [
            ("PROTECTED", "B2", "/kb/assert/confirm", None), ("OFFICIAL", None, "/kb/assert/confirm", None),
            ("TOP SECRET", None, "/kb/assert/confirm", None), (None, "C4", "/kb/assert/confirm", None)]
        # the offline seed is the other door that needs no network
        resp = live.client.post("/kb/seed/offline", headers=live.bearer,
                                params={"confirmed": "true", "classification": "OFFICIAL", "reliability": "A1"})
        assert resp.status_code == 200 and resp.json()["marks"]["claims"] == resp.json()["seeded"] > 0
        marked = store.conn.execute("SELECT COUNT(DISTINCT triple_id) AS n FROM source_marks WHERE route = ? AND "
                                    "classification = ? AND reliability = ?",
                                    ("/kb/seed/offline", "OFFICIAL", "A1")).fetchone()["n"]
        assert marked == resp.json()["seeded"]


@pytest.mark.parametrize("service", ["conceptnet", "wikidata"])
def test_c6_the_network_seeds_mark_every_claim_they_admit(tmp_path, service, monkeypatch):
    """The two seeds that ask a service: the route hands its marks on, and each claim they add carries them."""
    from backend import server
    from backend.classification import SourceMarks
    from backend.kb.granularity import Granularity
    seen = {}

    async def fake(concepts, *, confirmed, store, marks=None, **_more):
        seen["marks"] = marks
        store.add(subject=concepts[0], relation="is_a", object="radio site", weight=0.5, tier=2,
                  granularity=Granularity.TOPIC, source=service, marks=marks)
        return type("Result", (), {"seeded": 1, "warnings": [], "refusals": {}})()
    monkeypatch.setattr(server, f"seed_{service}", fake)
    with cl_rig.session(tmp_path) as live:
        path = f"/kb/seed/{service}"
        resp = live.client.post(path, headers=live.bearer, json={
            "concepts": ["relay station"], "confirmed": True, "classification": "SECRET", "reliability": "D3"})
        assert resp.status_code == 200, resp.text
        assert seen["marks"] == SourceMarks(classification="SECRET", reliability="D3", route=path)
        assert resp.json()["marks"] == {"classification": "SECRET", "reliability": "D3", "claims": 1}
        ids = [t.id for t in live.services.store.all() if (t.subject, t.object, t.source) == ("relay station", "radio site", service)]
        assert live.services.store.marks_in_force(ids) == {ids[0]: {"classification": "SECRET", "reliability": "D3"}}


def adds_of_a_claim(source: str) -> dict:
    """{line: whether it carries `marks=marks`} for each `.add(` of a claim in `source`: one that names a subject,
    whatever it is called on."""
    return {n.lineno: any(k.arg == "marks" and isinstance(k.value, ast.Name) and k.value.id == "marks" for k in n.keywords)
            for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr == "add" and any(k.arg == "subject" for k in n.keywords)}


def test_c6_every_seeders_add_passes_the_marks_on():
    """What C6's stub cannot show: each `.add(` of a claim in the seeders carries the marks. Derived from the source."""
    found = adds_of_a_claim((REPO / "backend" / "kb" / "seeder.py").read_text(encoding="utf-8"))
    assert len(found) >= 3 and [line for line, passed_on in found.items() if not passed_on] == []


def test_c6_witness_an_add_that_drops_the_marks_is_named():
    planted = ("def seed(kb, marks=None):\n"
               "    kb.triples.add(subject='a', relation='is_a', object='b', source='s', marks=marks)\n"
               "    kb.triples.add(subject='a', relation='is_a', object='b', source='s')\n"
               "    kb.triples.add(subject='a', relation='is_a', object='b', source='s', marks=None)\n"
               "    seen.add('a')\n")
    assert adds_of_a_claim(planted) == {2: True, 3: False, 4: False}


# ---------------------------------------------------------------- C7

def test_c7_a_claim_and_its_mark_commit_together_or_not_at_all(tmp_path):
    from backend.classification import SourceMarks
    from backend.kb.granularity import Granularity
    from backend.kb.tiered_store import TripleStore
    store = TripleStore(tmp_path / "kb.db")
    row = dict(relation="is_at", object="grid 12", weight=0.9, tier=1, granularity=Granularity.TOPIC,
               source="human_assertion")
    marks = SourceMarks(classification="SECRET", route="/kb/assert/confirm")
    first = store.add(subject="relay one", marks=marks, **row)
    # a level no door lets through: the table's own CHECK refuses the mark after the claim's row is written
    unheard_of = SourceMarks(classification="COSMIC TOP SECRET", route="/kb/assert/confirm")
    with pytest.raises(Exception, match="(?i)check constraint"):
        store.add(subject="relay two", marks=unheard_of, **row)
    store.add(subject="relay three", **row)                      # commits whatever is still open on the connection
    other = TripleStore(tmp_path / "kb.db")
    assert sorted(t.subject for t in other.all()) == ["relay one", "relay three"], (
        "a claim whose marking could not be written must not stay in the store without it")
    assert first


# ---------------------------------------------------------------- C8

def test_c8_the_grade_in_the_record_is_the_one_the_model_was_given(tmp_path):
    with cl_rig.session(tmp_path) as live:
        ids, _ = _assert_source(live, classification="OFFICIAL", reliability="E5")
        then = _chat(live)
        assert _item(then, ids[0])["reliability"] == "E5" and _item(then, ids[0])["classification"] == "OFFICIAL"
        # the source, and the names its claim is made of
        assert then.classification == "OFFICIAL" and then.context["classification_from"] == ["concepts", "sources"]
        unmarked = [i for i in then.injected if i["belief_id"] not in ids]
        assert all("reliability" not in i and "classification" not in i for i in unmarked)
        _assert_source(live, classification="SECRET", reliability="A1")        # graded again, and marked higher
        kept = live.services.lineage.get(then.lineage_id)
        assert _item(kept, ids[0])["reliability"] == "E5" and kept.classification == "OFFICIAL"
        assert live.services.lineage.verify_record(then.lineage_id)["record_intact"]
        now = _chat(live)
        assert _item(now, ids[0])["reliability"] == "A1" and now.classification == "SECRET"
        # what a reader of the record is given
        served = live.client.get(f"/lineage/{now.lineage_id}", headers=live.bearer).json()
        text = json.dumps(served)
        assert '"classification": "SECRET"' in text and '"reliability": "A1"' in text


# ---------------------------------------------------------------- C9

def test_c9_the_history_carries_its_marking_and_a_new_session_carries_none(tmp_path):
    (tmp_path / "one").mkdir()
    with cl_rig.session(tmp_path / "one") as live:
        marked = _chat(live, "what helps recovery?", classification="SECRET")
        assert marked.classification == "SECRET" and marked.context["classification_from"] == ["request"]
        after = _chat(live, "does caffeine improve endurance?")
        assert after.classification == "SECRET", "the second request carries the first answer, word for word"
        assert after.context["classification_from"] == ["history"]
        higher = _chat(live, "what helps recovery?", classification="TOP SECRET")
        assert higher.classification == "TOP SECRET" and higher.context["classification_from"] == ["request"]
    (tmp_path / "two").mkdir()
    with cl_rig.session(tmp_path / "two") as fresh:
        plain = _chat(fresh, "does caffeine improve endurance?")
        assert plain.classification is None and "classification_from" not in (plain.context or {})


def test_c9_the_state_carries_the_marking_until_the_history_is_gone():
    from backend.loop.state import NexusLoopState
    assert NexusLoopState().history_classification is None


# ---------------------------------------------------------------- C10

@pytest.mark.memory_as_of("1.4.0")
def test_c10_a_claim_read_out_of_a_marked_answer_keeps_the_marking(tmp_path):
    question = "does caffeine improve endurance?"
    with cl_rig.session(tmp_path) as live:
        store = live.services.store
        before = {t.id for t in store.all()}
        plain = _chat(live, "what helps recovery?")
        read_out = {t.id for t in store.all()} - before
        assert read_out and store.marks_in_force(read_out) == {}, "an unmarked turn marks nothing"
        rec = _chat(live, question, classification="PROTECTED")
        rows = store.conn.execute("SELECT * FROM source_marks ORDER BY id").fetchall()
        assert rows and {(r["classification"], r["reliability"], r["route"], r["lineage_id"]) for r in rows} == {
            ("PROTECTED", None, "turn", rec.lineage_id)}
        by_id = {t.id: t for t in store.all()}
        assert {(by_id[r["triple_id"]].subject, by_id[r["triple_id"]].source) for r in rows} == {
            ("caffeine", "extraction")}, "the claims this answer stated, and no other row"
        assert plain.classification is None
        live.services.store.close()
    # a later session on the same store: no history, no declared level, and the claim still says what it is
    with RigClock().installed():
        from backend.server import create_app, create_services
        svc = create_services(kb_db_path=tmp_path / "kb.db", chroma_dir=tmp_path / "chroma2",
                              eval_log_path=tmp_path / "m2.jsonl", archive_db_path=tmp_path / "archive.db",
                              snapshots_dir=tmp_path / "snapshots", provider=cl_rig.Stub())
        later = cl_rig.Session(client=TestClient(create_app(svc), base_url="http://localhost"), services=svc,
                               bearer=live.bearer, seeded=live.seeded)
        rec = _chat(later, question)
        assert rec.classification == "PROTECTED" and rec.context["classification_from"] == ["concepts", "sources"]


# ---------------------------------------------------------------- C11

def test_c11_both_mcp_doors_take_the_marking_and_the_grade_is_the_one_at_retrieval(tmp_path):
    from backend.mcp.mcp_server import build_server
    rt = _runtime(tmp_path / "d")
    srv = build_server(rt, with_lifespan=False)
    made = _call(srv, "nexus_assert_confirm", sentence=SENTENCE, confirmed=True, classification="OFFICIAL",
                 reliability="E5")
    ids = [b["belief_id"] for b in made["beliefs"]]
    assert rt.services.store.marks_in_force(ids)[ids[0]] == {"classification": "OFFICIAL", "reliability": "E5"}
    got = _call(srv, "nexus_retrieve", question=QUESTION, classification="PROTECTED")
    assert ids[0] in got["injected"]
    # graded again between the retrieval and the record: the client's model never saw this
    _call(srv, "nexus_assert_confirm", sentence=SENTENCE, confirmed=True, classification="TOP SECRET", reliability="A1")
    rec = _call(srv, "nexus_record", retrieval_id=got["retrieval_id"], answer="On diesel.")
    record = rt.services.lineage.get(rec["lineage_id"])
    assert record.classification == "PROTECTED" and record.context["classification_from"] == ["request"]
    assert _item(record, ids[0])["reliability"] == "E5" and _item(record, ids[0])["classification"] == "OFFICIAL"
    # MCP keeps no history, so the next retrieval inherits nothing from the last one
    got = _call(srv, "nexus_retrieve", question="tell me about python")
    rec = _call(srv, "nexus_record", retrieval_id=got["retrieval_id"], answer="Python is a programming_language.")
    assert rt.services.lineage.get(rec["lineage_id"]).classification is None


@pytest.mark.parametrize("tool,args", [
    ("nexus_retrieve", {"question": QUESTION}),
    ("nexus_assert_confirm", {"sentence": SENTENCE, "confirmed": True}),
])
def test_c11_an_mcp_door_refuses_an_unknown_level_by_name(tmp_path, tool, args):
    from backend.mcp.mcp_server import build_server
    rt = _runtime(tmp_path / "d")
    srv = build_server(rt, with_lifespan=False)
    before = _counts(rt.services)
    with pytest.raises(Exception, match="unknown_classification"):
        _call(srv, tool, classification="Secret", **args)
    assert _counts(rt.services) == before and len(rt.handles) == 0


# ---------------------------------------------------------------- C12

def test_c12_the_interceptors_record_carries_what_its_injected_sources_carry(tmp_path):
    from backend.classification import SourceMarks
    from backend.kb.granularity import Granularity
    from tests.test_w10c_interceptor import ANTHROPIC, Rig, ask, run

    async def go(root, marks):
        async with Rig(root, NEXUS_INTERCEPT_INJECT="on") as rig:
            rig.inner._inject.services.store.add(
                subject="qtc change at 600mg", relation="was", object="11.4ms", weight=0.8, tier=1,
                granularity=Granularity.TOPIC, source="human_assertion", marks=marks)
            status, *_ = await rig.post(ANTHROPIC, ask(ANTHROPIC, stream=False, messages=[
                {"role": "user", "content": "what was the QTc change at 600mg?"}]))
            assert status == 200
            return rig.records()[0]
    record = run(go(tmp_path / "marked", SourceMarks(classification="SECRET", reliability="B2", route="turn")))
    assert record.injected and record.injected[0]["reliability"] == "B2"
    assert record.injected[0]["classification"] == record.classification == "SECRET"
    plain = run(go(tmp_path / "plain", None))
    assert plain.injected and plain.classification is None
    assert sorted(plain.injected[0]) == ["belief_id", "cited", "tier_at_injection", "weight_at_injection"]


# ---------------------------------------------------------------- C13

def test_c13_a_tombstone_keeps_the_marking(tmp_path):
    lineage, chain, rec = _sealed(tmp_path, classification="SECRET", injected=_items(reliability="B2"))
    out = lineage.tombstone(rec.lineage_id, chain=chain, reason="a request for erasure",
                            actor={"id": "steward-1", "role": "steward", "source": "test"})
    assert "classification" in out["kept_fields"] and "query_hash" in out["dropped_fields"]
    after = lineage.get(rec.lineage_id)
    assert after.classification == "SECRET" and after.injected[0]["reliability"] == "B2"
    assert lineage.verify_record(rec.lineage_id)["record_intact"]
    lineage.conn.execute("UPDATE lineage_records SET classification = 'OFFICIAL' WHERE lineage_id = ?",
                         (rec.lineage_id,))
    lineage.conn.commit()
    assert not lineage.verify_record(rec.lineage_id)["record_intact"], "a disposed record's marking is still sealed"


# ---------------------------------------------------------------- C14

def test_c14_operation_is_a_unit_type_the_console_knows_and_no_type_is_refused(tmp_path):
    from backend.kb.work_units import KNOWN_UNIT_TYPES, OPERATION_UNIT_TYPE, PSEUDO_UNIT_TYPE
    assert OPERATION_UNIT_TYPE == "operation" and {OPERATION_UNIT_TYPE, PSEUDO_UNIT_TYPE} <= set(KNOWN_UNIT_TYPES)
    with cl_rig.session(tmp_path) as live:
        for unit, kind in (("OP-1", "operation"), ("CL-9", "a type of the caller's own")):
            rec = _chat(live, "what helps recovery?", work_unit=unit, work_unit_type=kind)
            assert rec.work_unit_id == unit
            assert live.services.work_units.get(unit)["work_unit_type"] == kind


# ---------------------------------------------------------------- C15

WRITERS = {"source_marks": ("backend/kb/tiered_store.py", "INSERT"), "turn_levels": ("backend/kb/tiered_store.py", "INSERT"),
           "records_raised": ("backend/memory/record_schema.py", "INSERT")}


def statements_over(table: str, sources: dict) -> list:
    """(file, verb) for every string in `sources` (path -> text) that is a statement over `table` and is
    not a read, a CREATE of it or its index. The verb is the statement's first word, whatever it is."""
    out = []
    for name, text in sources.items():
        for node in ast.walk(ast.parse(text)):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            for statement in node.value.split(";"):
                words = re.sub(r"--[^\n]*", " ", statement).split()
                if len(words) < 3 or not any(w.strip('"(),').lower() == table for w in words):
                    continue
                verb = words[0].upper()
                if verb.isalpha() and verb in VERBS and verb not in ("SELECT", "CREATE", "WITH"):
                    out.append((name, verb))
    return out


VERBS = frozenset("SELECT CREATE WITH INSERT UPDATE DELETE REPLACE DROP ALTER TRUNCATE MERGE VACUUM".split())


def _backend_sources() -> dict:
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked_backend()}


@pytest.mark.parametrize("table", WRITERS)
def test_c15_the_marks_have_one_writer_and_nothing_changes_or_removes_one(table):
    assert statements_over(table, _backend_sources()) == [WRITERS[table]]


@pytest.mark.parametrize("table", WRITERS)
def test_c15_witness_a_planted_writer_in_any_other_shape_is_named(table):
    planted = ("def tidy(conn):\n"
               "    conn.execute('UPDATE source_marks SET classification = NULL')\n"
               "    conn.execute(\"DELETE FROM source_marks WHERE id < ?\", (9,))\n"
               "    conn.execute('REPLACE INTO source_marks (triple_id) VALUES (1)')\n"
               "    conn.execute('''INSERT OR REPLACE INTO source_marks (triple_id) VALUES (1)''')\n"
               "    conn.executescript('DROP TABLE source_marks; SELECT 1')\n"
               "    conn.execute('SELECT * FROM source_marks')\n"
               "    note = 'a mark goes to source_marks beside the claim'\n").replace("source_marks", table)
    assert statements_over(table, {"backend/kb/tidy.py": planted}) == [
        ("backend/kb/tidy.py", v) for v in ("UPDATE", "DELETE", "REPLACE", "INSERT", "DROP")]


# ---------------------------------------------------------------- C16

def test_c16_the_store_refuses_a_level_outside_the_vocabulary(tmp_path):
    from backend.kb.tiered_store import TripleStore
    store = TripleStore(tmp_path / "kb.db")
    put = "INSERT INTO source_marks (triple_id, ts, classification, reliability, route) VALUES (?, ?, ?, ?, ?)"
    for level in (*LEVELS, None):
        store.conn.execute(put, (1, 1.0, level, None, "turn"))
        store.conn.commit()
    for bad in NOT_LEVELS:
        with pytest.raises(Exception):
            store.conn.execute(put, (1, 1.0, bad, None, "turn"))
        store.conn.rollback()
    n = store.conn.execute("SELECT COUNT(*) AS n FROM source_marks").fetchone()["n"]
    assert n == len(LEVELS) + 1
    for bad in (*NOT_LEVELS, None):
        if bad == "not declared":            # a level a turn can carry, and none a source can be given
            continue
        with pytest.raises(Exception):
            store.conn.execute("INSERT INTO turn_levels (level) VALUES (?)", (bad,))
        store.conn.rollback()
    assert store.turn_levels() == [], "and no turn has carried one"


def test_the_hash_input_of_a_row_reads_the_column(tmp_path):
    """The verifier's path (a row to its hash input) and the writer's agree on the field."""
    lineage, rec = _fixture_record(tmp_path, classification="SECRET")
    row = lineage.conn.execute("SELECT * FROM lineage_records WHERE lineage_id = ?", (rec.lineage_id,)).fetchone()
    assert LineageStore.compute_record_hash(_hash_payload_from_row(row)) == rec.record_hash


# ---------------------------------------------------------------- C17

def _lit_together(live, a: str, b: str) -> None:
    """The two names joined in the association graph, while no turn here has carried a marking: a turn below one that
    had would be shown no name the graph alone lit (tests/test_ui0_one_level.py, D14)."""
    from backend.cortex.edges import SynapticEdge
    for one, other in ((a, b), (b, a)):
        live.services.hippocampus.add_edge(SynapticEdge(one, other, weight=0.9, last_fired=time.time() - 60))


@pytest.mark.parametrize("held_by_another", [False, True])
def test_c17_a_name_only_a_marked_claim_holds_marks_the_record_it_was_shown_in(tmp_path, held_by_another):
    """The block names concepts as well as claims: `vemplic mast (act=…)`. The name is what a SECRET claim says, unless
    a claim nobody marked holds it too."""
    with cl_rig.session(tmp_path) as live:
        _assert_source(live, "vemplic mast was copper", classification="SECRET")
        if held_by_another:
            _assert_source(live, "vemplic mast is a landmark")
        _assert_source(live, "hobbern yard is at grid twelve")
        _lit_together(live, "hobbern yard", "vemplic mast")
        record = _chat(live, "where is hobbern yard?")                      # nothing declared, no marked source
        named = {line[0] for line in record.context["activation"]}
        assert "vemplic mast" in named, f"the fixture must show the model a name of the claim's: {named}"
        assert not any("classification" in i for i in record.injected), record.injected
        if held_by_another:
            assert record.classification is None and "classification_from" not in record.context
        else:
            assert record.classification == "SECRET", "the model was shown a name only a SECRET claim holds"
            assert record.context["classification_from"] == ["concepts"]
        assert live.services.lineage.verify_record(record.lineage_id)["record_intact"]


def test_c17b_an_association_between_names_takes_the_marking_of_the_names(tmp_path):
    from backend.kb.granularity import Granularity
    with cl_rig.session(tmp_path) as live:
        _assert_source(live, "vemplic mast was copper", classification="PROTECTED")
        _assert_source(live, "hobbern yard is at grid twelve")
        row = live.services.store.add(subject="hobbern yard", relation="co_activated", object="vemplic mast", weight=0.9,
                                      tier=1, granularity=Granularity.SESSION, source="hippocampus_consolidation")
        record = _chat(live, "where is hobbern yard?")
        item = _item(record, row)
        assert "classification" not in item, "nothing was declared for the row itself, so none is claimed for it"
        assert record.classification == "PROTECTED" and record.context["classification_from"] == ["concepts"]


def test_c17e_under_the_older_render_the_names_shown_mark_the_record_too(tmp_path, monkeypatch):
    """`NEXUS_PROMPT_RENDER=legacy` shows the ten most active nodes, whatever stands behind them."""
    monkeypatch.setenv("NEXUS_PROMPT_RENDER", "legacy")
    sent = []

    class Seen(cl_rig.Stub):
        async def stream_chat(self, model, messages, num_ctx):
            sent.append(messages[0]["content"])
            async for piece in super().stream_chat(model, messages, num_ctx):
                yield piece
    with cl_rig.session(tmp_path, stub=Seen()) as live:
        _assert_source(live, "vemplic mast was copper", classification="SECRET")
        _assert_source(live, "hobbern yard is at grid twelve")
        _lit_together(live, "hobbern yard", "vemplic mast")
        later = _chat(live, "where is hobbern yard?")
        block = [s for s in sent if "[CORTEX" in s][-1]
        assert "vemplic mast [" in block and "legacy" in later.context["render"], block[-900:]
        assert not any("classification" in i for i in later.injected), later.injected
        assert later.classification == "SECRET", "the model was shown a name only a SECRET claim holds"
        assert later.context["classification_from"] == ["concepts"]


def test_c17c_the_interceptors_record_carries_the_names_its_block_showed(tmp_path):
    from backend.classification import SourceMarks
    from backend.kb.granularity import Granularity
    from tests.test_w10c_interceptor import ANTHROPIC, Rig, ask, run

    async def go():
        async with Rig(tmp_path / "root", NEXUS_INTERCEPT_INJECT="on") as rig:
            store = rig.inner._inject.services.store
            row = dict(weight=0.9, tier=1, granularity=Granularity.TOPIC)
            store.add(subject="vemplic mast", relation="was", object="copper", source="human_assertion",
                      marks=SourceMarks(classification="SECRET", route="turn"), **row)
            store.add(subject="hobbern yard", relation="is_at", object="grid twelve", source="human_assertion", **row)
            shown = store.add(subject="hobbern yard", relation="co_activated", object="vemplic mast",
                              source="hippocampus_consolidation", **row)
            status, *_ = await rig.post(ANTHROPIC, ask(ANTHROPIC, stream=False, messages=[
                {"role": "user", "content": "where is hobbern yard?"}]))
            assert status == 200
            return shown, rig.records()[0]
    shown, record = run(go())
    assert shown in [i["belief_id"] for i in record.injected] and not any("classification" in i for i in record.injected)
    assert record.classification == "SECRET"


def test_c17d_a_store_that_marks_nothing_asks_one_question_of_an_empty_table(tmp_path):
    """The rule costs a turn on an unmarked store one read, however many names its block shows."""
    from backend.kb.tiered_store import TripleStore
    store = TripleStore(tmp_path / "kb.db")
    seen = []

    class Counting:
        def __init__(self, conn): self._conn = conn
        def execute(self, sql, *args):
            seen.append(sql)
            return self._conn.execute(sql, *args)
        def __getattr__(self, name): return getattr(self._conn, name)
    store.conn = Counting(store.conn)
    assert store.marking_of_names([f"name {n}" for n in range(40)], exclude_relations=("co_activated",)) is None
    assert len(seen) == 1, seen
