"""UI-1 U5 and U6 (run/specs/UI-1.md): what the console says of a record is true of that record, in a real browser.

WHAT IS HELD
    W1  Each kind of record (sealed or not, changed, disposed of; a console turn, an MCP client's, an application's
        exchange; with a web search, with no answer) is told in sentences that are true of it, on its page and on its
        card, and in none that are true of another kind.
    W2  One level is on the screen: opening a record moves the list to its level, choosing another level closes it, and
        an empty list names the level it is of.
    W3  Whatever string an answer or a frame gives, a character in it that turns the text is drawn as its code.
    W4  A request made to be slow to draw is drawn at once, and what is not drawn is counted.
    W5  Someone else's words stand in a box of their own, whatever they say.
    W6  Ask says of an answer only what this page can know, and what it offers goes at the level of the turn's own
        record, with everything the question was asked with.
SKIPPED, by name, where Playwright is not installed, as tests/test_ui1_screens.py is.
"""
from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import threading
import uuid
import zlib
from dataclasses import dataclass
from typing import Callable
from urllib.parse import parse_qs, urlsplit

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="no Playwright: these screens are the gate's browser check")

from tests.fixtures import cl_rig                                                                  # noqa: E402
from tests.test_ui1_screens import ASKED, H, HELD, Provider, _type, browser, console               # noqa: E402,F401

PERSON = dict(accountable_identity="j. rivera")
UPSTREAM = "https://api.invalid/v1/messages"
ASKS = {"model": "m", "messages": [{"role": "user", "content": ASKED}]}
BLOCK = "\n\nKB CONTEXT\n- hobbern yard is_a at grid twelve"
WEB = BLOCK + "\n\n[WEB SEARCH — top results]\n- the quillon gazette"
WITHHELD = {"state": "on", "admitted": 0, "withheld": 3, "by_rule": {"imperative_shape": 3},
            "withheld_results": [{"rank": n, "rules": ["imperative_shape"]} for n in (1, 2, 3)]}


def _source(belief_id: int, cited: bool = True) -> dict:
    return {"belief_id": belief_id, "weight_at_injection": 0.9, "tier_at_injection": 1, "cited": cited}


def _written(console, *, block: str = BLOCK, **more) -> str:
    """One console record with the request it keeps, written as a turn writes it; its id."""
    from backend.loop.prefix import STABLE_SYSTEM_PREFIX
    from backend.loop.prompt_render import context_hash, request_bytes_of
    raw = request_bytes_of([{"role": "system", "content": STABLE_SYSTEM_PREFIX + block}, {"role": "user", "content": ASKED}])
    return console.services.lineage.record_turn(**{
        "query": ASKED, "injected": [], "contradictions": [], "model_id": "stub-model", "response_text": "At grid twelve.",
        "answer_text": "At grid twelve.", "prompt_prefix": STABLE_SYSTEM_PREFIX, "context": {"hash": context_hash(block)},
        "request_hash": hashlib.sha256(raw).hexdigest(), "request_body": raw, **more}).lineage_id


def _for_a_client(console, block: str = BLOCK, **more) -> str:
    from backend.loop.prompt_render import context_hash
    from backend.memory.lineage import REQUEST_ENCODING_BLOCK
    raw = block.encode("utf-8")
    return _written(console, record_scope="mcp_block", model_id="client-reported:m", prompt_prefix="", request_body=raw,
                    request_hash=hashlib.sha256(raw).hexdigest(), request_body_encoding=REQUEST_ENCODING_BLOCK,
                    context={"hash": context_hash(block)}, **more)


def _did(console, lid: str, kind: str, state: str, status: "str | None", target: str = UPSTREAM, known: str = "runtime") -> str:
    """The row an action of a turn leaves beside its record; `known` is how the instance knows of it."""
    lineage, action = console.services.lineage, str(uuid.uuid4())
    lineage.action_requested({
        "action_id": action, "kind": kind, "evidence_class": known, "method": "POST", "target": target,
        "request_hash": "0" * 64, "credentials_json": "[]", "lineage_id": lid, "trigger_route": "intercept:/v1/messages",
        "accountable_identity": None, "identity_mechanism": None, "identity_salt": None, "identity_commitment": None,
        "signature_key_id": None, "signature": None, "requested_at": 1.0, "state": "requested"})
    if state != "requested":
        lineage.action_outcome(action, state=state, status=status, response_hash=None, completed_at=2.0, record_hash="0" * 64)
    return lid


def _tools(console, lid: str) -> str:
    """Three tool uses an exchange's answer asked for: one with a result, one with an error, one with neither yet."""
    for n, (state, status) in enumerate((("completed", "reported"), ("completed", "reported_error"), ("requested", None))):
        _did(console, lid, "tool_use", state, status, target=f"tool_use:toolu_{n}:find", known="intercepted")
    return lid


def _swept(console, lid: str) -> str:
    """The request a record keeps, gone from the store."""
    conn = console.services.lineage.conn
    conn.execute("DELETE FROM request_bodies WHERE request_hash = (SELECT request_hash FROM lineage_records WHERE lineage_id = ?)", (lid,))
    conn.commit()
    return lid


def _exchanged(state: str, status: "str | None", **more) -> "Callable":
    return lambda c: _did(c, c.relayed(ASKS, response_bytes=b"{}", **{
        k: v(c) if callable(v) else v for k, v in more.items()}), "model_exchange", state, status)


def _replaced(console, lid: str) -> str:
    """The request a record keeps, with another in its place."""
    conn = console.services.lineage.conn
    conn.execute("UPDATE request_bodies SET body = ? WHERE request_hash = (SELECT request_hash FROM lineage_records WHERE lineage_id = ?)",
                 (zlib.compress(b'[{"role":"user","content":"another"}]'), lid))
    conn.commit()
    return lid


def _changed(console, lid: str, with_its_hash: bool = False) -> str:
    from backend.memory.lineage import LineageStore, _hash_payload_from_row
    conn = console.services.lineage.conn
    conn.execute("UPDATE lineage_records SET model_id = 'another-model' WHERE lineage_id = ?", (lid,))
    if with_its_hash:
        row = conn.execute("SELECT * FROM lineage_records WHERE lineage_id = ?", (lid,)).fetchone()
        conn.execute("UPDATE lineage_records SET record_hash = ? WHERE lineage_id = ?",
                     (LineageStore.compute_record_hash(_hash_payload_from_row(row)), lid))
    conn.commit()
    return lid


def _noted(console, lid: str) -> str:
    """A note that no answer was stated, put beside a record that has one: no hash covers it, so nothing else changes."""
    conn = console.services.lineage.conn
    conn.execute("UPDATE lineage_records SET answer_empty_reason = ? WHERE lineage_id = ?", (SERVERS_ERROR, lid))
    conn.commit()
    return lid


def _disposed(console, lid: str) -> str:
    console.services.lineage.tombstone(lid, chain=console.services.archive_chain, reason=(
        "a request for erasure, by someone it was about, who asked that no word of it be kept here past the end of the month"),
                                       actor={"id": "steward-1", "role": "steward", "source": "test"})
    return lid


@dataclass(frozen=True)
class Kind:
    """One kind of record: how it is made, what its page says and must not say, and its card. `after` runs once every
    record made before it is sealed. `shown` is whether the record can show that a model was given what was sent: only
    where an answer came of it, and not where the model is another's, an MCP client's or the one an application asked."""
    make: Callable
    says: tuple
    never: tuple = ()
    card: tuple = ()
    card_never: tuple = ()
    after: "Callable | None" = None
    sealed: bool = True
    shown: bool = True


GIVEN_TO_A_MODEL = ("he model was shown", "the model was sent", "It was shown", "The request went to", "shown to the model", "when shown",
                    "before this answer")
