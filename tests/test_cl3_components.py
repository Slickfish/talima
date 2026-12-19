"""CL-3: a fit meets a store, and an artefact enters one (run/specs/CL-3.md, Q2 to Q5; run/specs/CL.md, rules 1, 2, 5, 6).

WHAT IS HELD
    The examples are the training labels and nothing held out: a label by claim weighs 1 and one by record 1/k; a
        claim's features are its stored weight and its age at the last label read; its vector is the store's.
    A fit gives two artefacts that name the acts they were fitted on, their count and digest; the same store gives
        the same bytes; A FIT WRITES NO ROW (every table's digest is the same after it).
    A fit refuses a ledger that does not verify (a claim row whose act nobody confirmed; with the governance
        verifier's word, an act rewritten), and one under the minimum, by name.
    AN ARTEFACT HOLDS NO CLAIM TEXT: none of the store's subjects or objects is in its bytes.
    Installing: a projection is recorded and moves nothing; a scorer is installed when the harness reads it over
        the null by more than the margin on the held-out labels, and its row carries the three figures.
    Each refusal by name: bytes that do not hash to what the request says; a version that is not the artefact's;
        a key or a text an artefact cannot hold; AN ACT OF THE HELD-OUT SET among those it was fitted on; an act
        the ledger does not hold; a digest or a count that does not recompute; a projection that is not installed;
        a version used before; a scorer that does not exceed what is in force by the margin; a ledger that does
        not verify. A refusal writes no component row.
    REPRODUCED, NOT TRUSTED (M2): a sent artefact is fitted again on its acts' labels with its own seed and is
        installed only when the bytes are the same. A scorer fitted on the held-out labels under the honest names
        reads higher on the exam and is refused `not_reproduced`; so is one naming no act, and an honest one after
        a row it was fitted on moved. A hand-made artefact is refused by the re-fit, and the later checks are
        reached past it only with the re-fit stubbed, said where it is.
    An artefact's seed and examples count are whole numbers: a store's subject, short enough for the text rule, is
        refused there (M4).
    In force is the latest scorer act: an uninstall ends it, and a restore puts an earlier scorer back under a new
        name without the promotion rule, saying so. The latest act is in force on a clock that stood still or
        stepped back (M5). A restore copies only a row whose own hash, and its projection's, still recompute:
        bytes and their hash rewritten together are refused (M3). A projection is in force through the scorer
        that names it.
    The governance verifier recomputes every component row, names an artefact whose bytes were edited and a
        figure rewritten, and the seal covers the rows.
    The ranker reads what is in force once and scores the rows it is given; with nothing in force it reads no
        vector and says nothing was applied.
WHAT IS NOT HELD
    The routes, the record and the turn (test_cl3_routes.py); what the scores are worth (the rig).
"""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pytest

from backend.kb.recalibration import ComponentRefused
from backend.learn import components, fit
from backend.learn import labels as ledger
from tests.fixtures import cl_rank_worlds
from tests.fixtures.cl_worlds import served

SEED = 1001                         # not one of the rig's (1 to 60), which are not drawn before its run
SHAPE = dict(claims=160, records=120, by_record=30, by_claim=140)


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    with cl_rank_worlds.world(tmp_path_factory.mktemp("cl3-scene"), SEED, **SHAPE) as world:
        world.candidate = components.fit_candidate(world.db)
        yield world


@pytest.fixture()
def clean(scene):
    """The module's world with no component act in it."""
    scene.db.execute("DELETE FROM learned_components")
    scene.db.commit()
    return scene


def recal(world):
    return world.live.services.recalibration


def table_digests(db) -> dict:
    out = {}
    for name in ("triples", "triple_embeddings", "lineage_records", "outcome_events", "recalibration_events",
                 "archival_events", "refused_requests", "learned_components", "envelope_versions"):
        rows = [tuple(str(v) for v in row) for row in db.execute(f"SELECT * FROM {name}").fetchall()]
        out[name] = hashlib.sha256(repr(sorted(rows)).encode("utf-8")).hexdigest()
    return out


def install(world, artefact, *, version=None, **more):
    return components.install(world.db, recal(world), version=version or artefact["version"],
                              reason="a test's install", artefact=artefact,
                              artefact_hash=fit.artefact_hash(artefact), chain=world.live.services.archive_chain,
                              **more)


def rehashed(artefact, **changes) -> dict:
    return {**json.loads(json.dumps(artefact)), **changes}


