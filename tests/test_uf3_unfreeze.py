"""UF-3 (W13; run/specs/UF-3.md D8 to D10): the two scripts an operator decides an unfreeze by, on the rig, before and after.

WHAT IS HELD
    D8   `unfreeze_decision.py` on an instance frozen for five days whose graph holds 300 pairs that only signals crossed, as
         the operator's holds 44,547: what the old count would add, what the count of uses adds, and what the first live
         cycle writes, which is what a live cycle then does write. Each reason to say DO NOT UNFREEZE, planted alone.
    D9   `unfreeze_after.py` after six live days: the 32 associations registered in the spec, each with its uses, and no fall
         in what is shown. A gate that counts crossings, put back, is GO BACK; a fall in claims shown or used, a rise in the
         reviews that say wrong, and a row made over too few episodes are LOOK. Too few of either is said, and is no pass; so
         is a time before that holds live days, or a time after that holds frozen ones, at whatever level.
    D10  The store's path first; not a byte of the store or its folder moved, and no copy left; refused, exit 3, while a
         process holds the store or something listens where NEXUS serves; words and exit 2 for what cannot be read.
    The runbook's section names each line it explains as the scripts print it, and each command as it runs.
WHAT IS NOT HELD
    An instance's figures: the operator runs these, and the run never does.
"""
from __future__ import annotations

import datetime
import hashlib
import os
import re
import shutil
import signal
import socket
import sqlite3
import sys
import time
from pathlib import Path

import pytest

from backend.kb.citation import CITATION_TEST_VERSION
from tests import _proc
from tests._tracked import REPO
from tests import _as_of
from tests.fixtures import cl_rig, uf_rig
from tests.test_ui1_traces import act, claim, write

# CM-2 — the days these scripts are read against were lived under 1.4.0's memory, own answers among the sources.
pytestmark = pytest.mark.memory_as_of("1.4.0")

CROSSED = 300


def _plant_crossings(db: Path) -> None:
    conn = sqlite3.connect(db)
    conn.executemany("INSERT INTO hebbian_edges (source, target, weight, fire_count, recurrence_count) VALUES (?, 'caffeine', 0.9, ?, ?)",
                     [(f"term {i}", 19 if i % 3 else 14, 5 if i % 3 else 4) for i in range(CROSSED)])
    conn.commit()
    conn.close()


def _lived(root: Path, gate=None) -> dict:
    """Five frozen days, the crossings planted, a restart, six live days: `{before, after: a copy of the store, days}`."""
    root.mkdir()
    with pytest.MonkeyPatch.context() as patched:
        patched.setenv("NEXUS_API_TOKEN", "t")
        patched.setenv("NEXUS_CALIBRATION_LOG", str(root / "cal.jsonl"))
        if gate is not None:
            patched.setattr("backend.memory.neocortex.clears", gate)
        with cl_rig.session(root) as first:
            days = [uf_rig.day(first, "frozen", patched) for _ in range(5)]
            base = time.time.base
        _plant_crossings(root / "kb.db")
        shutil.copyfile(root / "kb.db", root / "before.db")
        with cl_rig.session(root, base=base, fresh=False) as second:
            days += [uf_rig.day(second, "live", patched) for _ in range(6)]
        shutil.copyfile(root / "kb.db", root / "after.db")
    return {"root": root, "before": root / "before.db", "after": root / "after.db", "days": days, "base": base}


@pytest.fixture(scope="module")
def lived(tmp_path_factory):
    return _lived(tmp_path_factory.mktemp("uf3") / "rig")


def _run(script: str, db, *more, learning: str = "frozen", **env) -> tuple:
    folder = Path(db).parent
    scratch = folder / "scratch"
    scratch.mkdir(exist_ok=True)
    env = {**os.environ, "NEXUS_LEARNING": learning, "NEXUS_LEARNING_FROZEN_SINCE": "2026-10-01", "NEXUS_PORT": "9", "TMPDIR": str(scratch),
           "TEMP": str(scratch), "TMP": str(scratch), **env}
    before = hashlib.sha256(Path(db).read_bytes()).hexdigest() if Path(db).is_file() else None, sorted(p.name for p in folder.iterdir())
    done = _proc.run([sys.executable, str(REPO / "scripts" / f"{script}.py"), "--db", str(db), *more], cwd=REPO, env=env, capture_output=True,
                     text=True, encoding="utf-8", errors="replace", timeout=180)
    after = hashlib.sha256(Path(db).read_bytes()).hexdigest() if Path(db).is_file() else None, sorted(p.name for p in folder.iterdir())
    assert after == before and list(scratch.iterdir()) == [], "not a byte of the store or its folder moved, and no copy is left"
    first = done.stdout.splitlines()[0]
    assert str(Path(db).name) in first and "read-only" in first and "Traceback" not in done.stdout + done.stderr, (done.stdout, done.stderr)
    return done.returncode, done.stdout


def _answer(out: str) -> str:
    return out[out.index("ANSWER: "):]


# ---------------------------------------------------------------- D8, before

