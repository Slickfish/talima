"""CL-5: the plausibility report over a store (run/specs/CL-5.md, Q2 to Q6; run/specs/CL.md, rules 1 to 8).

WHAT IS HELD
    The population (rule 1) is the claims a confirmed act labelled, read from the training labels alone: an
        extracted claim no act labelled is not in it, a held-out act is not read, and a label by record weighs 1/k.
    A fit writes no row; it refuses a ledger that does not verify and a population under the minimum, with the
        count; its artefact holds claim references and no name.
    Installing is CL-3's confirmed act, a third kind: promoted only over the null (or the model in force) by the
        margin on the held-out labels, by the harness; a name as a key, a held-out act and a reused version are
        refused by name; an uninstall ends it; a restore puts an earlier one back.
    The reader resolves each reference to the name it stands for by the claim's own row, and scores by name.
    OFF (the default), nothing is reported and nothing is named: the frame is the base's, the record names no
        component, the review list holds no plausibility pair, the dedup read carries no `reversed`.
    ON, with a model installed: each extracted claim on `triples_extracted` carries `plausibility` (null where the
        model does not know a name), and the record names the model; the cycle adds near-duplicate pairs to the
        Law 3 review, which archives nothing until a person confirms; the dedup read lists reversed claims, the
        planted reverses among them; nothing refuses a claim and no weight moves.
    The idle fit (its own switch, off) holds one candidate in memory, writes no row, and installs by its version.
WHAT IS NOT HELD
    The fit's arithmetic (test_cl5_fit.py); the rig's figures (test_cl5_rig.py).
"""
from __future__ import annotations

import asyncio
import hashlib
import json

import pytest

from backend.cortex.extraction import ExtractedTriple
from backend.kb.recalibration import ComponentRefused
from backend.learn import components, fit
from backend.learn import labels as ledger
from backend.learn import plausibility as pl
from tests.fixtures import cl_plaus_worlds
from tests.fixtures.cl_rig import _frames

SEED = 1001
CONFIRM, PENDING = "/governance/components/confirm", "/kb/dedup/pending"


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    with cl_plaus_worlds.world(tmp_path_factory.mktemp("cl5-scene"), SEED) as world:
        world.candidate = components.fit_plausibility_candidate(world.db)
        yield world


@pytest.fixture()
def clean(scene, monkeypatch):
    monkeypatch.delenv(pl.SETTING, raising=False)
    monkeypatch.delenv(pl.FIT_SETTING, raising=False)
    scene.db.execute("DELETE FROM learned_components")
    scene.db.commit()
    services = scene.live.services
    services.last_dedup_candidates.clear()
    return scene


def recal(world):
    return world.live.services.recalibration


def digests(db) -> dict:
    out = {}
    for name in ("triples", "lineage_records", "outcome_events", "recalibration_events", "archival_events",
                 "learned_components", "refused_requests"):
        rows = [tuple(str(v) for v in row) for row in db.execute(f"SELECT * FROM {name}").fetchall()]
        out[name] = hashlib.sha256(repr(sorted(rows)).encode("utf-8")).hexdigest()
    return out


def body(artefact, **more) -> dict:
    return {"version": artefact["version"], "artefact": artefact, "artefact_hash": fit.artefact_hash(artefact),
            "reason": "a test's install", "confirmed": True, **more}


def install(world, artefact=None):
    artefact = artefact or world.candidate.artefact
    resp = world.live.post(CONFIRM, body(artefact))
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---- the population ----------------------------------------------------------------------------------------------
def test_the_population_is_the_labelled_claims_read_from_the_training_labels(scene):
    found = components.plausibility_population(scene.db)
    training = ledger.training_labels(scene.db)
    labelled = {l.claim_id for l in training}
    assert {c.id for c in found.claims} == labelled
    unlabelled = set(scene.claim_ids) - labelled
    assert unlabelled and not unlabelled & {c.id for c in found.claims}, "an unlabelled extracted claim is not in it"
    planted = {copy for _orig, copy in scene.duplicate_ids} | {back for _orig, back in scene.reversed_ids}
    assert not planted & {c.id for c in found.claims}
    held = {l.claim_id for l in ledger.held_out_labels(scene.db)}
    assert held and not held & {c.id for c in found.claims}, "a claim only a held-out act labelled is not read"
    assert found.labels.act_ids and not [a for a in found.labels.act_ids if ledger.held_out(a)]
    positives = sum(1 for c in found.claims if c.confirmed > c.refuted)
    assert positives >= pl.MIN_POSITIVES and found.positives == positives
    row = scene.db.execute("SELECT subject, relation, object FROM triples WHERE id = ?",
                           (found.claims[0].id,)).fetchone()
    assert (found.claims[0].subject, found.claims[0].relation, found.claims[0].object) == tuple(row)