def refused(rule, call, *args, **kwargs) -> ComponentRefused:
    with pytest.raises(ComponentRefused) as caught:
        call(*args, **kwargs)
    assert caught.value.rule == rule, (caught.value.rule, caught.value.detail)
    return caught.value


# ---- the examples ------------------------------------------------------------------------------------------------
def test_the_examples_are_the_training_labels_weighed_and_nothing_held_out(scene):
    found = components.examples(scene.db)
    training = ledger.training_labels(scene.db)
    assert {e.claim_id for e in found.examples} == {l.claim_id for l in training}
    assert len(found.examples) >= fit.MIN_EXAMPLES, "the scene is large enough to fit on"
    assert found.labels.count == len(training) and found.labels.split_seed == ledger.SPLIT_SEED
    assert set(found.labels.act_ids) == {l.act_id for l in training}
    assert not [a for a in found.labels.act_ids if ledger.held_out(a)]
    held = {l.act_id for l in ledger.held_out_labels(scene.db)}
    assert held and not held & set(found.labels.act_ids), "non-vacuity: the scene has held-out acts"
    lines = sorted(f"{l.act_id}|{l.claim_id}|{l.label}" for l in training)
    assert found.labels.digest == hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    spread = ledger.fan_out(scene.db, {l.act_id for l in training if l.via == ledger.BY_RECORD})
    want: dict = {}
    for l in training:
        share = 1.0 if l.via == ledger.BY_CLAIM else 1.0 / spread[l.act_id]
        want.setdefault(l.claim_id, [0.0, 0.0])[0 if l.label == ledger.CONFIRMED else 1] += share
    assert {1.0 / 3.0, 1.0} <= {round(s, 9) for pair in want.values() for s in pair if s} | {1.0 / 3.0}
    for e in found.examples:
        assert (e.confirmed, e.refuted) == pytest.approx(tuple(want[e.claim_id]))
    assert found.as_of == max(l.ts for l in training)


def test_an_example_carries_the_stores_vector_its_stored_weight_and_its_age(scene):
    found = components.examples(scene.db)
    by_claim = {e.claim_id: e for e in found.examples}
    for index in (0, 7, 31):
        claim = scene.claim_ids[index]
        if claim not in by_claim:
            continue
        e = by_claim[claim]
        assert e.vector.shape == (fit.DIM,)
        assert e.vector[:cl_rank_worlds.USED] == pytest.approx(scene.drawn.vectors[index], abs=1e-6)
        assert not e.vector[cl_rank_worlds.USED:].any()
        row = scene.db.execute("SELECT weight, created_at FROM triples WHERE id = ?", (claim,)).fetchone()
        assert e.features[0] == pytest.approx(scene.drawn.weights[index]) == pytest.approx(row[0])
        assert e.features[1] == pytest.approx(math.log1p(max(0.0, found.as_of - row[1]) / 86400.0))
    assert len(by_claim) > 3


def test_a_claim_whose_vector_the_store_does_not_hold_is_an_example_without_one(tmp_path):
    with cl_rank_worlds.world(tmp_path, SEED + 1, claims=12, records=6, by_record=2, by_claim=10) as world:
        labelled = sorted({l.claim_id for l in ledger.training_labels(world.db)})
        world.db.execute("DELETE FROM triple_embeddings WHERE triple_id = ?", (labelled[0],))
        world.db.commit()
        by_claim = {e.claim_id: e for e in components.examples(world.db).examples}
        assert by_claim[labelled[0]].vector is None and by_claim[labelled[1]].vector is not None


# ---- the fit -----------------------------------------------------------------------------------------------------
def test_a_fit_gives_two_artefacts_that_name_their_labels_and_writes_no_row(scene):
    before = table_digests(scene.db)
    candidate = components.fit_candidate(scene.db)
    assert table_digests(scene.db) == before, "a fit writes no row"
    found = components.examples(scene.db)
    p, s = candidate.projection, candidate.scorer
    assert p["kind"] == fit.PROJECTION and s["kind"] == fit.SCORER
    assert p["version"] == "p-" + found.labels.digest[:12] and s["version"] == "s-" + found.labels.digest[:12]
    assert s["projection_version"] == p["version"]
    for artefact in (p, s):
        assert artefact["fitted_on"] == sorted(found.labels.act_ids)
        assert (artefact["label_count"], artefact["label_digest"]) == (found.labels.count, found.labels.digest)
        assert artefact["split_seed"] == ledger.SPLIT_SEED and fit.text_problems(artefact) == []
    assert fit.canonical(p) == fit.canonical(scene.candidate.projection), "the same store, the same bytes"
    assert fit.canonical(s) == fit.canonical(scene.candidate.scorer)