SERVERS_ERROR = "the model's server answered with an error, whose words are not kept"
OVERRULED = ("The hash the record holds of the answer is not the hash of nothing, and a note beside the record, which its hash does not cover,"
             " says that no answer was stated. That is so in a record from before 1.4.0 after a reply of blank lines alone, and after a change"
             " to the note. The note:")
ERASED = ("The copy kept of its answer was deleted, if there was one, and so was its request, unless another record has the same one. The words "
          "of its question and its answer can still stand in the requests kept of later turns of its conversation, for as long as those are "
          "kept, and those of its answer in the citation capture's file, if that was on. Any source it names is shown below, and can repeat "
          "words of them.")
OWN_TURNS = ("Every source from memory is from its own earlier turns every source from this instance's memory is something it made out of its own"
             " earlier turns, and none of them came from a person or from outside")
ANOTHERS = ("next seal", "within a few minutes", "text is not kept: ", "answer's text is not kept")            # said once, and never true
KINDS = {
    "a sealed answer": Kind(lambda c: c.ask(), (
        "Verified: what block", "sealed has not changed", "Recorded, and sealed in block", "A question came in",
        "1 source found in memory", "The request went to", "An answer came back", "It answered in 31 characters.",
        "What the model was shown", "The kept request has the hash this record names. It is every message that was sent.",
        "The answer uses the words of its one source.", "How long it was is a note beside the record, which its hash does not cover.",
        "The answer Its words were not kept. The record holds their hash, and no request kept since, at this record's level, carries them.",
        "The record holds the hash of the answer and not its words. The hash: ",
        "Are the claims it used right? What you say of a claim is what NEXUS learns from."),
        ("Not sealed", "not sealed yet", "before it was sent", "Learning was frozen", "It leaves out", "web search",
         "Does not verify", "client", "application"), ("1 source, 1 used", "Console")),
    "an answer not sealed yet": Kind(lambda c: c.ask(), (
        "Not sealed yet: its hash matches, and a change made together with its hash would not show", "Recorded, and not sealed yet",
        "The record is not sealed yet. Evidence can be made of it once it is."), ("Verified", "sealed in block"), sealed=False),
    "one source of two used": Kind(lambda c: _written(c, injected=[_source(c.yard), _source(c.gate, cited=False)]), (
        "2 sources found in memory", "The answer uses the words of 1 of its 2 sources.", "Are the claims it used right? What you say of a claim is what NEXUS learns from.",
        "Not detected"), ("each of the 2", "Not recorded"), ("2 sources, 1 used",)),
    "no source used": Kind(lambda c: _written(c, injected=[_source(c.yard, cited=False)]), (
        "The answer does not use the words of its one source.",
        "The answer was not found to use any claim it was shown, so there is no claim here to judge."),
        ("Yes",), ("1 source, 0 used",)),
    "no source shown": Kind(lambda c: _written(c), (
        "No source found in memory", "No source was found in memory for this question.",
        "This answer had no source from memory, so there is no claim here to judge."), (), ("No source from memory",)),
    "no stated answer, while learning was frozen": Kind(
        lambda c: _written(c, answer_text="", answer_empty_reason="reasoning_cut_off", reasoning_text="x" * 40, learning_mode="frozen"), (
            "No stated answer came back", "It reasoned in 40 characters first. It gave no stated answer: reasoning_cut_off",
            "Why there was no answer is a note beside the record", "Learning was frozen"),
        ("An answer came back", "It answered in", "The record holds the hash", "is not the hash of nothing"), shown=False),
    "an error of the model's server": Kind(
        lambda c: _written(c, answer_text="", response_text="", injected=[_source(c.yard, cited=False)], answer_empty_reason=SERVERS_ERROR), (
            "The request was sent for stub-model to answer (", "No stated answer came back", f"What the model did It gave no stated answer: {SERVERS_ERROR}",
            "What was sent", "It is every message that was sent.",
            "1 source found in memory", "Stated by a person In force No answer",
            "No answer came, so there is nothing here to judge."),
        ("An answer came back", "It answered in", "It reasoned", "does not use the words", "Not detected", "The record holds the hash",
         "is not the hash of nothing"), ("1 source, 0 used",), shown=False),
    "an error of the model's server, its source replaced before it and graded since": Kind(
        lambda c: _written(c, answer_text="", response_text="", answer_empty_reason=SERVERS_ERROR,
                           injected=[{**_source(c.old, cited=False), "reliability": "B"}]), (
            "Superseded before this turn, ", "Reliability: B then, E now"), shown=False),
    "an empty answer": Kind(lambda c: _written(c, answer_text="", response_text="", injected=[_source(c.yard, cited=False)]), (
        "An empty answer came back", "What the model did It gave an empty answer.", "No answer came, so there is nothing here to judge."),
        ("An answer came back", "It answered in", "No stated answer", "does not use the words", "Not detected", "The record holds the hash"),
        shown=False),
    "an MCP client's": Kind(lambda c: _for_a_client(c, injected=[_source(c.yard)]), (
        "MCP client", "An MCP client asked for context", "The client was handed what NEXUS made of it", "What the client was handed",
        "The client reported an answer, and its model as client-reported:m", "The client reported an answer of 15 characters.",
        "It leaves out the client's own instructions and history, which never came here, and its question, of which only the hash is kept.",
        "The question An MCP client's question is not kept, only its hash.",
        "The record holds the hash of the answer and not its words. The hash: "),
        ("A question came in", "An answer came back", "It answered in", "It is every message", "The request went to", "Console", "never seen",
         "can hold"),
        ("An MCP client's question is not kept, only its hash", "MCP client"), shown=False),
    "an MCP client's, its answer empty": Kind(
        lambda c: _for_a_client(c, block=BLOCK + " again", answer_text="", response_text="", injected=[_source(c.yard, cited=False)]), (
            "The client reported an empty answer, and its model as client-reported:m", "What the model did The client reported an empty answer.",
            "No answer came, so there is nothing here to judge."),
        ("The client reported an answer", "An empty answer came back", "It gave an empty answer", "does not use the words",
         "The record holds the hash"), shown=False),
    "an MCP client's, handed nothing": Kind(lambda c: _for_a_client(c, block=""), (
        "There was nothing to hand the client", "No source found in memory"), ("The client was handed",), shown=False),
    "an MCP client's, its request gone": Kind(lambda c: _for_a_client(c, block=BLOCK + " still", injected=[_source(c.yard)]), (
        "The client was handed what NEXUS made of it The client reported",), ("There was nothing to hand", "It leaves out"), after=_swept, shown=False),
    "an MCP client's, with acts it reported under names this instance uses": Kind(
        lambda c: functools.reduce(
            lambda lid, did: _did(c, lid, did[0], "completed", did[1], target=did[2], known="client_reported"),
            (("deploy", "sent twice", "the yard"), ("model_exchange", "200", "a model"), ("web_search", "", "an engine")),
            _for_a_client(c, block=BLOCK + " too")), (
            "deploy the yard The client reported it In its words: sent twice", "model_exchange a model The client reported it In its words: 200",
            "web_search an engine The client reported it It gave no status"),
        ("A response came back", "This instance made it", "web search"), (), ("web search",), shown=False),
    "an exchange answered": Kind(_exchanged("completed", "200"), (
        "Intercepted exchange", "An application sent a request through this instance", "The request was recorded before it was sent",
        f"The request was recorded, and then sent on to {UPSTREAM}", "A response came back (HTTP 200)",
        "It is the whole request the application sent.", "This instance added no source to this request.",
        f"The last words sent as a user's {ASKED}", "The record holds the hash of what came back and not its words. The hash: ",
        "What was sent", "What the model did A response came back (HTTP 200). What came back is told by the exchange's own entry",
        "which is sealed apart from this record and is not checked here"),
        ("A question came in", "An answer came back", "It answered", "No source was found in memory", "model_exchange", "how long the answer was",
         "It is every message", "a user wrote"), ("Intercepted exchange",), ("Console",), shown=False),
    "an exchange that brought an error": Kind(_exchanged("completed", "500", injected=lambda c: [_source(c.yard, cited=False)]), (
        "What the model did What came back was no answer: HTTP 500", "Stated by a person In force No answer", "No answer came, so there is nothing here to judge.",
        "What was sent"), ("A response came back", "An answer came back", "was not tested", "Not tested"), shown=False),
    "an exchange that did not finish": Kind(_exchanged(
        "incomplete", "harness_disconnected: the harness closed the connection", injected=lambda c: [_source(c.yard, cited=False)]), (
            "What the model did The exchange did not finish: harness_disconnected: the harness closed the connection",
            "Stated by a person In force Not tested"),
        ("A response came back", "cut short", "o answer"), shown=False),            # all of it may have: the harness left first
    "an exchange with no outcome": Kind(_exchanged("requested", None), ("What came back is not recorded",), ("A response came back",), shown=False),
    "an exchange whose answer asked for tools": Kind(lambda c: _tools(c, _exchanged("completed", "200")(c)), (
        "tool_use:toolu_0:find Seen as it passed through A result was reported",
        "tool_use:toolu_1:find Seen as it passed through An error was reported",
        "tool_use:toolu_2:find Seen as it passed through No result was reported"), ("Done",), shown=False),
    "an exchange whose answer asked for more tools than are listed": Kind(
        lambda c: functools.reduce(lambda lid, n: _did(c, lid, "tool_use", "requested", None, target=f"tool_use:toolu_{n}:find", known="intercepted"),
                                   range(202), _exchanged("completed", "200")(c)),
        ("2 more tool uses are in the whole record, below.",), (), shown=False),
    "an exchange with a source added": Kind(
        _exchanged("completed", "200", injected=lambda c: [_source(c.yard, cited=False)], context={"hash": "0" * 64}), (
            "1 source from memory added to it", "Whether the answer used the source added to the request was not tested.", "Not tested",
            "It leaves out the retrieval block added to it before it was forwarded",
            "Whether the answer used its sources was not tested, so there is no claim here to judge."),
        ("It is the whole request", "does not use the words", "Not detected"), ("1 source, use not recorded",), shown=False),
    "a web search that was shown": Kind(lambda c: _did(c, _written(c, block=WEB, injected=[_source(c.own)]), "web_search", "completed", "200"), (
        "A web search was made", "What a web search found was in the request too: By part shows it.",
        f"What a person confirmed A web search. A response came back (HTTP 200) It was sent to {UPSTREAM}"),
        ("nothing it found", "own earlier answers"), ("1 source, 1 used; a web search",), ("gave it nothing",)),
    "a web search with every result withheld": Kind(
        lambda c: _did(c, _written(c, reference_gateway=WITHHELD), "web_search", "completed", "200"), (
            "A web search was made, and the reference gateway withheld 3 of its 3 results for imperative_shape",
            "Nothing a web search found was in the request.", "3 search results withheld"),
        ("was in the request too",), ("a web search that gave it nothing", "3 search results withheld")),
    "a web search with every result withheld, and its request gone": Kind(
        lambda c: _did(c, _written(c, block=BLOCK + " yet", reference_gateway=WITHHELD), "web_search", "completed", "200"), (
            "Nothing a web search found was in the request.",), ("could not be read here",), after=_swept),
    "a web search with one result withheld": Kind(lambda c: _did(c, _written(c, block=WEB + " again", reference_gateway={
        "state": "on", "admitted": 2, "withheld": 1, "by_rule": {"imperative_shape": 1},
        "withheld_results": [{"rank": 2, "rules": ["imperative_shape"]}]}), "web_search", "completed", "200"), (
            "A web search was made, and the reference gateway withheld 1 of its 3 results for imperative_shape",
            "was in the request too", "1 search result withheld"), ("Nothing a web search found",)),
    "a web search that found nothing": Kind(lambda c: _did(c, _written(c), "web_search", "completed", "200"), (
        "A web search was made", "Nothing a web search found was in the request."),
        ("was in the request too", "could not be read here", "reference gateway")),
    "a web search with nothing withheld": Kind(lambda c: _did(c, _written(c, block=WEB + " now", reference_gateway={
        "state": "on", "admitted": 3, "withheld": 0, "by_rule": {}, "withheld_results": []}), "web_search", "completed", "200"), (
            "A web search was made, and the reference gateway withheld none of its 3 results", "was in the request too"),
        ("results withheld",)),
    "a web search that brought an error": Kind(lambda c: _did(c, _written(c), "web_search", "completed", "502"), (
        "A web search was sent, and what came back was no results: HTTP 502", "Nothing a web search found was in the request.",
        "A web search. What came back was no answer: HTTP 502 It was sent to"),
        ("was in the request too", "A web search was made", "A response came back", "Done"), ("a web search that gave it nothing",)),
    "a web search that failed": Kind(lambda c: _did(c, _written(c), "web_search", "failed", "ReadTimeout"), (
        "A web search was tried, and it failed: ReadTimeout", "Nothing a web search found was in the request.",
        "A web search. The request failed: ReadTimeout It was sent to"),
        ("was in the request too", "A web search was made", "search was sent", "othing came back")),               # a part of it may have
    "a web search with no outcome": Kind(lambda c: _did(c, _written(c), "web_search", "requested", None), (
        "A web search was asked for, and what became of it is not recorded", "A web search. What came back is not recorded It was sent to"),
        ("was in the request too", "A web search was made", "search was sent")),
    "a web search, and its request gone": Kind(lambda c: _did(c, _written(c, block=WEB + " today"), "web_search", "completed", "200"), (
        "A web search was made",
        "Whether anything a web search found was in the request could not be read here."),
        ("was in the request too", "Nothing a web search found"), ("; a web search",), ("gave it nothing",), after=_swept),
    "a request replaced by another": Kind(lambda c: _written(c, block=BLOCK + " more"), (
        "The request went to stub-model An answer came back", "these bytes do not hash to the record's request_hash"),
        ("bytes)", "It is every message"), ("The kept request does not match the record's hash",), after=_replaced),
    "resting on its own earlier answers": Kind(lambda c: _written(c, injected=[_source(c.own)]), (
        OWN_TURNS, "Read out of an earlier answer"),
        ("Rests only", "every source this instance gave"), ("Every source from memory is from its own earlier turns",)),
    "a web search's results, from before searches were recorded": Kind(
        lambda c: _written(c, block=WEB + " long ago", injected=[_source(c.own)]), (
            "What a web search found was added to the request", "What a web search found was in the request too: By part shows it.", OWN_TURNS),
        ("A web search was made", "Nothing a web search found", "every source this instance gave"),
        ("Every source from memory is from its own earlier turns",)),
    "a note that there was no answer, put beside a sealed one": Kind(lambda c: c.ask(), (
        "Verified: what block", "An answer came back", "It answered in 31 characters. The answer uses the words of its one source.",
        f"{OVERRULED} {SERVERS_ERROR}", "In force Yes", "Are the claims it used right? What you say of a claim is what NEXUS learns from."),
        ("No stated answer came back", "It gave no stated answer", "No answer", "Why there was no answer"), after=_noted),
    "an answer of no words, after its reasoning, from before 1.4.0": Kind(
        lambda c: _written(c, answer_text="\n", response_text="\n", injected=[_source(c.yard, cited=False)], reasoning_text="x" * 40,
                           answer_empty_reason="the reply contained only reasoning"), (
            "It answered in 1 character. It reasoned in 40 characters first.",
            f"{OVERRULED} the reply contained only reasoning", "Not detected"),
        ("No stated answer came back", "It gave no stated answer")),
    "changed since it was written": Kind(lambda c: c.ask(), (
        "Does not verify: its fields do not match its hash",
        "The kept request has the hash this record names, and the record does not verify: it is no proof of what was sent."),
        ("Verified", "It is every message"), after=_changed),
    "changed together with its hash": Kind(lambda c: c.ask(), (
        "Does not verify: its hash is not the one that was sealed", "it is no proof of what was sent."), ("Verified", "It is every message"),
        after=lambda c, lid: _changed(c, lid, with_its_hash=True)),
    "disposed of": Kind(lambda c: _written(c, injected=[_source(c.yard), _source(c.gate, cited=False)], **PERSON), (
        "What this record held was disposed of on",
        "Its hash, its time, its classification, its sources, whether learning was frozen and some notes beside its hash are kept."
        f" {ERASED} The reason given: a request for erasure",
        "Verified: what is left of it is what block", "In force", "Yes", "Not detected"),
        ("Console", "tombstoned", "The request went to", "Accountable", "No one is recorded", "A question came in", "has not changed",
         "What the model did", "The question"), ("The record was disposed of", "2 sources, 1 used"), ("Console",), after=_disposed),
    "disposed of, no source found used": Kind(lambda c: _written(c, injected=[_source(c.yard, cited=False)]), (
        "Not recorded", "The record was disposed of, so there is nothing left here to judge."),
        ("Not detected", "Not tested", "The answer does not use"), ("1 source, use not recorded",), after=_disposed),
    "disposed of, with no source, while learning was frozen": Kind(lambda c: _written(c, learning_mode="frozen"), (
        "The record names no source.", "Learning was frozen", f"whether learning was frozen and some notes beside its hash are kept. {ERASED}"),
        ("No source was found in memory", "its sources are shown"), ("No source from memory",), after=_disposed),
}


