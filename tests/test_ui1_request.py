"""UI-1 U1 (B-56): `GET /lineage/{id}/request`, the exact request a record keeps, read back for a person.

    R1   a console turn: the exact bytes, verified; its four parts, each checked by the record's own hash, and the
         parts joined are the messages that were sent
    R2   an MCP turn (NEXUS's block alone) and an intercepted exchange (the harness's body): what the bytes cover,
         and what the model was shown beyond them
    R3   every reason for `not kept`, each on a record made to have it
    R4   a corrupted copy is said not to match and is shown all the same; one that cannot be read says so
    R5   the instructions end where the record's own hash says, whatever today's constant is
    R6   a body no protocol explains is shown whole, with the reason, and so is one that gives a name twice: two
         readers of it can each read another request
    R8   whether web results were in the request is read from the block the model was sent
    R7   gated, declared per-person, refused by name for an unknown record

The bytes are the evidence and the parts are a reading of them. Every rule here is held against a record a real turn
wrote through a real route, not one a test composed, except where only a composed one can show the fault.
"""
from __future__ import annotations

import base64
import hashlib
import json
import zlib

import pytest

from backend.classification import SourceMarks
from backend.loop.prefix import STABLE_SYSTEM_PREFIX
from tests.fixtures import cl_rig

OLDER_PREFIX = "You are an older NEXUS. Its instructions were not today's. "


def _sha(text: "str | bytes") -> str:
    return hashlib.sha256(text if isinstance(text, bytes) else text.encode("utf-8")).hexdigest()


def _chat(live, message: str, **more):
    resp = live.client.post("/chat", headers=live.bearer, json={"message": message, **more})
    assert resp.status_code == 200, resp.text
    done = [data for event, data in cl_rig._frames(resp) if event == "done"][-1]
    return live.services.lineage.get(done["lineage_id"])


def _request(live, lineage_id: str):
    return live.client.get(f"/lineage/{lineage_id}/request", headers=live.bearer)


def _parts(body: dict, name: str) -> list:
    return [p for p in body["parts"] if p["part"] == name]


@pytest.fixture()
def live(tmp_path):
    with cl_rig.session(tmp_path, stub=cl_rig.Stub()) as session:
        yield session


# ---------------------------------------------------------------- R1

def test_r1_a_console_turns_request_is_served_whole_and_verified_and_split_by_the_records_own_hashes(live):
    stub = live.services.provider
    _chat(live, "what does interval training increase?")
    record = _chat(live, "and what is nexus?", accountable="someone")
    body = _request(live, record.lineage_id).json()

    assert body["kept"] is True and body["reason"] is None
    assert body["verified"] is True and body["why"] == ""
    assert body["request_hash"] == record.request_hash == _sha(body["raw"]) and body["raw_encoding"] == "utf-8"
    assert body["complete"] is True and body["leaves_out"] == []
    sent = [{"role": m["role"], "content": m["content"]} for m in stub.requests[-1]]
    assert json.loads(body["raw"]) == sent, "what is served is what the provider was handed"

    assert [p["part"] for p in body["parts"]] == ["instructions", "context", "history", "history", "question"]
    (instructions,), (context,), (question,) = (_parts(body, n) for n in ("instructions", "context", "question"))
    assert instructions["check"] == {"against": "prompt_prefix_hash", "matches": True}
    assert context["check"] == {"against": "context.hash", "matches": True}
    assert question["check"] == {"against": "query_hash", "matches": True}
    assert question["text"] == "and what is nexus?" and [p["role"] for p in _parts(body, "history")] == ["user", "assistant"]
    assert all(p["check"] is None for p in _parts(body, "history")), "the record holds no hash of the history alone"
    assert instructions["text"] + context["text"] == sent[0]["content"]
    assert [(p["role"], p["text"]) for p in body["parts"][2:]] == [(m["role"], m["content"]) for m in sent[1:]]
    assert body["not_in_parts"] == [] and body["unsplit"] is None


def test_r1_a_turn_that_was_shown_nothing_says_so_with_an_empty_part(live):
    record = _chat(live, "zzzz qqqq?")
    body = _request(live, record.lineage_id).json()
    assert [p["part"] for p in body["parts"]] == ["instructions", "context", "question"]
    assert _parts(body, "context")[0]["text"] == "" and _parts(body, "context")[0]["check"]["matches"] is True


