"""CL-2: the measurement the order rests on (run/specs/CL-2.md, Q6; economy rule 9).

WHAT IS HELD
    The rule, on figures the test makes: ranked ships only when the mean difference EXCEEDS the margin over at
        least twenty worlds with a pair; at the margin, under it, with too few worlds, or with none, random ships.
    The record: `questions.MEASURED` is the pre-registered run's summary, the order in force is the one the rule
        gives on its own numbers, and the rule's constants are the spec's.
    The record is this script's: two of its forty worlds are run again here and their figures are the recorded
        ones to the digit, in both arms, from the same starting store; so is a world drawn twice.
    The rig's own refusals: two arms that did not start from the same store, and a budget not spent.
WHAT IS NOT HELD
    The other thirty-eight worlds: `python scripts/cl_question_rig.py` runs all forty and says whether the run
    matches the record. That a rig's worlds resemble an instance: they do not claim to.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.learn import questions
from scripts import cl_question_rig as rig
from tests._open_files import LISTED, held, held_at_last, under, under_at_last
from tests._tracked import REPO
from tests.fixtures import cl_worlds

# The first two worlds of the one run (7 December 2026), exactly as the script computed them.
RECORDED = {
    1: {"pairs": 60, "start": 0.45, "ranked": 0.5916666666666667, "random": 0.39166666666666666,
        "shared_questions": 3, "own_store": {"ranked": 0.71875, "random": 0.4739583333333333},
        "answers": {"ranked": {"right": 19, "wrong": 1}, "random": {"right": 16, "wrong": 4}}},
    2: {"pairs": 55, "start": 0.44545454545454544, "ranked": 0.5181818181818182, "random": 0.6636363636363637,
        "shared_questions": 6, "own_store": {"ranked": 0.461038961038961, "random": 0.7214285714285714},
        "answers": {"ranked": {"right": 18, "wrong": 2}, "random": {"right": 16, "wrong": 4}}},
}


def worlds(differences, uncomputed: int = 0) -> list:
    made = [{"seed": n, "pairs": 10, "computed": True, "start": 0.5, "ranked": 0.5 + d, "random": 0.5,
             "difference": d, "own_store": {"ranked": 0.6, "random": 0.6}} for n, d in enumerate(differences)]
    return made + [{"seed": 100 + n, "pairs": 0, "computed": False, "start": None, "ranked": None, "random": None,
                    "difference": None, "own_store": {"ranked": None, "random": None}} for n in range(uncomputed)]


@pytest.mark.parametrize("differences, uncomputed, ships, void", [
    ([0.02] * 20, 0, "ranked", False),                      # over the margin, on the fewest worlds that count
    ([0.02] * 19, 21, "random", True),                      # one world short: void, whatever the difference
    ([0.01] * 40, 0, "random", False),                      # AT the margin is not over it
    ([0.0] * 40, 0, "random", False),
    ([-0.05] * 40, 0, "random", False),
    ([0.5] * 10 + [-0.5] * 10 + [0.03] * 20, 0, "ranked", False),      # the mean decides, not the count of wins
    ([], 40, "random", True),                               # no exam anywhere
])
def test_the_rule_gives_the_order(differences, uncomputed, ships, void):
    found = rig.summarise(worlds(differences, uncomputed))
    assert (found["ships"], found["void"]) == (ships, void)
    assert found["computed"] == len(differences) and found["worlds"] == len(differences) + uncomputed
    assert rig.summary_lines(found)[-1] == f"the order that ships: {ships}"


def test_the_record_is_the_runs_summary_and_the_order_in_force_is_the_one_its_rule_gives():
    m = questions.MEASURED
    assert (rig.FIRST_WORLD, rig.LAST_WORLD, rig.MARGIN, rig.MIN_COMPUTED, rig.DAYS) == (1, 40, 0.01, 20, 4)
    assert (cl_worlds.N_CLAIMS, cl_worlds.TRUE_P, cl_worlds.N_RECORDS, cl_worlds.PER_RECORD, cl_worlds.N_REVIEWED,
            cl_worlds.BUDGET, cl_worlds.PER_DAY) == (120, 0.8, 300, 3, 40, 20, 5), "the spec's world"
    assert m["worlds"] == 40 and m["margin"] == rig.MARGIN and m["rule"] == rig.RULE
    assert m["difference"] == pytest.approx(m["ranked"] - m["random"], abs=1.5e-4), "a mean of differences"
    by_rule = "ranked" if (m["computed"] >= rig.MIN_COMPUTED and m["difference"] > m["margin"]) else "random"
    assert m["ships"] == by_rule == questions.ORDER
    assert m["void"] is (m["computed"] < rig.MIN_COMPUTED)
    assert m["standard_error"] == 0.0194, "the registered run's spread stands beside its mean"
    assert m["ranked_better_in"] + m["random_better_in"] <= m["computed"] <= m["worlds"]
    assert set(m) - {"script", "date"} == set(rig.summarise(worlds([0.02] * 20))), "the record is a summary's keys"


@pytest.mark.parametrize("seed", sorted(RECORDED))
def test_a_recorded_world_runs_again_to_the_digit(seed, tmp_path):
    found = rig.measure(seed, tmp_path)
    want = RECORDED[seed]
    assert found["computed"] is True and found["pairs"] == want["pairs"]
    assert (found["start"], found["ranked"], found["random"]) == (want["start"], want["ranked"], want["random"])
    assert found["difference"] == want["ranked"] - want["random"]
    assert found["own_store"] == want["own_store"] and found["answers"] == want["answers"]
    assert found["shared_questions"] == want["shared_questions"]


def test_a_world_is_a_function_of_its_seed_and_of_nothing_else():
    one, again, other = cl_worlds.draw(7), cl_worlds.draw(7), cl_worlds.draw(8)
    assert one == again and one != other
    assert len(one.truth) == 120 and len(one.records) == 300 and len(one.reviewed) == 40
    assert all(len(set(chosen)) == 3 for chosen in one.records) and len(set(one.reviewed)) == 40
    counted = [0] * 120
    for chosen in one.records:
        for index in chosen:
            counted[index] += 1
    assert sum(counted[:20]) > sum(counted[-60:]), "a few claims carry most answers"
    assert 0.6 < sum(one.truth) / 120 < 0.95


def test_the_rig_refuses_arms_that_did_not_start_from_the_same_store(monkeypatch, tmp_path):
    real = rig.arm

    def skewed(root, seed, order):
        out = real(root, seed, order)
        return {**out, "store": out["store"] + ("x" if order == questions.RANDOM else "")}
    monkeypatch.setattr(rig, "arm", skewed)
    with pytest.raises(RuntimeError, match="did not start from the same store"):
        rig.measure(1, tmp_path)


def test_the_rig_refuses_a_budget_that_was_not_spent(monkeypatch, tmp_path):
    monkeypatch.setattr(rig, "DAYS", 3)
    with pytest.raises(RuntimeError, match="15 questions asked, not the budget"):
        rig.measure(1, tmp_path)


PAGES = (("docs/CONTRACTS.md", "**Label questions (CL-2; off by default).**"),
         ("CLAUDE.md", "**The system asks, and an offer writes nothing (CL-2; off by default).**"),
         ("CHANGELOG.md", "- **The system can ask (off by default).**"))


def page_problems(texts: dict, measured: dict, replication: "dict | None" = None) -> list:
    """Each page's paragraph on the questions says the recorded figures, at the recorded precision; says the
    registered run's spread and the replication's figures, and that the one did not reproduce in the other; and
    does not say the ranked order's labels matter more, which the two runs together do not show."""
    replication = questions.REPLICATION if replication is None else replication
    problems = []
    for page, head in PAGES:
        text = texts.get(page)
        if text is None:
            continue                            # a tree that does not hold the page (the public one, CLAUDE.md)
        if head not in text:
            problems.append(f"{page}: no paragraph headed {head!r}")
            continue
        paragraph = " ".join(text[text.index(head):].split("\n\n")[0].split())
        for name in ("start", "ranked", "random"):
            if str(measured[name]) not in paragraph:
                problems.append(f"{page}: the {name} score {measured[name]} is not in its paragraph")
        if f"{measured['computed']} worlds" not in paragraph:
            problems.append(f"{page}: it does not say the {measured['computed']} worlds the figures are over")
        for what, value in (("the registered difference", f"+{measured['difference']}"),
                            ("the registered run's standard error", str(measured["standard_error"])),
                            ("the replication's difference", f"+{replication['difference']}"),
                            ("the replication's standard error", str(replication["standard_error"])),
                            ("the replication's worlds", f"{replication['computed']} "),
                            ("that it did not reproduce", "did not reproduce")):
            if value not in paragraph:
                problems.append(f"{page}: {what} ({value.strip()}) is not in its paragraph")
        if "matter more" in paragraph or "matters more" in paragraph:
            problems.append(f"{page}: says the ranked order's labels matter more, which the runs do not show")
    return problems