def test_a_label_by_record_weighs_a_third(tmp_path):
    """Six acts by record, each over three claims: every training act's claims weigh a third each, and a held-out
    act's claims are read by no fit; at least one act is a training act (the mutants found a test whose one act fell
    in the held-out set and checked nothing)."""
    with cl_plaus_worlds.world(tmp_path, SEED + 1, claims=60, reviewed=0) as world:
        groups = [world.claim_ids[3 * n: 3 * n + 3] for n in range(6)]
        for ids in groups:
            record = world.live.record(ids)
            assert world.live.outcome("confirming", lineage_id=record).status_code == 200
        found = {c.id: c for c in components.plausibility_population(world.db).claims}
        checked = 0
        for ids in groups:
            if all(ledger.held_out(l.act_id) for l in ledger.labels(world.db, claim_ids=ids)):
                assert not set(ids) & set(found), "a held-out act is read by no fit"
            else:
                assert all(found[i].confirmed == pytest.approx(1.0 / 3.0) and found[i].refuted == 0.0 for i in ids)
                checked += 1
        assert checked >= 1, "non-vacuity: a training act by record was weighed"


def test_two_rows_of_one_text_are_no_near_duplicate_pair():
    """A pair whose two ends are the same name is one claim twice (the deduplicator's), not a near-duplicate."""
    zero = [0.0] * pl.DIM
    model = {"vectors": {"entities": {"a": zero, "b": [1.0] + zero[1:], "c": zero}, "relations": {"r": zero}}}
    claims = [{"id": n, "subject": "a", "relation": "r", "object": o, "weight": 0.6, "source": "extraction"}
              for n, o in ((1, "b"), (2, "b"), (3, "c"))]
    pairs = components.near_duplicate_pairs(model, claims, "pl-test")
    assert {(p.triple_a["id"], p.triple_b["id"]) for p in pairs} == {(1, 3), (2, 3)}


# ---- the fit -----------------------------------------------------------------------------------------------------
def test_a_fit_writes_no_row_and_its_artefact_holds_no_name(scene):
    before = digests(scene.db)
    candidate = components.fit_plausibility_candidate(scene.db)
    assert digests(scene.db) == before
    art = candidate.artefact
    assert art["kind"] == pl.KIND and art["version"] == "pl-" + candidate.labels.digest[:12]
    assert pl.artefact_problems(art) == []
    assert fit.canonical(art) == fit.canonical(scene.candidate.artefact), "the same store, the same bytes"
    names = {t for row in scene.db.execute("SELECT subject, relation, object FROM triples").fetchall() for t in row}
    text = fit.canonical(art).decode("ascii")
    assert not [n for n in names if json.dumps(n) in text]
    assert candidate.positives >= pl.MIN_POSITIVES and art["label_count"] == candidate.labels.count


def test_a_fit_refuses_an_unverified_ledger_and_a_small_population(tmp_path):
    with cl_plaus_worlds.world(tmp_path, SEED + 2, claims=80, reviewed=40) as world:
        positives = sum(1 for c in components.plausibility_population(world.db).claims if c.confirmed > c.refuted)
        with pytest.raises(ComponentRefused) as caught:
            components.fit_plausibility_candidate(world.db)
        assert caught.value.rule == "too_few_labels" and f"{positives} positives, under 100" in caught.value.detail
        act = ledger.training_labels(world.db)[0].act_id
        world.db.execute("UPDATE recalibration_events SET outcome_ref = 'nobody' WHERE outcome_ref = ?", (act,))
        world.db.commit()
        with pytest.raises(ComponentRefused) as caught:
            components.fit_plausibility_candidate(world.db)
        assert caught.value.rule == "ledger_unverified" and "label_without_act" in caught.value.detail