#: The page's own stops that follow a box of someone else's words, or a code: a browser may break the line between them.
CLINGS = """() => {
  const boxed = (node) => node.parentElement.closest(".outside, .exact, .badge, code") !== null, out = [];
  const block = (node) => { let e = node.parentElement; while (getComputedStyle(e).display === "inline") e = e.parentElement; return e; };
  const around = (node) => { let e = node.parentElement.closest(".outside, .exact, .badge, code"); return block({parentElement: e.parentElement}); };
  const walk = document.createTreeWalker(document.querySelector("main"), NodeFilter.SHOW_TEXT);
  let last = null;
  for (let node = walk.nextNode(); node; node = walk.nextNode()) {
    if (node.data === "") continue;
    if (last && boxed(last) && !boxed(node) && /^[.,;:!?)\\]]/.test(node.data) && around(last) === block(node)) {
      out.push(`${last.data.slice(-40)}${node.data.slice(0, 20)}`);
    }
    last = node;
  }
  return out;
}"""
#: The page's own words that begin a line with a stop, wherever it came to stand there.
STRAY = """() => {
  const walk = document.createTreeWalker(document.querySelector("main"), NodeFilter.SHOW_TEXT), out = [];
  for (let node = walk.nextNode(); node; node = walk.nextNode()) {
    const at = node.data.search(/\\S/);
    if (at < 0 || !".,;:!?)]".includes(node.data[at]) || node.parentElement.closest(".outside, .exact")) continue;
    const range = document.createRange();
    range.setStart(node, at);
    range.setEnd(node, at + 1);
    let block = node.parentElement;
    while (getComputedStyle(block).display === "inline") block = block.parentElement;
    const edge = block.getBoundingClientRect().left + block.clientLeft + parseFloat(getComputedStyle(block).paddingLeft);
    if (range.getBoundingClientRect().left < edge + 2) out.push(node.parentElement.textContent.slice(-80));
  }
  return out;
}"""


