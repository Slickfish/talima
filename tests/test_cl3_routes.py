"""CL-3: the record names what learned, the two governance routes, the turn, the idle fit (run/specs/CL-3.md, Q3 to
Q7; run/specs/CL.md, rules 2, 3, 4, 8).

WHAT IS HELD
    The record: `learned_components` is in the hashed body only when a component dealt the turn's retrieval; absent
        it is the hash it always was; present it is sealed, and a value written into a sealed record's empty
        column, or taken away, is named. A value that names no component is refused at the write. A tombstone
        drops it.
    The turn: WITH NO COMPONENT INSTALLED, AND WITH ONE INSTALLED AND THE SWITCH OFF, the request is the one it
        was (the same request hash as a turn with nothing built) and the record names nothing. Installed and on,
        the record, `done` and `/lineage/{id}` name the scorer and its projection, the record recomputes, and the
        rows of the class are in the scorer's order. A ROLLBACK RESTORES THE EARLIER ORDER: an uninstall gives the
        base's order back, and a restore the scorer's.
    The routes: both gated; the read gives what is in force, the acts with their figures, the per-person
        declaration and the confirm block; the confirm route installs an artefact, the idle fit's candidate, a
        restore and an uninstall. Unconfirmed is Law 3's refusal, recorded. A refusal the instance WOULD NOT make
        is recorded (a held-out act, a digest, a version reused, not promoted) and one that was never valid is
        declared only. INSTALLING UNDER THE FREEZE SUCCEEDS AND IS RECORDED.
    `/cortex/stats.learned_components` says the switch, what is in force, what was applied since start and the
        idle fit's state.
    The idle fit: off by default, and off the cycle makes no call into it; on, it holds one candidate in memory
        and WRITES NO ROW; a turn in flight stops it, counted; a failure is declared and the cycle goes on.
    The interceptor's retrieval is handed no component.
WHAT IS NOT HELD
    The install checks one by one (test_cl3_components.py); the order rule (test_cl3_order.py); the figures (the rig).
"""
from __future__ import annotations

import asyncio
import json

import pytest

from backend.kb import learned_order
from backend.learn import components, fit
from backend.learn import labels as ledger
from tests.fixtures import cl_rank_worlds
from tests.fixtures.cl_rig import _frames

SEED = 1001
SHAPE = dict(claims=160, records=120, by_record=30, by_claim=140)
QUESTION = "what does the amber anchor require?"
ROUTE, CONFIRM = "/governance/components", "/governance/components/confirm"


@pytest.fixture(scope="module")
def candidate(tmp_path_factory):
    """The scene's two artefacts, fitted once: a world is a function of its seed, so they fit every copy of it."""
    with cl_rank_worlds.world(tmp_path_factory.mktemp("cl3-fit"), SEED, **SHAPE) as world:
        return components.fit_candidate(world.db)


@pytest.fixture()
def world(tmp_path):
    with cl_rank_worlds.world(tmp_path, SEED, **SHAPE) as made:
        yield made


@pytest.fixture()
def small(tmp_path):
    """A store of a few claims, for what needs a record and no fit."""
    with cl_rank_worlds.world(tmp_path, SEED + 9, claims=8, records=2, by_record=1, by_claim=2) as made:
        yield made


def body(artefact, **more) -> dict:
    return {"version": artefact["version"], "artefact": artefact, "artefact_hash": fit.artefact_hash(artefact),
            "reason": "a test's install", "confirmed": True, **more}


def install_both(world, candidate) -> None:
    for artefact in (candidate.projection, candidate.scorer):
        resp = world.live.post(CONFIRM, body(artefact))
        assert resp.status_code == 200, resp.text


def turn(world, question: str = QUESTION):
    resp = world.live.post("/chat", {"message": question})
    assert resp.status_code == 200, resp.text
    done = [data for event, data in _frames(resp) if event == "done"][-1]
    return done, world.live.services.lineage.get(done["lineage_id"])


def injected(record) -> list:
    return [row["belief_id"] for row in record.injected]


def stored(world, lineage_id, column="learned_components"):
    return world.db.execute(f"SELECT {column} FROM lineage_records WHERE lineage_id = ?",
                            (lineage_id,)).fetchone()[0]