def pages() -> dict:
    return {page: (REPO / page).read_text(encoding="utf-8") for page, _head in PAGES if (REPO / page).is_file()}


def test_the_pages_say_the_recorded_figures():
    found = pages()
    assert {PAGES[0][0], PAGES[2][0]} <= set(found), "the two pages every tree holds"
    assert page_problems(found, questions.MEASURED) == []


def test_the_replication_is_recorded_beside_the_registered_run_and_is_not_the_registered_run():
    """The registered run is left as run (economy rule 9). A replication four times its size, made afterwards at
    the verifier's finding, did not reproduce its difference: both stand in the module and on the surface, and
    which order ships is a setting, the operator's to choose."""
    m, r = questions.MEASURED, questions.REPLICATION
    assert r["registered"] is False and r["seeds"] == "41-200" and r["worlds"] == 160 and r["computed"] == 155
    assert (r["start"], r["ranked"], r["random"], r["difference"], r["standard_error"]) == (
        0.6539, 0.6794, 0.6742, 0.0052, 0.0102)
    assert (r["ranked_better_in"], r["random_better_in"]) == (80, 70)
    assert r["difference"] == pytest.approx(r["ranked"] - r["random"], abs=1.5e-4)
    by_rule = "ranked" if (r["computed"] >= rig.MIN_COMPUTED and r["difference"] > rig.MARGIN) else "random"
    assert r["ships_by_the_rule_alone"] == by_rule == "random" != m["ships"], "the two runs disagree, and say so"
    assert r["all_worlds"] == {"seeds": "1-200", "computed": 192, "difference": 0.0155, "standard_error": 0.0091}
    assert abs(r["difference"]) < 2 * r["standard_error"], "the replication cannot tell the two orders apart"
    assert m["difference"] - r["difference"] > 2 * (m["standard_error"] ** 2 + r["standard_error"] ** 2) ** 0.5, \
        "the registered block stands apart from the replication by more than twice their joint spread"


