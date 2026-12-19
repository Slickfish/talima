"""CL-1: per-claim evidence counts (run/specs/CL-1.md; run/specs/CL.md, CL-1).

WHAT IS HELD
    E1  The counts are what the routes said they did. On the fixture of every act kind (tests/fixtures/cl_acts.py)
        each claim's confirmations and refutations, by claim and by record, are the labels the routes' responses
        gave it; its archivals are counted apart. Derived on every read: nothing is written.
    E2  A label by record weighs 1/k, k the claims that act labelled; a label by claim weighs 1.
    E3  The confidence is the Beta posterior's mean and its equal-tailed 90% interval under a uniform prior. The
        quantile meets its closed forms (Beta(1,1), Beta(2,1), Beta(1,2), the symmetric median) and inverts the
        distribution function; one label reads as uncertain (0.67, between 0.22 and 0.97), ten as nearly sure.
    E4  SENTINEL: a claim with no label never shows a confidence. `state` is `never checked` and `confidence` is
        null in the derivation, on `GET /belief/{id}/provenance`, on each row of `GET /lineage/{id}`, and the page
        prints the words and no number. An archival alone checks nothing.
    E5  The two reads carry the derivation as it is, and the page prints what the server named.
    S2  SENTINEL: the counts read from a backup's copy of the store (what a restore puts back) are the live
        store's, for every claim.
    S3  SENTINEL: archiving a claim leaves its counts readable, and adds an archival to them.
    E6  Nothing ranks by it: the module's importers in the tracked backend are an answered set. Witness: a planted
        retriever that reads it is named.
WHAT IS NOT HELD
    Whether the weight of a label by record is the right one: it is a stated rule (E2), not a measured one. The
    counts at an answer's time: they are the claim's now, and the row says so.
"""
from __future__ import annotations

import ast
import json
import math
import random
import sys

import pytest

from backend.learn import evidence
from backend.learn import labels as ledger
from tests import _proc
from tests._tracked import REPO, tracked_backend
from tests.fixtures import cl_acts

TOKEN = "cl1-evidence-token"
ANSWERED_IMPORTERS = {
    "backend/server.py": "the two reads that show it: a claim's provenance, and a record's rows",
    "backend/learn/questions.py": "CL-2's question ranking: the interval's width decides what to ask a person "
                                  "about; it orders no retrieval and fills no slot",
}


@pytest.fixture
def made(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "calibration.jsonl"))
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    with cl_acts.acts(tmp_path) as built:
        built["conn"] = built["live"].services.store.conn
        built["root"] = tmp_path
        yield built


def every_claim(made) -> list:
    return sorted(t.id for t in made["live"].services.store.all())


def expected_counts(made) -> dict:
    """claim -> {(verdict, via): n}, from the routes' own responses."""
    out: dict = {}
    for claim, verdict, _kind, via, _act in made["expected"]:
        out.setdefault(claim, {}).setdefault((verdict, via), 0)
        out[claim][(verdict, via)] += 1
    return out


# ------------------------------------------------------------------------------------------------- E1, E2

def test_e1_the_counts_are_what_the_routes_said_they_did(made):
    claims, want = every_claim(made), expected_counts(made)
    before = made["conn"].execute("SELECT COUNT(*) FROM recalibration_events").fetchone()[0]
    got = evidence.evidence_for(made["conn"], claims)
    assert sorted(got) == claims, "every claim asked for is answered, labelled or not"
    checked = several = refuted_only = 0
    for claim in claims:
        w, e = want.get(claim, {}), got[claim]
        for via, counted in (("claim", e.by_claim), ("record", e.by_record)):
            assert counted == {"confirmed": w.get(("confirmed", via), 0), "refuted": w.get(("refuted", via), 0)}
        assert e.confirmations == e.by_claim["confirmed"] + e.by_record["confirmed"]
        assert e.refutations == e.by_claim["refuted"] + e.by_record["refuted"]
        assert e.archivals == w.get(("archived", "claim"), 0) + w.get(("unarchived", "claim"), 0)
        assert e.state == ("checked" if (e.confirmations or e.refutations) else "never checked")
        assert (e.confidence is None) == (e.state == "never checked")
        about = [l.ts for l in ledger.labels(made["conn"], claim_ids=[claim]) if l.label in ledger.ABOUT_THE_CLAIM]
        assert e.last_label_at == (max(about) if about else None)
        several += len(set(about)) > 1
        refuted_only += bool(e.refutations and not e.confirmations)
        checked += bool(e.confirmations or e.refutations)
    print(f"\nE1: {len(claims)} claims, {checked} with a label about them")
    assert checked >= 15 and checked < len(claims), "non-vacuity: labelled claims, and claims with none"
    assert several >= 3 and refuted_only >= 3, "non-vacuity: claims labelled at several times; claims only refuted"
    assert made["conn"].execute("SELECT COUNT(*) FROM recalibration_events").fetchone()[0] == before