def _in_line(page, widths=(1440, 1024, 390)) -> None:
    """No stop of the page's follows a box, and none stands at the start of a line at any of these widths."""
    clings = page.evaluate(CLINGS)
    assert clings == [], f"a stop follows a box, and a browser may begin a line with it: {clings}"
    for width in widths:
        page.set_viewport_size({"width": width, "height": 1000})
        assert page.evaluate(STRAY) == [], f"a stop stands at the start of a line, at {width} pixels"
    page.set_viewport_size({"width": 1440, "height": 1000})


def _told(console, lid: str) -> "tuple[str, str]":
    """What a record's page says of it (the record and the boxes beside it), and what its card says."""
    page = console.visit(f"/trace?id={lid}&q={lid}")
    sync_api.expect(page.locator(".record .badge").first).to_be_visible()
    card = page.locator(f'.card[href="/trace?id={lid}"]')
    sync_api.expect(card).to_be_visible()
    _in_line(page)
    plain = lambda where: " ".join(page.locator(where).inner_text().split())                                # noqa: E731
    return f"{plain('.record')} {plain('.side')}", " ".join(card.inner_text().split())


def test_w1_what_is_said_of_each_kind_of_record_is_true_of_it(console):                                    # noqa: F811
    console.yard, console.gate = console.state(), console.state("brastor gate is at grid nine")
    console.old = console.state("vemplic mast is at grid six", reliability="E")
    console.post("/outcome/confirm", event_type="correction", decision="superseded", direction="contradicting", magnitude=0.0,
                 references={"belief_ids": [console.old]}, notes="superseded_by: grid seven", confirmed=True)
    from backend.kb.granularity import Granularity
    console.own = console.services.store.add(subject="quillon lamp", relation="is_at", object="grid ten", weight=0.9, tier=2,
                                             source="extraction", granularity=Granularity.TOPIC)
    made = {name: kind.make(console) for name, kind in KINDS.items() if kind.sealed}
    console.seal()
    made |= {name: kind.make(console) for name, kind in KINDS.items() if not kind.sealed}
    for name, kind in KINDS.items():
        if kind.after:
            kind.after(console, made[name])
    wrong = {}
    for name, kind in KINDS.items():
        page, card = _told(console, made[name])
        never = (*kind.never, *ANOTHERS, *(() if kind.shown else GIVEN_TO_A_MODEL))
        said = {"not said": [s for s in kind.says if s not in page], "said": [s for s in never if s in page],
                "not on its card": [s for s in kind.card if s not in card], "on its card": [s for s in kind.card_never if s in card]}
        wrong |= {name: said} if any(said.values()) else {}
    assert wrong == {}, json.dumps(wrong, indent=1, ensure_ascii=False)


@pytest.mark.parametrize("planted", [
    """(p) => { const box = p.ownerDocument.createElement("code"); box.textContent = "9f86d0"; p.append(box, "?"); }""",
    """(p) => { const box = p.ownerDocument.createElement("b"); box.innerHTML = '<i class="outside given">a model</i>'; p.append("(by ", box, ") and more"); }""",
], ids=["a question mark after a code", "a bracket after a name inside other marks"])
def test_w1_witness_a_stop_after_a_box_is_named_at_every_width(console, planted):                            # noqa: F811
    page = console.visit(f"/trace?id={console.ask()}")
    sync_api.expect(page.locator(".record .badge").first).to_be_visible()
    _in_line(page)
    page.locator(".record p").last.evaluate(planted)
    with pytest.raises(AssertionError, match="a stop follows a box"):
        _in_line(page)