def test_r1_the_records_marking_and_accountable_identity_go_with_the_request(live):
    record = _chat(live, "what is nexus?", accountable="someone", classification="PROTECTED")
    body = _request(live, record.lineage_id).json()
    assert body["classification"] == "PROTECTED" and body["record_scope"] == "full_turn"
    assert body["accountable"] == "someone" and body["identity_mechanism"] == "asserted"
    unmarked = _request(live, _chat(live, "what is nexus?").lineage_id).json()
    assert unmarked["accountable"] is None and unmarked["classification"] == "PROTECTED", "the history is marked"
    assert body["marking_in_force"] == unmarked["marking_in_force"] == "PROTECTED"
    shown = live.services.store.get_by_id(record.injected[0]["belief_id"])
    live.services.store.add(subject=shown.subject, relation=shown.relation, object=shown.object, weight=shown.weight,
                            tier=shown.tier, granularity=shown.granularity, source=shown.source,
                            marks=SourceMarks(route="test", classification="SECRET"))
    since = _request(live, record.lineage_id).json()
    assert (since["classification"], since["marking_in_force"]) == ("PROTECTED", "SECRET"), "a source marked since"


# ---------------------------------------------------------------- R2

def test_r2_an_mcp_turns_request_is_nexuss_block_and_says_what_it_never_saw(tmp_path, monkeypatch):
    from backend.mcp.mcp_server import build_server
    from backend.request_view import view
    from tests.test_mcp2_build import LEARNING_KEYS, _call, _runtime
    for name, value in zip(LEARNING_KEYS, ("frozen", "2026-12-22")):
        monkeypatch.setenv(name, value)              # MCP mode's own default, set here so that it ends with this test
    runtime = _runtime(tmp_path)
    server = build_server(runtime, with_lifespan=False)
    said = _call(server, "nexus_retrieve", question="what is python?")
    made = _call(server, "nexus_record", retrieval_id=said["retrieval_id"], answer="It is a language.")
    body = view(runtime.services.lineage, runtime.services.lineage.get(made["lineage_id"]))
    assert "python" in body["raw"]
    assert body["record_scope"] == "mcp_block" and body["kept"] is True and body["verified"] is True
    assert [p["part"] for p in body["parts"]] == ["context"] and body["raw"] == body["parts"][0]["text"]
    assert body["complete"] is False and body["question_missing"] == "hash_only"
    (left_out,) = body["leaves_out"]
    assert "never seen" not in left_out, "its question came here: the record holds its hash"
    assert "which was sent the question alone and keeps only its hash" in left_out
    assert runtime.services.lineage.get(made["lineage_id"]).query_hash == hashlib.sha256(b"what is python?").hexdigest()
    assert body["parts"][0]["check"] == {"against": "context.hash", "matches": True}
    conn = runtime.services.lineage.conn
    conn.execute("UPDATE request_bodies SET body = ?", (zlib.compress(b"[KB CONTEXT] another block"),))
    conn.commit()
    body = view(runtime.services.lineage, runtime.services.lineage.get(made["lineage_id"]))
    assert body["verified"] is False and body["parts"][0]["check"] == {"against": "context.hash", "matches": False}


def _exchange(tmp_path, protocol: str, document: dict, **settings):
    """One exchange relayed by the real interceptor, and the view of its record."""
    from backend.request_view import view
    from tests.test_w10c_interceptor import Rig, run

    async def go():
        async with Rig(tmp_path / "root", **settings) as rig:
            if settings:
                from backend.kb.granularity import Granularity
                rig.inner._inject.services.store.add(
                    subject="hobbern yard", relation="is_at", object="grid twelve", source="human_assertion", weight=0.9,
                    tier=1, granularity=Granularity.TOPIC)
            await rig.post(protocol, json.dumps(document).encode("utf-8"))
            record = [r for r in rig.records() if r.record_scope == "intercepted"][-1]
            return record, view(rig.recorder.lineage, record)
    return run(go())


MESSAGES = [{"role": "user", "content": "where is hobbern yard?"},
            {"role": "assistant", "content": [{"type": "text", "text": "I will look."},
                                              {"type": "tool_use", "id": "t1", "name": "find", "input": {"q": "yard"}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "grid twelve"}]}]


