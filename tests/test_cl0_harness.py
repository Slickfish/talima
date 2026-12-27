"""CL-0: the evaluation harness, the label count and the loop's measurement (run/specs/CL-0.md, G3, S1 and S4).

WHAT IS HELD
    H1  On the fixture of every act kind (tests/fixtures/cl_acts.py) the harness computes its null, and the
        number is what a second count gives: over the held-out claims' last verdicts, the share of (confirmed,
        refuted) pairs that the store's own `effective_weight` orders right, a tie counting half.
    H2  With no held-out claim of one verdict or of the other it says `not computed`, gives the counts and a
        reason, and prints no number.
    H3  A scorer is graded beside the null: one that puts every confirmed claim above every refuted one reads
        1.0, its reverse 0.0 and a constant 0.5. A scorer that leaves a claim unscored is refused.
    H4  The scripts, run as an operator runs them on the store's file: `cl_evaluate.py` prints the null and loads
        a scorer named on the command line; `cl_label_count.py` prints the ledger's counts, says UNDER THE
        MINIMUM before anything it counts, and shows a write refused on `--selftest`; neither changes a byte of
        the file; a file that is no store, and a scorer that does not load, are refused by name (exit 2).
    M1  `cl_loop_measure.py` prints the figures the spec's S1 states (run/specs/CL-0.md is read for them where
        the tree holds it), and `--renders` the five rows: the spec and the script cannot drift apart.
WHAT IS NOT HELD
    A component: none exists yet, and the scorers here are stand-ins written for this file. The instance.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys

import pytest

from backend.learn import labels as ledger
from tests import _proc
from tests._tracked import REPO
from tests.fixtures import cl_acts

TOKEN = "cl0-harness-token"
SCRIPTS = REPO / "scripts"
SPEC = REPO / "run" / "specs" / "CL-0.md"
FILE_ONLY = "the script opens the SQLite file the fixture built, through the read-only open (law 15)"


def script(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def made(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "calibration.jsonl"))
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    with cl_acts.acts(tmp_path) as built:
        built["conn"] = built["live"].services.store.conn
        built["root"] = tmp_path
        yield built


def second_count(made) -> tuple:
    """(the null, counts) taken a second way: the store's own prominence, and the pairs counted here."""
    store = made["live"].services.store
    last = {}
    for label in ledger.held_out_labels(made["conn"]):
        last[label.claim_id] = label.label
    confirmed = [c for c, v in last.items() if v == "confirmed"]
    refuted = [c for c, v in last.items() if v == "refuted"]
    weight = {c: store.effective_weight(c) for c in last}
    right = sum(1.0 if weight[a] > weight[b] else 0.5 if weight[a] == weight[b] else 0.0
                for a in confirmed for b in refuted)
    return right / (len(confirmed) * len(refuted)), (len(confirmed), len(refuted))


# ------------------------------------------------------------------------------------------------- H1, H2, H3

def test_h1_the_null_is_computed_and_is_what_a_second_count_gives(made):
    harness = script("cl_evaluate")
    found = harness.evaluate(made["conn"])
    null, (confirmed, refuted) = second_count(made)
    print(f"\nH1: null {found['null']}, second count {null}; {confirmed} confirmed, {refuted} refuted held out")
    assert found["null"] == pytest.approx(null) and found["component"] is None
    assert found["counts"]["confirmed"] == confirmed > 0 and found["counts"]["refuted"] == refuted > 0
    assert found["counts"]["pairs"] == confirmed * refuted
    assert found["counts"]["ledger"]["under_minimum"] is True
    weights = {made["live"].services.store.effective_weight(l.claim_id) for l in ledger.held_out_labels(made["conn"])}
    assert len(weights) > 1, "non-vacuity: the held-out claims do not all tie, so the null orders something"


def test_h1_the_nulls_scores_are_the_stores_own_prominence_claim_by_claim(made, monkeypatch):
    """The null is the store's `effective_weight`, recorded adjustments and their kill switch included: one
    held-out claim is given an applied adjustment here, so a null that read the stored weight, or no adjustment,
    differs on it."""
    harness = script("cl_evaluate")
    store, conn = made["live"].services.store, made["conn"]
    claims = sorted({l.claim_id for l in ledger.held_out_labels(conn)})
    moved = claims[0]
    plain = store.effective_weight(moved)
    conn.execute(
        "INSERT INTO recalibration_events (event_id, ts, belief_id, delta, prominence_before, prominence_after, "
        "stored_weight, envelope_version, actor_id, actor_role, actor_source, outcome_ref, applied, record_hash) "
        "SELECT ?, ts, ?, ?, prominence_before, prominence_after, stored_weight, envelope_version, actor_id, "
        "actor_role, actor_source, '', 1, record_hash FROM recalibration_events LIMIT 1",
        ("planted-applied-adjustment", moved, 0.07))
    conn.commit()
    monkeypatch.setenv("NEXUS_RECALIBRATION", "on")
    assert store.effective_weight(moved) == pytest.approx(plain + 0.07), "non-vacuity: the adjustment is in force"
    scores = harness.prominence(claims, conn)
    assert scores == pytest.approx({claim: store.effective_weight(claim) for claim in claims})
    assert scores[moved] != pytest.approx(store.get_by_id(moved).weight), "not the stored weight"
    monkeypatch.setenv("NEXUS_RECALIBRATION", "off")                       # the kill switch: no adjustment
    assert harness.prominence([moved], conn)[moved] == pytest.approx(plain)
    assert store.effective_weight(moved) == pytest.approx(plain)