# ---- the install -------------------------------------------------------------------------------------------------
def test_it_installs_over_the_null_by_the_margin_and_is_in_force_until_an_uninstall(clean):
    world = clean
    act = install(world)
    assert act["kind"] == pl.KIND and act["promotion"] == "promoted" and act["margin"] == 0.02
    assert round(act["held_out_score"] - act["baseline_score"], 6) > 0.02
    assert act["baseline_score"] == act["null_score"]
    reader = world.live.services.plausibility
    assert reader.in_force() == {"plausibility": world.candidate.artefact["version"]}
    again = world.live.post(CONFIRM, body({**world.candidate.artefact, "version": "pl-again"}))
    assert again.status_code == 409 and again.json()["refused"] == "not_promoted", "it must beat the one in force"
    out = world.live.post(CONFIRM, {"version": "out-1", "uninstall": True, "reason": "r", "confirmed": True})
    assert out.status_code == 200 and reader.in_force() is None
    back = world.live.post(CONFIRM, {"version": "pl-back", "restores": world.candidate.artefact["version"],
                                     "reason": "r", "confirmed": True})
    assert back.status_code == 200 and back.json()["promotion"] == "skipped: a restore"
    assert reader.in_force() == {"plausibility": "pl-back"}


def test_a_name_as_a_key_a_held_out_act_and_a_reused_version_are_refused(clean):
    world, art = clean, clean.candidate.artefact
    named = {**art, "entities": {**art["entities"], "amber anchor": [0.0] * art["dim"]}}
    resp = world.live.post(CONFIRM, body(named))
    assert (resp.status_code, resp.json()["refused"]) == (422, "not_an_artefact")
    assert "no claim reference" in resp.json()["detail"]
    held = sorted({l.act_id for l in ledger.held_out_labels(world.db)})[0]
    resp = world.live.post(CONFIRM, body({**art, "fitted_on": sorted(art["fitted_on"] + [held])}))
    assert (resp.status_code, resp.json()["refused"]) == (409, "held_out_leak") and resp.json()["recorded"] is True
    install(world)
    resp = world.live.post(CONFIRM, body(art))
    assert (resp.status_code, resp.json()["refused"]) == (409, "version_reused")


def test_a_sent_model_is_the_ledgers_fit_and_this_store_reproduces_it(clean, monkeypatch):
    """CL-3's install rules hold for this kind (R1, R1b): a model fitted on another seed, or on the held-out labels
    under the honest names, is refused before anything is installed; the honest one installs."""
    world, art = clean, clean.candidate.artefact
    resp = world.live.post(CONFIRM, body({**art, "version": "pl-seed-1", "seed": 1}))
    assert (resp.status_code, resp.json()["refused"]) == (409, "not_the_ledger_fit") and resp.json()["recorded"] is True
    every = ledger.training_labels(world.db) + ledger.held_out_labels(world.db)
    with monkeypatch.context() as m:
        m.setattr(ledger, "training_labels", lambda db: every)
        found = components.plausibility_population(world.db)
    cheat = pl.artefact(art["version"], pl.fit(found.claims), found.claims, labels=clean.candidate.labels)
    resp = world.live.post(CONFIRM, body({**cheat, "examples": art["examples"]}))
    assert (resp.status_code, resp.json()["refused"]) == (409, "not_reproduced") and resp.json()["recorded"] is True
    assert world.live.services.recalibration.component_history() == []
    install(world)
    assert world.live.services.recalibration.kind_in_force(pl.KIND)["version"] == art["version"]


