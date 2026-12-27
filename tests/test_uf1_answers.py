"""UF-1 (run/specs/UF-1.md): an answer's words for whoever reviews it, and the answers that wait for a review.

WHAT IS HELD
    W1  `GET /lineage/{id}/answer`: for each kind of record the words, where they are held, and whether they hash to what
        the record sealed, or the one reason there are none. Every expectation is worked out here from the record's own
        columns and the words the stub said, and not from the route.
    W2  `NEXUS_KEEP_ANSWERS`: off (the default) writes no row; on writes the answer's bytes beside the record, changes no
        request, no record and no count, and disposal takes them away. A value that is neither is off.
    W4  The queue: `review=awaiting&order=oldest` holds exactly the records whose review would move a label, by the
        outcome route's own rule, oldest first, with a cursor that goes forward.
    W5  `GET /outcome/questions`: what this process asked about and nobody answered.
    Witnesses: a kept copy that says something else; a capture row that does; a copy only a higher level's request holds; a
        kept copy that another record shares.
WHAT IS NOT HELD
    What the page draws of it: tests/test_uf1_screens.py.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import zlib

import pytest

from backend.loop.history import HISTORY_ANSWER_CAP_CHARS, wrap_answer
from tests._tracked import tracked
from tests.fixtures import cl_rig
from tests.test_ui1_request import _chat
from tests.test_ui1_traces import act, claim, found, search, write

NEXUS, TRAINING = cl_rig.ANSWERS["what is nexus?"][0], cl_rig.ANSWERS["what does interval training improve?"][0]
KEEP = "NEXUS_KEEP_ANSWERS"
NOBODY = dict(id="op", role="user", source="ui")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Long(cl_rig.Stub):
    """Says as many words as the question asks for."""

    async def stream_chat(self, model, messages, num_ctx):
        asked = messages[-1]["content"]
        yield "A sentence of the answer. " * int(asked.split()[1]) if asked.startswith("say ") else "[]"


@pytest.fixture()
def live(tmp_path):
    with cl_rig.session(tmp_path, stub=cl_rig.Stub()) as session:
        yield session


def answer(live, record) -> dict:
    resp = live.client.get(f"/lineage/{getattr(record, 'lineage_id', record)}/answer", headers=live.bearer)
    assert resp.status_code == 200, resp.text
    return resp.json()


def rows(live) -> int:
    return live.services.lineage.conn.execute("SELECT COUNT(*) FROM answer_bodies").fetchone()[0]


def none(body: dict, reason: str) -> bool:
    return (body["kept"], body["words"], body["verified"], body["held_in"], body["reason"]) == (False, None, None, None, reason)


# ---------------------------------------------------------------- W1

def test_w1_the_next_request_of_the_conversation_shows_and_proves_the_answer(live):
    first = _chat(live, "what is nexus?")
    assert none(answer(live, first), "not_kept"), "nothing has carried it yet"
    second = _chat(live, "what does interval training improve?")
    body = answer(live, first)
    assert (body["kept"], body["verified"], body["words"], body["held_in"], body["carried_by"]) == (
        True, True, NEXUS, "later_request", second.lineage_id)
    assert (body["hash"], body["hash_of"]) == (first.answer_hash, "answer") and _sha(body["words"]) == first.answer_hash
    assert body["contract_version"] == 2 and body["record_scope"] == "full_turn" and body["marking_in_force"] == "not declared"
    assert none(answer(live, second), "not_kept"), "the last of a conversation has no request after it"
    assert body["keep_answers"] == {"setting": KEEP, "in_force": "off"}


def test_w1_an_answer_several_turns_back_is_found_and_only_so_far(live):
    first = _chat(live, "what is nexus?")
    live.services.lineage.conn.execute("DELETE FROM request_bodies")
    from backend.answer_view import LATER_READ
    said = [_chat(live, f"zzzz {n}?") for n in range(LATER_READ + 1)]
    conn = live.services.lineage.conn
    for record in said[:LATER_READ - 1]:
        conn.execute("DELETE FROM request_bodies WHERE request_hash = ?", (record.request_hash,))
    conn.commit()
    assert answer(live, first)["carried_by"] == said[LATER_READ - 1].lineage_id, "a request that was not kept is passed over"


def carrying(live, words: str):
    """A later turn's record whose kept request carries `words` as an earlier answer."""
    from backend.loop.prompt_render import request_bytes_of
    body = request_bytes_of([{"role": "system", "content": "P"}, {"role": "user", "content": "and then?"},
                             {"role": "assistant", "content": words}, {"role": "user", "content": "and now?"}])
    return write(live, question=None, request_body=body, request_hash=hashlib.sha256(body).hexdigest())