def test_d8_the_decision_on_an_instance_that_has_been_frozen(lived):
    code, out = _run("unfreeze_decision", lived["before"])
    assert code == 0 and _answer(out) == f"ANSWER: nothing here says not to. The procedure is in {_procedure()}\n", out
    for line in ("by your settings: frozen since 2026-10-01", "by the record: 40 turn(s) from 2023-11-14 to 2023-11-18, 40 of them marked frozen",
                 "pairs of terms in the association graph: 300", "of signals that crossed a pair: 300 (an unfreeze would have added up to so many",
                 "the most usual: 200 pair(s) at 19 crossing(s) over 5 episode(s); 100 pair(s) at 14 crossing(s) over 4 episode(s)",
                 "(7 turns that said both terms, over 3 episodes 12 hours apart): 0\n", "associations added: 0\n",
                 "THE BASELINE: the last 30 day(s) of the record, at the level not declared. unfreeze_after.py holds", "ALL: 40 record(s), 0 live and 40 frozen"):
        assert line in out, line
    judged = re.search(r"of the (\d+) record\(s\) whose use was judged", out)
    assert int(judged.group(1)) == 35, "the question that finds nothing was asked five times"
    shown = {k: sum(d.shown.get(k, 0) for d in lived["days"][:5]) for k in ("asserted", "extraction")}
    used = {k: sum(d.used.get(k, 0) for d in lived["days"][:5]) for k in shown}
    assert all(f"{k} {used[k]} of {shown[k]}" in out for k in shown), "the baseline is what the days were"
    claims = [(tier, weight) for tier, weight, relation in _rows(lived["before"], "SELECT tier, weight, relation FROM triples WHERE archived = 0")
              if relation not in ("co_activated", "recurring_query_term")]
    level = sum(claims.count(one) > 1 for one in claims)
    assert f"   {level} of {len(claims)} live claims stand level with another" in out and 0 < level < len(claims), "an association is no claim"


def test_d8_what_it_says_the_first_live_cycle_writes_is_what_one_then_writes(lived, tmp_path, monkeypatch):
    _code, out = _run("unfreeze_decision", lived["before"])
    said = re.search(r"associations added: (\d+)\n.*?another tier, claims and associations: \d+ \((\d+) up, (\d+) down\).*?relations: (\d+) event\(s\), of (\d+) turn", out, re.S)
    shutil.copyfile(lived["before"], tmp_path / "kb.db")
    monkeypatch.setenv("NEXUS_LEARNING", "live")
    with cl_rig.session(tmp_path, fresh=False, base=time.time()) as live:                       # the script reads the host's clock
        trails, laid = live.services.trails.scan_new, []
        monkeypatch.setattr(live.services.trails, "scan_new", lambda: laid.append(trails()) or laid[-1])
        cycle = live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).json()
    assert tuple(map(int, said.groups())) == (0, cycle["rebalanced"]["promoted"], cycle["rebalanced"]["demoted"], laid[0]["events"], laid[0]["records"])
    assert cycle["edges_promoted"] == 0 and cycle["rebalanced"]["promoted"] + cycle["rebalanced"]["demoted"] > 0 and laid[0]["events"] > 0, "non-vacuity"


def _rows(db, sql: str, *given) -> list:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql, given).fetchall()
    finally:
        conn.close()


def _changed(lived, tmp_path, *statements, of: str = "before") -> Path:
    db = tmp_path / "kb.db"
    shutil.copyfile(lived[of], db)
    conn = sqlite3.connect(db)
    for sql in statements:
        assert conn.execute(sql).rowcount, sql
    conn.commit()
    conn.close()
    return db


@pytest.mark.parametrize("why, statements, more, env", [
    ("learning is live already", (), (), {"learning": "live"}),
    ("there is nothing to compare with later: 21 record(s) of the window were shown a source whose use was judged, and 30 are needed", (),
     ("--days", "2.5"), {}),
    ("the baseline cannot be believed: counted a second way it differs by {'used':", (
        "UPDATE lineage_records SET injected_json = REPLACE(injected_json, '\"cited\": true', '\"cited\":true')",), (), {}),
    ("the first cycle would add 1 association(s), and on an instance that has been frozen it should add none", (
        "UPDATE hebbian_edges SET uses = 9, episodes = 4 WHERE source = 'term 7'",), (), {}),
    ("the baseline is not of frozen days alone: 5 of its 40 turn(s), over every level, are not marked frozen", (
        "UPDATE lineage_records SET learning_mode = NULL WHERE rowid IN (SELECT rowid FROM lineage_records ORDER BY ts DESC LIMIT 5)",), (), {}),
    ("your settings ask a pair for 999 episodes 12 hours apart (NEXUS_RECURRENCE_THRESHOLD, NEXUS_REFRACTORY_HOURS), which takes 499 days", (), (),
     {"NEXUS_RECURRENCE_THRESHOLD": "999"}),
], ids=["live already", "too short a baseline", "a record that is written otherwise", "a pair with uses", "turns that were live", "a gate that cannot open"])
def test_d8_each_reason_not_to_is_named_alone(lived, tmp_path, why, statements, more, env):
    code, out = _run("unfreeze_decision", _changed(lived, tmp_path, *statements), *more, **env)
    said = _answer(out).splitlines()
    assert code == 1 and said[0] == "ANSWER: DO NOT UNFREEZE" and why in said[1] and len(said) == 2, out


