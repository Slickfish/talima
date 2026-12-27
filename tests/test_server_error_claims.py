"""The operator's finding of 24 December: a claim read out of an error of the model's server is still in a store that
had one before 1.3.0 (Ruling 22 stops new ones). `scripts/server_error_claims.py` counts them.

WHAT IS HELD HERE
    E1  On rows that turns through `POST /chat` made, as they made them before 1.3.0 (`NEXUS_REPLY_SEPARATION=off` is
        that path; a stand-in for Ollama has no answering model, or fails, and its extraction model works): the record
        is found by its hash, the claim by its turn, and an ordinary turn's record and claim are not counted. For each
        it says in how many turns it was given as a source, or that this is not known, and whether a sealed record
        says that it was used or leaves it unsaid.
    E2  A claim that an ordinary turn of another work unit gave too is not counted. One with no link to a turn is told
        apart, by the error's own words wherever they stand in it; one that has those words and comes from an ordinary
        turn is not told at all. The records older than the links are counted, because their claims have none: they
        have no work unit, which came with the links, and an error whose text gave no claim is not one of them.
    E3  The text the script hashes is the text the provider makes, for each status from 400 to 599: read from the
        provider's own reply, so a change of either is named.
    E4  Nothing is written: the store's bytes are the same after, and the script has no option that writes. What it
        prints is what it found, line by line, and a character that Python does not call printable is written as its
        code.
    E5  A path that is no file, a file that is no store, a store so old that it lacks a column that is read, and a
        database's URL are refused by name with exit 2 and no traceback, and the URL's password is not printed. A store
        with no record yet is counted: none.

WHAT IS NOT HELD HERE
    A claim older than the links from a claim to its turn that the extraction model put in other words: neither a hash
    nor a word finds it, and the script says so. An ordinary turn of the same work unit that gave a claim after the
    error did: the store keeps the first turn of each unit, so that claim is counted.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import sys

import pytest

from backend.cortex.extraction import EXTRACTOR_ROLE
from backend.kb.tiered_store import Granularity
from backend.providers import base as PB
from backend.providers.model_map import resolve
from backend.providers.ollama import OllamaProvider
from scripts import server_error_claims as sec
from tests import _proc
from tests._tracked import REPO
from tests.fixtures import cl_rig
from tests.test_c38_reply_separation import _Daemon, ollama  # noqa: F401

READ_OUT = {"subject": "answering model", "relation": "not_found_in", "object": "Ollama", "confidence": 0.9}
ORDINARY = {"subject": "zebrafish", "relation": "regenerate", "object": "heart tissue", "confidence": 0.9}
AN_ANSWER = {"message": {"content": "Zebrafish regenerate heart tissue."}}
IT = "answering model | not_found_in | Ollama"


class Models(_Daemon):
    """An Ollama whose answering model gives `status` and these lines, and whose extraction model gives `claim`."""

    def __init__(self, status, *lines, claim):
        super().__init__(status, *lines)
        self.own, self.claim = (status, lines), {"message": {"content": json.dumps([claim] if claim else [])}}

    def stream(self, method, url, json=None):
        self.status_code, self.lines = (200, [self.claim]) if json["model"] == resolve(EXTRACTOR_ROLE) else self.own
        return super().stream(method, url, json=json)


@pytest.fixture
def before(monkeypatch, tmp_path):
    """The application on a store of its own, and one turn through `POST /chat` as the code before 1.3.0 took it."""
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    monkeypatch.setenv("NEXUS_REPLY_SEPARATION", "off")
    with cl_rig.session(tmp_path, stub=OllamaProvider()) as live:
        def turn(status, *lines, claim, message="what does the case hold?", **more):
            monkeypatch.setattr("backend.providers.ollama.httpx.AsyncClient", Models(status, *lines, claim=claim))
            answer = live.client.post("/chat", headers=live.bearer, json={"message": message, **more})
            assert answer.status_code == 200, answer.text
            return next(data for event, data in cl_rig._frames(answer) if event == "done")["lineage_id"]
        turn.live, turn.path = live, tmp_path / "kb.db"
        yield turn


def counted(turn) -> dict:
    conn = sec.opened(turn.path)
    try:
        return sec.found(conn)
    finally:
        conn.close()


def by_text(rows) -> dict:
    return {row["text"]: row for row in rows}


@pytest.mark.memory_as_of("1.4.0")
@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL it refuses by name")
def test_e1_the_record_is_found_by_its_hash_and_its_claim_by_its_turn(before):
    ordinary = before(200, AN_ANSWER, claim=ORDINARY)
    absent = before(404, claim=READ_OUT)
    failed = before(599, claim={**READ_OUT, "relation": "is_failing_in"})
    was = counted(before)
    assert {r["record"]: r["status"] for r in was["records"]} == {absent: 404, failed: 599} and ordinary not in str(was)
    assert was["records_read"] == 3 and by_text(was["claims"]).keys() == {IT, IT.replace("not_found", "is_failing")}, was
    assert was["by_words"] == [] and all(r["live"] and r["given_in"] == 0 and not r["left"] for r in was["claims"])
    assert was["older_records"] == 0
    # A later question brings one into a prompt, and the script says so; once that record is sealed, it says that too.
    before(200, {"message": {"content": "The answering model is not in Ollama."}}, claim=ORDINARY, message="where is the answering model?")
    row = by_text(counted(before)["claims"])[IT]
    assert row["given_in"] == 1 and not row["left"], "the record that was given it is not sealed"
    assert before.live.client.post("/kairos/cycle?force_snapshot=false", headers=before.live.bearer).status_code == 200
    was = counted(before)
    assert by_text(was["claims"])[IT]["left"]
    held = sum(row["left"] for row in was["claims"])
    assert held and any(line.endswith(f"or leaves it unsaid: {held}") for line in sec.lines(was)), sec.lines(was)
    # The turns it was given in are read from an index; a store without it says so, and not that there were none.
    was = without(before, "DROP TABLE lineage_injections")
    assert by_text(was["claims"])[IT]["given_in"] is None and "in how many turns it was given as a source is not known" in str(sec.lines(was))


def without(before, *statements) -> dict:
    """What is found on a copy of the store on which these statements were run."""
    copy = before.path.with_name("copy.db")
    copy.unlink(missing_ok=True)
    source, target = sqlite3.connect(before.path), sqlite3.connect(copy)
    source.backup(target)
    for statement in statements:
        target.execute(statement)
    target.commit(); target.close(); source.close()
    conn = sec.opened(copy)
    try:
        return sec.found(conn)
    finally:
        conn.close()


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL it refuses by name")
def test_e2_a_claim_with_another_origin_is_not_counted_and_one_with_no_turn_is_told_apart(before):
    before(404, claim=READ_OUT)
    assert by_text(counted(before)["claims"]).keys() == {IT}
    before(200, AN_ANSWER, claim=READ_OUT, work_unit="case-7")
    assert counted(before)["claims"] == [], "an ordinary turn of another work unit gave it too"
    # Older than the links: by its words, where it was read out of an answer and no turn is on record for it.
    add = dict(subject="fix", relation="is", object="ollama pull vemplic-coder:9b", weight=0.8, tier=2, granularity=Granularity.TURN)
    old = before.live.services.store.add(**add, source="extraction")
    before.live.services.store.add(**add, source="human_assertion")
    before(200, AN_ANSWER, claim={"subject": "a new model", "relation": "requires", "object": "ollama pull", "confidence": 0.9})
    was = counted(before)
    assert [row["claim"] for row in was["by_words"]] == [old] and was["claims"] == [], was


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL it refuses by name")
def test_e2_an_error_that_gave_no_claim_is_not_older_than_the_links(before):
    """A first run with neither model there: errors, no claim, no link, and nothing old."""
    before(404, claim=None)
    before(404, claim=None)
    before(200, AN_ANSWER, claim=ORDINARY)
    was = counted(before)
    assert len(was["records"]) == 2 and was["older_records"] == 0 and was["claims"] == was["by_words"] == [], was


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL it refuses by name")
def test_e2_a_claim_older_than_the_links_is_found_by_the_errors_words_wherever_they_stand(before):
    """The operator's own finding, on an older store: the words of the error stand across the claim's fields."""
    first = before(404, claim=READ_OUT)
    before(200, AN_ANSWER, claim=ORDINARY)
    as_it_was = (f"DELETE FROM triple_work_unit WHERE lineage_id = '{first}'",
                 f"UPDATE lineage_records SET work_unit_id = NULL WHERE lineage_id = '{first}'")
    was = without(before, *as_it_was)
    assert was["claims"] == [] and by_text(was["by_words"]).keys() == {IT}, was
    assert was["older_records"] == 1 and any("1 of them older than the links" in line for line in sec.lines(was)), sec.lines(was)
    assert "claims linked to them: 0 live, 0 archived" in sec.lines(was), "and not that none was read out of them"
    was = without(before, "DROP TABLE triple_work_unit", "ALTER TABLE lineage_records DROP COLUMN work_unit_id")
    assert was["older_records"] == 1 and by_text(was["by_words"]).keys() == {IT}, "a store from before both"
    add = dict(weight=0.8, tier=2, granularity=Granularity.TURN, source="extraction")
    before.live.services.store.add(subject="the Ollama", relation="error_status", object="five hundred", **add)
    before.live.services.store.add(subject="an operator", relation="runs", object="ollama_pull first", **add)
    before.live.services.store.add(subject="ollama", relation="serves", object="models", **add)
    assert by_text(counted(before)["by_words"]).keys() == {"the Ollama | error_status | five hundred", "an operator | runs | ollama_pull first"}


def test_e3_the_text_that_is_hashed_is_the_providers_own(ollama, monkeypatch):  # noqa: F811
    monkeypatch.setenv("NEXUS_REPLY_SEPARATION", "off")
    assert (min(sec.STATUSES), max(sec.STATUSES)) == (400, 599)
    for status in sec.STATUSES:
        _daemon, provider = ollama(status)
        reply, _capture = asyncio.run(PB.collect_reply(provider, "vemplic-coder:9b", [{"role": "user", "content": "q"}], num_ctx=4096))
        assert reply.answer == sec.reply_of(status, "vemplic-coder:9b"), status


def run(*argv):
    return _proc.run([sys.executable, str(REPO / "scripts" / "server_error_claims.py"), *map(str, argv)], cwd=REPO,
                     capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL it refuses by name")
def test_e4_it_prints_what_it_found_and_writes_nothing(before):
    lid = before(404, claim=READ_OUT)
    before.live.services.store.archive_ids([by_text(counted(before)["claims"])[IT]["claim"]], reason="a test")
    was = hashlib.sha256(before.path.read_bytes()).hexdigest()
    done = run("--db", before.path, "--json")
    assert done.returncode == 0, done.stderr
    assert hashlib.sha256(before.path.read_bytes()).hexdigest() == was, "the store's bytes moved"
    lines = done.stdout.splitlines()
    assert lines[0].startswith(f"database: {before.path.as_posix()} "), "the store first (law 15)"
    day = sec.day(counted(before)["records"][0]["at"])
    assert lines[1:3] == [f"records whose reply was an error of Ollama's: 1 of 1 (a model that was not there 1, another status 0; "
                          f"{day} to {day}, UTC); 0 of them older than the links from a claim to its turn",
                          "claims linked to them: 0 live, 1 archived"], lines
    assert lines[3].endswith(f'"{IT}"  archived, made {day}, given as a source in 0 turn(s)'), lines[3]
    assert lines[4] == "claims in such an error's words, with no turn on record: 0 live, 0 archived"
    assert json.loads(done.stdout[done.stdout.index("\n{"):])["records"][0]["record"] == lid


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL it refuses by name")
def test_e4_an_unprintable_character_is_written_as_its_code_and_a_cut_is_said(before):
    before.live.services.store.add(subject="ollama", relation="pull", object="vemplic\u202e coder\x9b caf\u00e9",
                                   weight=0.8, tier=2, granularity=Granularity.TURN, source="extraction")
    row = counted(before)["by_words"][0]
    line = sec.listed([row])[0]
    assert "\u202e" not in line and "\x9b" not in line and "\\u202e" in line and "\\x9b" in line and "caf\u00e9" in line, line
    assert "characters)" not in line
    long = sec.listed([{**row, "text": "a" * 400}])[0]
    assert "a" * sec.TEXT_MAX + f'" (the first {sec.TEXT_MAX} of 400 characters)' in long and "a" * (sec.TEXT_MAX + 1) not in long


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL it refuses by name")
def test_e4_the_store_is_not_written(before):
    before(404, claim=READ_OUT)
    was = hashlib.sha256(before.path.read_bytes()).hexdigest()
    done = run("--db", before.path)
    assert done.returncode == 0 and hashlib.sha256(before.path.read_bytes()).hexdigest() == was, done.stdout + done.stderr
    assert "--confirm" not in run("--help").stdout and run("--db", before.path, "--confirm").returncode == 2


def test_e5_a_path_that_is_no_store_is_refused_by_name(tmp_path):
    missing = run("--db", tmp_path / "nowhere.db")
    assert missing.returncode == 2 and "nowhere.db is not a file" in missing.stdout and not (tmp_path / "nowhere.db").exists()
    url = run("--db", "postgresql://someone:quillon-secret@127.0.0.1:9/store")
    assert url.returncode == 2 and "this script reads SQLite stores only" in url.stdout and "quillon-secret" not in url.stdout + url.stderr
    empty = sqlite3.connect(tmp_path / "other.db"); empty.execute("CREATE TABLE t (x)"); empty.commit(); empty.close()
    other = run("--db", tmp_path / "other.db")
    assert other.returncode == 2 and "holds no `lineage_records` table" in other.stdout
    text = run("--db", REPO / "README.md")
    assert text.returncode == 2 and "REFUSED: " in text.stdout and "Traceback" not in text.stderr, text.stdout + text.stderr


@pytest.mark.sqlite_only("the script reads the SQLite file that the turns wrote; a database's URL it refuses by name")
def test_e5_an_older_store_is_refused_by_name_and_an_empty_one_is_counted(before):
    assert counted(before)["records_read"] == 0 and sec.lines(counted(before))[0].startswith("records whose reply was an error of Ollama's: 0 of 0")
    assert run("--db", before.path).returncode == 0
    old = before.path.with_name("old.db")
    made = sqlite3.connect(old)
    made.execute("CREATE TABLE lineage_records (lineage_id TEXT, ts REAL, model_id TEXT, response_hash TEXT, injected_json TEXT, sealed_block INTEGER)")
    made.execute("CREATE TABLE triples (id INTEGER, subject TEXT, relation TEXT, object TEXT, source TEXT, created_at REAL)")
    made.commit(); made.close()
    done = run("--db", old)
    assert done.returncode == 2 and "no such column: archived" in done.stdout and "start this one on it once" in done.stdout, done.stdout
    assert "Traceback" not in done.stderr
