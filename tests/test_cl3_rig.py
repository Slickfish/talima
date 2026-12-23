"""CL-3: the ranking rig's rule and the fit script (run/specs/CL-3.md, Q3, Q8; economy rule 9).

WHAT IS HELD
    The rule is on an interval: promotable only if the mean difference less two standard errors exceeds the
        margin, compared at the four decimals that are printed; under 30 computed worlds the measurement is void.
    A world is a function of its seed: drawn twice it is the same; the registered shape is the spec's.
    A small world (not one of the registered seeds) is graded four ways and beside its ceiling, by the harness.
    A world closes what it opened: a rig of sixty holds no more files at the end than at the start. Chroma closes its
        own file from a thread of its own, so the count is given time to come down; a file nothing closes stays, and
        is counted.
    A run that is not worlds 1 to 60 says it is not the measurement.
    The fit script opens the store read-only and leaves its file byte for byte; writes the two artefacts with the
        hashes an install is given; refuses a missing store, an existing output file and a store under the
        minimum, by name, having written nothing; and what it wrote installs through the route.
    The record: `fit.MEASURED` is the registered run's summary, by the rule's own reading (the bound is the mean
        less two standard errors at four decimals, and promotable is that bound over the margin); worlds 1 and 2
        run again give the run's figures to the digit; each page says the difference, its standard error, the
        bound, the worlds, and the limit the rig cannot show (16 coordinates against 768).
    Beside it, deciding nothing (M9): `fit.UNSEEN`, the gain on the held-out claims no training label names; its
        worlds 1 and 2 run again to the digit; `--unseen` grades nothing else and says whether a registered run
        matches the record; the two pages with limits say the figure and its standard error.
WHAT IS NOT HELD
    An instance: the rig's vectors carry the truth by construction.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import sys

import pytest

from backend.learn import components, fit
from tests import _proc
from tests._open_files import LISTED, held, held_at_last, under_at_last
from tests._tracked import REPO, tracked
from tests.fixtures import cl_rank_worlds
from tests.fixtures.cl_worlds import served

SCRIPTS = REPO / "scripts"
SMALL = dict(claims=160, records=120, by_record=30, by_claim=140)
FILE_ONLY = "the script opens the SQLite file the fixture built, through the read-only open (law 15)"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def rig():
    return load("cl_rank_rig")


# Worlds 1 and 2 of the registered run (6b0e79d5, 7 December), at four decimals: what they give again.
RECORDED = {
    1: {"pairs": 3266, "training_labels": 667, "held_out_labels": 213, "null": 0.6555, "counts": 0.571,
        "scorer": 0.6555, "projected": 0.7557, "ceiling": 0.8345, "difference": 0.1001},
    2: {"pairs": 3900, "training_labels": 648, "held_out_labels": 232, "null": 0.5421, "counts": 0.5791,
        "scorer": 0.5421, "projected": 0.6233, "ceiling": 0.7724, "difference": 0.0813},
}
# Worlds 1 and 2 graded on the held-out claims no training label names (the verifier's probe on d3c7e399).
RECORDED_UNSEEN = {
    1: {"held_out_claims": 165, "unseen_claims": 39, "gain": 0.0179},
    2: {"held_out_claims": 181, "unseen_claims": 25, "gain": -0.131},
}
PAGES = (("docs/CONTRACTS.md", "**A learned ranker beside the frozen model (CL-3;"),
         ("CLAUDE.md", "**A learned ranker is an artefact, installed by a confirmed act,"),
         ("CHANGELOG.md", "- **A learned ranker beside the frozen model (nothing installed by default; off by default).**"))


def worlds(differences, *, null=0.6) -> list:
    return [{"seed": n, "computed": True, "pairs": 500, "null": null, "counts": null, "scorer": null,
             "projected": null + d, "ceiling": 0.8, "difference": d, "training_labels": 600,
             "held_out_labels": 150, "examples": 300} for n, d in enumerate(differences, 1)]


# ---- the rule ----------------------------------------------------------------------------------------------------
def test_the_registered_figures_are_the_specs(rig):
    assert (rig.FIRST_WORLD, rig.LAST_WORLD, rig.MARGIN, rig.MIN_COMPUTED) == (1, 60, 0.02, 30)
    assert (cl_rank_worlds.N_CLAIMS, cl_rank_worlds.N_RECORDS, cl_rank_worlds.PER_RECORD) == (400, 1200, 3)
    assert (cl_rank_worlds.BY_RECORD, cl_rank_worlds.BY_CLAIM, cl_rank_worlds.USED) == (240, 160, 16)
    assert (cl_rank_worlds.VECTOR_SIGNAL, cl_rank_worlds.QUALITY_SIGNAL, cl_rank_worlds.OFFSET) == (1.5, 0.8, -0.2)
    assert "less two standard errors exceeds 0.02" in rig.RULE and "under 30" in rig.RULE
    assert components.PROMOTION_MARGIN == rig.MARGIN


def test_the_rule_is_the_mean_less_two_standard_errors_over_the_margin(rig):
    steady = rig.summarise(worlds([0.05] * 40))
    assert steady["difference"] == 0.05 and steady["standard_error"] == 0.0 and steady["lower_bound"] == 0.05
    assert steady["promotable"] is True
    noisy = rig.summarise(worlds([0.25, -0.15] * 20))            # the same mean, 0.05, and a wide spread
    assert noisy["difference"] == 0.05 and noisy["standard_error"] > 0.015
    assert noisy["lower_bound"] == round(noisy["difference"] - 2 * noisy["standard_error"], 4) < 0.02
    assert noisy["promotable"] is False, "a mean over the margin is not enough: the interval decides"
    at_the_margin = rig.summarise(worlds([0.02] * 40))
    assert at_the_margin["lower_bound"] == 0.02 and at_the_margin["promotable"] is False, "exceeds, not reaches"
    just_over = rig.summarise(worlds([0.0201] * 40))
    assert just_over["promotable"] is True
    assert rig.summarise(worlds([-0.05] * 40))["promotable"] is False


def test_under_thirty_computed_worlds_the_measurement_is_void(rig):
    few = rig.summarise(worlds([0.2] * 29))
    assert few["void"] is True and few["promotable"] is False and few["computed"] == 29
    enough = rig.summarise(worlds([0.2] * 30))
    assert enough["void"] is False and enough["promotable"] is True
    mixed = worlds([0.2] * 29) + [{"seed": 99, "computed": False, "pairs": 0, "difference": None, "null": None,
                                   "counts": None, "scorer": None, "projected": None, "ceiling": None,
                                   "training_labels": 600, "held_out_labels": 0, "examples": 300}]
    summary = rig.summarise(mixed)
    assert (summary["worlds"], summary["computed"], summary["void"]) == (30, 29, True)
    assert "VOID" in "\n".join(rig.summary_lines(summary))
    none = rig.summarise(mixed[-1:])
    assert none["promotable"] is False and "void" in rig.summary_lines(none)[0]
    assert rig.world_line(mixed[-1]).endswith("not computed (the held-out set holds 0 pairs)")


def test_the_lines_print_each_figure_with_its_standard_error(rig):
    summary = rig.summarise(worlds([0.05, 0.07, 0.03, 0.06] * 10))
    text = "\n".join(rig.summary_lines(summary))
    assert f"{summary['difference']:+.4f}  (standard error {summary['standard_error']:.4f}" in text
    assert f"the mean less two standard errors: {summary['lower_bound']:+.4f}" in text
    assert "promotable on the rig: yes" in text and "a scorer that knew each claim's truth" in text
    assert rig.parse_worlds("1-60") == list(range(1, 61)) and rig.parse_worlds("7") == [7]


# ---- a world -----------------------------------------------------------------------------------------------------
def test_a_world_is_a_function_of_its_seed():
    one, again, other = cl_rank_worlds.draw(1000), cl_rank_worlds.draw(1000), cl_rank_worlds.draw(1002)
    assert one == again and one != other
    assert len(one.truth) == 400 and len(one.records) == 1200 and all(len(set(r)) == 3 for r in one.records)
    assert len(set(one.reviewed_records)) == 240 and len(set(one.reviewed_claims)) == 160
    assert abs(sum(h * h for h in one.hidden) - 1.0) < 1e-9 and len(one.vectors[0]) == 16
    assert all(0.05 <= w <= 0.95 for w in one.weights)
    share = sum(one.truth) / len(one.truth)
    assert 0.3 < share < 0.65, share
    assert len({cl_rank_worlds.claim_text(i) for i in range(400)}) == 400


def test_a_small_world_is_graded_four_ways_and_beside_its_ceiling(rig, tmp_path):
    got = rig.measure(1001, root=tmp_path, **SMALL)
    assert got["computed"] is True and got["pairs"] > 100
    assert {"null", "counts", "scorer", "projected", "ceiling", "difference", "training_labels",
            "held_out_labels", "examples"} <= set(got)
    assert got["difference"] == got["projected"] - got["null"]
    assert got["ceiling"] > got["projected"] > got["null"], got
    assert abs(got["scorer"] - got["null"]) < 0.08, "with no vector to read the scorer has the weight and the age"
    assert rig.world_line(got).startswith("world 1001: pairs")
    assert os.environ.get("NEXUS_CALIBRATION_LOG") != str(tmp_path / "calibration.jsonl"), "the settings are put back"


@pytest.mark.skipif(not LISTED, reason="the system does not list a process's open files")
def test_a_file_that_nothing_closes_is_still_counted(tmp_path):
    left = [open(tmp_path / f"left{n}", "w", encoding="utf-8") for n in range(3)]
    try:
        assert under_at_last(tmp_path, seconds=0.5) == [os.path.realpath(f.name) for f in left]
        assert held_at_last(len(left) - 1, seconds=0.5) >= len(left)
    finally:
        for f in left:
            f.close()
    assert under_at_last(tmp_path) == []


def test_a_world_closes_what_it_opened(rig, tmp_path):
    tiny = dict(claims=12, records=6, by_record=2, by_claim=6)

    def one(n: int) -> None:
        root = tmp_path / f"w{n}"
        root.mkdir()
        with cl_rank_worlds.world(root, 1010 + n, **tiny):
            pass
    one(0)
    before = held()
    for n in range(1, 6):
        one(n)
    assert under_at_last(tmp_path) == []
    assert held_at_last(before + 2) <= before + 2, (before, held())


# ---- the fit script ----------------------------------------------------------------------------------------------
def run(name: str, *args, cwd):
    return _proc.run([sys.executable, str(SCRIPTS / f"{name}.py"), *args], cwd=cwd, capture_output=True,
                     text=True, encoding="utf-8", errors="replace", timeout=300)


def digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture()
def store_file(tmp_path, monkeypatch):
    """A fitted-on store, written out and closed: the file an operator would point the script at."""
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "calibration.jsonl"))
    root = tmp_path / "store"
    root.mkdir()
    with cl_rank_worlds.world(root, 1001, **SMALL) as world:
        world.db.commit()
        candidate = components.fit_candidate(world.db)
    return root, candidate


@pytest.mark.sqlite_only(FILE_ONLY)
def test_the_fit_script_reads_the_store_read_only_and_writes_what_installs(store_file, tmp_path):
    root, candidate = store_file
    db, out = root / "kb.db", tmp_path / "candidate.json"
    before = digest(db)
    done = run("cl_fit", "--db", str(db), "--out", str(out), cwd=tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    lines = done.stdout.splitlines()
    assert lines[0].startswith("database: ") and "opened read-only" in lines[0], lines[0]
    assert "no held-out label was read" in lines[1] and lines[-1] == f"written: {out}"
    assert digest(db) == before, "the store's file changed"
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert fit.canonical(doc["scorer"]) == fit.canonical(candidate.scorer), "the bytes a fit in the process gives"
    assert fit.canonical(doc["projection"]) == fit.canonical(candidate.projection)
    assert doc["hashes"] == {"scorer": fit.artefact_hash(candidate.scorer),
                             "projection": fit.artefact_hash(candidate.projection)}
    assert doc["hashes"]["scorer"] in done.stdout and doc["hashes"]["projection"] in done.stdout
    texts = {t for name in ("north amber anchor", "anchor calibration amber") for t in [name]}
    assert not [t for t in texts if t in out.read_text(encoding="utf-8")], "no claim's text is in the file"
    again = run("cl_fit", "--db", str(db), "--out", str(out), cwd=tmp_path)
    assert again.returncode == 2 and "REFUSED" in again.stdout and "exists" in again.stdout
    again_root = tmp_path / "served-again"          # the store's file in a new folder: a vector store's client
    again_root.mkdir()                              # cannot be opened twice on one folder in one process
    shutil.copy(db, again_root / "kb.db")
    with served(again_root, base=cl_rank_worlds.cl_worlds.RIG_CLOCK_BASE + 86400.0) as live:
        for kind in ("projection", "scorer"):
            resp = live.post("/governance/components/confirm", {
                "version": doc[kind]["version"], "artefact": doc[kind], "artefact_hash": doc["hashes"][kind],
                "reason": "the file the script wrote", "confirmed": True})
            assert resp.status_code == 200 and resp.json()["installed"] is True, resp.text
        assert live.get("/governance/components").json()["in_force"]["scorer"] == doc["scorer"]["version"]


@pytest.mark.sqlite_only(FILE_ONLY)
def test_the_fit_script_refuses_by_name_and_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "calibration.jsonl"))
    out = tmp_path / "candidate.json"
    missing = run("cl_fit", "--db", str(tmp_path / "nowhere.db"), "--out", str(out), cwd=tmp_path)
    assert missing.returncode == 2 and "REFUSED" in missing.stdout and "is not a file" in missing.stdout
    root = tmp_path / "few"
    root.mkdir()
    with cl_rank_worlds.world(root, 1004, claims=24, records=10, by_record=3, by_claim=20) as world:
        world.db.commit()
    few = run("cl_fit", "--db", str(root / "kb.db"), "--out", str(out), cwd=tmp_path)
    assert few.returncode == 2 and "REFUSED: too_few_labels" in few.stdout and "under 100" in few.stdout, few.stdout
    assert not out.exists()


def test_a_run_that_is_not_the_registered_worlds_says_so(rig, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["cl_rank_rig.py", "--worlds", "1001-1002"])
    monkeypatch.setattr(rig, "measure", lambda seed: worlds([0.05])[0] | {"seed": seed})
    assert rig.main() == 0
    printed = capsys.readouterr().out
    assert printed.splitlines()[0].startswith("store: temporary fixtures made here")
    assert "NOT THE MEASUREMENT: 2 worlds" in printed and "the recorded measurement" not in printed


# ---- the record ----------------------------------------------------------------------------------------------------
def test_the_record_is_the_rules_reading_of_the_run():
    m = fit.MEASURED
    assert (m["worlds"], m["computed"], m["void"], m["margin"]) == (60, 60, False, 0.02)
    assert m["lower_bound"] == round(m["difference"] - 2 * m["standard_error"], 4) == 0.0868
    assert m["promotable"] is True and m["lower_bound"] > m["margin"]
    assert round(m["projected"] - m["null"], 4) == m["difference"], "every world computed: the mean of differences"
    assert m["projected_better_in"] + m["null_better_in"] == m["computed"]
    assert m["scorer"] == m["null"] and m["scorer_less_null"] == 0.0
    assert m["null"] < m["counts"] < m["projected"] < m["ceiling"]


def test_the_rig_says_whether_a_registered_run_matches_the_record(monkeypatch, capsys):
    rig = load("cl_rank_rig")
    summary = {k: v for k, v in fit.MEASURED.items() if k not in ("script", "date", "build")}
    monkeypatch.setattr(sys, "argv", ["cl_rank_rig.py"])
    monkeypatch.setattr(rig, "measure", lambda seed: {"seed": seed, "computed": True})
    monkeypatch.setattr(rig, "summarise", lambda worlds: dict(summary))
    monkeypatch.setattr(rig, "world_line", lambda w: f"world {w['seed']}")
    monkeypatch.setattr(rig, "summary_lines", lambda s: [])
    assert rig.main() == 0
    assert capsys.readouterr().out.splitlines()[-1] == \
        "the recorded measurement (backend/learn/fit.py, MEASURED): this run matches it"
    monkeypatch.setattr(rig, "summarise", lambda worlds: {**summary, "difference": 0.1057})
    assert rig.main() == 0
    assert "THIS RUN DOES NOT MATCH IT" in capsys.readouterr().out


@pytest.mark.parametrize("seed", sorted(RECORDED))
def test_a_recorded_world_runs_again_to_the_digit(rig, seed):
    got = rig.measure(seed)
    assert {k: (round(got[k], 4) if isinstance(got[k], float) else got[k]) for k in RECORDED[seed]} == RECORDED[seed]


# ---- beside it, deciding nothing: the held-out claims no training label names (the verifier's M9) ----------------
@pytest.mark.parametrize("seed", sorted(RECORDED_UNSEEN))
def test_an_unseen_world_runs_again_to_the_digit(rig, seed):
    got = rig.measure_unseen(seed)
    assert {k: (round(got[k], 4) if isinstance(got[k], float) else got[k])
            for k in RECORDED_UNSEEN[seed]} == RECORDED_UNSEEN[seed]


def test_the_unseen_record_is_its_rules_reading_and_decides_nothing(rig):
    u = fit.UNSEEN
    assert u["lower_bound"] == round(u["gain"] - 2 * u["standard_error"], 4) and u["lower_bound"] < fit.MEASURED["margin"]
    assert u["higher_in"] + u["null_higher_in"] <= u["computed"] <= u["worlds"] == fit.MEASURED["worlds"]
    assert u["decides"].startswith("nothing") and fit.MEASURED["promotable"] is True, "the registered verdict stands"
    rows = [{"seed": n, "held_out_claims": 10, "unseen_claims": 2, "gain": g} for n, g in enumerate((0.1, -0.1, None))]
    s = rig.summarise_unseen(rows)
    assert (s["computed"], s["gain"], s["higher_in"], s["null_higher_in"], s["share_unseen"]) == (2, 0.0, 1, 1, 0.2)
    assert "DECIDING NOTHING" in rig.unseen_summary_lines(s)[0]


def test_the_unseen_mode_says_whether_a_registered_run_matches_its_record(monkeypatch, capsys):
    rig = load("cl_rank_rig")
    summary = {k: v for k, v in fit.UNSEEN.items() if k not in ("script", "date", "build", "decides")}
    monkeypatch.setattr(sys, "argv", ["cl_rank_rig.py", "--unseen"])
    monkeypatch.setattr(rig, "measure_unseen", lambda seed: {"seed": seed})
    monkeypatch.setattr(rig, "summarise_unseen", lambda rows: dict(summary))
    monkeypatch.setattr(rig, "unseen_line", lambda r: f"world {r['seed']}")
    monkeypatch.setattr(rig, "unseen_summary_lines", lambda s: [])
    monkeypatch.setattr(rig, "measure", lambda seed: pytest.fail("the registered grading ran in --unseen"))
    assert rig.main() == 0
    assert capsys.readouterr().out.splitlines()[-1] == \
        "the recorded figures (backend/learn/fit.py, UNSEEN): this run matches them"
    monkeypatch.setattr(rig, "summarise_unseen", lambda rows: {**summary, "gain": 0.0478})
    assert rig.main() == 0
    assert "THIS RUN DOES NOT MATCH THEM" in capsys.readouterr().out


def page_problems(texts: dict, measured: dict, unseen: "dict | None" = None) -> list:
    """Each page's paragraph on the learned ranker says the run's difference, its standard error and its bound, the
    worlds it is over, and what the rig cannot show (its 16 coordinates against an instance's 768); and, beyond the
    changelog, the gain on the held-out claims no training label names, with its standard error (M9)."""
    unseen = fit.UNSEEN if unseen is None else unseen
    problems = []
    for page, head in PAGES:
        text = texts.get(page)
        if text is None:
            continue                            # a tree that does not hold the page (the public one, CLAUDE.md)
        if head not in text:
            problems.append(f"{page}: no paragraph headed {head!r}")
            continue
        paragraph = " ".join(text[text.index(head):].split("\n\n")[0].split())
        for what, value in (("the difference", f"+{measured['difference']}"),
                            ("its standard error", str(measured["standard_error"])),
                            ("the worlds", f"{measured['worlds']} worlds"),
                            ("the rig's coordinates", "16 coordinates"),
                            ("an instance's", "768")):
            if value not in paragraph:
                problems.append(f"{page}: {what} ({value}) is not in its paragraph")
        if page != "CHANGELOG.md" and f"+{measured['lower_bound']}" not in paragraph:
            problems.append(f"{page}: the bound (+{measured['lower_bound']}) is not in its paragraph")
        if page != "CHANGELOG.md":
            for what, value in (("the unseen gain", f"+{unseen['gain']}"),
                                ("the unseen standard error", str(unseen["standard_error"]))):
                if value not in paragraph:
                    problems.append(f"{page}: {what} ({value}) is not in its paragraph")
    return problems


def pages() -> dict:
    return {page: (REPO / page).read_text(encoding="utf-8") for page, _head in PAGES if tracked(page)}


def test_the_pages_say_the_recorded_figures():
    assert page_problems(pages(), fit.MEASURED) == []


def test_witness_a_page_with_another_figure_or_without_its_paragraph_is_named():
    texts = pages()
    other = {**texts, "docs/CONTRACTS.md": texts["docs/CONTRACTS.md"].replace("+0.1058", "+0.1085")}
    found = page_problems(other, fit.MEASURED)
    assert found == [f"docs/CONTRACTS.md: the difference (+{fit.MEASURED['difference']}) is not in its paragraph"]
    no_limit = {**texts, "CHANGELOG.md": texts["CHANGELOG.md"].replace("all 768", "all the")}
    found = page_problems(no_limit, fit.MEASURED)
    assert len(found) == 1 and "CHANGELOG.md: an instance's" in found[0], found
    held = [(page, head) for page, head in PAGES[:2] if page in texts]     # no CLAUDE.md in the public snapshot
    assert held and held[0][0] == "docs/CONTRACTS.md", "non-vacuity: a page every tree holds"
    for page, head in held:
        gone = {**texts, page: texts[page].replace(head, "**A ranker.**")}
        assert page_problems(gone, fit.MEASURED) == [f"{page}: no paragraph headed {head!r}"]
        hidden = {**texts, page: texts[page].replace(f"+{fit.UNSEEN['gain']}", "+0.0744")}
        assert page_problems(hidden, fit.MEASURED) == [f"{page}: the unseen gain (+{fit.UNSEEN['gain']}) is not in "
                                                       f"its paragraph"]


def test_claude_md_is_read_only_where_git_tracks_it(tmp_path, monkeypatch):
    """v1.2.0's verifier (must-fix 6) and its first delta check (M4): whether CLAUDE.md is read was decided by a file
    of that name lying in the tree, so a public checkout holding a contributor's own untracked CLAUDE.md failed these
    tests. Git decides, and git is asked: a temporary index without CLAUDE.md, the file left on disk."""
    import os
    from tests import _proc
    if not (REPO / "CLAUDE.md").is_file() or not tracked("CLAUDE.md"):
        pytest.skip("this tree neither holds nor tracks a CLAUDE.md to hide from git")
    index = tmp_path / "index"
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    for argv in (["git", "read-tree", "HEAD"], ["git", "rm", "--cached", "-q", "CLAUDE.md"]):
        done = _proc.run(argv, cwd=REPO, env=env, timeout=60, capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
        assert done.returncode == 0, (argv, done.stderr)
    monkeypatch.setenv("GIT_INDEX_FILE", str(index))
    assert not tracked("CLAUDE.md") and tracked("docs/CONTRACTS.md"), "git, asked, no longer tracks CLAUDE.md"
    held = pages()
    assert "CLAUDE.md" not in held and "docs/CONTRACTS.md" in held, sorted(held)