def test_w1_the_next_eight_requests_are_looked_in_and_no_more(live):
    from backend.answer_view import LATER_READ
    first = write(live, response_text="It is so.", answer_text="It is so.")
    others = [write(live, question=f"zzzz {n}?") for n in range(LATER_READ)]
    later = carrying(live, "It is so.")
    assert none(answer(live, first), "not_kept"), "one too far"
    live.services.lineage.conn.execute("DELETE FROM request_bodies WHERE request_hash = ?", (others[0].request_hash,))
    live.services.lineage.conn.commit()
    assert answer(live, first)["carried_by"] == later.lineage_id, "a request that was not kept is none of the eight"


def test_w1_a_request_through_another_door_is_none_of_the_eight(live):
    from backend.answer_view import LATER_READ
    first = write(live, response_text="It is so.", answer_text="It is so.")
    for n in range(LATER_READ):
        write(live, question=f"zzzz {n}?", record_scope="mcp_block" if n % 2 else "intercepted")
    assert answer(live, first)["words"] is None
    assert answer(live, first)["carried_by"] is None and carrying(live, "It is so.").lineage_id == answer(live, first)["carried_by"]


def test_w1_it_is_looked_for_at_the_level_the_record_is_at_now(live):
    """Its source was marked SECRET after it was written, so it is read at SECRET, and so are the requests after it."""
    from backend.classification import SourceMarks
    from backend.kb.granularity import Granularity
    a = claim(live, "hobbern yard")
    first = write(live, response_text="It is so.", answer_text="It is so.", claims=[(a, 0.9, True)])
    later = carrying(live, "It is so.")
    live.services.lineage.conn.execute("UPDATE lineage_records SET classification = 'SECRET' WHERE lineage_id = ?", (later.lineage_id,))
    live.services.lineage.conn.commit()
    assert none(answer(live, first), "not_kept") and answer(live, first)["marking_in_force"] == "not declared"
    live.services.store.add(subject="hobbern yard", relation="is_at", object="grid twelve", source="human_assertion", weight=0.9, tier=1,
                            granularity=Granularity.TOPIC, marks=SourceMarks(route="test", classification="SECRET"))
    assert (answer(live, first)["marking_in_force"], answer(live, first)["carried_by"]) == ("SECRET", later.lineage_id)


def test_w1_history_that_was_never_wrapped_proves_it_too(live, monkeypatch):
    monkeypatch.setenv("NEXUS_HISTORY_WRAP", "off")
    first, _ = _chat(live, "what is nexus?"), _chat(live, "what does interval training improve?")
    assert (answer(live, first)["words"], answer(live, first)["verified"]) == (NEXUS, True)


def test_w1_an_answer_too_long_to_be_carried_whole_says_so(tmp_path, monkeypatch):
    with cl_rig.session(tmp_path, stub=Long()) as live:
        size = len("A sentence of the answer. ")
        fits, over = _chat(live, f"say {HISTORY_ANSWER_CAP_CHARS // size}"), _chat(live, f"say {HISTORY_ANSWER_CAP_CHARS // size + 1}")
        _chat(live, "say 1")
        assert fits.answer_chars <= HISTORY_ANSWER_CAP_CHARS < over.answer_chars, "the two sides of the cap"
        assert answer(live, fits)["verified"] is True and none(answer(live, over), "too_long")
        last = _chat(live, f"say {HISTORY_ANSWER_CAP_CHARS // size + 1}")
        told = answer(live, last)["detail"]
        assert told == answer(live, over)["detail"] and f"longer than {HISTORY_ANSWER_CAP_CHARS:,} characters" in told
        assert "would hold its beginning alone" in told, "true of the one before, and of this one, which no request carries"
        monkeypatch.setenv(KEEP, "on")
        kept = _chat(live, "say 400")
        assert (answer(live, kept)["held_in"], len(answer(live, kept)["words"])) == ("kept", kept.answer_chars)