def test_the_summary_gives_the_spread_of_the_differences():
    found = rig.summarise(worlds([0.10, -0.10] * 20))
    assert found["difference"] == 0.0 and found["standard_error"] == round((0.4 / 39 / 40) ** 0.5, 4) == 0.016
    assert rig.summarise(worlds([0.05] * 40))["standard_error"] == 0.0
    assert rig.summarise(worlds([0.05]))["standard_error"] is None, "one world has no spread"
    assert rig.summarise(worlds([], 40))["standard_error"] is None
    assert any("standard error" in line for line in rig.summary_lines(found))


def test_witness_a_page_with_another_figure_or_without_its_paragraph_is_named():
    found = pages()
    moved = {**questions.MEASURED, "ranked": 0.7123}
    assert [p for p in page_problems(found, moved) if "the ranked score 0.7123" in p], "a figure the pages do not say"
    contracts = PAGES[0][0]
    gone = {**found, contracts: found[contracts].replace("**Label questions (CL-2", "**Questions (CL-2")}
    assert page_problems(gone, questions.MEASURED) == [
        f"{contracts}: no paragraph headed '**Label questions (CL-2; off by default).**'"]
    fewer = {**questions.MEASURED, "computed": 36}
    assert any("36 worlds" in p for p in page_problems(found, fewer))
    other = {**questions.REPLICATION, "difference": 0.0444}
    assert any("the replication's difference (+0.0444)" in p for p in page_problems(found, questions.MEASURED, other))
    contracts = PAGES[0][0]
    boast = {**found, contracts: found[contracts].replace("did not reproduce", "did not reproduce; they matter more")}
    assert any("matter more" in p for p in page_problems(boast, questions.MEASURED))
    silent = {**found, contracts: found[contracts].replace("did not reproduce", "was run")}
    assert any("that it did not reproduce" in p for p in page_problems(silent, questions.MEASURED))



@pytest.mark.skipif(not LISTED,
                    reason="open files are counted from the process's own list, which this platform does not give")
def test_a_served_store_closes_every_file_it_opened(tmp_path):
    """Forty worlds, two arms each: a store that kept its files would pass the usual limit of 1,024 open files
    before the measurement finished (it did, at world 35)."""
    (tmp_path / "first").mkdir()
    with cl_worlds.served(tmp_path / "first"):               # the first loads modules and their own caches
        pass
    before = held()
    for n in range(5):
        (tmp_path / str(n)).mkdir()
        with cl_worlds.served(tmp_path / str(n)) as live:
            claim = live.claim("amber anchor", "requires", "weekly inspection")
            live.record([claim])
            assert live.outcome("confirming", belief_ids=[claim]).status_code == 200
            during = {Path(name).name for name in under(tmp_path / str(n))}        # on Postgres its claims are in no file
            assert {"chroma.sqlite3", "kb.db.lock"} <= during, ("non-vacuity: a served store holds files open", during)
    # The vector store closes its own file from a thread of its own, some time after its client is collected, so both are
    # given time: the stores' own files to none, and everything open to a bound that does not grow with the stores.
    assert under_at_last(tmp_path) == []
    assert held_at_last(before + 2) <= before + 2, (before, held())
