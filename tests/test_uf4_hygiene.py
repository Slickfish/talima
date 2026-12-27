"""UF-4 (run/specs/UF-4.md) — `scripts/store_hygiene_report.py`: what the store holds that it should not.

WHAT IS HELD HERE
    H1  On a store that turns through `POST /chat` made, each class holds its members and none of the near misses beside them:
        a claim read out of a server's error; one known only from the instance's own answers, beside one a person confirmed,
        one a person said and one an outside source has; associations by what they say and not by who wrote them. The ids are
        written down as they are made, not read back by the report's own selectors.
    H2  What it cannot tell is told, with its count: a claim that names no turn, one whose turn was disposed of, an error from
        before the links, a source this version does not know. A class it can tell a part of is "at least"; one it can tell
        nothing of is "cannot be told", and never a zero.
    H3  What a sealed record used is counted as exempt, and what `archive_pregate.py` would do is that script's own plan, in
        all and for each class.
    H4  It writes nothing: the store's bytes are the same after. No claim's words are printed. A path it cannot read is
        refused in words, with exit 2.

WHAT IS NOT HELD HERE
    That any such row is false, or should go. That the text hashed for class 1 is the provider's: tests/test_server_error_claims.py.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys

import pytest

from backend.kb.tiered_store import Granularity
from backend.store import as_database
from scripts import archive_pregate, store_hygiene_report as shr
from tests import _as_of
from tests import _proc
from tests._tracked import REPO
from tests.test_server_error_claims import READ_OUT, before  # noqa: F401 — the store as turns before 1.3.0 left it

ACTOR = {"id": "tester", "role": "tester", "source": "human"}
OWN = ("own", "echo", "error", "from both", "in two units", "from a person's", "disposed", "old claim")
ASSOCIATIONS = ("association", "old association", "term", "association by another name")


def saying(subject, relation, object, message, answer="It is so.") -> dict:  # noqa: A002
    """A turn whose question no claim here answers, unless it is given one that does: each asks in words of its own, since a
    word asked often enough becomes a row too."""
    return {"claim": {"subject": subject, "relation": relation, "object": object, "confidence": 0.9}, "message": message, "answer": answer}


@pytest.fixture
def planted(before, monkeypatch):  # noqa: F811
    """The store, and the ids as each row was made, by turns that were given what 1.4.0 gave: own answers among it."""
    for name, value in _as_of.rollbacks("1.4.0").items():
        monkeypatch.setenv(name, value)
    live, made = before.live, {}

    def newest() -> int:
        return live.services.store.conn.execute("SELECT MAX(id) AS id FROM triples").fetchone()["id"]

    def turn(name, *, claim, message, answer, status=200, **more):
        was = newest()
        record = before(*((status,) if status != 200 else (200, {"message": {"content": answer}})), claim=claim, message=message, **more)
        assert newest() > was or name in made, f"{name}: this turn gave no claim"
        made.setdefault(name, newest())
        made[f"{name}'s {'later ' if name + chr(39) + 's record' in made else ''}record"] = record

    def add(name, **row):
        made[name] = live.services.store.add(**{"weight": 0.5, "tier": 2, "granularity": Granularity.TURN, **row})

    live.services.store.archive_ids(list(range(1, live.seeded + 1)), reason="the rig's own rows: what is archived is not counted")
    # Class 2, and the answer whose only source it is: that answer's own claim is an echo.
    turn("own", **saying("zebrafish", "regenerate", "heart tissue", "quorl?"))
    turn("echo", **saying("cardiomyocytes", "divide_in", "zebrafish", "what do zebrafish regenerate?", "Zebrafish regenerate heart tissue."))
    # Class 1, and class 2 as well: nobody else has said it. Another is archived already.
    turn("error", status=404, claim=READ_OUT, message="brint?", answer="")
    turn("archived error", status=500, claim={**READ_OUT, "relation": "failed_in"}, message="skarn?", answer="")
    live.services.store.archive_ids([made["archived error"]], reason="a test")
    # Near misses: a person confirmed the one, said the other in another case and before it was archived, and an outside
    # source has the third.
    turn("confirmed", **saying("axolotl", "regrows", "limbs", "dasp?"))
    assert live.client.post("/outcome/confirm", headers=live.bearer, json={
        "event_type": "qc", "decision": "pass", "direction": "confirming", "magnitude": 0.0, "confirmed": True,
        "references": {"belief_ids": [made["confirmed"]]}}).status_code == 200
    turn("said too", **saying("newt", "regrows", "eye lens", "flemm?"))
    add("a person's", subject="Newt", relation="regrows", object="Eye  lens", source="human_assertion")
    live.services.store.archive_ids([made["a person's"]], reason="a test")
    turn("outside too", **saying("gecko", "sheds", "tails", "vorn?"))
    add("an outside source's", subject="Gecko", relation="sheds", object="tails", source="wikidata")
    # Answers given what a person said, alone and beside what the instance made: their claims are the instance's own word, and
    # no echo of itself. Nor is one that an answer with no source gave as well, in another unit.
    add("another person's", subject="marmot", relation="sleeps_in", object="burrows", source="human_assertion")
    turn("from a person's", **saying("burrows", "stay_above", "freezing", "marmot?", answer="A marmot sleeps in burrows."))
    turn("from both", **saying("marmots", "outlive", "fish", "marmot or zebrafish?", answer="A marmot sleeps in burrows."))
    turn("in two units", **saying("tissue", "heals_in", "weeks", "zebrafish regenerate?", "Zebrafish regenerate heart tissue."))
    turn("in two units", **saying("tissue", "heals_in", "weeks", "plim?"), work_unit="case-7")
    # A turn that is disposed of below, once it is sealed.
    turn("disposed", **saying("olm", "lives_in", "karst caves", "wuzzle?"))
    # Class 3, by what a row says and not by who wrote it; the gate refuses the second, and a sealed record used it.
    add("association", subject="heart", relation="co_activated", object="tissue", source="hippocampus_consolidation")
    monkeypatch.setenv("NEXUS_INGEST_GATE", "off")
    add("old association", subject="tell", relation="co_activated", object="know", source="hippocampus_consolidation")
    add("old claim", subject="hemoglobin", relation="carries_oxygen_to", object="None", source="extraction")
    monkeypatch.delenv("NEXUS_INGEST_GATE")
    add("term", subject="user", relation="recurring_query_term", object="zebrafish", source="procedural_promotion")
    add("association by another name", subject="weeks", relation="co_activated", object="healing", source="extraction")
    add("no association", subject="sleep", relation="precedes", object="recovery", source="hippocampus_consolidation")
    add("not known", subject="a heron", relation="eats", object="frogs", source="somewhere_else")
    made["used it"] = live.services.lineage.record_turn(
        query="q", injected=[{"belief_id": made["old association"], "tier_at_injection": 2, "weight_at_injection": 0.5, "cited": True}],
        contradictions=[], model_id="m", response_text="a", prompt_prefix="P", context={"render": "narrow", "hash": "0" * 64}).lineage_id
    assert live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).status_code == 200
    live.services.lineage.tombstone(made["disposed's record"], chain=live.services.archive_chain, actor=ACTOR, reason="asked to")
    return before, made


def without(planted, *statements) -> dict:
    """The report on a copy of the store on which these statements were run; `{a name}` is what was made under it."""
    before, made = planted  # noqa: F811
    copy = before.path.with_name("copy.db")
    copy.unlink(missing_ok=True)
    source, target = sqlite3.connect(before.path), sqlite3.connect(copy)
    source.backup(target)
    for statement in statements:
        target.execute(statement.format_map(made))
    target.commit(); target.close(); source.close()
    conn = as_database(shr.open_read_only(copy))
    try:
        return shr.report(conn)
    finally:
        conn.close()


SQLITE = "the script reads the SQLite file that the turns wrote; a database's URL is read by test_w3b_secrets' recipes"


@pytest.mark.sqlite_only(SQLITE)
def test_h1_each_class_holds_its_members_and_none_of_the_rows_beside_them(planted):
    before, made = planted  # noqa: F811
    was = without(planted)
    classes = {name: set(said["ids"]) for name, said in was["classes"].items()}
    names = {one: name for name, one in made.items()}
    assert classes[shr.ERROR] == {made["error"]}, "and not the archived one"
    assert classes[shr.OWN_WORD] == {made[name] for name in OWN}, {names.get(i, i) for i in classes[shr.OWN_WORD] ^ {made[name] for name in OWN}}
    assert classes[shr.ASSOCIATION] == {made[name] for name in ASSOCIATIONS}
    assert was["own_word_in_class_1"] == 1 and was["by_relation"] == {"co_activated": 3, "recurring_query_term": 1}
    assert was["own_word_from_own_sources"] == 1, "the echo's: every turn that gave it, and every source each was given"
    # How many turns were given one, by hand from the records: a turn given two of a class is one turn.
    given = {lid: {item["belief_id"] for item in before.live.services.lineage.get(lid).injected} for name, lid in made.items() if "record" in name}
    given[made["used it"]] = {made["old association"]}
    of = {shr.ERROR: {made["error"]}, shr.OWN_WORD: {made[name] for name in OWN}, shr.ASSOCIATION: {made[name] for name in ASSOCIATIONS}}
    turns = {lid: ids for lid, ids in given.items() if ids}
    assert was["turns_given_a_source"] == len(turns) == 5
    assert {name: said["given_in"] for name, said in was["classes"].items()} == {name: sum(bool(ids & members) for ids in turns.values()) for name, members in of.items()}
    assert any(len(ids & of[shr.OWN_WORD]) > 1 for ids in turns.values()), "non-vacuity: one turn was given two of them"


@pytest.mark.sqlite_only(SQLITE)
def test_h2_what_it_cannot_tell_is_told_and_is_never_a_zero(planted):
    _before, made = planted
    was = without(planted)
    assert was["cannot_tell"] == {"names_no_turn": 1, "names_no_turn_and_holds_an_errors_words": 0, "error_records_older_than_the_links": 0,
                                  "its_turn_was_disposed_of": 1, "its_turn_has_no_record": 0, "a_source_not_known_here": 1}
    said = shr.lines(was)
    assert any(line.startswith("   cannot tell: 1 live claim(s) read out of answers name no turn; 0 of them hold an error's own words") for line in said), said
    assert "   cannot tell: 1 name a turn whose record was disposed of, and the hash of its reply with it" in said
    assert "of a source this version does not know, and so in no class by it: 1" in said
    assert "   cannot tell: whether a person has said the same in other words, or in a question: what was asked is not looked at" in said
    assert all(any(line.startswith("   cannot tell: ") for line in said[said.index(head):]) for head in said if head[:2] in ("1.", "2.", "3."))
    assert "1. READ OUT OF AN ERROR OF THE MODEL'S SERVER: at least 1" in said and "   in class 1 too: at least 1" in said


UNLINKED, UNRECORDED = "DELETE FROM triple_work_unit WHERE triple_id = {error}", "DELETE FROM lineage_records WHERE lineage_id = '{error's record}'"
GONE = "DELETE FROM triples WHERE id IN ({disposed}, {old claim})"               # the two that keep the first class from being exact
OLDER = "UPDATE lineage_records SET work_unit_id = NULL WHERE lineage_id = '{archived error's record}'"


@pytest.mark.sqlite_only(SQLITE)
@pytest.mark.parametrize("statements, says, why", [
    ((GONE,), "1", None),
    ((GONE.replace("{old claim}", "0"),), "at least 1", "1 live claim(s) read out of answers name no turn"),
    ((GONE.replace("{disposed}", "0"),), "at least 1", "1 name a turn whose record was disposed of"),
    ((GONE, OLDER), "1", None),
    ((GONE, OLDER, "DELETE FROM triples WHERE id = {error}"), "0", None),
    ((GONE, UNLINKED), "cannot be told", "1 live claim(s) read out of answers name no turn; 1 of them hold an error's own words"),
    ((GONE, UNLINKED, UNRECORDED), "cannot be told", "1 live claim(s) read out of answers name no turn; 1 of them hold an error's own words"),
    ((GONE, UNRECORDED), "cannot be told", "1 name a turn that has no record"),
], ids=["every live claim's turn is on record", "but one that names no turn", "but one whose turn was disposed of", "an older error, and none of its claims live",
        "that, and no claim of any error", "the error's claim has no link", "nor has its turn a record", "its turn alone has none"])
def test_h2_the_first_class_is_exact_where_every_live_claims_turn_is_on_record_and_nowhere_else(planted, statements, says, why):
    """What keeps it from being exact is a live claim that nobody can place, and never an error that left none."""
    said = shr.lines(without(planted, *statements))
    assert f"1. READ OUT OF AN ERROR OF THE MODEL'S SERVER: {says}" in said, said
    assert why is None or any(line.startswith(f"   cannot tell: {why}") for line in said), said


@pytest.mark.sqlite_only(SQLITE)
@pytest.mark.parametrize("statements, says", [
    (("DROP TABLE triple_work_unit",), "   cannot tell: this store links no claim to its turn"),
    (("DELETE FROM triple_work_unit", "UPDATE lineage_records SET work_unit_id = NULL"),
     "   cannot tell: 2 record(s) of such an error are older than the links, so which claims they gave is on no record"),
], ids=["no table of links", "the table there, and nothing in it from before"])
def test_h2_an_older_store_cannot_tell_the_first_class_and_does_not_say_none(planted, statements, says):
    """Every store this version has opened has the table: that it is there says nothing of the turns from before."""
    was = without(planted, *statements)
    assert was["classes"][shr.ERROR] is None and was["own_word_in_class_1"] is None
    assert was["cannot_tell"]["names_no_turn_and_holds_an_errors_words"] == 1, "found by its words, and told apart"
    said = shr.lines(was)
    assert "1. READ OUT OF AN ERROR OF THE MODEL'S SERVER: cannot be told" in said and says in said, said
    assert "   class 1: cannot be told" in said and "   how many are in class 1 too cannot be told" in said


@pytest.mark.sqlite_only(SQLITE)
def test_h2_without_the_index_of_what_each_turn_was_given_that_is_not_told_either(planted):
    was = without(planted, "DROP TABLE lineage_injections")
    assert was["turns_given_a_source"] is None and was["own_word_from_own_sources"] is None
    assert [said["given_in"] for said in was["classes"].values()] == [None] * 3
    said = shr.lines(was)
    assert said.count("   in how many turns one was given as a source is not known") == 3 and " 0 of the " not in "\n".join(said)


@pytest.mark.sqlite_only(SQLITE)
def test_h3_what_a_sealed_record_used_is_exempt_and_the_instruments_plan_is_its_own(planted):
    before, made = planted  # noqa: F811
    was = without(planted)
    exempt = {name: said["exempt"] for name, said in was["classes"].items()}
    assert exempt == {shr.ERROR: 0, shr.OWN_WORD: 1, shr.ASSOCIATION: 1}, "the claim that answers said again, and the old association"
    conn = shr.open_read_only(before.path)
    try:
        plan = archive_pregate.plan(conn)
    finally:
        conn.close()
    assert plan["candidate_ids"] == [made["old claim"]] and plan["exempt_ids"] == [made["old association"]], plan
    assert was["archive_pregate"] == {"judged": was["live_rows"], "archive": 1, "exempt": 1}
    told = {name: said["pregate"] for name, said in was["classes"].items()}
    assert told == {shr.ERROR: {"archive": 0, "exempt": 0, "not_touched": 1}, shr.OWN_WORD: {"archive": 1, "exempt": 0, "not_touched": len(OWN) - 1},
                    shr.ASSOCIATION: {"archive": 0, "exempt": 1, "not_touched": len(ASSOCIATIONS) - 1}}
    said = shr.lines(was)
    assert f"of {was['live_rows']} live rows it would archive 1, which the gate refuses today, and leave 1 that" in "\n".join(said)
    assert f"   class 2: archive 1, leave 0 as exempt, not touch {len(OWN) - 1}, which the gate admits" in said
    assert "   1 of them a sealed record says were used, or leaves it unsaid: the archival scripts leave those (I-4)" in said


def run(*argv):
    return _proc.run([sys.executable, str(REPO / "scripts" / "store_hygiene_report.py"), *map(str, argv)], cwd=REPO,
                     capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


@pytest.mark.sqlite_only(SQLITE)
def test_h4_it_prints_counts_and_writes_nothing(planted):
    before, made = planted  # noqa: F811
    was = hashlib.sha256(before.path.read_bytes()).hexdigest()
    done = run("--db", before.path)
    assert done.returncode == 0 and "Traceback" not in done.stderr, done.stdout + done.stderr
    lines = done.stdout.splitlines()
    assert lines[0].startswith(f"database: {before.path.as_posix()} "), "the store first (law 15)"
    live = json.loads(run("--db", before.path, "--json").stdout.partition("\n")[2])["live_rows"]
    assert lines[1] == f"live rows: {live}, over every level; what is archived already is not counted, and no words are shown"
    assert lines[1:] == shr.lines(without(planted)) and f"2. KNOWN ONLY FROM THIS INSTANCE'S OWN ANSWERS: {len(OWN)}" in lines
    assert not [word for word in ("zebrafish", "Ollama", "newt", "heron", "hemoglobin", "marmot", "gecko") if word in done.stdout], done.stdout
    document = json.loads(run("--db", before.path, "--json").stdout.partition("\n")[2])
    assert document["classes"][shr.ERROR]["ids"] == [made["error"]]
    assert hashlib.sha256(before.path.read_bytes()).hexdigest() == was, "the store's bytes moved"


def test_h4_what_it_cannot_read_is_refused_in_words(tmp_path):
    empty = tmp_path / "empty.db"
    sqlite3.connect(empty).executescript("CREATE TABLE notes (id INTEGER);")
    for db, why in ((tmp_path / "none.db", "none.db"), (empty, "has no triples and no lineage_records table that can be read")):
        done = run("--db", db)
        assert done.returncode == 2 and why in done.stdout and "Traceback" not in done.stdout + done.stderr, (db, done.stdout, done.stderr)


@pytest.mark.skipif(os.name == "nt", reason="a shell's own pipe, which this test closes; Windows has no bash of its own")
@pytest.mark.parametrize("script", ["store_hygiene_report.py", "unfreeze_decision.py", "unfreeze_after.py"])
def test_h4_a_reader_that_stops_is_no_answer(tmp_path, script):
    """Exit 1 is an answer of the two that go with an unfreeze; what it is not is a pipe that nobody reads."""
    sqlite3.connect(tmp_path / "empty.db").executescript("CREATE TABLE notes (id INTEGER);")
    done = _proc.run(["bash", "-c", 'set -o pipefail; "$0" "$@" | head -n 1', sys.executable, str(REPO / "scripts" / script), "--db", str(tmp_path / "empty.db")],
                     cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert done.returncode == 2 and "read-only" in done.stdout and "Traceback" not in done.stderr, (done.returncode, done.stdout, done.stderr)