def test_an_artefact_holds_no_claim_text(scene):
    texts = {t for row in scene.db.execute("SELECT subject, object FROM triples").fetchall() for t in row}
    assert len(texts) > 100
    for artefact in (scene.candidate.projection, scene.candidate.scorer):
        body = fit.canonical(artefact).decode("ascii")
        assert not [t for t in texts if t in body]


def tiny(tmp_path, seed=SEED + 2):
    return cl_rank_worlds.world(tmp_path, seed, claims=24, records=10, by_record=3, by_claim=20)


def test_a_planted_label_from_an_unconfirmed_source_fails_the_fit(tmp_path):
    """A claim row that carries an act's id where nobody confirmed such an act."""
    with tiny(tmp_path) as world:
        act = ledger.training_labels(world.db)[0].act_id
        world.db.execute("UPDATE recalibration_events SET outcome_ref = ? WHERE outcome_ref = ?",
                         ("an-act-nobody-confirmed", act))
        world.db.commit()
        e = refused("ledger_unverified", components.fit_candidate, world.db)
        assert "label_without_act" in e.detail and "an-act-nobody-confirmed" in e.detail


def test_a_fit_given_the_governance_verifiers_word_refuses_an_act_that_was_rewritten(tmp_path):
    with tiny(tmp_path) as world:
        act = ledger.training_labels(world.db)[0].act_id
        world.db.execute("UPDATE outcome_events SET direction = 'confirming', decision = 'rewritten' "
                         "WHERE event_id = ?", (act,))
        world.db.commit()
        governance = recal(world).verify_governance_records(world.live.services.archive_chain)
        e = refused("ledger_unverified", components.fit_candidate, world.db, governance=governance)
        assert "act_does_not_recompute" in e.detail and act in e.detail


def test_under_the_minimum_nothing_is_fitted_and_the_count_is_said(tmp_path):
    with tiny(tmp_path) as world:
        n = len(ledger.training_labels(world.db))
        assert 0 < n < ledger.MIN_USABLE
        e = refused("too_few_labels", components.fit_candidate, world.db)
        assert f"{n} training labels, under {ledger.MIN_USABLE}" in e.detail


# ---- the install -------------------------------------------------------------------------------------------------
def test_a_projection_is_recorded_and_a_scorer_is_installed_when_it_reads_over_the_null_by_the_margin(clean):
    world, p, s = clean, clean.candidate.projection, clean.candidate.scorer
    ranker = components.Ranker(recal(world), world.db)
    assert ranker.in_force() is None
    row = install(world, p)
    assert (row["kind"], row["version"], row["artefact_hash"]) == (fit.PROJECTION, p["version"], fit.artefact_hash(p))
    assert row["promotion"].startswith("not applicable") and row["held_out_score"] is None
    assert row["artefact"] == fit.canonical(p).decode("ascii") and row["sealed_block"] is None
    assert ranker.in_force() is None, "a projection moves nothing until a scorer names it"
    row = install(world, s)
    assert row["promotion"] == "promoted" and row["margin"] == components.PROMOTION_MARGIN == 0.02
    assert row["baseline_score"] == row["null_score"], "nothing was in force: the null is what it had to exceed"
    assert round(row["held_out_score"] - row["baseline_score"], 6) > components.PROMOTION_MARGIN
    measured = components.measure(world.db, s, p)
    assert row["held_out_score"] == pytest.approx(measured["component"], abs=1e-6)
    assert row["null_score"] == pytest.approx(measured["null"], abs=1e-6)
    assert (row["label_count"], row["label_digest"]) == (s["label_count"], s["label_digest"])
    assert ranker.in_force() == {"scorer": s["version"], "projection": p["version"]}
    assert [r["version"] for r in recal(world).component_history()] == [p["version"], s["version"]]


def a_plain_scorer(world) -> dict:
    """An honest scorer with no projection, fitted on this store: it reproduces, and on the rig's worlds it reads
    the null exactly (the stored weight and the age order claims as prominence does), so it is not promoted."""
    found = components.read_for_fit(world.db)
    return fit.scorer_artefact("s-plain", fit.fit_scorer(found.examples, None), found.examples,
                               projection_version=None, labels=found.labels)