def test_w1_an_answer_at_one_level_is_never_read_out_of_a_higher_turns_request(live):
    first = _chat(live, "what is nexus?")
    higher = _chat(live, "what does interval training improve?", classification="SECRET")
    assert wrap_answer(NEXUS, 1) in zlib.decompress(live.services.lineage.kept_request(higher.request_hash)["body"]).decode(
        ).replace("\\n", "\n").replace('\\"', '"'), "non-vacuity: the higher turn's request does carry it"
    body = answer(live, first)
    assert none(body, "not_kept") and body["carried_by"] is None and "SECRET" not in json.dumps(body)


def test_w1_that_a_higher_turn_gave_the_same_answer_is_not_told(live, monkeypatch):
    """The copy kept of an answer stands beside its own record. Kept under the answer's hash alone, it told the record
    below that somebody above it was given the same words."""
    low = _chat(live, "zzzz?")
    told = lambda: (answer(live, low), live.client.get(f"/lineage/{low.lineage_id}/verify", headers=live.bearer).json())    # noqa: E731
    before = told()
    assert none(before[0], "not_kept") and before[1]["answer_bodies"]["checked"] == 0
    monkeypatch.setenv(KEEP, "on")
    high = _chat(live, "qqqq?", classification="SECRET")
    assert high.answer_hash == low.answer_hash and answer(live, high)["verified"] is True, "non-vacuity: the same answer, kept"
    monkeypatch.setenv(KEEP, "off")
    assert told() == before


def test_w1_a_kept_copy_that_says_something_else_is_named_and_is_not_the_answer(live, monkeypatch):
    monkeypatch.setenv(KEEP, "on")
    record = _chat(live, "what is nexus?")
    assert (answer(live, record)["held_in"], answer(live, record)["words"], answer(live, record)["verified"]) == ("kept", NEXUS, True)
    conn = live.services.lineage.conn
    conn.execute("UPDATE answer_bodies SET body = ?", (zlib.compress(b"Nexus is something else."),))
    conn.commit()
    body = answer(live, record)
    assert (body["kept"], body["verified"], body["words"]) == (True, False, "Nexus is something else.")
    assert "do not hash to what the record holds" in body["why"] and "Where the record is sealed and verifies, it was the copy" in body["why"]
    checked = live.client.get(f"/lineage/{record.lineage_id}/verify", headers=live.bearer).json()
    assert checked["answer_bodies"]["verdict"] == "copy_corrupted" and checked["layers"]["row"]["failed"] == 0, "the record is intact"
    conn.execute("UPDATE answer_bodies SET body = ?", (b"no such stream",))
    conn.commit()
    body = answer(live, record)
    assert (body["verified"], body["words"]) == (False, None) and "does not decompress" in body["why"]
    _chat(live, "what does interval training improve?")
    assert (answer(live, record)["held_in"], answer(live, record)["words"]) == ("later_request", NEXUS), "a copy that is it is given"