@pytest.mark.parametrize("found, said", [
    (None, "Not checked: The instance failed while it answered (HTTP 500)."),
    ({"proofs": {"failed": 1}}, "Does not verify: its proof is not the one that was sealed"),
    ({"layers": {"chain": {"ok": False}}}, "Does not verify: the chain of sealed blocks is broken"),
    ({}, "Does not verify: a later word")], ids=["no answer", "its proof", "the chain", "a verdict this page does not know"])
def test_w1_a_check_that_was_not_made_or_did_not_hold_is_told_as_that(console, found, said):                # noqa: F811
    lid = console.ask()
    console.seal()

    def checked(route):
        if found is None:
            return route.fulfill(status=500, body="")
        got = route.fetch().json()
        route.fulfill(json={**got, "verdict": "a later word", **found, "layers": {**got["layers"], **found.get("layers", {})}})
    console.context.route(f"**/lineage/{lid}/verify", checked)
    page, _ = _told(console, lid)
    worth = "could not be checked" if found is None else "does not verify"
    assert said in page and f"and the record {worth}: it is no proof of what was sent." in page
    assert "Verified" not in page and "It is every message" not in page


def test_w1_a_request_that_could_not_be_read_is_not_said_to_be_gone(console):                               # noqa: F811
    lid = _did(console, _written(console, block=WEB), "web_search", "completed", "200")
    console.context.route(f"**/lineage/{lid}/request", lambda route: route.fulfill(status=500, body=""))
    page, _ = _told(console, lid)
    assert "The kept request could not be read." in page and "the request could not be read here." in page
    assert "is kept" not in page and "was in the request too" not in page and "bytes)" not in page


# W2 -------------------------------------------------------------------------------------------------------------

def test_w2_a_record_is_never_on_the_screen_beside_records_of_another_level(console):                      # noqa: F811
    plain = console.ask("what is the weather today?")
    marked = console.ask("what is the vemplic mast?", classification="SECRET")
    console.apart()
    cards, record = console.page.locator(".cards .card"), console.page.get_by_role("article", name="Record")
    chooser, level = console.page.locator("select[name=classification]"), lambda: parse_qs(urlsplit(console.page.url).query)
    for asked in ("", "&classification=not+declared", "&classification=SECRET"):
        page = console.visit(f"/trace?id={marked}{asked}")
        sync_api.expect(record.locator(".badge.level")).to_have_text("SECRET")
        sync_api.expect(cards).to_have_count(1)
        sync_api.expect(cards).to_have_attribute("href", f"/trace?id={marked}")
        sync_api.expect(chooser).to_have_value("SECRET")
        assert level().get("classification", ["SECRET"]) == ["SECRET"], "the address says the level that is shown"

    # another level is chosen: what is on the screen is watched, at every change, for the two together
    page.evaluate("""() => {
      window.together = [];
      new MutationObserver(() => {
        const at = document.querySelector(".record .badge.level"), rows = document.querySelector(".cards").textContent;
        if (at && rows.includes("weather")) window.together.push(rows);
      }).observe(document.querySelector("main"), {subtree: true, childList: true, characterData: true});
    }""")
    chooser.select_option("not declared")
    sync_api.expect(record.get_by_role("heading", level=1)).to_contain_text(plain)
    sync_api.expect(cards).to_have_attribute("href", f"/trace?id={plain}")
    assert page.evaluate("window.together") == [], "the record is closed before the other level is listed"


@pytest.mark.parametrize("late", ["the record", "the list"])
def test_w2_a_level_chosen_while_another_is_being_read_is_the_one_shown(console, late):                    # noqa: F811
    """What was asked for first arrives last: it does not take the page back to its own level."""
    plain = console.ask("what is the weather today?")
    marked = console.ask("what is the vemplic mast?", classification="SECRET")
    console.apart()
    page, held = console.visit("/trace"), []
    chooser, cards = page.locator("select[name=classification]"), page.locator(".cards .card")
    chooser.select_option("not declared")
    sync_api.expect(cards).to_have_attribute("href", f"/trace?id={plain}")
    console.context.route(f"**/lineage/{marked}" if late == "the record" else "**/lineage/search?classification=SECRET", lambda r: held.append(r))
    chooser.select_option("SECRET")
    for _ in range(400):
        if held:
            break
        page.wait_for_timeout(50)
    sync_api.expect(cards.filter(has_text="weather")).to_have_count(0)         # none of the level that was left
    chooser.select_option("not declared")
    sync_api.expect(cards).to_have_attribute("href", f"/trace?id={plain}")
    held[0].continue_()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    sync_api.expect(cards).to_have_attribute("href", f"/trace?id={plain}")
    sync_api.expect(page.get_by_role("article", name="Record").get_by_role("heading", level=1)).to_contain_text(plain)
    assert parse_qs(urlsplit(page.url).query) == {"id": [plain], "classification": ["not declared"]}


def test_w2_a_record_that_arrives_in_the_moment_another_level_is_chosen_is_not_opened(console):             # noqa: F811
    """After the choice and before the page has drawn it: the frame is held back here, so the moment lasts."""
    plain = console.ask("what is the weather today?")
    marked = console.ask("what is the vemplic mast?", classification="SECRET")
    console.apart()
    console.context.add_init_script("""(() => {
      const real = window.fetch;
      window.held = [];
      window.requestAnimationFrame = () => 0;
      window.fetch = async (...asked) => {
        const got = await real(...asked);
        if (!String(asked[0]).includes(%s)) return got;
        const body = await got.text();
        await new Promise((go) => window.held.push(go));
        return new Response(body, {status: got.status, headers: got.headers});
      };
    })()""" % json.dumps(marked))
    page = console.visit("/trace?classification=SECRET")
    page.wait_for_load_state("networkidle")
    assert page.evaluate("""() => {
      const chooser = document.querySelector("select[name=classification]");
      chooser.value = "not declared";
      chooser.dispatchEvent(new Event("change", {bubbles: true}));
      window.held.forEach((go) => go());
      return [chooser.value, window.held.length > 0];
    }""") == ["not declared", True]
    sync_api.expect(page.locator(".cards .card")).to_have_attribute("href", f"/trace?id={plain}")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    sync_api.expect(page.locator(".cards .card")).to_have_attribute("href", f"/trace?id={plain}")
    sync_api.expect(page.get_by_role("article", name="Record").get_by_role("heading", level=1)).to_contain_text(plain)


def test_w2_an_empty_list_names_the_level_it_is_of(console):                                                # noqa: F811
    console.ask("what is the vemplic mast?", classification="SECRET")
    console.apart()
    said = console.page.locator(".list-state")
    for address, words in (
            ("/trace?classification=OFFICIAL", "This instance holds no record at OFFICIAL. It holds records at other levels (SECRET)."),
            ("/trace?classification=OFFICIAL&q=mast", "Nothing matched in any record at OFFICIAL. Records at other levels were not searched (SECRET)."),
            ("/trace?q=zzz", "Nothing matched, in the whole record.")):
        console.visit(address)
        sync_api.expect(said).to_have_text(words)


def test_w2_a_record_says_that_what_a_higher_level_holds_is_not_told(console):                              # noqa: F811
    held = console.state()
    lid = console.ask()
    console.apart()
    page, _ = _told(console, lid)
    assert "is not told here" not in page
    console.state("vemplic mast is at grid nine", classification="SECRET")
    page, _ = _told(console, lid)
    assert held and "This instance also holds something at a higher level, and whether any of it is about this source is not told here: SECRET" in page


# W3 -------------------------------------------------------------------------------------------------------------