def test_the_reader_resolves_each_reference_by_its_claims_row_and_scores_by_name(clean):
    world = clean
    install(world)
    reader = world.live.services.plausibility
    model = reader.model()
    art = world.candidate.artefact
    for ref in list(art["entities"])[:5]:
        claim, role = pl.parse_reference(ref)
        row = world.db.execute("SELECT subject, object FROM triples WHERE id = ?", (claim,)).fetchone()
        assert (row[0] if role == "s" else row[1]) in model["vectors"]["entities"]
    truth = world.truth_of()
    rows = {r[0]: r[1:] for r in world.db.execute("SELECT id, subject, relation, object FROM triples").fetchall()}
    scored = [(reader.score(*rows[c]), truth[c]) for c in world.claim_ids[:200]]
    true = [s for s, t in scored if t and s is not None]
    false = [s for s, t in scored if not t and s is not None]
    assert sum(true) / len(true) > sum(false) / len(false)
    assert reader.score("a name nobody used", "requires", "amber anchor") is None


# ---- off: nothing reported, nothing named ------------------------------------------------------------------------
def extracting(monkeypatch, triples):
    async def fake(_text, _provider):
        return list(triples)
    import backend.loop.agentic_loop as loop
    monkeypatch.setattr(loop, "extract_triples", fake)


def turn(world):
    resp = world.live.post("/chat", {"message": "what does the amber anchor require?"})
    assert resp.status_code == 200, resp.text
    frames = _frames(resp)
    done = [d for e, d in frames if e == "done"][-1]
    extracted = [d for e, d in frames if e == "triples_extracted"]
    return done, world.live.services.lineage.get(done["lineage_id"]), (extracted[-1] if extracted else None)


def known_and_unknown(world):
    first = components.plausibility_population(world.db).claims[0]
    return [ExtractedTriple(first.subject, first.relation, first.object, 0.9),
            ExtractedTriple("a name nobody used", first.relation, first.object, 0.9)]


def test_off_the_frame_the_record_and_the_review_are_the_bases(clean, monkeypatch):
    world = clean
    monkeypatch.setenv("NEXUS_PLAUSIBILITY_REPORT", "off")        # the rollback's own literal
    install(world)
    extracting(monkeypatch, known_and_unknown(world))
    done, record, frame = turn(world)
    assert frame is not None and all(set(item) == {"subject", "relation", "object", "confidence"} for item in frame)
    assert record.learned_components is None and "learned_components" not in done
    asyncio.run(world.live.services.kairos.run_one_cycle())
    assert not [c for c in world.live.services.last_dedup_candidates if getattr(c, "source", None) == pl.KIND]
    assert "reversed" not in world.live.get(PENDING).json()


# ---- on: the three reports ---------------------------------------------------------------------------------------
def test_on_each_extracted_claim_carries_its_score_and_the_record_names_the_model(clean, monkeypatch):
    world = clean
    install(world)
    monkeypatch.setenv(pl.SETTING, "on")
    extracting(monkeypatch, known_and_unknown(world))
    done, record, frame = turn(world)
    version = world.candidate.artefact["version"]
    assert isinstance(frame[0]["plausibility"], float) and frame[1]["plausibility"] is None
    assert record.learned_components == {"plausibility": version} and done["learned_components"] == record.learned_components
    assert world.live.services.lineage.verify_record(done["lineage_id"])["record_intact"] is True


def test_on_with_nothing_known_the_record_names_nothing(clean, monkeypatch):
    world = clean
    install(world)
    monkeypatch.setenv(pl.SETTING, "on")
    extracting(monkeypatch, [ExtractedTriple("a name nobody used", "requires", "another name nobody used", 0.9)])
    done, record, frame = turn(world)
    assert frame[0]["plausibility"] is None and record.learned_components is None