def test_w1_the_capture_file_shows_it_and_its_own_word_for_it_is_not_taken(live, tmp_path, monkeypatch):
    path = tmp_path / "capture.jsonl"
    monkeypatch.setenv("NEXUS_CITATION_CAPTURE", "on")
    monkeypatch.setenv("NEXUS_CITATION_CAPTURE_PATH", str(path))
    record = _chat(live, "what is nexus?")
    path.write_text('{"lineage_id": "' + record.lineage_id + '", cut short\n' + path.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setenv("NEXUS_CITATION_CAPTURE", "off")                       # what it wrote while it was on is still there
    assert (answer(live, record)["held_in"], answer(live, record)["words"]) == ("capture", NEXUS)
    row = json.loads(path.read_text(encoding="utf-8").splitlines()[1])
    path.write_text(json.dumps({**row, "answer": "Nexus is something else."}) + "\n", encoding="utf-8")
    assert none(answer(live, record), "not_kept"), "its row says that its hash is the record's, and its words are not"


def test_w1_a_record_with_no_answer_of_its_own_says_which_kind_it_is(live):
    empty = write(live, response_text="", answer_text="")
    assert none(answer(live, empty), "no_answer")
    exchange = write(live, response_text="", record_scope="intercepted")
    assert none(answer(live, exchange), "exchange")
    client = write(live, response_text="It is so.", answer_text="It is so.", record_scope="mcp_block")
    assert none(answer(live, client), "hash_only")
    assert live.client.get("/lineage/none-such/answer", headers=live.bearer).status_code == 404
    assert live.client.get(f"/lineage/{empty.lineage_id}/answer", headers={"Authorization": ""}).status_code == 401, "gated"


def test_w1_a_disposed_records_own_copy_is_deleted_and_where_its_words_may_still_be_is_said(live, monkeypatch):
    monkeypatch.setenv(KEEP, "on")
    first, later = _chat(live, "what is nexus?"), _chat(live, "what does interval training improve?")
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
    assert answer(live, first)["verified"] is True and rows(live) == 2
    live.services.lineage.tombstone(first.lineage_id, chain=live.services.archive_chain, actor=NOBODY, reason="asked to")
    body = answer(live, first)
    assert none(body, "disposed") and body["hash"] is None and rows(live) == 1, "and the copy went with it"
    live.services.lineage.tombstone(later.lineage_id, chain=live.services.archive_chain, actor=NOBODY, reason="asked to")
    third = _chat(live, "what helps recovery?")
    left = zlib.decompress(live.services.lineage.kept_request(third.request_hash)["body"]).decode()
    assert "persistent graph memory" in left, "disposing of the next turn too leaves the words in the one after"
    assert "the copy kept beside it was deleted" in body["detail"] and "the requests kept of later turns of the conversation, for as long as those are kept" in body["detail"]
    assert "the citation capture's file" in body["detail"]


def test_w1_what_disposal_is_said_to_leave_is_what_it_leaves(live, monkeypatch, tmp_path):
    """The citation capture's file, and a request that another record has too: an MCP client that asks the same thing twice
    is handed the same block, one kept request for two records."""
    capture = tmp_path / "capture.jsonl"
    monkeypatch.setenv("NEXUS_CITATION_CAPTURE", "on")
    monkeypatch.setenv("NEXUS_CITATION_CAPTURE_PATH", str(capture))
    asked = _chat(live, "what does interval training improve?")
    block = b"[KB CONTEXT] interval training improves vo2 max"
    same = dict(request_body=block, request_hash=hashlib.sha256(block).hexdigest(), request_body_encoding="zlib:utf8-block:v1", record_scope="mcp_block")
    first, _second = (write(live, answer_text=f"It is so {n}.", response_text=f"It is so {n}.", **same) for n in (1, 2))
    assert live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).status_code == 200
    (words,) = [json.loads(line)["answer"] for line in capture.read_text(encoding="utf-8").splitlines()]
    assert hashlib.sha256(words.encode()).hexdigest() == asked.answer_hash
    for record in (asked, first):
        live.services.lineage.tombstone(record.lineage_id, chain=live.services.archive_chain, actor=NOBODY, reason="asked to")
    held = lambda digest: live.services.lineage.conn.execute(  # noqa: E731
        "SELECT COUNT(*) AS n FROM request_bodies WHERE request_hash = ?", (digest,)).fetchone()["n"]
    assert held(asked.request_hash) == 0 and held(first.request_hash) == 1, "its own is gone, and the shared one stays"
    assert words in capture.read_text(encoding="utf-8")


