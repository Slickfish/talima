"""CL-0: the label ledger and the held-out set (run/specs/CL-0.md, G1 and G2; run/specs/CL.md, rules 1 and 7).

WHAT IS HELD
    L1  The ledger is what the routes said they did. On a store that holds every kind of confirmed act
        (tests/fixtures/cl_acts.py), `labels()` is exactly the set of (claim, verdict, kind, via, act) taken from
        the routes' own responses: an outcome by record fans out to the claims the route resolved, a supersede
        labels by its selector and not its direction, a neutral outcome and an unconfirmed one label nothing,
        an assertion's act is its row, an archival is a label that counts for neither. Oldest first, in one total
        order; `claim_ids` and `until` narrow it.
    L2  Nothing is written: the store's tables hold the same rows before and after every read here.
    L3  `verify_labels()` is clean on that store, and names each planted divergence: an accepted outcome with no
        claim row; a claim row whose outcome is missing, and one whose outcome was refused; a claim row for a
        claim the act did not name; a label on a claim the store does not hold; an act whose row no longer
        recomputes.
    H1  The held-out set is one act in five by a committed seed: the same side on every run (three literals), by
        act and not by claim, near a fifth over ten thousand ids. `training_labels()` and `held_out_labels()`
        part the usable labels and share none; `assert_no_held_out` raises on a held-out act and names how many.
    C1  `counts()` is the ledger counted: by kind, by verdict, by claim and by record, training and held out, and
        whether the usable labels are under the minimum. It carries no actor.
    Runs on both backends (the conftest's store routing): every planted row goes through the store's own handle.
WHAT IS NOT HELD
    A fan-out's claims against the lineage record (the route resolves them; the ledger reads what it wrote). An
    instance: the fixture is a few dozen acts.
"""
from __future__ import annotations

import collections
import json

import pytest

from backend.learn import labels as ledger
from tests.fixtures import cl_acts

TOKEN = "cl0-labels-token"
TABLES = ("triples", "outcome_events", "recalibration_events", "archival_events", "lineage_records")


@pytest.fixture
def made(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "calibration.jsonl"))
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")              # how an instance runs (law 12)
    with cl_acts.acts(tmp_path) as built:
        built["conn"] = built["live"].services.store.conn
        yield built


def as_set(labels) -> set:
    return {(l.claim_id, l.label, l.kind, l.via, l.act_id) for l in labels}


def rows(conn) -> dict:
    return {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in TABLES}


def governance(made) -> dict:
    services = made["live"].services
    return services.recalibration.verify_governance_records(services.archive_chain)


# ---------------------------------------------------------------------------------------------------- L1, L2

def test_l1_the_ledger_is_what_the_routes_said_they_did(made):
    before = rows(made["conn"])
    got = ledger.labels(made["conn"])
    shape = collections.Counter((l.kind, l.label, l.via) for l in got)
    print(f"\nL1: {len(got)} labels: {dict(sorted(shape.items()))}")
    assert as_set(got) == made["expected"]
    assert len(got) == len(made["expected"]), "one label for an act and a claim"
    for kind, verdict, via in (("outcome", "confirmed", "record"), ("outcome", "refuted", "record"),
                               ("outcome", "confirmed", "claim"), ("outcome", "refuted", "claim"),
                               ("supersede", "refuted", "claim"), ("assertion", "confirmed", "claim"),
                               ("archival", "archived", "claim"), ("archival", "unarchived", "claim")):
        assert shape[(kind, verdict, via)], f"non-vacuity: the fixture holds no {kind} {verdict} by {via}"
    assert not {l.act_id for l in got} & set(made["silent"]), "a neutral or a refused outcome labels nothing"
    assert rows(made["conn"]) == before, "L2: a read writes nothing"