TURNS = "\u202e"
KEYED = {"by_rule", "commitments"}                                    # dictionaries whose names are data
FREE = {"question", "text", "raw", "subject", "object", "relation", "model_id", "work_unit_id", "scope", "accountable_identity",
        "target", "kind", "archive_reason", "reason", "detail", "hint", "error", "t", "message", "sentence", "model", "login", "why",
        "leaves_out", "not_in_parts", "beside", "role", "boundary_not_applied", "answer_empty_reason", "flags", "unsplit", "severity"}
#: What is on the page, text and attribute alike, that would turn the words after it. A value is not drawn: a person
#: chooses it by the words beside it.
RAW = """() => {
  const turns = /[\\u202a-\\u202e\\u2066-\\u2069]/, found = [];
  const walk = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  for (let node = walk.nextNode(); node; node = walk.nextNode()) {
    if (node.nodeType === Node.TEXT_NODE) {
      if (turns.test(node.data)) found.push(node.parentElement.outerHTML.slice(0, 200));
    } else {
      for (const a of node.attributes) if (a.name !== "value" && turns.test(a.value)) found.push(`${node.localName} ${a.name}`);
    }
  }
  return found;
}"""


def _planted(value, only, name: str = ""):
    """`value` with a character that turns the text in each string it holds; with `only`, in those of these names."""
    if isinstance(value, dict):
        return {(k[:2] + TURNS + k[2:] if name in KEYED else k): _planted(v, only, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_planted(v, only, name) for v in value]
    if isinstance(value, str) and value and (name in only if only else name != "lineage_id"):       # the id is what the page asked by
        return value[:2] + TURNS + value[2:]
    return value


def _plant(console, only, more: dict) -> None:                                                              # noqa: F811
    """Every answer of the instance is planted, and every frame; `more` is what else a frame of that name carries."""
    def answered(r):
        url, sent = r.request.url.replace("%E2%80%AE", ""), (r.request.post_data or "").replace(TURNS, "").replace("\\u202e", "")
        answer = r.fetch(url=url, headers={**r.request.headers, "sec-fetch-site": "same-origin"}, **({"post_data": sent} if sent else {}))
        kind = answer.headers.get("content-type", "").partition(";")[0]
        if kind == "application/json":
            body = {**answer.json(), "login": "j. rivera"} if urlsplit(url).path == "/whoami" else answer.json()
            return r.fulfill(response=answer, json=_planted(body, only))
        if kind != "text/event-stream":
            return r.fulfill(response=answer)
        event, lines = "", []
        for line in answer.text().split("\n"):
            event = line[6:].strip() if line[:6] == "event:" else event
            if line[:5] == "data:":
                data = json.loads(line[5:])
                line = "data: " + json.dumps(_planted({**data, **more.get(event, {})} if isinstance(data, dict) else data, only))
            lines.append(line)
        return r.fulfill(response=answer, body="\n".join(lines))
    console.context.route("**/*", answered)


def test_w3_what_a_later_version_flags_is_told_by_its_own_name_and_words(console):                          # noqa: F811
    lid = console.ask()

    def later(route):
        got = route.fetch()
        kept = got.json()
        route.fulfill(response=got, json={**kept, "flags": [{"flag": "a_later_one", "n": 1, "of": 1, "belief_ids": [1]}],
                                          "flag_meaning": {**kept["flag_meaning"], "a_later_one": "what a later version looks for"}})
    console.context.route(f"**/lineage/{lid}", later)
    page = console.visit(f"/trace?id={lid}")
    sync_api.expect(page.locator(".stands-out")).to_have_text("a_later_onewhat a later version looks for")


@pytest.mark.parametrize("only", [None, FREE], ids=["every string", "the words alone"])
def test_w3_no_string_from_the_instance_reaches_the_page_raw(console, only):                                # noqa: F811
    """In the first run no name, state or reason is one the page knows, so what it falls back to is held as well."""
    old = console.state()
    lid = _exchanged("completed", "500", injected=lambda c: [_source(old, cited=False)], work_unit_id="case-7", scope="north", **PERSON)(console)
    _did(console, lid, "tool_use", "requested", None, target="find")
    twice = b'{"model": "m", "model": "n", "messages": []}'
    whole = console.relayed({}, request_body=twice, request_hash=hashlib.sha256(twice).hexdigest())             # it is not split
    searched = _did(console, _written(console, block=WEB, reference_gateway=WITHHELD, injected=[_source(old)]), "web_search", "failed", "ConnectError")
    console.post("/outcome/confirm", event_type="correction", decision="superseded", direction="contradicting",
                 references={"belief_ids": [old]}, magnitude=0.0, notes="superseded_by: grid nine", confirmed=True)
    gone = console.ask()
    console.seal()
    _disposed(console, gone)
    marked = console.ask("what is the vemplic mast?", classification="SECRET")
    console.apart()
    _plant(console, only, {
        "done": {"answer_empty": True, "answer_empty_reason": "cut off", "unit_closed": True, "unit_already_closed": True,
                 "unit_closed_at_time_of_turn": True, "boundary_not_applied": "no one accountable", "flags": ["a flag"]}})
    codes = console.page.locator(".unseen[data-code='U+202E']")
    drawn = lambda: codes.count() + console.page.locator("main").inner_text().count("‹U+202E")                # noqa: E731
    for record in (lid, searched, gone, marked, whole):
        page = console.visit(f"/trace?id={record}")
        sync_api.expect(page.locator(".record .badge").first).to_be_visible()
        page.wait_for_load_state("networkidle")
        for view in ("By source", "By part", "Exact request"):
            if page.get_by_role("button", name=view).count():
                page.get_by_role("button", name=view).click()
            assert page.evaluate(RAW) == [], (record, view)
            _in_line(page, (1440, 390))
            assert drawn() > 5, "and what was planted is on the page, as codes"
    for address in ("/trace?flag=gleaming", "/trace?id=nobody", "/trace"):
        console.visit(address).wait_for_load_state("networkidle")
        assert console.page.evaluate(RAW) == [], address

    console.services.pending_alerts += [{"event": "kb_pressure_alert", **alert} for alert in (
        {"type": "web_search", "action": "not_recorded", "detail": "the search was not sent"},
        {"type": "semantic_duplicates", "count": 2}, {"type": "cortex_drift", "distance": 0.3, "severity": "warn"},
        {"type": "staleness", "action": "review", "detail": "a domain is stale"},
        {"type": "label_question", "subject": "hobbern yard", "relation": "is_a", "object": "at grid twelve", "rests_on": 2,
         "answers": {"right": {"event_type": "label_question"}}})]
    page = console.visit("/")
    _type(page, "The vemplic mast is at grid nine.")
    sync_api.expect(page.locator(".rests")).to_contain_text("See what the model was shown")
    page.wait_for_load_state("networkidle")
    assert page.evaluate(RAW) == [] and page.locator(".proposal").count() >= 5 and drawn() > 10
    _in_line(page)
    page.locator("input[name=scope]").fill("x" * 5000)
    _type(page, ASKED)
    sync_api.expect(page.locator(".turn .failure")).to_be_visible()
    assert page.evaluate(RAW) == []


# W4 -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, said", [
    ("\u200b" * 1_000_000, ["1,000,000 characters here show nothing", "U+200B ×1,000,000"]),
    ("\u200b\u200c" * 500_000, [
        "6,250 characters here show nothing", "After the first 200, the codes stand in the text itself, as ‹U+200B›.", "‹U+200C›‹U+200B›‹U+200C›",
        "This text is long, and is drawn without its last 993,750 characters."]),
    ("a\u05d0" * 500_000, ["This text is long, and is drawn without its last 950,006 characters."]),
    ("\u0628" * 1_000_000, ["This text is long, and is drawn without its last 950,006 characters."]),
], ids=["one run", "two kinds in turn", "two directions in turn", "one word"])
def test_w4_a_request_made_to_be_slow_to_draw_is_drawn_at_once(console, text, said):                        # noqa: F811
    """A million characters each, that a browser needs minutes to lay out whole."""
    lid = console.relayed({"model": "m", "messages": [{"role": "user", "content": "first " + text}]})
    page = console.visit(f"/trace?id={lid}")
    page.set_default_timeout(10_000)
    page.get_by_role("button", name="By part").click()
    for words in said:
        console.sees(words)
    page.get_by_role("button", name="Exact request").click()
    sync_api.expect(page.locator(".computed.same")).to_be_visible(), "the hash is still of every byte"
    assert page.evaluate("document.querySelectorAll('.unseen').length") <= 600