# ---- the record --------------------------------------------------------------------------------------------------
def write(world, **more):
    return world.live.services.lineage.record_turn(
        query="q", contradictions=[], model_id="m", response_text="an answer", prompt_prefix="p",
        injected=[{"belief_id": world.claim_ids[0], "weight_at_injection": 0.6, "tier_at_injection": 2,
                   "cited": False}], **more)


def test_the_field_is_in_the_hash_only_when_a_component_was_applied(small):
    world = small
    from backend.memory.lineage import LineageStore
    lineage = world.live.services.lineage
    plain = write(world)
    assert plain.learned_components is None and stored(world, plain.lineage_id) is None
    assert "learned_components" not in LineageStore.hashed_body(
        {**plain.to_dict(), "injected": list(plain.injected), "contradictions": list(plain.contradictions)})
    named = write(world, learned_components={"scorer": "s-1", "projection": "p-1"})
    assert named.learned_components == {"projection": "p-1", "scorer": "s-1"}
    assert stored(world, named.lineage_id) == '{"projection":"p-1","scorer":"s-1"}'
    assert lineage.get(named.lineage_id).learned_components == {"projection": "p-1", "scorer": "s-1"}
    assert lineage.get(named.lineage_id).to_dict()["learned_components"] == {"projection": "p-1", "scorer": "s-1"}
    assert lineage.verify_record(named.lineage_id)["record_intact"] is True
    assert lineage.verify_record(plain.lineage_id)["record_intact"] is True
    alone = write(world, learned_components={"scorer": "s-2"})
    assert stored(world, alone.lineage_id) == '{"scorer":"s-2"}'
    empty = write(world, learned_components={})
    assert empty.learned_components is None and stored(world, empty.lineage_id) is None, "nothing applied says nothing"


@pytest.mark.parametrize("value", ['{"scorer":"s-9"}', "{}", '""', "0", "null-ish", '{"scorer": "s-1"}'])
def test_a_value_written_into_a_records_empty_column_is_named(small, value):
    world = small
    record = write(world)
    world.db.execute("UPDATE lineage_records SET learned_components = ? WHERE lineage_id = ?",
                     (value, record.lineage_id))
    world.db.commit()
    assert world.live.services.lineage.verify_record(record.lineage_id)["record_intact"] is False


def test_a_value_taken_away_or_changed_is_named(small):
    world = small
    lineage = world.live.services.lineage
    record = write(world, learned_components={"scorer": "s-1", "projection": "p-1"})
    for value in (None, '{"projection":"p-1","scorer":"s-2"}', '{"scorer":"s-1"}'):
        world.db.execute("UPDATE lineage_records SET learned_components = ? WHERE lineage_id = ?",
                         (value, record.lineage_id))
        world.db.commit()
        assert lineage.verify_record(record.lineage_id)["record_intact"] is False, value
    world.db.execute("UPDATE lineage_records SET learned_components = ? WHERE lineage_id = ?",
                     ('{"projection":"p-1","scorer":"s-1"}', record.lineage_id))
    world.db.commit()
    assert lineage.verify_record(record.lineage_id)["record_intact"] is True


@pytest.mark.parametrize("value", [{"ranker": "r-1"}, {"projection": "p-1"}, {"scorer": ""}, {"scorer": 3},
                                   {"scorer": "s" * 65}, ["s-1"], "s-1"])
def test_a_value_that_names_no_component_is_refused_at_the_write(small, value):
    world = small
    before = world.db.execute("SELECT COUNT(*) FROM lineage_records").fetchone()[0]
    with pytest.raises(ValueError, match="learned_components"):
        write(world, learned_components=value)
    assert world.db.execute("SELECT COUNT(*) FROM lineage_records").fetchone()[0] == before


def test_a_tombstone_drops_the_field(small):
    world = small
    lineage = world.live.services.lineage
    record = write(world, learned_components={"scorer": "s-1"})
    assert asyncio.run(world.live.services.kairos.maybe_seal_governance()) is not None
    lineage.tombstone(record.lineage_id, chain=world.live.services.archive_chain,
                      actor={"id": "operator", "role": "local_operator", "source": "local"}, reason="disposed")
    assert stored(world, record.lineage_id) is None
    assert lineage.verify_record(record.lineage_id)["record_intact"] is True