def test_on_the_cycle_offers_near_duplicates_for_review_and_nothing_is_archived_unconfirmed(clean, monkeypatch):
    world = clean
    install(world)
    monkeypatch.setenv(pl.SETTING, "on")
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")        # the cycle's own learning writes stop; the report runs

    def archived():
        return dict(world.db.execute("SELECT id, archived FROM triples").fetchall())
    before, flags = digests(world.db), archived()
    result = asyncio.run(world.live.services.kairos.run_one_cycle())
    offered = [c for c in world.live.services.last_dedup_candidates if getattr(c, "source", None) == pl.KIND]
    assert 0 < len(offered) <= pl.MAX_CANDIDATES and result.plausibility_offered == len(offered)
    first = offered[0]
    assert first.triple_a["relation"] == first.triple_b["relation"]
    assert archived() == flags and digests(world.db)["triples"] == before["triples"], "an offer archives nothing"
    asyncio.run(world.live.services.kairos.run_one_cycle())
    again = [c for c in world.live.services.last_dedup_candidates if getattr(c, "source", None) == pl.KIND]
    assert len(again) == len(offered), "a cycle replaces its offers, never piles them"
    shown = world.live.get(PENDING).json()["candidates"]
    assert any(c.get("source") == pl.KIND for c in shown)
    a, b = first.triple_a, first.triple_b
    unconfirmed = world.live.post("/kb/dedup/confirm", {"subject_a": a["subject"], "relation_a": a["relation"],
                                                        "object_a": a["object"], "subject_b": b["subject"],
                                                        "relation_b": b["relation"], "object_b": b["object"],
                                                        "keep": "a", "confirmed": False})
    assert unconfirmed.status_code == 422
    assert archived() == flags


def test_on_the_dedup_read_lists_reversed_claims_the_planted_ones_among_them(clean, monkeypatch):
    world = clean
    install(world)
    monkeypatch.setenv(pl.SETTING, "on")
    listed = world.live.get(PENDING).json()["reversed"]
    assert 0 < len(listed) <= pl.MAX_CANDIDATES
    assert all(item["reverse_score"] - item["score"] > pl.MARGIN for item in listed)
    planted = {back for _orig, back in world.reversed_ids}
    assert planted & {item["belief_id"] for item in listed}, "a planted reverse is listed"
    assert set(listed[0]) == {"belief_id", "score", "reverse_score"}


def test_nothing_refuses_a_claim_or_moves_a_weight(clean, monkeypatch):
    world = clean
    install(world)
    monkeypatch.setenv(pl.SETTING, "on")
    weights = dict(world.db.execute("SELECT id, weight FROM triples").fetchall())
    extracting(monkeypatch, known_and_unknown(world))
    turn(world)
    asyncio.run(world.live.services.kairos.run_one_cycle())
    world.live.get(PENDING)
    after = dict(world.db.execute("SELECT id, weight FROM triples").fetchall())
    assert {k: after[k] for k in weights} == weights


# ---- the idle fit ------------------------------------------------------------------------------------------------
def test_the_idle_fit_holds_one_candidate_writes_nothing_and_installs_by_its_version(clean, monkeypatch):
    world = clean
    monkeypatch.setenv("NEXUS_PLAUSIBILITY_FIT", "off")           # the rollback's own literal: nothing is fitted
    assert asyncio.run(world.live.services.kairos.run_one_cycle()).plausibility_fit is None
    monkeypatch.setenv(pl.FIT_SETTING, "on")
    before = digests(world.db)
    result = asyncio.run(world.live.services.kairos.run_one_cycle())
    assert result.plausibility_fit == "fitted", result
    held = world.live.services.kairos.plausibility_fitter.candidate
    assert fit.canonical(held.artefact) == fit.canonical(world.candidate.artefact)
    assert {k: v for k, v in digests(world.db).items() if k != "lineage_records"} == \
        {k: v for k, v in before.items() if k != "lineage_records"}
    resp = world.live.post(CONFIRM, {"version": held.artefact["version"], "candidate": True, "reason": "r",
                                     "confirmed": True})
    assert resp.status_code == 200 and resp.json()["kind"] == pl.KIND
    monkeypatch.setenv(pl.FIT_SETTING, "off")
    assert asyncio.run(world.live.services.kairos.run_one_cycle()).plausibility_fit is None


def test_the_stats_say_the_switches_what_is_in_force_and_the_population(clean, monkeypatch):
    world = clean
    said = world.live.get("/cortex/stats").json()["plausibility"]
    assert said["setting"] == pl.SETTING and said["enabled"] is False and said["in_force"] is None
    assert said["fit"]["setting"] == pl.FIT_SETTING and "only flags" in said["note"]
    install(world)
    monkeypatch.setenv(pl.SETTING, "on")
    said = world.live.get("/cortex/stats").json()["plausibility"]
    assert said["enabled"] is True and said["in_force"] == {"plausibility": world.candidate.artefact["version"]}
    assert said["population"]["examples"] == world.candidate.artefact["examples"]