def test_a_gate_by_the_operators_own_settings_is_told_as_that_and_one_that_cannot_open_is_told_after_too(lived):
    """`NEXUS_RECURRENCE_THRESHOLD=999` muted consolidation before there was a freeze switch, and an `.env` may hold it still."""
    for script, db, mode, whose in (("unfreeze_decision", "before", "frozen", "; by your settings, where NEXUS ships with 3 episodes 12 hours apart"),
                                    ("unfreeze_after", "after", "live", "over 3 episodes, the less of what NEXUS ships with and your settings ask")):
        assert whose not in _run(script, lived[db], learning=mode)[1]
        code, out = _run(script, lived[db], learning=mode, NEXUS_RECURRENCE_THRESHOLD="4")
        assert whose in out and "which takes" not in out and code == 0, out
    assert "which takes" not in _run("unfreeze_decision", lived["before"], "--days", "4.5", NEXUS_RECURRENCE_THRESHOLD="12")[1], "eleven half days are no month"
    code, out = _run("unfreeze_after", lived["after"], learning="live", NEXUS_RECURRENCE_THRESHOLD="999")
    assert "   your settings ask a pair for 999 episodes 12 hours apart" in _answer(out), out


def test_d8_over_a_url_what_it_would_add_is_what_is_not_there_yet(lived, tmp_path, monkeypatch, capsys):
    """No copy is made of a hosted store. After six live days 32 pairs clear and all 32 are associations already, so a first
    cycle adds none; with one taken away it adds that one, and one that the gate for claims refuses it does not."""
    from backend.store import as_database
    from scripts import unfreeze_decision as script
    from scripts._readonly import open_read_only
    a, b = _rows(lived["after"], "SELECT subject, object FROM triples WHERE source = 'hippocampus_consolidation' ORDER BY id DESC")[0]
    gone = f"DELETE FROM triples WHERE source = 'hippocampus_consolidation' AND subject = '{a}' AND object = '{b}'"
    refused = "UPDATE hebbian_edges SET source = 'None', uses = 9, episodes = 4 WHERE source = 'term 7'"
    found = []
    for statements in ((), (gone,), (refused,)):
        conn = as_database(open_read_only(_changed(lived, tmp_path, *statements, of="after")))
        found.append((script.edges(conn)["used_enough"], script.would_add(conn)))
        conn.close()
    assert found == [(32, 0), (32, 1), (33, 0)]
    db = _changed(lived, tmp_path, gone, of="after")
    monkeypatch.setattr(script, "is_url", lambda _db: True)
    monkeypatch.setenv("NEXUS_PORT", "9")
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    assert script.main(["--db", str(db)]) == 1
    out = capsys.readouterr().out
    assert "not run: a copy is made of a SQLite store only." in out and "and are no association yet: 1\n" in out
    assert "the first cycle would add 1 association(s)" in _answer(out)


STOPPED = """
import signal, sys
from backend.kb.trails import TrailStore
from scripts import unfreeze_decision
stop = getattr(signal, sys.argv[2])
signal.signal(stop, signal.default_int_handler if sys.argv[2] == "SIGINT" else signal.SIG_DFL)    # whatever started the tests
TrailStore.scan_new = lambda self: signal.raise_signal(stop)
unfreeze_decision.first_live_cycle(sys.argv[1])
"""


@pytest.mark.parametrize("stop", ["SIGTERM", "SIGHUP", "SIGBREAK", "SIGINT"])
def test_d8_the_copy_is_gone_also_when_the_script_is_told_to_stop(lived, tmp_path, stop):
    """A stop, a terminal that is closed, and the two keys. It comes in a process of its own: one that nothing handles would
    end this one, and name no test."""
    if not hasattr(signal, stop):
        pytest.skip(f"{sys.platform} has no {stop}")
    done = _proc.run([sys.executable, "-c", STOPPED, str(lived["before"]), stop], cwd=REPO, capture_output=True, text=True, encoding="utf-8",
                     errors="replace", timeout=120, env={**os.environ, **dict.fromkeys(("TMPDIR", "TEMP", "TMP"), str(tmp_path))})
    assert done.returncode not in (0, 1) and list(tmp_path.iterdir()) == [], (done.returncode, done.stdout, done.stderr, list(tmp_path.iterdir()))


def test_d8_a_copy_that_could_not_be_deleted_is_said_with_its_place(lived, tmp_path, monkeypatch):
    import tempfile
    from scripts import unfreeze_decision as script
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(tempfile.TemporaryDirectory, "_rmtree", classmethod(lambda cls, *_a, **_k: None))
    was = [signal.getsignal(s) for s in script.STOPS]
    with pytest.raises(script.Refused, match="could not be deleted: delete it") as kept:
        script.first_live_cycle(str(lived["before"]))
    assert str(next(tmp_path.iterdir())) in str(kept.value) and [signal.getsignal(s) for s in script.STOPS] == was


# ---------------------------------------------------------------- D9, after