def scorer_refusals(world):
    p, s = world.candidate.projection, world.candidate.scorer
    held = sorted({l.act_id for l in ledger.held_out_labels(world.db)})[0]
    return [
        ("held_out_leak", rehashed(s, fitted_on=sorted(s["fitted_on"] + [held]))),
        ("unknown_act", rehashed(s, fitted_on=sorted(s["fitted_on"] + ["no-such-act"]))),
        ("label_digest_mismatch", rehashed(s, label_digest="0" * 64)),
        ("label_digest_mismatch", rehashed(s, label_count=s["label_count"] + 1)),
        ("label_digest_mismatch", rehashed(s, fitted_on=s["fitted_on"][1:])),
        ("not_an_artefact", {**rehashed(s), "note": "the bridge reopened on Monday after its inspection"}),
        ("not_an_artefact", rehashed(s, weights=s["weights"][:-1])),
        ("not_an_artefact", rehashed(s, weights=["a"] * len(s["weights"]))),
        ("not_an_artefact", rehashed(p, matrix=[row[:-1] for row in p["matrix"]])),
        ("not_an_artefact", rehashed(s, kind="ranker")),
        ("not_reproduced", rehashed(s, weights=[-w for w in s["weights"]])),
        ("not_promoted", a_plain_scorer(world)),
    ]


def test_each_refusal_is_named_and_writes_no_component_row(clean):
    world, p, s = clean, clean.candidate.projection, clean.candidate.scorer
    refused("projection_not_installed", install, world, s)
    install(world, p)
    rows = recal(world).component_history()
    for rule, artefact in scorer_refusals(world):
        e = refused(rule, install, world, artefact)
        assert e.detail, rule
    held = sorted({l.act_id for l in ledger.held_out_labels(world.db)})[0]
    assert held in refused("held_out_leak", install, world, rehashed(s, fitted_on=sorted(s["fitted_on"] + [held]))).detail
    refused("version_mismatch", install, world, s, version="another-name")
    e = refused("hash_mismatch", components.install, world.db, recal(world), version=s["version"], reason="r",
                artefact=s, artefact_hash="0" * 64)
    assert fit.artefact_hash(s) in e.detail
    refused("bad_request", components.install, world.db, recal(world), version="x", reason="r")
    refused("bad_request", components.install, world.db, recal(world), version="x", reason="r", artefact=s,
            artefact_hash=fit.artefact_hash(s), uninstall=True)
    refused("bad_request", components.install, world.db, recal(world), version="a name with spaces", reason="r",
            uninstall=True)
    refused("bad_request", components.install, world.db, recal(world), version="x" * 65, reason="r", uninstall=True)
    refused("reason_required", components.install, world.db, recal(world), version="x", reason="  ", uninstall=True)
    refused("version_reused", install, world, p)
    assert recal(world).component_history() == rows, "a refusal writes no component row"
    not_promoted = refused("not_promoted", install, world, a_plain_scorer(world))
    assert "0.02" in not_promoted.detail and "the null" in not_promoted.detail


def test_a_ledger_that_does_not_verify_refuses_the_install_before_anything_is_fitted_again(tmp_path):
    with tiny(tmp_path) as world:
        found = components.examples(world.db)
        artefact = fit.projection_artefact("p-hand", np.zeros((fit.K, fit.DIM)), found.examples, labels=found.labels)
        e = refused("not_reproduced", install, world, artefact)
        assert "nothing could be fitted" in e.detail, "made by hand, on a store too small to fit: nothing reproduces it"
        act = found.labels.act_ids[0]
        world.db.execute("UPDATE outcome_events SET decision = 'rewritten' WHERE event_id = ?", (act,))
        world.db.commit()
        e = refused("ledger_unverified", install, world, rehashed(artefact, version="p-hand-2"))
        assert "act_does_not_recompute" in e.detail