def test_e2_a_label_by_record_weighs_one_over_the_claims_its_act_labelled(made):
    got = evidence.evidence_for(made["conn"], every_claim(made))
    by_act: dict = {}
    for claim, verdict, kind, via, act in made["expected"]:
        if kind in ("outcome", "supersede"):
            by_act.setdefault(act, []).append((claim, verdict, via))
    fanned = {act: rows for act, rows in by_act.items() if rows[0][2] == "record"}
    assert fanned and max(len(rows) for rows in fanned.values()) >= 3, "non-vacuity: an act that labelled several"
    weight = {claim: {"confirmed": 0.0, "refuted": 0.0} for claim in got}
    for claim, verdict, kind, via, act in made["expected"]:
        if verdict in weight[claim]:
            weight[claim][verdict] += 1.0 if via == "claim" else 1.0 / len(by_act[act])
    for claim, e in got.items():
        assert e.weight == pytest.approx(weight[claim]), claim
    assert [e for e in got.values() if e.by_record["confirmed"] or e.by_record["refuted"]], "non-vacuity"
    for e in got.values():
        assert e.confidence == evidence.confidence(e.weight["confirmed"], e.weight["refuted"])
    k = max(len(rows) for rows in fanned.values())
    alone = evidence.confidence(1.0 / k, 0.0)          # a claim an approved answer rested on, and nothing else says
    assert alone["mean"] == pytest.approx((1 + 1 / k) / (2 + 1 / k), abs=1e-4)
    assert alone["mean"] < 0.6 < evidence.confidence(1.0, 0.0)["mean"], "weaker than a label that named the claim"


# ------------------------------------------------------------------------------------------------- E3

def test_e3_the_quantile_meets_its_closed_forms_and_inverts_the_distribution():
    for p in (0.05, 0.25, 0.5, 0.95):
        assert evidence.beta_quantile(p, 1, 1) == pytest.approx(p, abs=1e-9)
        assert evidence.beta_quantile(p, 2, 1) == pytest.approx(math.sqrt(p), abs=1e-9)
        assert evidence.beta_quantile(p, 1, 2) == pytest.approx(1 - math.sqrt(1 - p), abs=1e-9)
        assert evidence.beta_quantile(p, 3, 1) == pytest.approx(p ** (1 / 3), abs=1e-9)
    for a in (0.5, 2.0, 7.25, 40.0):
        assert evidence.beta_quantile(0.5, a, a) == pytest.approx(0.5, abs=1e-9)
    rng = random.Random(20261207)
    for _ in range(200):
        a, b, p = rng.uniform(0.2, 60), rng.uniform(0.2, 60), rng.uniform(0.01, 0.99)
        x = evidence.beta_quantile(p, a, b)
        assert 0.0 < x < 1.0 and evidence.beta_cdf(x, a, b) == pytest.approx(p, abs=1e-8), (a, b, p)
    assert evidence.beta_cdf(0.0, 2, 3) == 0.0 and evidence.beta_cdf(1.0, 2, 3) == 1.0
    assert evidence.beta_cdf(0.3, 2, 3) < evidence.beta_cdf(0.31, 2, 3)