# ---- the turn ----------------------------------------------------------------------------------------------------
def test_off_and_with_nothing_installed_the_request_and_the_record_are_as_before(tmp_path, candidate, monkeypatch):
    """Three copies of one world, the same question: nothing built on (the switch unset, nothing installed); the
    switch on with nothing installed; a scorer installed with the switch off. One request hash, one order."""
    seen = []
    for name, switch, installed in (("base", None, False), ("on, nothing installed", "on", False),
                                    ("installed, off", "off", True)):
        if switch is None:
            monkeypatch.delenv(learned_order.SETTING, raising=False)
        else:
            monkeypatch.setenv(learned_order.SETTING, switch)
        root = tmp_path / name.replace(",", "").replace(" ", "-")
        root.mkdir()
        with cl_rank_worlds.world(root, SEED, **SHAPE) as world:
            if installed:
                install_both(world, candidate)
            done, record = turn(world)
            assert record.learned_components is None and "learned_components" not in done, name
            assert stored(world, done["lineage_id"]) is None
            seen.append((record.request_hash, tuple(world.claim_ids.index(c) for c in injected(record))))
    assert seen[0] == seen[1] == seen[2] and len(seen[0][1]) > 3


def test_installed_and_on_the_record_and_done_name_what_dealt_the_order(world, candidate, monkeypatch):
    monkeypatch.delenv(learned_order.SETTING, raising=False)
    _done, base = turn(world)
    install_both(world, candidate)
    monkeypatch.setenv(learned_order.SETTING, "on")
    done, record = turn(world)
    names = {"scorer": candidate.scorer["version"], "projection": candidate.projection["version"]}
    assert record.learned_components == names and done["learned_components"] == names
    assert json.loads(stored(world, done["lineage_id"])) == names
    assert world.live.services.lineage.verify_record(done["lineage_id"])["record_intact"] is True
    shown = world.live.get(f"/lineage/{done['lineage_id']}").json()
    assert shown["learned_components"] == names
    scores = components.score_claims(world.db, injected(record), candidate.scorer, candidate.projection,
                                     now=record.ts)
    order = [scores[c] for c in injected(record)]
    assert order == sorted(order, reverse=True), "one tier and one class: the scorer's order"
    assert injected(record) != injected(base), "non-vacuity: the scorer moved something"
    weights = {row["belief_id"]: row["weight_at_injection"] for row in record.injected}
    assert all(0.0 <= w <= 1.0 for w in weights.values()) and len(set(weights.values())) > 3, \
        "weight_at_injection is each row's prominence still, not a usefulness"


def test_a_rollback_restores_the_earlier_order(world, candidate, monkeypatch):
    monkeypatch.setenv(learned_order.SETTING, "on")
    _done, base = turn(world)
    install_both(world, candidate)
    _done, dealt = turn(world)
    assert injected(dealt) != injected(base)
    resp = world.live.post(CONFIRM, {"version": "out-1", "uninstall": True, "reason": "back to the base",
                                     "confirmed": True})
    assert resp.status_code == 200 and resp.json()["in_force"] is None, resp.text
    done, after = turn(world)
    assert injected(after) == injected(base) and after.learned_components is None
    assert "learned_components" not in done
    resp = world.live.post(CONFIRM, {"version": "s-back", "restores": candidate.scorer["version"],
                                     "reason": "and forward again", "confirmed": True})
    assert resp.status_code == 200 and resp.json()["promotion"] == "skipped: a restore", resp.text
    _done, again = turn(world)
    assert injected(again) == injected(dealt)
    assert again.learned_components == {"scorer": "s-back", "projection": candidate.projection["version"]}