def test_with_no_held_out_pair_no_scorer_is_promoted(tmp_path, monkeypatch):
    """The promotion rule's own refusal, reached past the re-fit (stubbed): a world of three acts holds no fit
    to reproduce, and a hand-made scorer is refused there by the re-fit first (the test above)."""
    monkeypatch.setattr(components, "reproduce", lambda work, **kw: None)
    with cl_rank_worlds.world(tmp_path, SEED + 3, claims=12, records=4, by_record=0, by_claim=3) as world:
        found = components.examples(world.db)
        scorer = {"features": fit.feature_names(None), "weights": np.array([1.0, 0.0]), "mean": np.zeros(2),
                  "std": np.ones(2)}
        artefact = fit.scorer_artefact("s-hand", scorer, found.examples, projection_version=None, labels=found.labels)
        if components.measure(world.db, artefact, None)["component"] is None:
            e = refused("promotion_not_computed", install, world, artefact)
            assert "no pair" in e.detail
        else:
            pytest.skip("this seed's three acts left a held-out pair")


# ---- reproduction: what an artefact says of itself is checked by fitting it again (the verifier's M2) ------------
def a_cheat(world, monkeypatch) -> dict:
    """The verifier's probe: a scorer fitted on the training labels AND the held-out ones, under the honest
    scorer's name, acts, count and digest, fitted with the installed projection so that it applies as the honest
    one does. Every check before the re-fit passes it."""
    s, p = world.candidate.scorer, world.candidate.projection
    every = ledger.training_labels(world.db) + ledger.held_out_labels(world.db)
    with monkeypatch.context() as m:
        m.setattr(ledger, "training_labels", lambda db: every)
        found = components.examples(world.db)
    made = fit.scorer_artefact(s["version"], fit.fit_scorer(found.examples, fit.projection_of(p)), found.examples,
                               projection_version=p["version"])
    return rehashed(s, weights=made["weights"], mean=made["mean"], std=made["std"])


def test_a_scorer_fitted_on_the_held_out_set_under_honest_labels_is_refused_not_reproduced(clean, monkeypatch):
    world, p, s = clean, clean.candidate.projection, clean.candidate.scorer
    install(world, p)
    cheat = a_cheat(world, monkeypatch)
    assert components.measure(world.db, cheat, p)["component"] > components.measure(world.db, s, p)["component"], \
        "non-vacuity: the cheat read the exam, and reads higher on it"
    e = refused("not_reproduced", install, world, cheat)
    assert "weights" in e.detail and "fit again" in e.detail and str(s["label_count"]) in e.detail
    assert [r["version"] for r in recal(world).component_history()] == [p["version"]]
    assert install(world, s)["promotion"] == "promoted", "the honest scorer is reproduced, byte for byte"


def test_an_artefact_that_names_no_act_is_not_the_ledgers_fit(clean):
    world, p = clean, clean.candidate.projection
    nothing = rehashed(p, fitted_on=[], label_count=0, label_digest=hashlib.sha256(b"").hexdigest())
    e = refused("not_the_ledger_fit", install, world, nothing)
    assert f"0 of the {len(p['fitted_on'])} training acts" in e.detail
    assert recal(world).component_history() == []