def test_r2_an_intercepted_exchange_is_split_by_its_own_protocol(tmp_path):
    from tests.test_w10c_interceptor import ANTHROPIC
    document = {"model": "m", "max_tokens": 5, "system": [{"type": "text", "text": "Be brief."}], "messages": MESSAGES,
                "tools": [{"name": "find", "input_schema": {}}]}
    record, body = _exchange(tmp_path, ANTHROPIC, document)
    assert body["verified"] is True and body["raw"] == json.dumps(document) and body["complete"] is True
    assert [p["part"] for p in body["parts"]] == ["instructions", "history", "history", "last_message"]
    assert body["parts"][0]["text"] == "Be brief." and body["parts"][1]["text"] == "where is hobbern yard?"
    assert "I will look." in body["parts"][2]["text"] and '"name": "find"' in body["parts"][2]["text"]
    assert "grid twelve" in body["parts"][3]["text"] and body["parts"][3]["role"] == "user"
    assert body["not_in_parts"] == ["max_tokens", "model", "tools"], "what the parts leave out of the bytes is named"


def test_r2_the_other_protocol_and_its_leading_system_messages(tmp_path):
    from tests.test_w10c_interceptor import OPENAI
    document = {"model": "m", "messages": [{"role": "system", "content": "One."}, {"role": "developer", "content": "Two."},
                                           {"role": "system", "name": "rules", "content": "Also."},
                                           {"role": "user", "content": "Three?"}], "temperature": 0}
    _record, body = _exchange(tmp_path, OPENAI, document)
    assert [(p["part"], p["role"], p["text"]) for p in body["parts"]] == [
        ("instructions", "system", "One."), ("instructions", "developer", "Two."),
        ("instructions", "system", '{"name": "rules", "content": "Also."}'), ("last_message", "user", "Three?")]
    assert body["not_in_parts"] == ["model", "temperature"]


def test_r2_a_block_nexus_added_to_an_exchange_is_named_as_not_kept(tmp_path):
    from tests.test_w10c_interceptor import ANTHROPIC
    record, body = _exchange(tmp_path, ANTHROPIC, {"model": "m", "max_tokens": 5, "messages": MESSAGES[:1]},
                             NEXUS_INTERCEPT_INJECT="on")
    assert record.injected and body["verified"] is True
    assert body["complete"] is False and "context.hash" in " ".join(body["leaves_out"])


def test_r2_what_a_text_block_holds_beside_its_words_is_shown_with_them(tmp_path):
    """A marking for a cache, a list of citations, a field of a protocol to come: none is left for the reader to miss."""
    from tests.test_w10c_interceptor import ANTHROPIC
    cited = {"type": "text", "text": "The mast stands.", "citations": [{"cited_text": "hobbern", "start": 0}]}
    document = {"model": "m", "max_tokens": 5,
                "system": [{"type": "text", "text": "Be brief.", "cache_control": {"type": "ephemeral"}}],
                "messages": [{"role": "user", "content": [{"type": "text", "text": "One"}, cited, {"type": "image", "n": 1}]}]}
    _record, body = _exchange(tmp_path, ANTHROPIC, document)
    system, last = body["parts"]
    assert (system["text"], system["beside"]) == ("Be brief.", ['block 1: {"cache_control": {"type": "ephemeral"}}'])
    assert last["text"] == 'One\nThe mast stands.\n{"type": "image", "n": 1}'
    assert last["beside"] == ['block 2: {"citations": [{"cited_text": "hobbern", "start": 0}]}'], "and none for the others"


# ---------------------------------------------------------------- R3