def test_d9_after_six_live_days_nothing_says_to_go_back(lived):
    """The effect registered before the fix: 32 associations, and the claims shown and used are what they were."""
    code, out = _run("unfreeze_after", lived["after"], learning="live")
    assert code == 0 and _answer(out).startswith("ANSWER: nothing here says to go back"), out
    assert "associations: 32, of which 0 without the 7 uses over 3 episodes that the gate asks" in out
    assert out.count(" use(s) over ") == 20 and "…and 12 more" in out
    (asked,), = _rows(lived["after"], "SELECT COUNT(*) FROM triples WHERE source = 'procedural_promotion'")
    assert f"words of questions asked often: {asked}\n" in out and asked > 0
    live = lived["days"][5:]
    after = out[out.index("   AFTER: "):out.index("3. WHAT LEARNING WROTE")]
    assert "AFTER: 48 record(s), 48 live and 0 frozen" in after and "BEFORE: 40 record(s), 0 live and 40 frozen" in out
    for of in ("asserted", "external", "extraction"):
        assert f"{of} {sum(d.used.get(of, 0) for d in live)} of {sum(d.shown.get(of, 0) for d in live)}" in after
    assert f"consolidation 0 of {sum(d.shown['consolidation'] for d in live)}" in after
    assert "Too few reviews to compare: 0 before and 0 after say right or wrong, and 10 are needed on each side" in out


def test_witness_a_gate_that_counts_crossings_is_go_back(tmp_path):
    """The defect put back: the 300 planted pairs, and hundreds that the turns only crossed, become associations."""
    old = _lived(tmp_path / "old", gate=lambda edge, uses, episodes: edge.fire_count >= uses and edge.recurrence_count >= episodes)
    code, out = _run("unfreeze_after", old["after"], learning="live")
    said = _answer(out)
    without = int(re.search(r"associations: \d+, of which (\d+) without the 7 uses", out).group(1))
    unused = int(re.search(r"- (\d+) association\(s\) were made of pairs nobody used 7 times", said).group(1))
    assert code == 1 and said.startswith("ANSWER: GO BACK") and without >= unused > CROSSED and "set NEXUS_LEARNING=frozen in .env" in said, out


OF_THE_LAST = ("(SELECT e.rowid FROM hebbian_edges e JOIN triples t ON t.subject = e.source AND t.object = e.target "
               "WHERE t.source = 'hippocampus_consolidation' ORDER BY t.id DESC LIMIT 1)")


def test_d9_what_learning_wrote_is_said_to_be_since_the_moment_it_is_counted_from(lived):
    """Counted from a moment that was named, and headed as since the last frozen turn, 32 rows were none."""
    code, out = _run("unfreeze_after", lived["after"], learning="live")
    assert code == 0 and "\n3. WHAT LEARNING WROTE SINCE THE LAST FROZEN TURN\n   associations: 32," in out, out
    made = _rows(lived["after"], "SELECT MAX(created_at) FROM triples WHERE source = 'hippocampus_consolidation'")[0][0]
    late = datetime.datetime.fromtimestamp(made + 60, datetime.timezone.utc).isoformat()
    code, out = _run("unfreeze_after", lived["after"], "--since", late, learning="live")
    assert code == 0 and "\n3. WHAT LEARNING WROTE SINCE THE MOMENT YOU NAMED\n   associations: 0," in out and "LAST FROZEN TURN" not in out, out


def test_d9_how_many_have_not_what_the_settings_ask_today_is_all_of_them(lived, tmp_path):
    """One of two episodes, and 31 of six, at a setting of five and of seven: the first is among them each time."""
    db = _changed(lived, tmp_path, "UPDATE hebbian_edges SET episodes = 2 WHERE rowid = " + OF_THE_LAST, of="after")
    for asked, short in (("5", 1), ("7", 32)):
        out = _run("unfreeze_after", db, learning="live", NEXUS_RECURRENCE_THRESHOLD=asked)[1]
        assert f"; {short} of them have not the {asked} episodes that your settings ask today: a row may be older than a setting" in out, out
    assert "have not the" not in _run("unfreeze_after", db, learning="live")[1]


def test_d9_a_pair_used_over_too_few_episodes_is_for_a_person_to_explain(lived, tmp_path):
    """Seven uses in one afternoon make an association where the setting asked for one episode then, and a row does not say what
    was asked. Whoever set it knows."""
    db = _changed(lived, tmp_path, "UPDATE hebbian_edges SET episodes = 2 WHERE rowid = " + OF_THE_LAST, of="after")
    code, out = _run("unfreeze_after", db, learning="live")
    said = _answer(out).splitlines()
    assert code == 1 and said[0] == "ANSWER: LOOK before you go on" and "of which 1 without the 7 uses over 3 episodes that the gate asks" in out, out
    assert said[1].startswith("   - 1 association(s) were made of pairs used over fewer than 3 episodes: right only if NEXUS_RECURRENCE_THRESHOLD was "
                              "lower then. If it never was, something other than the count of uses is letting them through: go back"), out
    code, out = _run("unfreeze_after", db, learning="live", NEXUS_RECURRENCE_THRESHOLD="2")
    assert code == 0 and "used over fewer than" not in out, "and where it is lower now, that is what it was"