def test_a_subset_of_the_acts_or_another_seed_is_not_the_ledgers_fit(clean):
    """Delta check 1's M2 remainder: with the honest scorer in force, a subset of the training acts chosen by its
    held-out grade (one in eight read +0.0475 over it) is reproduced byte for byte, and so promoted, and every seed
    is a free try. The store decides what is fitted on: every training act the ledger holds, with seed 0."""
    world = clean
    found = components.read_for_fit(world.db)
    acts = sorted(found.labels.act_ids)
    some = components.fit_examples(components.examples(world.db, acts=acts[: len(acts) * 17 // 20]))
    e = refused("not_the_ledger_fit", install, world, some.projection)
    assert f"{len(acts) * 17 // 20} of the {len(acts)} training acts" in e.detail
    other = components.fit_examples(found, seed=1)
    e = refused("not_the_ledger_fit", install, world, rehashed(other.projection, version="p-seed-1"))
    assert "seed 1" in e.detail
    assert recal(world).component_history() == []


def test_a_row_that_moved_since_the_fit_is_named_and_a_new_fit_is_asked_for(clean):
    world, p, s = clean, clean.candidate.projection, clean.candidate.scorer
    install(world, p)
    claim = sorted({l.claim_id for l in ledger.training_labels(world.db)})[0]
    kept = world.db.execute("SELECT weight FROM triples WHERE id = ?", (claim,)).fetchone()[0]
    world.db.execute("UPDATE triples SET weight = ? WHERE id = ?", (round(kept * 0.5, 6), claim))
    world.db.commit()
    try:
        e = refused("not_reproduced", install, world, s)
        assert "fit again" in e.detail
    finally:
        world.db.execute("UPDATE triples SET weight = ? WHERE id = ?", (kept, claim))
        world.db.commit()
    assert install(world, s)["promotion"] == "promoted"


def test_a_scorer_naming_a_projection_it_was_not_fitted_with_is_refused(clean):
    """Applied with another projection's matrix, a scorer's weights would score coordinates it never saw. The
    projection was installed, then a vector moved: the scorer, honest about the store as it is now, was fitted with
    today's projection and names yesterday's."""
    world, p = clean, clean.candidate.projection
    install(world, p)
    claim = sorted({l.claim_id for l in ledger.training_labels(world.db)})[0]
    kept = world.db.execute("SELECT vec FROM triple_embeddings WHERE triple_id = ?", (claim,)).fetchone()[0]
    moved = np.frombuffer(bytes(kept), dtype="<f4").copy()
    moved[:cl_rank_worlds.USED] *= -1.0
    world.db.execute("UPDATE triple_embeddings SET vec = ? WHERE triple_id = ?", (moved.tobytes(), claim))
    world.db.commit()
    try:
        found = components.read_for_fit(world.db)
        scorer = fit.fit_scorer(found.examples, fit.fit_projection(found.examples))
        misnamed = fit.scorer_artefact(clean.candidate.scorer["version"], scorer, found.examples,
                                       projection_version=p["version"], labels=found.labels)
        e = refused("not_reproduced", install, world, misnamed)
        assert f"{p['version']!r}, is not the one its acts and seed give" in e.detail
    finally:
        world.db.execute("UPDATE triple_embeddings SET vec = ? WHERE triple_id = ?", (bytes(kept), claim))
        world.db.commit()


def test_the_promotion_rule_and_the_install_route_meet_only_an_artefact_this_store_reproduces(clean, monkeypatch):
    """With the re-fit stubbed, nothing else stands between a hand-made artefact and the later checks: so the
    re-fit is what refuses one (the test above), and the stub is how the later checks are reached here."""
    world = clean
    found = components.examples(world.db)
    hand = fit.projection_artefact("p-hand", np.zeros((fit.K, fit.DIM)), found.examples, labels=found.labels)
    refused("not_reproduced", install, world, hand)
    monkeypatch.setattr(components, "reproduce", lambda work, **kw: None)
    assert install(world, hand)["version"] == "p-hand"


# ---- what an artefact may hold: a whole number where one is asked (the verifier's M4) ----------------------------
def test_a_seed_or_an_examples_count_that_is_not_a_whole_number_is_refused(clean):
    world, p = clean, clean.candidate.projection
    subject = world.db.execute("SELECT subject FROM triples ORDER BY id LIMIT 1").fetchone()[0]
    assert 0 < len(subject) <= fit.MAX_STRING, "non-vacuity: a store's subject is short enough to pass the text rule"
    for key, value in (("seed", subject), ("seed", True), ("seed", 1.5), ("seed", -1), ("examples", subject),
                       ("examples", None)):
        e = refused("not_an_artefact", install, world, rehashed(p, **{key: value}))
        assert key in e.detail, (key, value)
    assert recal(world).component_history() == []


# ---- the order of the acts on a clock that stood still or stepped back (the verifier's M5) -------------------------
def test_the_latest_act_is_in_force_on_a_clock_that_stood_still_or_stepped_back(clean, monkeypatch):
    from types import SimpleNamespace

    from backend.kb import recalibration as module
    world, s = clean, clean.candidate.scorer
    store = recal(world)
    for name, readings in (("stood still", [5000.0, 5000.0]), ("stepped back", [5000.0, 4000.0])):
        world.db.execute("DELETE FROM learned_components")
        world.db.commit()
        clock = list(readings)
        monkeypatch.setattr(module, "time", SimpleNamespace(time=lambda: clock.pop(0) if len(clock) > 1 else clock[0]))
        store.record_component(version="s-b", kind=fit.SCORER, reason="r", promotion=components.PROMOTED,
                               artefact_text=fit.canonical(s).decode("ascii"), artefact_hash=fit.artefact_hash(s))
        store.record_component(version="a-out", kind="none", reason="taken out", promotion=components.AN_UNINSTALL)
        assert [r["version"] for r in store.component_history()] == ["s-b", "a-out"], name
        assert store.scorer_in_force() is None, name
        assert components.Ranker(store, world.db).in_force() is None, name


# ---- in force: uninstall, restore --------------------------------------------------------------------------------
def test_an_uninstall_ends_what_is_in_force_and_a_restore_puts_an_earlier_scorer_back_without_the_rule(clean):
    world, p, s = clean, clean.candidate.projection, clean.candidate.scorer
    ranker = components.Ranker(recal(world), world.db)
    install(world, p)
    install(world, s)
    refused("not_promoted", install, world, rehashed(s, version="s-again"))
    row = components.install(world.db, recal(world), version="out-1", reason="taken out for a week", uninstall=True)
    assert (row["kind"], row["artefact"], row["artefact_hash"]) == ("none", None, None)
    assert row["promotion"].startswith("not applicable") and ranker.in_force() is None
    refused("restore_unknown", components.install, world.db, recal(world), version="s-back", reason="r",
            restores="no-such-version")
    refused("restores_a_projection", components.install, world.db, recal(world), version="p-back", reason="r",
            restores=p["version"])
    refused("restores_an_uninstall", components.install, world.db, recal(world), version="x-back", reason="r",
            restores="out-1")
    row = components.install(world.db, recal(world), version="s-back", reason="the week is over",
                             restores=s["version"])
    assert (row["kind"], row["restores"], row["artefact_hash"]) == (fit.SCORER, s["version"], fit.artefact_hash(s))
    assert row["promotion"] == "skipped: a restore" and row["held_out_score"] is None
    assert row["artefact"] == fit.canonical(s).decode("ascii")
    assert ranker.in_force() == {"scorer": "s-back", "projection": p["version"]}
    refused("version_reused", components.install, world.db, recal(world), version="s-back", reason="r",
            restores=s["version"])
    assert [r["version"] for r in recal(world).component_history()] == [p["version"], s["version"], "out-1", "s-back"]


def test_a_restore_of_a_row_that_no_longer_recomputes_is_refused(clean):
    """The verifier's M3: bytes and their hash rewritten together pass a check of one against the other; the
    row's own hash, which covers the artefact's hash, does not recompute."""
    world, p, s = clean, clean.candidate.projection, clean.candidate.scorer
    install(world, p)
    install(world, s)
    components.install(world.db, recal(world), version="out-3", reason="out", uninstall=True)

    def forge(version, column, value=None):
        kept = world.db.execute(f"SELECT artefact, artefact_hash, {column} FROM learned_components WHERE version = ?",
                                (version,)).fetchone()
        if column == "artefact":
            artefact = json.loads(kept[0])
            key = "weights" if artefact["kind"] == fit.SCORER else "matrix"
            text = fit.canonical({**artefact, key: json.loads(json.dumps(artefact[key]).replace("0.", "0.0"))}
                                 ).decode("ascii")
            world.db.execute("UPDATE learned_components SET artefact = ?, artefact_hash = ? WHERE version = ?",
                             (text, hashlib.sha256(text.encode("utf-8")).hexdigest(), version))
        else:
            world.db.execute(f"UPDATE learned_components SET {column} = ? WHERE version = ?", (value, version))
        world.db.commit()
        return kept

    for version, column, value in ((s["version"], "artefact", None), (p["version"], "artefact", None),
                                   (s["version"], "reason", "a reason written later")):
        kept = forge(version, column, value)
        try:
            e = refused("restore_unverified", components.install, world.db, recal(world), version="s-back",
                        reason="r", restores=s["version"])
            assert version in e.detail, (version, column)
        finally:
            world.db.execute("UPDATE learned_components SET artefact = ?, artefact_hash = ? WHERE version = ?",
                             (kept[0], kept[1], version))
            if column != "artefact":
                world.db.execute(f"UPDATE learned_components SET {column} = ? WHERE version = ?", (kept[2], version))
            world.db.commit()
    row = components.install(world.db, recal(world), version="s-back", reason="r", restores=s["version"])
    assert row["artefact"] == fit.canonical(s).decode("ascii")


# ---- the governance verifier and the seal ------------------------------------------------------------------------
def test_the_governance_verifier_recomputes_a_component_row_and_names_what_was_edited(clean):
    world, p, s = clean, clean.candidate.projection, clean.candidate.scorer
    install(world, p)
    install(world, s)
    chain = world.live.services.archive_chain

    def failures():
        return [f for f in recal(world).verify_governance_records(chain)["row"]["failures"]
                if f["table"] == "learned_components"]
    assert failures() == []
    for column, value, problem in (("artefact", fit.canonical(rehashed(s, weights=[0.0] * len(s["weights"]))).decode(),
                                    "artefact_bytes_differ"),
                                   ("held_out_score", 0.99, None), ("promotion", "promoted twice", None),
                                   ("reason", "another reason", None), ("restores", "s-0", None),
                                   ("artefact_hash", "0" * 64, None), ("label_count", 7, None)):
        kept = world.db.execute(f"SELECT {column} FROM learned_components WHERE version = ?",
                                (s["version"],)).fetchone()[0]
        world.db.execute(f"UPDATE learned_components SET {column} = ? WHERE version = ?", (value, s["version"]))
        world.db.commit()
        found = failures()
        assert [f["key"] for f in found] == [s["version"]], column
        assert found[0].get("problem") == problem, column
        world.db.execute(f"UPDATE learned_components SET {column} = ? WHERE version = ?", (kept, s["version"]))
        world.db.commit()
    assert failures() == []


def test_the_seal_covers_a_component_row_and_a_sealed_row_taken_away_is_named(tmp_path):
    import asyncio
    with tiny(tmp_path, seed=SEED + 4) as world:
        found = components.examples(world.db)
        artefact = fit.projection_artefact("p-sealed", np.zeros((fit.K, fit.DIM)), found.examples,
                                           labels=found.labels)
        row = recal(world).record_component(               # the writer itself: the seal is what is held here
            version="p-sealed", kind=fit.PROJECTION, reason="a test's row", promotion=components.PROJECTION_ORDERS_NOTHING,
            artefact_text=fit.canonical(artefact).decode("ascii"), artefact_hash=fit.artefact_hash(artefact),
            label_count=found.labels.count, label_digest=found.labels.digest)
        assert ("p-sealed", row["record_hash"]) in recal(world).unsealed()
        block = asyncio.run(world.live.services.kairos.maybe_seal_governance())
        assert block is not None and row["record_hash"] in block.fingerprint["recalibration_seal"]["record_hashes"]
        assert recal(world).component("p-sealed")["sealed_block"] == block.index
        chain = world.live.services.archive_chain
        assert recal(world).verify_governance_records(chain)["verdict"] == "intact"
        world.db.execute("DELETE FROM learned_components WHERE version = 'p-sealed'")
        world.db.commit()
        verdict = recal(world).verify_governance_records(chain)
        assert verdict["seal"]["sealed_without_row"] >= 1 and verdict["verdict"] == "seal_mismatch"


# ---- the ranker --------------------------------------------------------------------------------------------------
def test_the_ranker_scores_what_it_is_given_by_what_is_in_force_and_reads_nothing_when_nothing_is(clean):
    world, p, s = clean, clean.candidate.projection, clean.candidate.scorer
    ranker = components.Ranker(recal(world), world.db)
    triples = [world.live.services.store.get_by_id(c) for c in world.claim_ids[:40]]
    import time
    now = time.time()
    assert ranker.usefulness(triples, now) == ({}, None) and ranker.vector_reads == 0
    install(world, p)
    install(world, s)
    scores, applied = ranker.usefulness(triples, now)
    assert applied == {"scorer": s["version"], "projection": p["version"]} and ranker.vector_reads == 1
    assert set(scores) == {t.id for t in triples}
    want = components.score_claims(world.db, [t.id for t in triples], s, p, now=now)
    assert scores == pytest.approx(want)
    truth = world.truth_of()
    true_mean = np.mean([scores[t.id] for t in triples if truth[t.id]])
    false_mean = np.mean([scores[t.id] for t in triples if not truth[t.id]])
    assert true_mean > false_mean, "in a world whose vectors carry the truth, the true claims score higher"
    components.install(world.db, recal(world), version="out-2", reason="out", uninstall=True)
    assert ranker.usefulness(triples, now) == ({}, None) and ranker.in_force() is None


def test_the_harness_grades_the_installed_scorer_by_its_own_function(scene):
    p, s = scene.candidate.projection, scene.candidate.scorer
    measured = components.measure(scene.db, s, p)
    from scripts import cl_evaluate
    by_hand = cl_evaluate.evaluate(scene.db, components.harness_scorer(s, p))
    assert measured["component"] == by_hand["component"] and measured["null"] == by_hand["null"]
    assert measured["counts"]["pairs"] > 0 and measured["component"] > measured["null"]