def _forgets_what_is_left(text: str) -> list:
    """The sentences that tell what disposal does to an answer's words without saying, there or in the sentence before or
    after, that a later turn's request can still hold them, or that disposal does not reach it."""
    import re
    said = re.split(r"(?<=[.:])\s+", " ".join(text.replace("\n# ", " ").split()))
    return [one for before, one, then in zip(["", *said], said, [*said[1:], ""]) if re.search(r"\bdispos(?:al|ed|ing)\b", one, re.I)
            and re.search(r"\b(?:copy|copies|answer|answers|words)\b", one, re.I) and not re.search(r"\b(?:not|still|though)\b[^.]*\blater (?:turn|request)|\blater (?:turn|request)[^.]*\b(?:not|still)\b",
                                  f"{before} {one} {then}", re.I)]


PAGES = {".env.example": ("NEXUS_KEEP_REQUESTS=on", "NEXUS_KEEP_ANSWERS=off"), "CHANGELOG.md": ("- **The answer beside its question", "- **A queue of"),
         "CLAUDE.md": ("**A review that can count (UF-1", "**Defence is a named"), "docs/CONTRACTS.md": ("**A review that can count (UF-1).**", "**Advice recall"),
         "docs/OPERATOR_RUNBOOK.md": ("## Reviewing answers so that they count", "\n## ")}


@pytest.mark.parametrize("page", [page for page in PAGES if tracked(page)])            # the public snapshot holds no CLAUDE.md
def test_w1_each_page_that_tells_of_disposal_says_what_it_leaves(page):
    from tests._tracked import REPO
    text, (start, end) = (REPO / page).read_text(encoding="utf-8"), PAGES[page]
    part = text[text.index(start) + len(start):]
    part = part[:part.index(end)]
    assert "dispos" in part.lower() and _forgets_what_is_left(part) == [], page
    for planted in ("Disposing of a record takes every copy of its answer out of the store.", "A disposed record's answer is gone.",
                    "Disposing of a record deletes its answer from every later request."):
        assert _forgets_what_is_left(part + "\n\nNothing else.\n\n" + planted) == [planted], "a wording no page has"


def test_w1_a_record_from_before_the_answer_was_hashed_apart_is_checked_by_its_replys_hash(live):
    from backend.loop.prompt_render import request_bytes_of
    old = write(live, response_text="It is at grid twelve.")
    assert old.answer_hash is None and none(answer(live, old), "not_kept")
    body = request_bytes_of([{"role": "system", "content": "P"}, {"role": "user", "content": "where is it?"},
                             {"role": "assistant", "content": "It is at grid twelve."}, {"role": "user", "content": "and now?"}])
    write(live, question=None, request_body=body, request_hash=hashlib.sha256(body).hexdigest())
    told = answer(live, old)
    assert (told["hash_of"], told["hash"], told["words"], told["verified"]) == (
        "reply", old.response_hash, "It is at grid twelve.", True)


# ---------------------------------------------------------------- W2

@pytest.mark.memory_as_of("1.4.0")
def test_w2_off_keeps_nothing_and_on_changes_no_request_and_no_record(tmp_path, monkeypatch):
    """The base's own capture (tests/_uf_base_pins.json), with the setting on: every request hash, every record's carried
    fields and the store's rows are the base's, and the answers are kept beside them."""
    from backend.memory.lineage import LineageStore
    from tests.test_cl_base_pins import capture
    from tests.test_uf_base_pins import pin

    def ran(name: str) -> "tuple[dict, set]":
        (tmp_path / name).mkdir()
        assert capture(tmp_path / name, monkeypatch, "frozen") == pin()["frozen"]["turns"], name
        store = LineageStore(tmp_path / name / "kb.db")
        kept = {r["answer_hash"]: zlib.decompress(r["body"]) for r in store.conn.execute(
            "SELECT r.answer_hash, a.body FROM answer_bodies a JOIN lineage_records r ON r.lineage_id = a.lineage_id")}
        said = {r["answer_hash"] for r in store.conn.execute("SELECT answer_hash FROM lineage_records")}
        store.close()
        return kept, said
    monkeypatch.delenv("NEXUS_KEEP_ANSWERS", raising=False)
    assert ran("unset")[0] == {}, "the default"
    monkeypatch.setenv("NEXUS_KEEP_ANSWERS", "off")
    assert ran("off")[0] == {}
    monkeypatch.setenv("NEXUS_KEEP_ANSWERS", "yes")
    assert ran("neither")[0] == {}, "what is neither on nor off keeps nothing"
    monkeypatch.setenv("NEXUS_KEEP_ANSWERS", "on")
    kept, said = ran("on")
    assert set(kept) == said and all(hashlib.sha256(raw).hexdigest() == key for key, raw in kept.items())
    assert len(said) >= 5, "non-vacuity: eight turns, and at least five answers that differ"