@pytest.mark.parametrize("statement, why", [
    ("INSERT INTO triples (subject, relation, object, weight, tier, granularity, source, fire_count, created_at, last_fired) SELECT 'a crane', "
     "'co_activated', 'a pump', 0.5, 1, 'session', 'hippocampus_consolidation', 0, MAX(ts) + 1, MAX(ts) + 1 FROM lineage_records WHERE learning_mode = 'frozen'",
     "1 association(s) were made of pairs nobody used 7 times"),
    ("UPDATE hebbian_edges SET uses = 6 WHERE rowid = " + OF_THE_LAST, "1 association(s) were made of pairs nobody used 7 times"),
    ("UPDATE lineage_records SET injected_json = REPLACE(injected_json, '\"cited\": true', '\"cited\":true') WHERE learning_mode IS NULL",
     "the ledger of the time after cannot be believed: counted a second way it differs by {'used':"),
    ("UPDATE lineage_records SET injected_json = REPLACE(injected_json, '\"cited\": true', '\"cited\":true') WHERE learning_mode = 'frozen'",
     "the ledger of the time before cannot be believed: counted a second way it differs by {'used':"),
], ids=["made by the first cycle, before anybody asked", "one use too few", "a ledger after", "a ledger before"])
def test_d9_each_reason_to_go_back_is_named_alone(lived, tmp_path, statement, why):
    code, out = _run("unfreeze_after", _changed(lived, tmp_path, statement, of="after"), learning="live")
    said = [line for line in _answer(out).splitlines() if line.startswith("   - ")]
    assert code == 1 and _answer(out).startswith("ANSWER: GO BACK\n") and len(said) == 1 and why in said[0], out


def test_d9_a_pair_whose_edge_has_an_older_spelling_is_the_associations_own(lived, tmp_path):
    """The store tidies a term's spaces when it writes a row, and an edge made from an older row keeps them."""
    a, b = _rows(lived["after"], "SELECT subject, object FROM triples WHERE source = 'hippocampus_consolidation' AND subject LIKE '% %' ORDER BY id")[0]
    db = _changed(lived, tmp_path, f"UPDATE hebbian_edges SET source = REPLACE(source, ' ', '  ') WHERE source = '{a}' AND target = '{b}'", of="after")
    code, out = _run("unfreeze_after", db, learning="live")
    assert code == 0 and "associations: 32, of which 0 without" in out


def test_d9_the_words_of_an_association_are_not_told_where_the_store_holds_several_levels(lived, tmp_path):
    """Nothing says at which level a pair was said, and the console shows no such graph at all."""
    db = _changed(lived, tmp_path, "UPDATE lineage_records SET classification = 'SECRET' WHERE learning_mode IS NULL AND rowid % 2 = 0", of="after")
    code, out = _run("unfreeze_after", db, "--classification", "not declared", learning="live")
    assert code == 0 and "associations: 32, of which 0 without" in out and " use(s) over " not in out
    assert "3. WHAT LEARNING WROTE SINCE THE LAST FROZEN TURN, over every level" in out and "not listed: this store holds turns at several levels" in out


@pytest.fixture()
def two_sides(tmp_path):
    """Records written by hand: `(claims shown, claims used, reviews that say wrong)` for the frozen time and the live time, 32
    turns each, ten of them reviewed; and beside those as many more turns, each `(claims, associations)` shown, none used."""
    def made(before: tuple, after: tuple, turns: int = 32, beside: tuple = ((), ())) -> Path:
        with cl_rig.session(tmp_path) as live:
            ids = [claim(live, f"yard {n}") for n in range(10)]
            near = [claim(live, f"near {n}", source="hippocampus_consolidation", relation="co_activated", obj=f"far {n}") for n in range(5)]
            live.services.store.conn.execute("UPDATE triples SET created_at = 1 WHERE source = 'hippocampus_consolidation'")
            live.services.store.conn.commit()
            for (shown, used, wrong, *more), others, frozen in ((before, beside[0], True), (after, beside[1], False)):
                mode, put = "frozen" if frozen else None, near[:more[0]] if more else []
                for n in range(turns):
                    record = write(live, claims=[*((i, 0.5, at < used) for at, i in enumerate(ids[:shown])), *((i, 0.5, False) for i in put)],
                                   citation_test=CITATION_TEST_VERSION, learning_mode=mode)
                    time.time.base += 600.0
                    if 5 <= n < 15 and shown:
                        verdict = ("wrong", "contradicting") if n < 5 + wrong else ("right", "confirming")
                        act(live, record, decision=verdict[0], direction=verdict[1])
                    if others:
                        write(live, claims=[*((i, 0.5, False) for i in ids[:others[0]]), *((i, 0.5, False) for i in near[:others[1]])],
                              citation_test=CITATION_TEST_VERSION, learning_mode=mode)
                        time.time.base += 600.0
            live.services.lineage.conn.commit()
        shutil.copyfile(tmp_path / "kb.db", tmp_path / "copy.db")
        return tmp_path / "copy.db"
    return made


@pytest.mark.parametrize("before, after, beside, says", [
    ((10, 5, 2), (10, 5, 2), ((0, 0), (0, 4)), []),
    ((10, 5, 2), (10, 5, 2), ((10, 0), (0, 0)), ["claims shown fell from 10.00 a turn to 5.00"]),
    ((10, 5, 2), (5, 5, 2, 5), ((), ()), ["claims shown fell from 10.00 a turn to 5.00"]),
    ((10, 5, 2), (0, 0, 0), ((), ()), ["claims shown fell from 10.00 a turn to 0.00", "claims used fell from 5.00 a turn to 0.00"]),
], ids=["turns that found nothing now find associations", "half the turns find nothing now", "associations stand where claims stood", "no turn finds a claim"])
def test_d9_a_turn_that_finds_no_claim_is_a_turn_all_the_same(two_sides, before, after, beside, says):
    code, out = _run("unfreeze_after", two_sides(before, after, beside=beside), learning="live")
    said = [line.removeprefix("   - ") for line in _answer(out).splitlines() if line.startswith("   - ")]
    assert said == says and code == (1 if says else 0), out