# ---- the routes --------------------------------------------------------------------------------------------------
def test_both_routes_need_the_token(world, candidate):
    none = {"Authorization": ""}
    assert world.live.client.get(ROUTE, headers=none).status_code == 401
    assert world.live.client.get(ROUTE, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert world.live.client.post(CONFIRM, json=body(candidate.projection), headers=none).status_code == 401
    assert world.live.services.recalibration.component_history() == []


def test_the_read_gives_what_is_in_force_the_acts_and_the_confirm_block(world, candidate):
    empty = world.live.get(ROUTE).json()
    assert empty["in_force"] is None and empty["acts"] == [] and empty["enabled"] is False
    assert empty["confirm"]["endpoint"] == CONFIRM and empty["confirm"]["method"] == "POST"
    assert empty["confirm"]["body"]["confirmed"] is True and empty["promotion_margin"] == 0.02
    assert empty["per_person"]["declared"] is True and empty["per_person"]["field"] == "actor_id"
    install_both(world, candidate)
    got = world.live.get(ROUTE).json()
    assert got["in_force"] == {"scorer": candidate.scorer["version"], "projection": candidate.projection["version"]}
    assert [a["version"] for a in got["acts"]] == [candidate.projection["version"], candidate.scorer["version"]]
    act = got["acts"][1]
    assert act["kind"] == "scorer" and act["promotion"] == "promoted" and act["actor"]["id"] == "operator"
    assert act["artefact_hash"] == fit.artefact_hash(candidate.scorer) and act["sealed_block"] is None
    assert round(act["held_out_score"] - act["baseline_score"], 6) > 0.02 and act["reason"] == "a test's install"
    assert "artefact" not in act, "the acts are listed; an artefact's bytes are read by its version"
    one = world.live.get(f"{ROUTE}?version={candidate.scorer['version']}").json()
    assert one["act"]["artefact"] == candidate.scorer and world.live.get(f"{ROUTE}?version=nope").status_code == 404


def refusal_rows(world) -> list:
    return [tuple(r) for r in world.db.execute(
        "SELECT route, rule FROM refused_requests ORDER BY ts").fetchall()]


def test_unconfirmed_is_refused_and_recorded_and_nothing_is_installed(world, candidate):
    resp = world.live.post(CONFIRM, body(candidate.projection, confirmed=False))
    assert resp.status_code == 422 and resp.json()["recorded"] is True and "Law 3" in resp.json()["error"]
    assert refusal_rows(world) == [(CONFIRM, "law3_unconfirmed")]
    assert world.live.services.recalibration.component_history() == []


def test_a_refusal_the_instance_would_not_make_is_recorded_and_one_never_valid_is_declared(world, candidate):
    p, s = candidate.projection, candidate.scorer
    assert world.live.post(CONFIRM, body(p)).status_code == 200
    held = sorted({l.act_id for l in ledger.held_out_labels(world.db)})[0]
    found = components.read_for_fit(world.db)
    plain = fit.scorer_artefact("s-plain", fit.fit_scorer(found.examples, None), found.examples,
                                projection_version=None, labels=found.labels)
    cases = [
        ("held_out_leak", {**s, "fitted_on": sorted(s["fitted_on"] + [held])}, 409, True),
        ("label_digest_mismatch", {**s, "label_digest": "0" * 64}, 409, True),
        ("not_reproduced", {**s, "weights": [-w for w in s["weights"]]}, 409, True),
        ("not_the_ledger_fit", {**s, "seed": 1}, 409, True),
        ("not_promoted", plain, 409, True),
        ("version_reused", p, 409, True),
        ("unknown_act", {**s, "fitted_on": sorted(s["fitted_on"] + ["no-such-act"])}, 422, False),
        ("not_an_artefact", {**s, "note": "the bridge reopened on Monday after its inspection"}, 422, False),
        ("projection_not_installed", {**s, "projection_version": "p-nowhere"}, 422, False),
    ]
    recorded = []
    for rule, artefact, status, is_recorded in cases:
        resp = world.live.post(CONFIRM, body(artefact))
        got = resp.json()
        assert (resp.status_code, got["refused"]) == (status, rule), (rule, resp.text)
        assert got.get("recorded", False) is is_recorded and got["detail"], rule
        if is_recorded:
            recorded.append((CONFIRM, rule))
            assert got["event_id"]
    resp = world.live.post(CONFIRM, {**body(s), "artefact_hash": "0" * 64})
    assert (resp.status_code, resp.json()["refused"]) == (422, "hash_mismatch")
    resp = world.live.post(CONFIRM, {**body(s), "reason": " "})
    assert (resp.status_code, resp.json()["refused"]) == (422, "reason_required")
    resp = world.live.post(CONFIRM, {**body(s), "uninstall": True})
    assert (resp.status_code, resp.json()["refused"]) == (422, "bad_request")
    resp = world.live.post(CONFIRM, {"version": "s-x", "restores": "nope", "reason": "r", "confirmed": True})
    assert (resp.status_code, resp.json()["refused"]) == (404, "restore_unknown")
    resp = world.live.post(CONFIRM, {"version": "s-x", "candidate": True, "reason": "r", "confirmed": True})
    assert (resp.status_code, resp.json()["refused"]) == (404, "no_candidate")
    assert refusal_rows(world) == recorded
    assert [r["version"] for r in world.live.services.recalibration.component_history()] == [p["version"]]


def test_installing_under_the_freeze_succeeds_and_is_recorded(world, candidate, monkeypatch):
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    install_both(world, candidate)
    rows = world.live.services.recalibration.component_history()
    assert [r["version"] for r in rows] == [candidate.projection["version"], candidate.scorer["version"]]
    stats = world.live.get("/cortex/stats").json()
    assert stats["learning"]["state"] == "frozen"
    assert stats["learned_components"]["in_force"]["scorer"] == candidate.scorer["version"]
    verdict = world.live.services.recalibration.verify_governance_records(world.live.services.archive_chain)
    assert verdict["verdict"] == "intact"


def watch_the_refit(monkeypatch) -> list:
    """Each re-fit the install makes, and whether an event loop runs on its thread."""
    seen, real = [], components.reproduce

    def watched(work, **kwargs):
        try:
            asyncio.get_running_loop()
            seen.append("on the event loop")
        except RuntimeError:
            seen.append("off it")
        return real(work, **kwargs)
    monkeypatch.setattr(components, "reproduce", watched)
    return seen


def test_the_route_fits_a_sent_artefact_again_where_no_event_loop_runs(world, candidate, monkeypatch):
    """A fit is seconds on a rig's world and grows with the square of the labelled claims: run on the event loop
    it would hold every turn for that long (run/specs/CL.md, rule 8)."""
    seen = watch_the_refit(monkeypatch)
    install_both(world, candidate)
    assert seen == ["off it", "off it"]


def test_the_idle_fits_candidate_is_installed_by_its_version(world, candidate, monkeypatch):
    seen = watch_the_refit(monkeypatch)
    fitter = world.live.services.kairos.learned_fitter
    fitter.candidate = candidate
    wrong = world.live.post(CONFIRM, {"version": "s-another", "candidate": True, "reason": "r", "confirmed": True})
    assert (wrong.status_code, wrong.json()["refused"]) == (404, "no_candidate")
    for artefact in (candidate.projection, candidate.scorer):
        resp = world.live.post(CONFIRM, {"version": artefact["version"], "candidate": True,
                                         "reason": "the idle fit's candidate", "confirmed": True})
        assert resp.status_code == 200 and resp.json()["installed"] is True, resp.text
        assert resp.json()["artefact_hash"] == fit.artefact_hash(artefact)
    assert world.live.get(ROUTE).json()["in_force"]["scorer"] == candidate.scorer["version"]
    assert seen == [], "the idle fit's own candidate was fitted here, from the training labels: nothing to reproduce"


def test_the_stats_say_the_switch_what_is_in_force_and_what_was_applied(world, candidate, monkeypatch):
    monkeypatch.delenv(learned_order.SETTING, raising=False)
    said = world.live.get("/cortex/stats").json()["learned_components"]
    assert said["setting"] == "NEXUS_LEARNED_RANKING" and said["enabled"] is False and said["in_force"] is None
    assert said["acts"] == 0 and said["since_start"] == {"asked": 0, "applied": 0, "failures": 0, "last_error": ""}
    assert said["fit"]["setting"] == "NEXUS_LEARNED_FIT" and said["fit"]["enabled"] is False
    assert said["fit"]["candidate"] is None and said["route"] == ROUTE
    install_both(world, candidate)
    monkeypatch.setenv(learned_order.SETTING, "on")
    turn(world)
    said = world.live.get("/cortex/stats").json()["learned_components"]
    assert said["enabled"] is True and said["in_force"]["scorer"] == candidate.scorer["version"]
    assert said["since_start"]["asked"] >= 1 and said["since_start"]["applied"] >= 1 and said["acts"] == 2


# ---- the idle fit ------------------------------------------------------------------------------------------------
class MustNotBeAsked:
    candidate = None

    def __getattr__(self, name):
        raise AssertionError(f"the idle fit was called: {name}")


def cycle(world):
    return asyncio.run(world.live.services.kairos.run_one_cycle())


def test_off_the_cycle_makes_no_call_into_the_fit(world, monkeypatch):
    monkeypatch.delenv(components.FIT_SETTING, raising=False)
    world.live.services.kairos.learned_fitter = MustNotBeAsked()
    result = cycle(world)
    assert result.skipped is False and result.learned_fit is None and result.learned_fit_error == ""
    monkeypatch.setenv("NEXUS_LEARNED_FIT", "off")               # the rollback's own literal
    assert cycle(world).learned_fit is None


def test_on_the_cycle_holds_one_candidate_in_memory_and_writes_no_component_row(world, candidate, monkeypatch):
    monkeypatch.setenv(components.FIT_SETTING, "on")
    result = cycle(world)
    assert result.learned_fit == "fitted" and result.learned_fit_error == "", result
    fitter = world.live.services.kairos.learned_fitter
    assert fit.canonical(fitter.candidate.scorer) == fit.canonical(candidate.scorer), "the fit the store gives"
    assert fit.canonical(fitter.candidate.projection) == fit.canonical(candidate.projection)
    assert world.live.services.recalibration.component_history() == []
    said = world.live.get("/cortex/stats").json()["learned_components"]["fit"]
    assert said["enabled"] is True and said["candidate"]["scorer"] == candidate.scorer["version"]
    assert said["candidate"]["scorer_hash"] == fit.artefact_hash(candidate.scorer) and said["fits"] == 1
    assert cycle(world).learned_fit == "unchanged" and fitter.fits == 1, "the labels have not moved"
    assert world.live.outcome("confirming", belief_ids=[world.claim_ids[0]]).status_code == 200
    again = cycle(world).learned_fit
    assert again in ("fitted", "unchanged")       # a held-out act moves no training label


def test_a_turn_in_flight_stops_the_fit_and_it_is_counted(world, monkeypatch):
    monkeypatch.setenv(components.FIT_SETTING, "on")
    kairos = world.live.services.kairos
    real = components.fit_examples

    def a_turn_begins(found, **kwargs):
        kairos.session_active = True
        try:
            return real(found, **kwargs)
        finally:
            kairos.session_active = False
    monkeypatch.setattr(components, "fit_examples", a_turn_begins)
    result = cycle(world)
    assert result.learned_fit == "interrupted" and kairos.learned_fitter.candidate is None
    assert kairos.learned_fitter.interrupted == 1 and "stopped at step 0" in kairos.learned_fitter.last_error
    monkeypatch.setattr(components, "fit_examples", real)
    assert cycle(world).learned_fit == "fitted", "the next idle cycle fits: nothing was remembered as done"


def test_a_fit_that_fails_is_declared_and_the_cycle_goes_on(world, monkeypatch):
    monkeypatch.setenv(components.FIT_SETTING, "on")

    def broken(found, **kwargs):
        raise RuntimeError("the fit broke")
    monkeypatch.setattr(components, "fit_examples", broken)
    result = cycle(world)
    assert result.skipped is False and result.learned_fit == "failed: RuntimeError: the fit broke"
    assert "the fit broke" in result.learned_fit_error
    fitter = world.live.services.kairos.learned_fitter
    assert fitter.failures == 1 and fitter.candidate is None
    world.db.execute("UPDATE recalibration_events SET outcome_ref = 'nobody' WHERE outcome_ref = ?",
                     (ledger.training_labels(world.db)[0].act_id,))
    world.db.commit()
    result = cycle(world)
    assert result.learned_fit == "refused: ledger_unverified" and "label_without_act" in result.learned_fit_error


# ---- the interceptor ---------------------------------------------------------------------------------------------
def test_the_interceptors_retrieval_is_handed_no_component(tmp_path, monkeypatch):
    from backend.intercept.inject import Injector

    class Config:
        data_root = tmp_path / "intercept"
        owner = "cl3-test"
    Config.data_root.mkdir()
    injector = Injector(Config())
    try:
        assert injector.services.retriever.components is None
        assert injector.services.learned is not None, "non-vacuity: the services built one; the interceptor took it away"
    finally:
        injector.close()