def test_l1_one_total_order_and_the_two_narrowings(made):
    got = ledger.labels(made["conn"])
    keys = [(l.ts, l.act_id, l.claim_id) for l in got]
    assert keys == sorted(keys) and len(set(keys)) == len(keys)
    claim = next(l.claim_id for l in got if l.kind == "supersede")
    of_claim = ledger.labels(made["conn"], claim_ids=[claim])
    assert of_claim == [l for l in got if l.claim_id == claim] and len(of_claim) >= 2, of_claim
    assert ledger.labels(made["conn"], claim_ids=[]) == []
    middle = got[len(got) // 2].ts
    assert ledger.labels(made["conn"], until=middle) == [l for l in got if l.ts <= middle]
    assert 0 < len(ledger.labels(made["conn"], until=middle)) < len(got)


def test_l1_witness_an_act_named_twice_labels_its_claim_once(made):
    """The route writes one claim row for each id it was sent, so the same id sent twice is two rows of one act."""
    live = made["live"]
    claim = sorted(c for c, _l, kind, _v, _a in made["expected"] if kind == "assertion")[0]
    resp = live.client.post("/outcome/confirm", headers=live.bearer, json={
        "event_type": "review", "decision": "approved", "direction": "confirming",
        "references": {"belief_ids": [claim, claim]}, "magnitude": 0.05, "confirmed": True})
    assert resp.status_code == 200, resp.text
    act = resp.json()["event_id"]
    claim_rows = made["conn"].execute(
        "SELECT COUNT(*) FROM recalibration_events WHERE outcome_ref = ?", (act,)).fetchone()[0]
    assert claim_rows == 2, "non-vacuity: the act left two claim rows"
    assert [l.claim_id for l in ledger.labels(made["conn"]) if l.act_id == act] == [claim]


def test_l1_witness_an_outcome_that_was_not_accepted_labels_nothing_even_with_claim_rows(made):
    """The route writes no claim row for an outcome it refuses. Where one stands all the same (a store rewritten
    by hand), the ledger still reads accepted acts only; `verify_labels` names the row."""
    act = an_outcome(made)
    assert [l for l in ledger.labels(made["conn"]) if l.act_id == act], "non-vacuity: the act labels a claim"
    made["conn"].execute("UPDATE outcome_events SET accepted = 0 WHERE event_id = ?", (act,))
    made["conn"].commit()
    assert not [l for l in ledger.labels(made["conn"]) if l.act_id == act]


def test_l1_confirmed_claims_is_the_last_verdict_and_an_archival_is_none(made):
    """What the render asks: confirmed last. An archival after a confirmation changes nothing; a refutation
    after one does; a confirmation after a refutation does again."""
    conn, live = made["conn"], made["live"]
    by_claim = {}
    for label in ledger.labels(conn):
        by_claim.setdefault(label.claim_id, []).append(label)

    def last_verdict(labels_of_one):
        said = [l.label for l in labels_of_one if l.label in ledger.ABOUT_THE_CLAIM]
        return said[-1] if said else None

    then_archived = {c: last_verdict(ls) for c, ls in by_claim.items() if ls[-1].kind == "archival"}
    archived_after = sorted(c for c, verdict in then_archived.items() if verdict == "confirmed")
    refuted_before = sorted(c for c, verdict in then_archived.items() if verdict == "refuted")
    assert archived_after and refuted_before, "non-vacuity: the fixture archives a confirmed claim and a refuted one"
    assert ledger.confirmed_claims(conn, archived_after + refuted_before) == set(archived_after)

    def outcome(direction, claim):
        resp = live.client.post("/outcome/confirm", headers=live.bearer, json={
            "event_type": "review", "decision": "approved", "direction": direction,
            "references": {"belief_ids": [claim]}, "magnitude": 0.05, "confirmed": True})
        assert resp.status_code == 200, resp.text

    claim = archived_after[0]
    outcome("contradicting", claim)
    assert claim not in ledger.confirmed_claims(conn, [claim]), "refuted after: no longer confirmed"
    outcome("confirming", claim)
    assert claim in ledger.confirmed_claims(conn, [claim]), "confirmed again after"
    assert ledger.confirmed_claims(conn, []) == set()


# ---------------------------------------------------------------------------------------------------- L3

def test_l3_the_fixture_verifies_clean(made):
    verdict = ledger.verify_labels(made["conn"], governance=governance(made))
    print(f"\nL3: {verdict['labels']} labels, {verdict['acts_checked']} acts checked, "
          f"{len(verdict['problems'])} problems")
    assert verdict["ok"] and verdict["problems"] == [] and verdict["governance_checked"]
    assert verdict["labels"] == len(made["expected"])
    assert ledger.verify_labels(made["conn"])["governance_checked"] is False


def an_outcome(made, *, via: str = "claim") -> str:
    return sorted(act for _c, _l, kind, how, act in made["expected"] if kind == "outcome" and how == via)[0]


def plant_no_claim_rows(made):
    made["conn"].execute("DELETE FROM recalibration_events WHERE outcome_ref = ?", (an_outcome(made),))
    return "act_without_claims", an_outcome(made)


def plant_claim_row_to_nowhere(made):
    made["conn"].execute("UPDATE recalibration_events SET outcome_ref = ? WHERE outcome_ref = ?",
                         ("no-such-outcome", an_outcome(made)))
    return "label_without_act", "no-such-outcome"


def plant_outcome_refused_after_the_fact(made):
    made["conn"].execute("UPDATE outcome_events SET accepted = 0 WHERE event_id = ?", (an_outcome(made),))
    return "label_without_act", an_outcome(made)


def plant_claim_the_act_did_not_name(made):
    act = an_outcome(made)
    other = max(c for c, _l, _k, _v, _a in made["expected"])
    made["conn"].execute(
        "INSERT INTO recalibration_events (event_id, ts, belief_id, delta, prominence_before, prominence_after, "
        "stored_weight, envelope_version, actor_id, actor_role, actor_source, outcome_ref, applied, record_hash) "
        "SELECT ?, ts, ?, delta, prominence_before, prominence_after, stored_weight, envelope_version, actor_id, "
        "actor_role, actor_source, outcome_ref, applied, record_hash FROM recalibration_events "
        "WHERE outcome_ref = ?", ("planted-claim-row", other, act))
    return "claim_not_named_by_act", act


def plant_label_on_a_claim_the_store_does_not_hold(made):
    made["conn"].execute("UPDATE recalibration_events SET belief_id = 999999 WHERE outcome_ref = ?",
                         (an_outcome(made, via="record"),))
    return "claim_missing", an_outcome(made, via="record")


def plant_an_act_rewritten(made):
    act = an_outcome(made)
    made["conn"].execute("UPDATE outcome_events SET decision = 'rewritten' WHERE event_id = ?", (act,))
    return "act_does_not_recompute", act


@pytest.mark.parametrize("plant", [plant_no_claim_rows, plant_claim_row_to_nowhere,
                                   plant_outcome_refused_after_the_fact, plant_claim_the_act_did_not_name,
                                   plant_label_on_a_claim_the_store_does_not_hold, plant_an_act_rewritten],
                         ids=lambda plant: plant.__name__)
def test_l3_witness_each_planted_divergence_is_named(made, plant):
    problem, act = plant(made)
    made["conn"].commit()
    verdict = ledger.verify_labels(made["conn"], governance=governance(made))
    named = [p for p in verdict["problems"] if p["problem"] == problem and p["act_id"] == act]
    assert named, json.dumps(verdict["problems"], indent=1)[:900]
    assert verdict["ok"] is False
    with pytest.raises(AssertionError):
        assert verdict["ok"], verdict["problems"]


# ---------------------------------------------------------------------------------------------------- H1

PINNED_SIDES = {"cl-pin-act-0": True, "cl-pin-act-1": False, "cl-pin-act-3": True, "assertion:1": False,
                "00000000-0000-0000-0000-000000000001": False}


def test_h1_the_split_is_fixed_by_its_seed():
    """Literals: a changed seed, modulus or digest moves at least one of them."""
    assert (ledger.SPLIT_SEED, ledger.SPLIT_MODULUS) == ("cl-split-1", 5)
    sides = {act: ledger.held_out(act) for act in PINNED_SIDES}
    print(f"\nH1: {sides}")
    assert sides == PINNED_SIDES
    held = sum(ledger.held_out(f"act-{n}") for n in range(10_000))
    assert 1_850 <= held <= 2_150, held


def test_h1_the_two_reads_part_the_usable_labels_by_act(made):
    usable = [l for l in ledger.labels(made["conn"]) if l.label in ledger.ABOUT_THE_CLAIM]
    training, held = ledger.training_labels(made["conn"]), ledger.held_out_labels(made["conn"])
    assert sorted(training + held, key=lambda l: (l.ts, l.act_id, l.claim_id)) == usable
    assert not {l.act_id for l in training} & {l.act_id for l in held}, "an act falls on one side"
    verdicts = collections.Counter(l.label for l in held)
    print(f"\nH1: {len(training)} training, {len(held)} held out {dict(verdicts)}")
    assert verdicts["confirmed"] and verdicts["refuted"], "non-vacuity: the fixture holds out both verdicts"
    assert all(l.label in ledger.ABOUT_THE_CLAIM for l in training + held), "an archival is neither"
    fanned = [l for l in held + training if l.via == "record"]
    assert len({(l.act_id in {h.act_id for h in held}) for l in fanned if l.act_id == fanned[0].act_id}) == 1


def test_h1_a_fit_that_declares_a_held_out_act_is_refused(made):
    training, held = ledger.training_labels(made["conn"]), ledger.held_out_labels(made["conn"])
    ledger.assert_no_held_out(l.act_id for l in training)
    with pytest.raises(ledger.HeldOutLeak) as leak:
        ledger.assert_no_held_out([training[0].act_id, held[0].act_id, held[-1].act_id])
    assert str(len({held[0].act_id, held[-1].act_id})) in str(leak.value)


# ---------------------------------------------------------------------------------------------------- C1

def test_c1_the_counts_are_the_ledger_counted(made):
    got, every = ledger.counts(made["conn"]), ledger.labels(made["conn"])
    usable = [l for l in every if l.label in ledger.ABOUT_THE_CLAIM]
    assert got["total"] == len(every) and got["usable"] == len(usable)
    assert got["by_kind"] == {kind: sum(l.kind == kind for l in every) for kind in ledger.KINDS}
    assert sum(got["by_label"].values()) == len(every)
    assert got["by_claim"] + got["by_record"] == got["usable"] == got["training"] + got["held_out"]
    assert got["held_out"] == len(ledger.held_out_labels(made["conn"])) > 0
    assert got["under_minimum"] is True and got["minimum"] == 100, "a few dozen labels are under the minimum"
    assert not [key for key in json.dumps(got) .split('"') if key.startswith("actor")], "no actor in the counts"


def test_c1_the_status_surface_carries_the_counts(made):
    live = made["live"]
    resp = live.client.get("/cortex/stats", headers=live.bearer)
    assert resp.status_code == 200, resp.text
    assert resp.json()["labels"] == ledger.counts(made["conn"])
    assert resp.json()["labels"]["usable"] > 20 and resp.json()["labels"]["under_minimum"] is True


# ---- the pages say the split the code computes, and who reads a held-out act ------------------------------------
SPLIT_PAGES = ("docs/CONTRACTS.md", "backend/learn/labels.py", "scripts/cl_evaluate.py", "CLAUDE.md")


def split_page_problems(texts: dict) -> list:
    """A page that gives the split's formula says it is the digest's first eight bytes; and no page says the
    held-out set is READ by the harness alone (the counts, the evidence, the renders and the question ranking
    read every label: it is `held_out_labels()` that the harness alone calls, and a fit that reads none)."""
    problems = []
    for page, text in sorted(texts.items()):
        flat = " ".join(text.split())
        for at in [i for i in range(len(flat)) if flat.startswith("% 5 == 0", i)]:
            if "first eight bytes" not in flat[max(0, at - 260):at + 160]:
                problems.append(f"{page}: gives the split as a whole digest modulo 5; the code takes its first eight bytes")
        for phrase in ("read by the evaluation harness alone", "read by this harness alone", "is its one reader"):
            if phrase in flat:
                problems.append(f"{page}: says the held-out set is {phrase!r}; other reads see held-out acts")
    return problems


def test_the_pages_state_the_split_as_the_code_computes_it_and_who_reads_a_held_out_act():
    import hashlib
    from tests._tracked import REPO
    texts = {page: (REPO / page).read_text(encoding="utf-8") for page in SPLIT_PAGES if (REPO / page).is_file()}
    assert len(texts) >= 3
    assert split_page_problems(texts) == []
    ids = [f"act-{n}" for n in range(2000)]
    by_code = [ledger.held_out(i) for i in ids]
    first_eight = [int.from_bytes(hashlib.sha256(f"cl-split-1:{i}".encode()).digest()[:8], "big") % 5 == 0 for i in ids]
    whole = [int.from_bytes(hashlib.sha256(f"cl-split-1:{i}".encode()).digest(), "big") % 5 == 0 for i in ids]
    assert by_code == first_eight and by_code != whole, "the two formulas are different splits: the page must say which"
    assert split_page_problems({"a.md": 'held out by `sha256("cl-split-1:" + act id) % 5 == 0`, read by the '
                                        'evaluation harness alone'}) != []
    assert split_page_problems({"a.md": "the first eight bytes of sha256(seed + act id), as a number, % 5 == 0; "
                                        "`held_out_labels()` is called by the harness alone"}) == []