@pytest.mark.parametrize("before, after, says", [
    ((10, 5, 2), (10, 5, 2), []),
    ((10, 5, 2), (8, 5, 2), []),
    ((10, 5, 2), (7, 5, 2), ["claims shown fell from 10.00 a turn to 7.00"]),
    ((10, 5, 2), (10, 3, 2), ["claims used fell from 5.00 a turn to 3.00"]),
    ((10, 5, 2), (10, 5, 6), ["reviews that say wrong rose from 2 of 10 to 6 of 10"]),
], ids=["the same", "a fifth less is not more than a fifth", "fewer shown", "fewer used", "more wrong"])
def test_d9_a_fall_or_a_rise_is_for_a_person_to_explain(two_sides, before, after, says):
    code, out = _run("unfreeze_after", two_sides(before, after), learning="live")
    said = _answer(out).splitlines()
    assert said[0] == ("ANSWER: LOOK before you go on" if says else f"ANSWER: nothing here says to go back. The procedure is in {_procedure()}")
    assert [line.removeprefix("   - ") for line in said[1:]] == says and code == (1 if says else 0), out


def _procedure() -> str:
    from scripts._unfreeze import PROCEDURE
    return PROCEDURE


def test_d9_too_few_turns_are_said_and_not_passed_over(two_sides):
    code, out = _run("unfreeze_after", two_sides((10, 5, 2), (2, 1, 2), turns=20), learning="live")
    assert code == 0 and ("Too few to compare what was shown and used: the time before has 20 turn(s) whose sources were judged and the time after has "
                          "20 turn(s), and 30 are needed on each side") in out


def _in_turn(tmp_path, spec: str, hours: float = 1.0) -> Path:
    """A store whose record was written frozen and live by turns, `F40 L35`: ten claims a turn, five of them used, but one
    used in a lower-case part. `L12@SECRET` are turns at that level."""
    with cl_rig.session(tmp_path) as live:
        ids = [claim(live, f"yard {n}") for n in range(10)]
        for part, _, level in (part.partition("@") for part in spec.split()):
            for _n in range(int(part[1:])):
                write(live, claims=[(i, 0.5, at < (5 if part[0].isupper() else 1)) for at, i in enumerate(ids)], citation_test=CITATION_TEST_VERSION,
                      learning_mode="frozen" if part[0] in "Ff" else None, **({"classification": level} if level else {}))
                time.time.base += 3600.0 * hours
        live.services.lineage.conn.commit()
    shutil.copyfile(tmp_path / "kb.db", tmp_path / "copy.db")
    return tmp_path / "copy.db"


@pytest.mark.parametrize("spec, hours, before, after, says", [
    ("F40 L35", 1, 40, 35, []),
    ("F32 L33 F3", 1, 32, 33, ["when it was frozen again"]),
    ("F31 l32 F33 L34", 1, 96, 34, ["The time before is not of frozen days alone: 32 of its 96 turn(s), over every level, were live"]),
    ("f40 F32 L32", 23, 32, 32, []),
    ("L9 F31 L32", 1, 40, 32, ["The time before is not of frozen days alone: 9 of its 40 turn(s), over every level, were live"]),
], ids=["once", "and then frozen again", "the last of two", "a baseline of thirty days", "live before the freeze"])
def test_d9_the_unfreeze_is_the_last_one_and_the_time_before_is_the_baselines(tmp_path, spec, hours, before, after, says):
    """What was used before is told by the 30 days up to the last frozen turn, as the decision told it."""
    code, out = _run("unfreeze_after", _in_turn(tmp_path, spec, hours), learning="live")
    told = [int(n) for n in re.findall(r"(?:BEFORE|AFTER): (\d+) record\(s\)", out)]
    assert told == [before, after] and code == 0 and all(word in out for word in says), out
    assert ("not of frozen days alone" in out) == any("not of frozen days alone" in word for word in says), out
    if "f40" in spec:
        assert "used 5.00 before and 5.00 after" in out, "the older days, of one use a turn, are not in it"


def test_what_learning_did_at_another_level_is_in_the_baseline_too(tmp_path):
    """Learning is not of one level: what a live turn at SECRET moved, a turn at OFFICIAL finds."""
    db = _in_turn(tmp_path, "F20@OFFICIAL L12@SECRET F20@OFFICIAL L31@OFFICIAL")
    code, out = _run("unfreeze_after", db, "--classification", "OFFICIAL", learning="live")
    assert code == 0 and "The time before is not of frozen days alone: 12 of its 52 turn(s), over every level, were live" in out, out
    conn = sqlite3.connect(db)
    conn.execute("DELETE FROM lineage_records WHERE rowid > 52")
    conn.commit()
    conn.close()
    code, out = _run("unfreeze_decision", db, "--classification", "OFFICIAL")
    assert code == 1 and "the baseline is not of frozen days alone: 12 of its 52 turn(s), over every level, are not marked frozen" in _answer(out), out