def test_r3_every_reason_for_not_kept_is_said(live, monkeypatch):
    from backend.request_view import NOT_KEPT
    lineage, seen = live.services.lineage, {}

    def reason(record) -> str:
        body = _request(live, record.lineage_id).json()
        assert body["kept"] is False and body["verified"] is None and body["raw"] is None and body["parts"] == []
        assert body["detail"], body
        return body["reason"]

    monkeypatch.setenv("NEXUS_KEEP_REQUESTS", "off")
    seen["keep_off"] = reason(_chat(live, "what is nexus?"))
    monkeypatch.delenv("NEXUS_KEEP_REQUESTS")

    record = _chat(live, "what does caffeine delay?")
    lineage.conn.execute("DELETE FROM request_bodies WHERE request_hash = ?", (record.request_hash,))
    lineage.conn.commit()
    seen["removed"] = reason(record)

    from tests.test_ls_learning_state import FIXTURE_TURN
    seen["no_request_hash"] = reason(lineage.record_turn(**{**FIXTURE_TURN, "injected": [], "request_hash": None}))
    seen["before_capture"] = reason(lineage.record_turn(**{**FIXTURE_TURN, "injected": [], "request_hash": _sha("x")}))
    seen["refused_at_write"] = reason(lineage.record_turn(**{**FIXTURE_TURN, "injected": [], "request_hash": _sha("x")},
                                                          request_body=b"not those bytes"))

    record = _chat(live, "what is nexus?")
    live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
    lineage.tombstone(record.lineage_id, chain=live.services.archive_chain, reason="a request for erasure",
                      actor={"id": "steward-1", "role": "steward", "source": "test"})
    seen["disposed"] = reason(record)
    assert seen == {name: name for name in NOT_KEPT}, "each on a record made to have it, and none left over"


# ---------------------------------------------------------------- R4

def _corrupt(live, record, body: bytes) -> None:
    live.services.lineage.conn.execute("UPDATE request_bodies SET body = ? WHERE request_hash = ?", (body, record.request_hash))
    live.services.lineage.conn.commit()