def test_w4_a_person_may_ask_for_all_of_a_long_text(console):                                               # noqa: F811
    lid = console.relayed({"model": "m", "messages": [{"role": "user", "content": "word " * 40_000 + "the end of it"}]})
    page = console.visit(f"/trace?id={lid}")
    page.get_by_role("button", name="By part").click()
    drawn = page.locator(".exact")
    console.sees("This text is long, and is drawn without its last 150,013 characters.")
    assert "the end of it" not in drawn.inner_text()
    page.get_by_role("button", name="Draw all of it").click()
    sync_api.expect(drawn).to_contain_text("the end of it")
    sync_api.expect(page.get_by_text("This text is long")).to_have_count(0)


def test_w4_a_text_is_never_cut_inside_a_character(console):                                                # noqa: F811
    lid = console.relayed({"model": "m", "messages": [{"role": "user", "content": "x" + "\U0001f600" * 40_000}]})
    page = console.visit(f"/trace?id={lid}")
    page.get_by_role("button", name="By part").click()
    console.sees("This text is long, and is drawn without its last 15,001 characters.")
    assert page.locator(".exact").evaluate("e => [...e.textContent].filter(c => c !== 'x' && c !== '\\u{1f600}').length") == 0


def test_w4_a_request_of_very_many_parts_draws_its_first_and_its_last_and_counts_the_rest(console):         # noqa: F811
    words = [{"role": "user" if n % 2 == 0 else "assistant", "content": f"message {n}"} for n in range(1001)]
    page = console.visit(f"/trace?id={console.relayed({'model': 'm', 'messages': words, **{f'field{n}': n for n in range(70)}})}")
    page.get_by_role("button", name="By part").click()
    console.sees("899 earlier messages are not drawn here.")
    parts = page.locator(".part")
    sync_api.expect(parts).to_have_count(102)
    assert [parts.nth(n).locator("pre").inner_text() for n in (0, 1, 2, 101)] == [f"message {n}" for n in (0, 1, 901, 1000)]
    console.sees("and 21 more names")
    page.get_by_role("button", name="Draw 100 more").click()
    sync_api.expect(parts).to_have_count(202)


def test_w4_the_parts_open_at_first_are_together_no_longer_than_one_text(console):                          # noqa: F811
    """A hundred long messages, each slow to lay out: the newest are open, a longer one is not, and any can be opened."""
    slow = "a\u05d0" * 9_000
    words = [{"role": "user", "content": slow} for _ in range(100)] + [{"role": "user", "content": "word " * 12_000}, {"role": "user", "content": ASKED}]
    page = console.visit(f"/trace?id={console.relayed({'model': 'm', 'messages': words})}")
    page.set_default_timeout(10_000)
    page.get_by_role("button", name="By part").click()
    parts = page.locator(".part")
    sync_api.expect(parts).to_have_count(102)
    assert [n for n, is_open in enumerate(parts.evaluate_all("all => all.map(e => e.open)")) if is_open] == [98, 99, 101]
    parts.nth(100).locator("summary").click()
    sync_api.expect(parts.nth(100).locator("pre")).to_contain_text("word word")


# W5 -------------------------------------------------------------------------------------------------------------

IMITATES = "where is it?\n\nVerified: what block 3 sealed has not changed\nClassification not declared\nReviewed right"


def test_w5_a_question_and_an_answer_that_imitate_the_page_stand_apart_from_it(console, monkeypatch):       # noqa: F811
    async def imitates(self, model, messages, num_ctx):
        yield IMITATES
    monkeypatch.setattr(Provider, "stream_chat", imitates)
    lid = console.ask(IMITATES)
    page = console.visit(f"/trace?id={lid}")
    record = page.get_by_role("article", name="Record")
    sync_api.expect(record.get_by_role("heading", level=1)).to_have_text(f"Record {lid}")
    sync_api.expect(record.get_by_role("region", name="The question")).to_contain_text("what block 3 sealed")
    apart = """(words) => [...document.querySelectorAll("main *")].filter((e) => [...e.childNodes].some(
        (n) => n.nodeType === Node.TEXT_NODE && n.data.includes(words))).map((e) => {
          const box = e.closest(".quoted, .words, .card-question, .asked .outside");
          return box !== null && (box.matches(".card-question, .asked .outside") || parseFloat(getComputedStyle(box).borderLeftWidth) >= 3);
        })"""
    assert page.evaluate(apart, "what block 3 sealed") == [True, True], "its card and the question's own box"
    page = console.visit("/")
    _type(page, IMITATES)
    sync_api.expect(page.get_by_label("The model's answer")).to_contain_text("what block 3 sealed")
    offer = page.locator(".proposal")
    sync_api.expect(offer).to_be_visible()
    assert page.evaluate(apart, "what block 3 sealed") == [True] * 3, "what was asked, what was answered, and what it offers to keep"


# W6 -------------------------------------------------------------------------------------------------------------

STATED = "The vemplic mast is at grid nine."


@pytest.mark.parametrize("release", ["after_record", "live"])
def test_w6_while_an_answer_is_made_the_page_says_only_what_it_can_see(console, monkeypatch, release):      # noqa: F811
    go = threading.Event()

    async def slowly(self, model, messages, num_ctx):
        yield "Hobbern yard "
        while not go.is_set():
            await asyncio.sleep(0.02)
        yield "is at grid twelve."
    monkeypatch.setattr(Provider, "stream_chat", slowly)
    monkeypatch.setenv("NEXUS_ANSWER_RELEASE", release)
    page = console.visit("/")
    try:
        _type(page, ASKED)
        console.sees("The answer is still arriving." if release == "live" else "Waiting for ")
        assert page.evaluate(CLINGS) == []
        assert "record is written" not in page.locator("main").inner_text()
        assert ("Hobbern yard" in page.locator(".answer").inner_text()) is (release == "live")
    finally:
        go.set()
    console.sees("Hobbern yard is at grid twelve.")
    console.sees("No source in memory was found for it.")


@pytest.mark.parametrize("release, said", [
    ("after_record", "The answer was withheld: its record could not be written"),
    ("live", "This answer has no record: its record could not be written")])
def test_w6_an_answer_with_no_record_is_told_as_what_became_of_it_and_offers_nothing(console, monkeypatch, release, said):   # noqa: F811
    monkeypatch.setenv("NEXUS_ANSWER_RELEASE", release)

    def refuses(**_):
        raise RuntimeError("the disk is full")
    monkeypatch.setattr(console.services.lineage, "record_turn", refuses)
    page = console.visit("/")
    _type(page, STATED)
    sync_api.expect(page.locator(".turn .failure")).to_contain_text(said)
    assert (page.locator(".words").count() == 1) is (release == "live")
    assert page.locator(".proposal").count() == 0 and page.get_by_role("link", name="See what the model was shown").count() == 0


def test_w6_with_no_record_to_read_nothing_is_offered(console):                                              # noqa: F811
    """What would be offered goes at the record's level, and no one here knows it."""
    console.context.route("**/lineage/*", lambda route: route.fulfill(status=500, body=""))
    page = console.visit("/")
    _type(page, STATED)
    console.sees("Its record could not be read: The instance failed while it answered (HTTP 500).")
    assert page.locator(".proposal").count() == 0 and page.locator(".words").count() == 1