def test_e3_the_distribution_function_is_accurate_at_both_ends():
    """P(X <= x) for Beta(a, b) is 1 - P(Y <= 1 - x) for Beta(b, a). It holds to twelve places only where each end
    is computed by the fraction that converges there: far in a tail, the other fraction is short by about 1e-8."""
    rng = random.Random(7)
    cases = [(0.9922660696286407, 45.68948156363365, 7.296726578945893), (0.999, 30.0, 2.0), (0.001, 2.0, 30.0)]
    cases += [(rng.uniform(0.5, 0.9999), rng.uniform(1, 300), rng.uniform(0.2, 10)) for _ in range(300)]
    worst = max(abs(evidence.beta_cdf(x, a, b) - (1.0 - evidence.beta_cdf(1.0 - x, b, a))) for x, a, b in cases)
    print(f"\nE3: the reflection identity holds to {worst:.1e} over {len(cases)} cases")
    assert worst < 1e-12


@pytest.mark.parametrize("confirmed,refuted,mean,low,high", [
    (1, 0, 0.6667, 0.2236, 0.9747), (0, 1, 0.3333, 0.0253, 0.7764), (2, 0, 0.75, 0.3684, 0.983),
    (10, 0, 0.9167, 0.7616, 0.9953), (1, 1, 0.5, 0.1354, 0.8646)])
def test_e3_the_confidence_is_the_posteriors_mean_and_its_ninety_percent_interval(confirmed, refuted, mean, low, high):
    got = evidence.confidence(float(confirmed), float(refuted))
    assert got == {"mean": mean, "low": low, "high": high, "level": 0.9}
    assert got["low"] < got["mean"] < got["high"]


def test_e3_one_label_reads_as_uncertain_and_ten_as_nearly_sure():
    one, ten = evidence.confidence(1.0, 0.0), evidence.confidence(10.0, 0.0)
    assert one["high"] - one["low"] > 0.7 and ten["high"] - ten["low"] < 0.25
    assert evidence.confidence(0.0, 0.0) is None, "no label is no confidence, not the prior's 0.5"


# ------------------------------------------------------------------------------------------------- E4, E5

def unlabelled(made) -> int:
    labelled = {claim for claim, verdict, _k, _v, _a in made["expected"]}
    return next(claim for claim in every_claim(made) if claim not in labelled)


def only_archived(made) -> "int | None":
    said: dict = {}
    for claim, verdict, _k, _v, _a in made["expected"]:
        said.setdefault(claim, set()).add(verdict)
    return next((c for c, v in sorted(said.items()) if v <= {"archived", "unarchived"}), None)


def test_e4_sentinel_a_claim_with_no_label_never_shows_a_confidence(made):
    live, claim = made["live"], unlabelled(made)
    e = evidence.evidence_for(made["conn"], [claim])[claim]
    assert (e.state, e.confidence, e.confirmations, e.refutations) == (evidence.NEVER_CHECKED, None, 0, 0)
    body = live.client.get(f"/belief/{claim}/provenance", headers=live.bearer).json()
    assert body["evidence"]["state"] == "never checked" and body["evidence"]["confidence"] is None
    assert "confidence" in body["evidence"], "the key is there and null, never absent and never a number"
    nobody = evidence.evidence_for(made["conn"], [987654])[987654]
    assert nobody.state == evidence.NEVER_CHECKED and nobody.confidence is None
    assert evidence.evidence_for(made["conn"], []) == {}


def test_e4_an_archival_alone_checks_nothing(made):
    store, claim = made["live"].services.store, unlabelled(made)
    triple = store.get_by_id(claim)
    assert store.archive(triple.subject, triple.relation, triple.object, source=triple.source,
                         reason="a duplicate") == 1
    e = evidence.evidence_for(made["conn"], [claim])[claim]
    assert e.archivals == 1 and e.state == evidence.NEVER_CHECKED and e.confidence is None