def test_r4_a_copy_that_does_not_match_is_said_not_to_and_is_shown(live):
    record = _chat(live, "what is nexus?")
    good = json.loads(_request(live, record.lineage_id).json()["raw"])
    good[-1]["content"] = "what is something else?"
    good[0]["content"] += "\n(a line nobody added) [w=0.99]"
    planted = json.dumps(good, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    _corrupt(live, record, zlib.compress(planted.encode("utf-8")))
    body = _request(live, record.lineage_id).json()
    assert body["kept"] is True and body["verified"] is False and "request_hash" in body["why"]
    assert body["raw"] == planted, "the reader sees what is there, and that it is not what was sealed"
    assert body["complete"] is None, "how much of the request a copy holds that is not its copy, nobody can say"
    assert _parts(body, "question")[0]["check"] == {"against": "query_hash", "matches": False}
    assert _parts(body, "context")[0]["check"] == {"against": "context.hash", "matches": False}
    assert _parts(body, "instructions")[0]["check"]["matches"] is True, "this part is as it was"


def test_r4_a_copy_that_cannot_be_read_says_so(live):
    record = _chat(live, "what is nexus?")
    _corrupt(live, record, b"not a compressed body")
    body = _request(live, record.lineage_id).json()
    assert body["kept"] is True and body["verified"] is False and body["raw"] is None and body["parts"] == []
    assert "cannot be read" in body["why"] and body["complete"] is None


# ---------------------------------------------------------------- R5

@pytest.mark.parametrize("own", [OLDER_PREFIX, STABLE_SYSTEM_PREFIX + " And one more rule."],
                         ids=["another version's", "a version that begins with today's"])
def test_r5_the_instructions_end_where_the_records_own_hash_says(live, own):
    from backend.request_view import view
    messages = [{"role": "system", "content": own + "\n\n[KB CONTEXT] é → a line"}, {"role": "user", "content": "q?"}]
    raw = json.dumps(messages, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    from tests.test_ls_learning_state import FIXTURE_TURN
    lineage = live.services.lineage
    record = lineage.record_turn(**{**FIXTURE_TURN, "injected": [], "query": "q?", "prompt_prefix": own,
                                    "context": {"render": "x", "hash": _sha("\n\n[KB CONTEXT] é → a line")},
                                    "request_hash": _sha(raw)}, request_body=raw)
    body = view(lineage, record)
    assert [(p["part"], p["text"]) for p in body["parts"]] == [
        ("instructions", own), ("context", "\n\n[KB CONTEXT] é → a line"), ("question", "q?")]
    assert all(p["check"]["matches"] for p in body["parts"])


def test_r5_a_system_message_the_record_cannot_split_is_shown_whole_and_said(live):
    from backend.request_view import view
    from tests.test_ls_learning_state import FIXTURE_TURN
    raw = b'[{"content":"Another start.","role":"system"},{"content":"q?","role":"user"}]'
    lineage = live.services.lineage
    record = lineage.record_turn(**{**FIXTURE_TURN, "injected": [], "query": "q?", "prompt_prefix": OLDER_PREFIX,
                                    "request_hash": _sha(raw)}, request_body=raw)
    body = view(lineage, record)
    assert [(p["part"], p["text"]) for p in body["parts"]] == [("system", "Another start."), ("question", "q?")]
    assert body["parts"][0]["check"] == {"against": "prompt_prefix_hash", "matches": False} and body["verified"] is True


# ---------------------------------------------------------------- R6

@pytest.mark.parametrize("raw", [b"\xff\xfe not text", b"[1, 2", b'{"messages": "none"}', b'{"input": "another protocol"}', b"[]",
                                 b'{"messages": ["bare words", {"role": "user", "content": "asked"}]}'])
def test_r6_a_body_no_protocol_explains_is_shown_whole(live, raw):
    from backend.memory.lineage import REQUEST_ENCODING_HTTP_BODY
    from backend.request_view import view
    from tests.test_ls_learning_state import FIXTURE_TURN
    lineage = live.services.lineage
    record = lineage.record_turn(**{**FIXTURE_TURN, "injected": [], "request_hash": _sha(raw)}, request_body=raw,
                                 request_body_encoding=REQUEST_ENCODING_HTTP_BODY, record_scope="intercepted")
    body = view(lineage, record)
    assert body["verified"] is True and body["parts"] == [] and body["unsplit"]
    if body["raw_encoding"] == "base64":
        assert base64.b64decode(body["raw"]) == raw
    else:
        assert body["raw"].encode("utf-8") == raw


def _relayed(live, raw: bytes):
    from backend.memory.lineage import REQUEST_ENCODING_HTTP_BODY
    from tests.test_ls_learning_state import FIXTURE_TURN
    return live.services.lineage.record_turn(**{
        **FIXTURE_TURN, "injected": [], "query": "", "record_scope": "intercepted", "request_hash": _sha(raw),
        "request_body": raw, "request_body_encoding": REQUEST_ENCODING_HTTP_BODY})


@pytest.mark.parametrize("raw", [
    b'{"messages":[{"role":"user","content":"a"}],"messages":[{"role":"user","content":"b"}]}',
    b'{"messages":[{"role":"user","content":"a","content":"b"}]}',
    b'{"system":"a","system":"b","messages":[{"role":"user","content":"x"}]}',
    b'{"messages":[{"role":"assistant","content":[{"type":"tool_use","input":{"path":"a","path":"b"}}]},'
    b'{"role":"user","content":"x"}]}',
], ids=["messages", "content", "system", "deep inside"])
def test_r6_a_request_that_gives_a_name_twice_is_shown_whole_and_given_no_question(live, raw):
    """This instance would read the last of the two, and the model's server may read the first."""
    from backend.request_view import NO_QUESTION
    record = _relayed(live, raw)
    body = _request(live, record.lineage_id).json()
    assert body["verified"] is True and body["raw"] == raw.decode() and body["parts"] == []
    assert "twice" in body["unsplit"]
    assert (body["question"], body["question_missing"]) == (None, "name_given_twice") and "twice" in NO_QUESTION["name_given_twice"]
    listed = live.client.get("/lineage/search", headers=live.bearer).json()["records"]
    assert [(r["question"], r["question_missing"]) for r in listed] == [(None, "name_given_twice")]


# ---------------------------------------------------------------- R8

def test_r8_whether_web_results_were_in_the_request_is_read_from_what_was_sent(tmp_path, monkeypatch):
    from backend.memory.lineage import LineageStore
    from backend.request_view import view
    from tests.test_ui1_gateway_record import PLANTED, _turns
    for name, position, results, shown in (
            ("off", "off", None, True), ("on", "on", None, True), ("withheld", "on", [PLANTED], False), ("none", "on", [], False)):
        (tmp_path / name).mkdir()
        rows = _turns(tmp_path / name, monkeypatch, position, results=results)
        lineage = LineageStore(tmp_path / name / "kb.db")
        assert [view(lineage, r["record"])["web_results"] for r in rows[:2]] == [False, shown], name
        lineage.close()


@pytest.mark.parametrize("system, asked, prefix, found", [
    (STABLE_SYSTEM_PREFIX + "\n\nKB CONTEXT\n- the page is_headed [WEB SEARCH — top results]", "q?", STABLE_SYSTEM_PREFIX, False),
    (STABLE_SYSTEM_PREFIX, "what is this?\n\n[WEB SEARCH — top results]\nthe gazette", STABLE_SYSTEM_PREFIX, False),
    (STABLE_SYSTEM_PREFIX + "\n\n[WEB SEARCH — top results]\nthe gazette", "q?", STABLE_SYSTEM_PREFIX, True),
    ("Another start.\n\n[WEB SEARCH — top results]\nthe gazette", "q?", OLDER_PREFIX, True)],
    ids=["a claim that quotes the header", "a question that holds it", "the block", "a block the record cannot split"])
def test_r8_web_results_are_a_header_of_its_own_line_in_what_nexus_added(live, system, asked, prefix, found):
    from backend.request_view import view
    from tests.test_ls_learning_state import FIXTURE_TURN
    raw = json.dumps([{"content": system, "role": "system"}, {"content": asked, "role": "user"}], separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    record = live.services.lineage.record_turn(**{**FIXTURE_TURN, "injected": [], "query": asked, "prompt_prefix": prefix,
                                                  "request_hash": _sha(raw)}, request_body=raw)
    body = view(live.services.lineage, record)
    assert (body["verified"], body["web_results"]) == (True, found)


def test_r8_it_is_not_said_of_a_copy_that_does_not_match_nor_of_an_exchange(live):
    record = _chat(live, "what is nexus?")
    assert _request(live, record.lineage_id).json()["web_results"] is False
    _corrupt(live, record, zlib.compress(b'[{"content":"\\n\\n[WEB SEARCH \xe2\x80\x94 top results]\\n  x","role":"system"}]'))
    assert _request(live, record.lineage_id).json()["web_results"] is None
    relayed = _relayed(live, b'{"messages":[{"role":"user","content":"x"}]}')
    assert _request(live, relayed.lineage_id).json()["web_results"] is None, "a harness's own search is not this instance's to tell"
    from tests.test_ls_learning_state import FIXTURE_TURN
    raw = b'{"of": "another shape"}'
    odd = live.services.lineage.record_turn(**{**FIXTURE_TURN, "injected": [], "request_hash": _sha(raw)}, request_body=raw)
    body = _request(live, odd.lineage_id).json()
    assert (body["verified"], body["parts"], body["web_results"]) == (True, [], None) and body["unsplit"], "nothing was read out of it"


def test_r6_half_a_character_is_shown_by_its_escape(live):
    """A harness that cuts its text inside an emoji sends half of it: JSON, and not text a page can carry."""
    from backend.memory.lineage import REQUEST_ENCODING_HTTP_BODY
    from tests.test_ls_learning_state import FIXTURE_TURN
    raw = (b'{"system": "\\udc00 rules", "messages": [{"role": "user", "content": [{"type": "text", "text": "", "of": "\\ud83c"}, {"type": "image", "of": "\\ud83d"}]}, '
           b'{"role": "\\udfff", "content": "the \\ud83d yard"}], "\\ud800": 1}')
    record = live.services.lineage.record_turn(
        **{**FIXTURE_TURN, "injected": [], "request_hash": _sha(raw)}, request_body=raw,
        request_body_encoding=REQUEST_ENCODING_HTTP_BODY, record_scope="intercepted")
    answer = _request(live, record.lineage_id)
    assert answer.status_code == 200 and answer.json()["raw"].encode("utf-8") == raw
    assert [p["text"] for p in answer.json()["parts"]] == [
        "\\udc00 rules", '\n{"type": "image", "of": "\\ud83d"}', "the \\ud83d yard"]
    assert answer.json()["parts"][1]["beside"] == ['block 1: {"of": "\\ud83c"}']
    assert answer.json()["parts"][2]["role"] == "\\udfff" and answer.json()["not_in_parts"] == ["\\ud800"]


# ---------------------------------------------------------------- R7

def test_r7_the_route_is_gated_declares_itself_and_refuses_an_unknown_record(live):
    from backend.request_view import CONTRACT_VERSION
    record = _chat(live, "what is nexus?")
    assert live.client.get(f"/lineage/{record.lineage_id}/request", headers={"Authorization": ""}).status_code == 401
    assert _request(live, "no-such-record").status_code == 404
    body = _request(live, record.lineage_id).json()
    assert body["contract_version"] == CONTRACT_VERSION == 1 and body["per_person"]["declared"] is True