def test_w2_each_record_keeps_its_own_copy_and_disposal_takes_that_one_alone(live, monkeypatch):
    monkeypatch.setenv(KEEP, "on")
    first, second = _chat(live, "what is nexus?"), _chat(live, "what is nexus?")
    assert first.answer_hash == second.answer_hash and rows(live) == 2
    checked = live.client.get(f"/lineage/{first.lineage_id}/verify", headers=live.bearer).json()["answer_bodies"]
    assert (checked["checked"], checked["verdict"]) == (1, "intact"), "a record's own"
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
    live.services.lineage.tombstone(first.lineage_id, chain=live.services.archive_chain, actor=NOBODY, reason="asked to")
    assert rows(live) == 1 and (answer(live, second)["held_in"], answer(live, second)["words"]) == ("kept", NEXUS)


@pytest.mark.parametrize("value, keeps", [("on", 1), (" ON ", 1), ("true", 0), ("1", 0), ("yes", 0), ("off", 0), ("", 0)])
def test_w2_only_on_is_on(live, monkeypatch, value, keeps):
    monkeypatch.setenv(KEEP, value)
    write(live, response_text="It is so.", answer_text="It is so.")
    assert rows(live) == keeps


def test_w2_an_mcp_clients_answer_is_kept_by_the_same_setting(live, monkeypatch):
    monkeypatch.setenv(KEEP, "on")
    client = write(live, response_text="It is so.", answer_text="It is so.", record_scope="mcp_block")
    assert (answer(live, client)["held_in"], answer(live, client)["words"]) == ("kept", "It is so.")
    write(live, response_text="", answer_text="")
    assert rows(live) == 1, "an empty answer has no words to keep"


@pytest.mark.sqlite_only("a backup of the store's file, restored: a hosted store's is pg_restore's")
def test_w2_the_check_of_a_restored_backup_names_a_kept_answer_that_changed(live, tmp_path, monkeypatch, capsys):
    from scripts import restore_verify
    monkeypatch.setenv(KEEP, "on")
    _chat(live, "what is nexus?")
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)

    def checked(name: str) -> "tuple[bool, str]":
        scratch = tmp_path / name
        (scratch / "restored").mkdir(parents=True)
        for db in ("kb.db", "archive.db"):
            restore_verify.copy_database(tmp_path / db, scratch / "restored" / db)
        return restore_verify.r4_verifiers(scratch / "restored", scratch), capsys.readouterr().out
    held, said = checked("sound")
    assert held and "verify_answer_bodies: intact (1 checked, 0 failed)" in said, said
    live.services.lineage.conn.execute("UPDATE answer_bodies SET body = ?", (zlib.compress(b"another answer"),))
    live.services.lineage.conn.commit()
    held, said = checked("altered")
    assert not held and "verify_answer_bodies: copy_corrupted (1 checked, 1 failed)" in said, said


# ---------------------------------------------------------------- W4

def queue(live, **params) -> list:
    return found(live, review="awaiting", order="oldest", **params)