def test_w6_what_is_offered_goes_at_the_level_of_the_turns_own_record(console):                              # noqa: F811
    """The conversation carries a SECRET answer: the next question is asked at no level, and its record is at SECRET."""
    page = console.visit("/")
    page.locator("select[name=classification]").select_option("SECRET")
    _type(page, "what is the brastor gate?")
    sync_api.expect(page.locator(".turn[data-state=answered]")).to_have_count(1)
    page.locator("select[name=classification]").select_option("")
    _type(page, STATED)
    offer = page.get_by_role("region", name="Keep this as something you stated?")
    sync_api.expect(offer).to_contain_text("As this answer's record is, it would be marked SECRET")
    _in_line(page)
    offer.get_by_role("button", name="Keep it").click()
    sync_api.expect(offer).to_contain_text("Kept, as 1 claim.")
    assert [(path, body["classification"]) for path, body in console.posted] == [
        ("/chat", "SECRET"), ("/chat", ""), ("/kb/assert/confirm", "SECRET")]
    _type(page, "what is the latest quillon news today?")
    card = page.get_by_role("region", name="A web search could help")
    sync_api.expect(card).to_contain_text("so this page does not offer it for a record at SECRET")
    assert card.get_by_role("button").all_inner_texts() == ["Dismiss"]


@pytest.mark.parametrize("pieces, told", [
    ([("error", "Ollama error 500 for model 'm'")],
     "No stated answer came back: the model's server answered with an error: Ollama error 500 for model 'm'"),
    ([("thinking", "Let me recall.")], "No stated answer came back: the reply contained only reasoning"),
    ([], "An empty answer came back."),
], ids=["an error of the model's server", "reasoning alone", "nothing at all"])
def test_w6_where_no_answer_came_none_is_shown_as_the_models(console, monkeypatch, pieces, told):            # noqa: F811
    """The stream puts the instance's own word for it where the answer would be, and it is not drawn as the model's."""
    async def answers(self, model, messages, num_ctx):
        for piece in pieces:
            yield piece
    monkeypatch.setattr(Provider, "stream_pieces", answers, raising=False)
    console.state()
    page = console.visit("/")
    _type(page, ASKED)
    console.sees(told)
    sync_api.expect(page.locator(".rests")).to_contain_text("1 source from memory went with the question. See what was sent")
    assert page.get_by_label("The model's answer").count() == 0 and "cut off" not in page.locator("main").inner_text()
    _in_line(page)


@pytest.mark.parametrize("pieces, why, kept", [
    ([("thinking", "Let me recall."), ("content", "\n \n")], "the reply contained only reasoning", "the reply contained only reasoning"),
    ([("content", "\n"), ("error", "Ollama error 500 for model 'm'")],
     "the model's server answered with an error: Ollama error 500 for model 'm'", SERVERS_ERROR),
], ids=["after a reasoning", "before an error"])
def test_w6_blank_lines_alone_are_no_stated_answer_on_either_page(console, monkeypatch, pieces, why, kept):  # noqa: F811
    """One turn, as Ask tells it and as Traces tells its record (UI-B69): no answer was stated, and the same reason."""
    async def answers(self, model, messages, num_ctx):
        for piece in pieces:
            yield piece
    monkeypatch.setattr(Provider, "stream_pieces", answers, raising=False)
    console.state()
    page = console.visit("/")
    _type(page, ASKED)
    console.sees(f"No stated answer came back: {why}")
    assert page.get_by_label("The model's answer").count() == 0
    lid = parse_qs(urlsplit(page.locator(".rests a").get_attribute("href")).query)["id"][0]
    traced, _card = _told(console, lid)
    assert "No stated answer came back" in traced and f"It gave no stated answer: {kept}" in traced
    assert "An answer came back" not in traced and "It answered in" not in traced and "is not the hash of nothing" not in traced


def test_w6_a_claim_that_opposes_another_is_told_in_words_true_of_this_answer_and_of_the_one_before(console):   # noqa: F811
    """It is found among the claims of this answer and between them and the last answer's; the frame does not say which."""
    def also(route):
        answer = route.fetch(headers={**route.request.headers, "sec-fetch-site": "same-origin"})
        route.fulfill(response=answer, body=answer.text().replace(
            "event: done\n", 'event: contradiction_found\ndata: {"subject": "the mast"}\n\nevent: done\n'))
    console.context.route("**/chat", also)
    page = console.visit("/")
    _type(page, ASKED)
    console.sees("A claim read out of it opposes another claim, in it or in the answer before it.")


def test_w6_a_question_asked_again_is_asked_with_everything_it_was_first_asked_with(console):                # noqa: F811
    page = console.visit("/")
    for name, value in (("accountable", "j. rivera"), ("scope", "north"), ("work_unit", "case-7")):
        page.locator(f"input[name={name}]").fill(value)
    _type(page, "what is the latest quillon news today?")
    card = page.get_by_role("region", name="Search the web for this?")
    sync_api.expect(card).to_be_visible()
    for name in ("accountable", "scope", "work_unit"):
        page.locator(f"input[name={name}]").fill("someone else")
    card.get_by_role("button", name="Search and ask again").click()
    sync_api.expect(page.locator(".turn[data-state=answered]")).to_have_count(2)
    asked = [body for path, body in console.posted if path == "/chat"]
    assert asked[1].pop("search") == "what is the latest quillon news today?", "and with the words that were confirmed (CM-6)"
    assert len(asked) == 2 and asked[0] == asked[1] and (asked[1]["accountable"], asked[1]["scope"], asked[1]["work_unit"]) == (
        "j. rivera", "north", "case-7")


@pytest.mark.parametrize("shown, said", [(None, "A web search was made for it, and it brought no results."),
                                         (True, "A web search was made for it."),
                                         (False, "A web search was made for it, and it brought no results.")])
def test_w6_an_answer_a_web_search_was_made_for_says_so(console, shown, said):                              # noqa: F811
    def kept(route):
        got = route.fetch()
        route.fulfill(json={**got.json(), "web_search": {"state": "completed", "status": "200", "shown": shown}})
    console.context.route("**/lineage/*", kept)
    page = console.visit("/")
    _type(page, ASKED)
    sync_api.expect(page.locator(".rests")).to_contain_text(f"No source in memory was found for it. {said}")


def test_w6_a_search_that_gave_nothing_is_told_in_words_true_of_every_such_search(console):                  # noqa: F811
    """`not_recorded` is said of a search that was never sent and of one whose results were withheld after it was."""
    console.services.pending_alerts += [{"event": "kb_pressure_alert", "type": "web_search", "action": "not_recorded", "detail": f"the reason {n}"}
                                        for n in (1, 2)]
    page = console.visit("/")
    _type(page, "what is the weather today?")
    told = page.get_by_role("region", name="The web search gave this answer nothing")
    sync_api.expect(told).to_have_count(2)
    assert ["the reason 1" in told.nth(0).inner_text(), "the reason 2" in told.nth(1).inner_text()] == [True, True]


def test_w6_what_the_instance_noted_of_a_turn_is_shown(console):                                            # noqa: F811
    page = console.visit("/")
    page.locator("input[name=work_unit]").fill("case-7")
    page.locator("input[name=accountable]").fill("j. rivera")
    page.locator("input[name=close]").check()
    _type(page, "what is the weather today?")
    console.sees("Work unit case-7 is closed.")
    _type(page, "what is the weather tomorrow?")
    console.sees("Work unit case-7 was closed when this was asked.")