def test_d9_a_moment_that_is_named_does_not_hide_the_days_that_were_frozen_after_it(tmp_path):
    """Ten live days of few uses, then sixty frozen ones of many: together they look like no fall."""
    db = _in_turn(tmp_path, "F31 l10 F60 L30 F4")
    first = datetime.datetime.fromtimestamp(_rows(db, "SELECT MIN(ts) FROM lineage_records WHERE learning_mode IS NULL")[0][0], datetime.timezone.utc)
    code, out = _run("unfreeze_after", db, "--since", first.isoformat(), learning="live")
    assert "AFTER: 100 record(s), 40 live and 60 frozen" in out, "and not the four frozen turns at the end"
    assert "The time after is not of live days alone: 60 of its 100 turn(s), over every level, were frozen" in _answer(out), out
    assert code == 0 and "--since" not in _answer(out), "which is what named it"
    assert "not of live days alone" not in _run("unfreeze_after", db, learning="live")[1]


@pytest.mark.parametrize("asked, short", [("7", 32), ("999", 32), ("4", 0), ("2", 0)])
def test_d9_an_association_made_before_the_setting_was_raised_is_not_a_reason_to_go_back(lived, asked, short):
    """All 32 were made at three episodes, and their pairs stand at six now. A row does not say what was asked when it was made."""
    code, out = _run("unfreeze_after", lived["after"], learning="live", NEXUS_RECURRENCE_THRESHOLD=asked)
    assert code == 0 and "GO BACK" not in out, out
    assert (f"{short} of them have not the {asked} episodes that your settings ask today: a row may be older than a setting" in out) == bool(short), out


def test_d9_an_instance_that_passed_the_decision_has_a_time_before_to_compare_with(tmp_path):
    """34 turns in 29 days are baseline enough for the one script, so they are for the other, a week later."""
    db = _in_turn(tmp_path, "F34", 29 * 24 / 34)
    assert _run("unfreeze_decision", db)[0] == 0
    shutil.rmtree(tmp_path / "scratch")
    code, out = _run("unfreeze_after", _in_turn_more(tmp_path, 34, 7 * 24 / 34), learning="live")
    assert code == 0 and "Too few to compare what was shown" not in out, out


def _in_turn_more(tmp_path, n: int, hours: float) -> Path:
    base, = _rows(tmp_path / "copy.db", "SELECT MAX(ts) FROM lineage_records")[0]
    with cl_rig.session(tmp_path, fresh=False, base=base + 3600.0) as live:
        ids = [t.id for t in live.services.store.all() if t.subject.startswith("yard ")]
        for _n in range(n):
            write(live, claims=[(i, 0.5, at < 5) for at, i in enumerate(ids)], citation_test=CITATION_TEST_VERSION)
            time.time.base += 3600.0 * hours
        live.services.lineage.conn.commit()
    shutil.copyfile(tmp_path / "kb.db", tmp_path / "copy.db")
    return tmp_path / "copy.db"


def test_d9_a_store_this_version_never_opened_is_told_as_that(lived, tmp_path):
    db = _changed(lived, tmp_path, of="after")
    conn = sqlite3.connect(db)
    for column in ("uses", "episodes", "first_used_at", "last_episode_at"):
        conn.execute(f"ALTER TABLE hebbian_edges DROP COLUMN {column}")
    conn.commit()
    conn.close()
    code, out = _run("unfreeze_after", db, learning="live")
    assert code == 2 and "this version has not opened this store yet, so no use was ever counted in it" in out


def test_d9_a_record_with_no_unfreeze_in_it_is_told_as_that(lived):
    code, out = _run("unfreeze_after", lived["before"])
    assert code == 2 and "the record holds no unfreeze: no turn in it was live after a frozen one" in out
    code, out = _run("unfreeze_after", lived["before"], "--since", "2023-11-16T00:00:00+00:00")
    assert code == 0 and "2023-11-16 00:00 UTC, as you named it" in out
    assert _run("unfreeze_after", lived["before"], "--since", "2023-11-16")[0] == 2


# ---------------------------------------------------------------- D10, neither runs while NEXUS serves

@pytest.mark.parametrize("script", ["unfreeze_decision", "unfreeze_after"])
def test_d10_neither_runs_while_a_process_holds_the_store_or_something_serves(tmp_path, script):
    with cl_rig.session(tmp_path) as live:
        live.services.lineage.conn.commit()
        code, out = _run(script, tmp_path / "kb.db")
        assert code == 3 and f"this store is in use by process {os.getpid()} (services, since " in out and "Stop it first" in out
    shutil.copyfile(tmp_path / "kb.db", tmp_path / "copy.db")
    with socket.socket() as listening:
        listening.bind(("127.0.0.1", 0))
        listening.listen()
        code, out = _run(script, tmp_path / "copy.db", NEXUS_PORT=str(listening.getsockname()[1]))
        assert code == 3 and "something is listening on 127.0.0.1:" in out
    assert _run(script, tmp_path / "none.db")[0] == 2 == _run(script, tmp_path)[0]