def test_h2_with_no_pair_it_says_not_computed_and_prints_no_number(made, capsys):
    harness = script("cl_evaluate")
    refuted = sorted({l.act_id for l in ledger.held_out_labels(made["conn"]) if l.label == "refuted"})
    assert refuted, "non-vacuity: the fixture holds out a refuted label"
    for act in refuted:                                   # the held-out refutations, taken out of the store
        made["conn"].execute("DELETE FROM recalibration_events WHERE outcome_ref = ?", (act,))
    made["conn"].commit()
    found = harness.evaluate(made["conn"])
    assert found["null"] == harness.NOT_COMPUTED and found["component"] is None and "no pair" in found["reason"]
    assert found["counts"]["refuted"] == 0 and found["counts"]["confirmed"] > 0 and found["counts"]["pairs"] == 0
    text = "\n".join(harness.lines(found, None))
    assert text.count(harness.NOT_COMPUTED) == 2 and not re.search(r"\b[01]\.\d{4}\b", text), text
    scored = harness.evaluate(made["conn"], lambda claims, db: {c: 1.0 for c in claims})
    assert scored["component"] is None, "a scorer is not graded on no pair"
    assert harness.pairwise({1: 0.3, 2: 0.9}, {1: "confirmed", 2: "confirmed"}) is None
    assert harness.pairwise({1: 0.3}, {1: "refuted"}) is None and harness.pairwise({}, {}) is None


def test_h3_a_scorer_is_graded_beside_the_null(made):
    harness = script("cl_evaluate")
    verdict = {l.claim_id: l.label for l in ledger.held_out_labels(made["conn"])}

    def knows(claims, db):
        return {c: (1.0 if verdict[c] == "confirmed" else 0.0) for c in claims}

    def wrong(claims, db):
        return {c: -knows(claims, db)[c] for c in claims}

    assert harness.evaluate(made["conn"], knows)["component"] == 1.0
    assert harness.evaluate(made["conn"], wrong)["component"] == 0.0
    assert harness.evaluate(made["conn"], lambda claims, db: {c: 7 for c in claims})["component"] == 0.5
    assert harness.evaluate(made["conn"], knows)["null"] == harness.evaluate(made["conn"])["null"]
    with pytest.raises(KeyError, match="unscored"):
        harness.evaluate(made["conn"], lambda claims, db: {c: 1.0 for c in claims[1:]})


def test_h3_claims_the_caller_names_are_left_out_of_the_grading_and_the_whole_is_counted(made):
    """CL-3's `--unseen` grades the held-out claims no training label names: the caller names the claims to leave
    out, never the held-out ones, so the held-out set is still read here and nowhere else."""
    harness = script("cl_evaluate")
    every = harness.evaluate(made["conn"])
    named = sorted({l.claim_id for l in ledger.held_out_labels(made["conn"])})[:1]
    asked = []

    def scorer(claims, db):
        asked.append(list(claims))
        return {c: 1.0 for c in claims}
    left = harness.evaluate(made["conn"], scorer, excluding=set(named) | {-1})
    assert left["counts"]["held_out_claims"] == every["counts"]["held_out_claims"] - 1
    assert left["counts"]["held_out_claims_in_all"] == every["counts"]["held_out_claims"]
    assert "held_out_claims_in_all" not in every["counts"] and named[0] not in asked[0]
    assert left["counts"]["held_out_labels"] == every["counts"]["held_out_labels"], "the labels read are the same"


# ------------------------------------------------------------------------------------------------- H4

def run(name: str, *args, cwd):
    return _proc.run([sys.executable, str(SCRIPTS / f"{name}.py"), *args], cwd=cwd, capture_output=True,
                     text=True, encoding="utf-8", errors="replace", timeout=300)


@pytest.fixture
def store_file(tmp_path, monkeypatch):
    """The fixture's store, written out and closed: the file an operator would point a script at."""
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "calibration.jsonl"))
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    with cl_acts.acts(tmp_path) as built:
        built["live"].services.store.conn.commit()
        counts = ledger.counts(built["live"].services.store.conn)
    return tmp_path / "kb.db", counts


def digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.sqlite_only(FILE_ONLY)
def test_h4_the_label_count_prints_the_ledger_and_says_under_the_minimum_first(store_file, tmp_path):
    db, counts = store_file
    before = digest(db)
    done = run("cl_label_count", "--db", str(db), "--selftest", "--json", cwd=tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    lines = done.stdout.splitlines()
    assert lines[0].startswith("database: ") and "opened read-only" in lines[0], lines[0]
    assert lines[1].startswith("selftest: write refused"), lines[1]
    assert lines[2].startswith(f"UNDER THE MINIMUM: {counts['usable']} usable labels, under 100"), lines[2]
    assert f"usable labels (confirmed + refuted): {counts['usable']}" in lines[3]
    printed = json.loads(done.stdout[done.stdout.index("\n{") + 1:])
    assert printed["counts"] == counts and printed["verify"]["ok"] is True
    assert printed["outcome_events"]["neutral"] >= 1 and printed["outcome_events"]["refused"] >= 1, (
        "the outcomes that label nothing are counted beside the ones that do")
    assert digest(db) == before, "the store's file changed"


@pytest.mark.sqlite_only(FILE_ONLY)
def test_h4_the_harness_prints_the_null_and_grades_a_scorer_named_on_the_command_line(store_file, tmp_path):
    db, _counts = store_file
    before = digest(db)
    (tmp_path / "standin_scorer.py").write_text(
        "def constant(claims, db):\n    return {claim: 0.25 for claim in claims}\n", encoding="utf-8")
    done = run("cl_evaluate", "--db", str(db), cwd=tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert re.search(r"^null \(prominence order\): [01]\.\d{4}   \(chance 0\.5\)$", done.stdout, re.M), done.stdout
    assert "component: none given" in done.stdout
    import os
    env = {**os.environ, "PYTHONPATH": str(tmp_path)}
    graded = _proc.run([sys.executable, str(SCRIPTS / "cl_evaluate.py"), "--db", str(db), "--scorer",
                        "standin_scorer:constant"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=300, env=env)
    assert graded.returncode == 0, graded.stdout + graded.stderr
    assert re.search(r"^component standin_scorer:constant: 0\.5000 ", graded.stdout, re.M), graded.stdout
    assert digest(db) == before, "the store's file changed"


@pytest.mark.sqlite_only(FILE_ONLY)
@pytest.mark.parametrize("name,args,said", [
    ("cl_label_count", ["--db", "{missing}"], "is not a file"),
    ("cl_label_count", ["--db", "{empty}"], "holds no `triples` table"),
    ("cl_evaluate", ["--db", "{missing}"], "is not a file"),
    ("cl_evaluate", ["--db", "{db}", "--scorer", "no_such_module_here:score"], "the scorer cannot be loaded"),
    ("cl_evaluate", ["--db", "{db}", "--scorer", "not-a-name"], "the scorer cannot be loaded"),
])
def test_h4_what_is_no_store_and_a_scorer_that_does_not_load_are_refused_by_name(store_file, tmp_path, name, args,
                                                                                 said):
    import sqlite3
    db, _counts = store_file
    empty = tmp_path / "empty.db"
    sqlite3.connect(empty).close()
    places = {"missing": str(tmp_path / "nothing-here.db"), "empty": str(empty), "db": str(db)}
    done = run(name, *[a.format(**places) for a in args], cwd=tmp_path)
    assert done.returncode == 2 and "REFUSED" in done.stdout and said in done.stdout, done.stdout + done.stderr


# ------------------------------------------------------------------------------------------------- M1

def test_m1_the_measurement_prints_the_figures_the_spec_states(tmp_path):
    done = run("cl_loop_measure", "--renders", "--json", cwd=tmp_path)
    assert done.returncode == 0, done.stdout[-600:] + done.stderr[-600:]
    found = json.loads(done.stdout[done.stdout.index("\n{") + 1:])
    live, frozen = (one["totals"] for one in found["establish"])
    assert (live["injected"], live["extraction"]) == (67, 51)
    assert (live["self_extracted"], live["self_extracted_cited"]) == (10, 3)
    assert (live["zero"], frozen["zero"], live["zero_cited"], frozen["zero_cited"]) == (29, 35, 5, 7)
    assert (live["zero_other_subject"], live["other_subject"], live["other_subject_cited"]) == (16, 16, 0)
    assert "live against frozen: the requests differ at turns [4, 7]" in done.stdout
    renders = {one["name"]: one["totals"] for one in found["renders"]}
    said = ["as of 1.4.0", "association", "own answers out", "floor 0.05", "omit and floor 0.05"]       # CM-2 named them again
    assert [(renders[one]["injected"], renders[one]["zero"], renders[one]["cited"]) for one in said] == [
        (67, 35, 17), (67, 35, 17), (16, 0, 5), (32, 0, 10), (16, 0, 5)]
    assert renders["association"]["shown_unconfirmed"] == 51 and renders["own answers out"]["withheld_unconfirmed"] == 51
    assert renders["floor 0.05"]["withheld_under_floor"] == 35
    assert done.stdout.splitlines()[0].startswith("store: a temporary fixture made here"), "law 15: the store first"
    if SPEC.exists():                                    # the spec is the run's, and not in the public tree
        spec = " ".join(SPEC.read_text(encoding="utf-8").split())
        for said in ("Of 67 injected claims, 51 are of the `extraction` class; 10 were written by an earlier turn",
                     "Live: 29 of 67 injected rows (43%); frozen: 35 of 67 (52%)",
                     "`association` 67, 35 and 17 with 51 shown as unconfirmed; `omit` 16, 0 and 5; a floor of 0.05 "
                     "32, 0 and 10"):
            assert said in spec, f"the spec no longer states: {said}"