def test_w4_the_queue_holds_exactly_the_answers_whose_review_would_count_and_the_oldest_first(live):
    from backend.server import _resolve_outcome_references
    a, b = claim(live, "hobbern yard"), claim(live, "brastor gate")
    made = {
        "used one": write(live, claims=[(a, 0.9, True), (b, 0.9, False)]),
        "used none": write(live, claims=[(a, 0.9, False)]),
        "no source": write(live),
        "says nothing of use": write(live, injected=[{"belief_id": a, "weight_at_injection": 0.9, "tier_at_injection": 2}]),
        "reviewed right": write(live, claims=[(a, 0.9, True)]),
        "reviewed not sure": write(live, claims=[(a, 0.9, True)]),
        "used both": write(live, claims=[(a, 0.9, True), (b, 0.9, True)]),
        "disposed": write(live, claims=[(a, 0.9, True)]),
        "answered nothing, and says nothing of use": write(live, response_text="", injected=[
            {"belief_id": a, "weight_at_injection": 0.9, "tier_at_injection": 2}]),
        "a source that is no claim": write(live, injected=[{"belief_id": None, "weight_at_injection": 0.9, "tier_at_injection": 2}]),
    }
    act(live, made["reviewed right"])
    act(live, made["reviewed not sure"], decision="not_sure", direction="neutral")
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
    live.services.lineage.tombstone(made["disposed"].lineage_id, chain=live.services.archive_chain, actor=NOBODY, reason="asked to")
    would_count = [name for name, record in made.items()
                   if _resolve_outcome_references(live.services, {"lineage_id": record.lineage_id})[0]]
    nothing_said = "answered nothing, and says nothing of use"
    assert would_count == ["used one", "says nothing of use", "reviewed right", "reviewed not sure", "used both", "disposed", nothing_said]
    waiting = [name for name in would_count if name not in ("reviewed right", "reviewed not sure", "disposed", nothing_said)]
    assert queue(live) == [made[name].lineage_id for name in waiting], "what the outcome route counts, less what is done"
    assert found(live, review="awaiting") == [made[name].lineage_id for name in reversed(waiting)], "newest first when not asked"
    act(live, made["used one"], decision="wrong", direction="contradicting")
    assert queue(live) == [made[name].lineage_id for name in waiting[1:]], "a review takes it out"


def test_w4_the_cursor_goes_forward_and_misses_none_that_share_an_instant(live):
    a = claim(live, "hobbern yard")
    made = [write(live, claims=[(a, 0.9, True)]) for _ in range(7)]
    live.services.lineage.conn.execute("UPDATE lineage_records SET ts = ?", (made[0].ts,))
    live.services.lineage.conn.commit()
    want, got, cursor = sorted(r.lineage_id for r in made), [], ""
    while True:
        body = search(live, review="awaiting", order="oldest", limit=3, cursor=cursor).json()
        got += [r["lineage_id"] for r in body["records"]]
        cursor = body["next"]
        if not cursor:
            break
    assert got == want and body["contract_version"] == 4


def test_w4_each_row_says_whether_its_answer_can_be_read(live, monkeypatch):
    first = _chat(live, "what does interval training improve?")
    last = _chat(live, "does caffeine improve endurance?")
    body = search(live, review="awaiting", order="oldest").json()
    said = {r["lineage_id"]: r["answer_readable"] for r in body["records"]}
    assert said == {lid: answer(live, lid)["verified"] is True for lid in said} and {first.lineage_id, last.lineage_id} & set(said)
    assert first.lineage_id not in said or said[first.lineage_id] is True
    assert "answer_readable" not in search(live).json()["records"][0], "only the queue asks it"
    refused = search(live, order="by_person")
    assert refused.status_code == 422 and refused.json() == {"error": "unknown_order", "order": "by_person", "valid": ["newest", "oldest"]}


@pytest.mark.parametrize("module, old, new, form", [
    ("backend.memory.lineage", "r.lineage_id > ?) ORDER BY r.ts ASC, r.lineage_id ASC LIMIT ?",
     "r.lineage_id > ?) ORDER BY r.accountable_identity, r.ts LIMIT ?", "sql:order_by"),
    ("backend.traces", "    questions = request_view.questions(lineage, rows)\n",
     "    rows.sort(key=lambda row: row['accountable_identity'])\n    questions = request_view.questions(lineage, rows)\n",
     "py:sort(key=)"),
    ("backend.learn.questions", "    rests_on = lineage.injection_counts()\n    known =",
     "    rests_on = lineage.injection_counts()\n    asked = Counter(row.actor_id for row in rows)\n    known =",
     "py:Counter"),
], ids=["the list's own statement", "the page made of it", "the questions"])
def test_w4_witness_a_queue_that_orders_or_counts_by_a_person_is_named(live, module, old, new, form):
    """The just-culture guard, which reads the whole backend: the plant stands where the queue is made."""
    from tests.test_just_culture_guard import planted_hits
    assert planted_hits(live.client.app, module, (old, new)) == [form]