def test_d10_asking_who_holds_a_store_takes_nothing_and_writes_nothing(tmp_path):
    from backend import store_lock
    db = tmp_path / "kb.db"
    db.write_bytes(b"")
    assert store_lock.held_now(db) is None and [p.name for p in tmp_path.iterdir()] == ["kb.db"], "no lock file is made"
    held = store_lock.acquire(db, mode="console")
    text = store_lock.lock_path(db).read_bytes()
    try:
        assert store_lock.held_now(db)["mode"] == "console" and store_lock.held_here(db) == 1
        assert store_lock.held_now(db)["pid"] == os.getpid() and store_lock.lock_path(db).read_bytes() == text
    finally:
        held.release()
    released = store_lock.lock_path(db).read_bytes()
    assert store_lock.held_now(db) is None and store_lock.lock_path(db).read_bytes() == released
    again = store_lock.acquire(db, mode="console")                          # and it is free for whoever comes next
    again.release()


def test_d10_a_lock_that_may_not_be_opened_is_not_nobody(tmp_path, monkeypatch):
    """Another account's process can hold the store, and its lock file be closed to whoever asks."""
    from backend import store_lock
    from scripts import _unfreeze
    db = tmp_path / "kb.db"
    db.write_bytes(b"")
    held = store_lock.acquire(db, mode="console")
    held.release()
    real = os.open

    def closed(path, *more, **kw):
        if str(path) == str(store_lock.lock_path(db)):
            raise PermissionError(13, "Permission denied", str(path))
        return real(path, *more, **kw)
    monkeypatch.setattr(store_lock.os, "open", closed)
    with pytest.raises(PermissionError):
        store_lock.held_now(db)
    monkeypatch.setenv("NEXUS_PORT", "9")
    with pytest.raises(_unfreeze.Refused, match=r"whether a process holds this store could not be asked \(Permission denied\)") as refused:
        _unfreeze.not_while_serving(str(db))
    assert refused.value.code == 2


def test_d10_a_store_that_a_crash_left_in_the_middle_of_a_write_is_told_as_that(lived, tmp_path):
    """The pages of a transaction that is still open, and its journal, copied as a crash would leave them."""
    db = _changed(lived, tmp_path, of="before")
    conn = sqlite3.connect(db, isolation_level=None)
    conn.execute("PRAGMA cache_size = 1")
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("UPDATE triples SET weight = weight / 2")
    conn.execute("UPDATE hebbian_edges SET weight = weight / 2")
    crashed = tmp_path / "crashed"
    crashed.mkdir()
    for beside in ("kb.db", "kb.db-journal"):
        shutil.copyfile(tmp_path / beside, crashed / beside)
    conn.execute("ROLLBACK")
    conn.close()
    for script in ("unfreeze_decision", "unfreeze_after"):
        code, out = _run(script, crashed / "kb.db")
        assert code == 2 and "a crash left a write to finish beside the store, and this only reads: start NEXUS once" in out, out


# ---------------------------------------------------------------- the procedure

def test_the_runbook_explains_the_lines_the_scripts_print(lived):
    page = (REPO / "docs" / "OPERATOR_RUNBOOK.md").read_text(encoding="utf-8")
    section = page[page.index("## The unfreeze decision"):]
    section = section[:section.index("\n## ", 5)]
    shipped = dict.fromkeys(_as_of.AS_OF["1.4.0"], "")                      # as an operator reads them, at what ships (CM-2)
    printed = " ".join((_run("unfreeze_decision", lived["before"], **shipped)[1] + _run("unfreeze_after", lived["after"], learning="live", **shipped)[1]).split())
    named = [" ".join(m.split()) for m in re.findall(r"^- \*\*(.+?)\*\*", section, re.M | re.S)]
    assert len(named) >= 12 and [n for n in named if n not in printed] == []
    commands = re.findall(r"^    python scripts/(\w+)\.py", section, re.M)
    assert {"unfreeze_decision", "unfreeze_after", "backup", "archive_consolidation"} <= set(commands)
    assert all((REPO / "scripts" / f"{c}.py").is_file() for c in commands)
    for word in ("DO NOT UNFREEZE", "GO BACK", "LOOK", "NEXUS_LEARNING=frozen", "NEXUS_LEARNING=live"):
        assert word in section, word


@pytest.mark.parametrize("hours, enough", [(None, 0), ("2", 1)], ids=["its own twelve hours", "a window of two"])
def test_an_episode_is_as_long_as_the_setting_says(tmp_path, monkeypatch, hours, enough):
    """Seven uses three hours apart: two episodes by the default, seven by `NEXUS_REFRACTORY_HOURS=2`, which the count reads."""
    from scripts import _unfreeze
    if hours is not None:
        monkeypatch.setenv("NEXUS_REFRACTORY_HOURS", hours)
    with cl_rig.session(tmp_path) as live:
        one = claim(live, "hobbern yard")
        for n in range(7):
            record = write(live, claims=[(one, 0.5, True)])
            live.services.lineage.conn.execute("UPDATE lineage_records SET ts = ? WHERE lineage_id = ?", (1e9 + n * 3 * 3600.0, record.lineage_id))
        assert _unfreeze.used_by_the_record(live.services.lineage.conn) == {"claims": 1, "enough": enough}