def test_e5_the_provenance_read_carries_the_derivation_as_it_is(made):
    live = made["live"]
    checked = next(claim for claim, verdict, kind, via, _a in sorted(made["expected"])
                   if kind == "outcome" and via == "claim")
    body = live.client.get(f"/belief/{checked}/provenance", headers=live.bearer).json()
    assert body["evidence"] == evidence.evidence_for(made["conn"], [checked])[checked].to_dict()
    assert body["evidence"]["state"] == "checked" and body["evidence"]["rule"] == evidence.RULE
    assert set(body["evidence"]["confidence"]) == {"mean", "low", "high", "level"}
    assert not [key for key in json.dumps(body["evidence"]).split('"') if key.startswith("actor")]


def test_e5_each_row_of_a_record_carries_its_claims_counts_now(made):
    live = made["live"]
    lineage_id = made["turns"][0][1]
    body = live.client.get(f"/lineage/{lineage_id}", headers=live.bearer).json()
    assert body["evidence_rule"] == evidence.RULE
    rows = [row for row in body["injected"] if row["resolved"]]
    assert len(rows) >= 5
    want = evidence.evidence_for(made["conn"], [row["belief_id"] for row in rows])
    for row in rows:
        assert row["evidence"] == {k: v for k, v in want[row["belief_id"]].to_dict().items() if k != "rule"}
    assert {row["evidence"]["state"] for row in rows} == {"checked", "never checked"} or all(
        row["evidence"]["state"] == "checked" for row in rows)


def test_e5_the_page_prints_what_the_server_named_and_the_words_for_never_checked():
    from pathlib import Path

    from tests.test_provenance_surface import NODE, _run_js
    if not Path(NODE).exists():
        pytest.skip("node not available")
    row = {"resolved": True, "belief_id": 7, "subject": "nexus", "relation": "keeps", "object": "sealed record",
           "source": "extraction", "cited": True, "archived": False, "weight_at_injection": 0.9,
           "tier_at_injection": 2, "current_prominence": 0.9, "current_tier": 2, "high_water_weight": 0.9}
    checked = {**row, "evidence": {"state": "checked", "confirmations": 2, "refutations": 0, "archivals": 0,
                                   "by_claim": {"confirmed": 2, "refuted": 0},
                                   "by_record": {"confirmed": 0, "refuted": 0},
                                   "weight": {"confirmed": 2.0, "refuted": 0.0}, "last_label_at": 1.0,
                                   "confidence": {"mean": 0.75, "low": 0.3684, "high": 0.983, "level": 0.9}}}
    html = _run_js(f"console.log(renderBeliefRow({json.dumps(checked)}))")
    assert "now: confirmed 2, refuted 0 · confidence 0.75, 90% between 0.37 and 0.98" in html, html
    never = {**row, "evidence": {"state": "never checked", "confirmations": 0, "refutations": 0, "archivals": 1,
                                 "by_claim": {"confirmed": 0, "refuted": 0},
                                 "by_record": {"confirmed": 0, "refuted": 0},
                                 "weight": {"confirmed": 0.0, "refuted": 0.0}, "last_label_at": None,
                                 "confidence": None}}
    html = _run_js(f"console.log(renderBeliefRow({json.dumps(never)}))")
    assert "now: " in html and "never checked" in html and "confidence" not in html and "0.50" not in html, html
    by_record = {**checked, "evidence": {**checked["evidence"], "by_claim": {"confirmed": 0, "refuted": 0},
                                         "by_record": {"confirmed": 2, "refuted": 0}}}
    assert "by an answer that rested on it" in _run_js(f"console.log(renderBeliefRow({json.dumps(by_record)}))")
    old = _run_js(f"console.log(renderBeliefRow({json.dumps(row)}))")
    assert "never checked" not in old and "confirmed" not in old, "a row with no evidence field prints none"
    hostile = {**never, "evidence": {**never["evidence"], "state": "<img src=x onerror=alert(1)>"}}
    assert "<img" not in _run_js(f"console.log(renderBeliefRow({json.dumps(hostile)}))")


# ------------------------------------------------------------------------------------------------- S2, S3