# ---------------------------------------------------------------- W5

def questions(live, **params) -> dict:
    resp = live.client.get("/outcome/questions", headers=live.bearer, params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_w5_a_question_nobody_answered_is_still_there_and_an_answer_takes_it_out(live, monkeypatch):
    _chat(live, "what does interval training improve?")
    assert (questions(live)["questions"], questions(live)["in_force"]) == ([], "off")
    monkeypatch.setenv("NEXUS_LABEL_QUESTIONS", "on")
    asyncio.run(live.services.kairos.run_one_cycle(force_snapshot=False))
    queued = [p["belief_id"] for p in live.services.pending_alerts if p.get("type") == "label_question"]
    body = questions(live)
    assert queued and [q["belief_id"] for q in body["questions"]] == queued and body["in_force"] == "on"
    _chat(live, "zzzz qqqq?")                                                     # the turn that shows them
    assert not [p for p in live.services.pending_alerts if p.get("type") == "label_question"]
    assert [q["belief_id"] for q in questions(live)["questions"]] == queued, "shown once, and not lost"
    answered = body["questions"][0]
    resp = live.client.post("/outcome/confirm", headers=live.bearer, json=answered["answers"]["not_sure"])
    assert resp.status_code == 200, resp.text
    assert [q["belief_id"] for q in questions(live)["questions"]] == queued[1:], "not sure is an answer"
    assert live.client.get("/outcome/questions", headers={"Authorization": ""}).status_code == 401


def test_w5_a_question_goes_with_its_week_and_its_claim_and_reading_it_changes_neither(live, monkeypatch):
    import time
    _chat(live, "what does interval training improve?")
    monkeypatch.setenv("NEXUS_LABEL_QUESTIONS", "on")
    asyncio.run(live.services.kairos.run_one_cycle(force_snapshot=False))
    first, *others = [q["belief_id"] for q in questions(live)["questions"]]
    assert others, "non-vacuity: more than one was asked"
    live.services.store.archive_ids([first], reason="asked to")
    assert [q["belief_id"] for q in questions(live)["questions"]] == others, "a claim that is archived is asked about no more"
    time.time.base += 6 * 86400.0
    assert [q["belief_id"] for q in questions(live)["questions"]] == others
    time.time.base += 86400.0 + 60.0
    assert questions(live)["questions"] == [], "a week from when it was put, and not from when it was last read"


def test_w5_a_question_is_at_its_claims_level(live, monkeypatch):
    from backend.classification import SourceMarks
    _chat(live, "what does interval training improve?")
    monkeypatch.setenv("NEXUS_LABEL_QUESTIONS", "on")
    asyncio.run(live.services.kairos.run_one_cycle(force_snapshot=False))
    first, *others = [q["belief_id"] for q in questions(live)["questions"]]
    assert others, "non-vacuity: more than one was asked"
    shown = live.services.store.get_by_id(first)
    live.services.store.add(subject=shown.subject, relation=shown.relation, object=shown.object, weight=shown.weight, tier=shown.tier,
                            granularity=shown.granularity, source=shown.source, marks=SourceMarks(route="test", classification="SECRET"))
    refused = live.client.get("/outcome/questions", headers=live.bearer)
    assert refused.status_code == 409 and refused.json()["refused"] == "mixed_classification"
    assert [q["belief_id"] for q in questions(live, classification="SECRET")["questions"]] == [first]
    assert [q["belief_id"] for q in questions(live, classification="not declared")["questions"]] == others