@pytest.mark.sqlite_only("scripts/backup.py copies the SQLite files of a data root; the copy is opened as a store")
def test_s2_sentinel_the_counts_read_from_a_backups_copy_are_the_live_stores(made, tmp_path):
    live = made["live"]
    claims = every_claim(made)
    want = {c: e.to_dict() for c, e in evidence.evidence_for(made["conn"], claims).items()}
    live.services.store.conn.commit()
    out = tmp_path / "backups"
    done = _proc.run([sys.executable, str(REPO / "scripts" / "backup.py"), "--data-root", str(made["root"]),
                      "--out", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                     timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
    copies = sorted(out.glob("*/kb.db"))
    assert len(copies) == 1, done.stdout
    from backend.kb.tiered_store import TripleStore
    restored = TripleStore(copies[0])
    try:
        got = {c: e.to_dict() for c, e in evidence.evidence_for(restored.conn, claims).items()}
    finally:
        restored.close()
    assert got == want
    assert sum(1 for e in got.values() if e["state"] == "checked") >= 15


def test_s3_sentinel_archiving_a_claim_leaves_its_counts_readable(made):
    live, store = made["live"], made["live"].services.store
    claim = next(c for c, verdict, kind, via, _a in sorted(made["expected"])
                 if kind == "outcome" and via == "claim" and not store.get_by_id(c).archived)
    before = evidence.evidence_for(made["conn"], [claim])[claim]
    triple = store.get_by_id(claim)
    assert store.archive(triple.subject, triple.relation, triple.object, source=triple.source,
                         reason="a duplicate of another row") == 1
    after = evidence.evidence_for(made["conn"], [claim])[claim]
    assert (after.confirmations, after.refutations, after.weight, after.confidence) == (
        before.confirmations, before.refutations, before.weight, before.confidence)
    assert after.archivals == before.archivals + 1 and after.state == "checked"
    body = live.client.get(f"/belief/{claim}/provenance", headers=live.bearer).json()
    assert body["evidence"]["confirmations"] == before.confirmations and body["evidence"]["state"] == "checked"


# ------------------------------------------------------------------------------------------------- E6

def importers(sources: dict) -> list:
    found = []
    for name, text in sorted(sources.items()):
        for node in ast.walk(ast.parse(text)):
            module = getattr(node, "module", "") or ""
            names = ([a.name for a in getattr(node, "names", [])]
                     if isinstance(node, (ast.Import, ast.ImportFrom)) else [])
            if (isinstance(node, ast.ImportFrom) and (module == "backend.learn.evidence"
                                                      or (module == "backend.learn" and "evidence" in names))) or (
                    isinstance(node, ast.Import) and "backend.learn.evidence" in names):
                found.append(name)
    return sorted(set(found))


def importer_problems(sources: dict, answered: dict) -> list:
    return [f"E6: {name} imports backend.learn.evidence and is answered for nowhere: the counts move no rank"
            for name in importers(sources) if name not in answered]


def test_e6_nothing_but_the_two_reads_imports_the_counts():
    sources = {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked_backend()}
    assert importer_problems(sources, ANSWERED_IMPORTERS) == []
    assert importers(sources) == sorted(ANSWERED_IMPORTERS), "an answer for an import nobody makes"


def test_e6_witness_a_retriever_that_reads_the_counts_is_named():
    planted = {"backend/kb/planted_ranker.py": "from backend.learn import evidence\n\n\ndef rank(conn, hits):\n"
                                               "    return sorted(hits, key=lambda h: evidence.evidence_for(conn, "
                                               "[h.triple.id])[h.triple.id].confirmations)\n",
               "backend/loop/planted_turn.py": "import backend.learn.evidence\n",
               "backend/kb/innocent.py": "from backend.learn import labels\n"}
    problems = importer_problems(planted, ANSWERED_IMPORTERS)
    assert len(problems) == 2 and "planted_ranker.py" in problems[0] and "planted_turn.py" in problems[1], problems
    with pytest.raises(AssertionError):
        assert importer_problems(planted, ANSWERED_IMPORTERS) == []
