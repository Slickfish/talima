"""UI-1 (B-56, run/specs/UI-1.md U1): the request a record keeps, read back for a person.

THE BYTES are the evidence: `request_bodies` holds, by `request_hash`, what a record's `request_hash` covers, and this
module hands them on exactly as kept, with whether they hash to it. THE PARTS are a reading of them, made here on each
request and stored nowhere. Where the record holds a hash of one part (`prompt_prefix_hash`, `context.hash`,
`query_hash`) the part carries that check, so the split is the record's and not this module's opinion: the instructions
end where the record says they do, whatever the constant is today.

WHAT THE BYTES COVER depends on the door. A console turn's are the whole message list NEXUS sent. An MCP turn's are
NEXUS's block alone: the client's own instructions and history never came here, and of its question, which did, the hash
is kept. An intercepted exchange's are the harness's request as it came, before any block NEXUS added to it. `complete`
says whether they are all the model was shown, and `leaves_out` what they are not; neither is said of a copy that is not
the record's.

ONE READING. A request that gives a name twice can be read as two: `json` keeps the last of them, and the model's server
may keep the first. It is shown whole, with that said, and no part or question is read out of it.

Everything in a request is data written by someone else. It is served as JSON strings and never interpreted.
"""
from __future__ import annotations

import base64
import hashlib
import json
import zlib

from backend.classification import NOT_DECLARED
from backend.intercept.protocols import OPENAI, protocol_of
from backend.loop.prefix import STABLE_SYSTEM_PREFIX
from backend.loop.prompt_render import context_hash
from backend.loop.reference_gateway import WEB_HEADER
from backend.memory.capture_settings import KEEP_SETTING
from backend.memory.lineage import IDENTITY_MECHANISMS, INTERCEPTED, MCP_BLOCK

CONTRACT_VERSION = 2                    # 2: `record_scope` and `identity_mechanism` null on a disposed record (CM-0)

#: The declaration a surface that names a person makes on its payload.
PER_PERSON = {
    "declared": True, "field": "accountable", "label": "identity_mechanism", "labels": dict(IDENTITY_MECHANISMS),
    "note": "this names the identity recorded as answerable for one answer, labelled by how it was established; this "
            "instance itself authenticates no person, and it aggregates nothing by person",
}

# Why a record has no kept request: closed, each with the sentence a person reads.
NOT_KEPT = {
    "keep_off": f"{KEEP_SETTING} was off when the record was written, so no request was kept.",
    "refused_at_write": "The bytes offered for this record did not hash to its request_hash, so they were not kept.",
    "disposed": "The record was disposed of, and its request with it. The record's tombstone says when and why.",
    "no_request_hash": "The record has no request_hash, so no request can be tied to it. Records written before the "
                       "hash existed have none.",
    "before_capture": "The record was written before requests were kept.",
    "removed": "The request was kept and is no longer there. The record noted no reason.",
}

MCP_LEAVES_OUT = ("the client's own instructions, history and question: its model ran outside this instance, which was "
                  "sent the question alone and keeps only its hash")
ADDED_LEAVES_OUT = ("the retrieval block added to it before it was forwarded: its hash is on the record (context.hash) "
                    "and its text is not kept")


class NameGivenTwice(ValueError):
    """An object of a request gives one name two values."""


def _once(pairs: list) -> dict:
    out = dict(pairs)
    if len(out) != len(pairs):
        raise NameGivenTwice
    return out


def _document(raw: bytes):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_once)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def absent(rec, disposed: bool) -> str:
    """The one reason, of the closed list, that this record has no kept request."""
    if disposed:
        return "disposed"
    if not rec.request_hash:
        return "no_request_hash"
    note = str((rec.capture_notes or {}).get("request_body") or "")
    if note:
        return "keep_off" if KEEP_SETTING in note else "refused_at_write"
    captured = any(v is not None for v in (rec.inference_seed, rec.model_digest, rec.inference_config_hash,
                                           rec.environment_hash, rec.capture_notes))
    return "removed" if captured else "before_capture"


def _instructions_end(system: str, digest: "str | None") -> "int | None":
    """How long the start of a system message is that hashes to the record's `prompt_prefix_hash`; None when none is.
    Today's constant is tried first; a record of another version is read to the character its hash ends at."""
    if not digest:
        return None
    if system.startswith(STABLE_SYSTEM_PREFIX) and _sha(STABLE_SYSTEM_PREFIX.encode("utf-8")) == digest:
        return len(STABLE_SYSTEM_PREFIX)
    so_far = hashlib.sha256()
    for at, character in enumerate(system, 1):
        so_far.update(character.encode("utf-8", "surrogatepass"))
        if so_far.hexdigest() == digest:
            return at
    return None


def _carried(text: str) -> str:
    """Text a page can carry. A harness that cuts its words inside an emoji sends half of one, which JSON allows and
    UTF-8 does not: it is shown by its escape, as the request holds it."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def _part(name: str, role: str, text: str, against: "str | None" = None, matches: "bool | None" = None,
          beside: tuple = ()) -> dict:
    return {"part": name, "role": _carried(role), "text": _carried(text), "beside": [_carried(b) for b in beside],
            "check": None if against is None else {"against": against, "matches": bool(matches)}}


def _console(rec, messages: list) -> list:
    """The message list NEXUS sent: the instructions, what it added to them, the history, the question."""
    parts, rest = [], list(messages)
    if rest and rest[0]["role"] == "system":
        system = rest.pop(0)["content"]
        end = _instructions_end(system, rec.prompt_prefix_hash)
        if end is None:
            parts.append(_part("system", "system", system, "prompt_prefix_hash", False))
        else:
            block, hashed = system[end:], (rec.context or {}).get("hash")
            parts += [_part("instructions", "system", system[:end], "prompt_prefix_hash", True),
                      _part("context", "system", block, "context.hash" if hashed else None, context_hash(block) == hashed)]
    question = rest.pop() if rest and rest[-1]["role"] == "user" else None
    parts += [_part("history", m["role"], m["content"]) for m in rest]
    if question is not None:
        text = question["content"]
        parts.append(_part("question", "user", text, "query_hash", _sha(text.encode("utf-8")) == rec.query_hash))
    return parts


def _words(content) -> "tuple[str, tuple]":
    """A message's content as text, and what stands beside its words: a text block's own words, with what else the
    block holds named beside them, and any other block (a tool use, a tool result, an image) as its JSON."""
    if isinstance(content, str):
        return content, ()
    said, beside = [], []
    for at, b in enumerate(content if isinstance(content, list) else [content], 1):
        if not (isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)):
            said.append(json.dumps(b, ensure_ascii=False))
            continue
        said.append(b["text"])
        rest = {k: v for k, v in b.items() if k not in ("type", "text")}
        if rest:
            beside.append(f"block {at}: {json.dumps(rest, ensure_ascii=False)}")
    return "\n".join(said), tuple(beside)


def _message(name: str, m: dict) -> dict:
    """One message of a harness's as a part, whatever else it carries beside its words shown with them."""
    said = {k: v for k, v in m.items() if k != "role"} if set(m) - {"role", "content"} else m.get("content")
    text, beside = _words(said)
    return _part(name, str(m.get("role")), text, beside=beside)


def _exchange(protocol: str, document: dict) -> "tuple[list, list]":
    """A harness's request by its own protocol: (the parts, the top-level names no part shows)."""
    messages, shown, parts = list(document["messages"]), {"messages"}, []
    if protocol == OPENAI:
        while messages and messages[0].get("role") in ("system", "developer"):
            parts.append(_message("instructions", messages.pop(0)))
    elif document.get("system"):
        shown.add("system")
        text, beside = _words(document["system"])
        parts.append(_part("instructions", "system", text, beside=beside))
    parts += [_message("history" if at < len(messages) - 1 else "last_message", m) for at, m in enumerate(messages)]
    return parts, [_carried(name) for name in sorted(set(document) - shown)]


def _asked(document) -> "str | None":
    """The last words of a harness's request sent as a user's. A tool's result is sent as one too, and is no one's words."""
    messages = document.get("messages") if isinstance(document, dict) else None
    for m in reversed(messages if isinstance(messages, list) else []):
        content = m.get("content") if isinstance(m, dict) and m.get("role") == "user" else None
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content
        text = _words([b for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
                      if isinstance(blocks, list) else [])[0].strip()
        if text:
            return _carried(text)
    return None


#: Why a kept request gives a list no question, beside the reasons a request was not kept.
NO_BODY = "no_body"                                        # a caller names which of NOT_KEPT it is
NO_QUESTION = {
    "hash_only": "An MCP client's question reaches this instance and is not kept: the record holds its hash alone.",
    "not_verified": "The kept copy does not match the record's hash, so its words are not shown here.",
    "no_question": "No words sent as a user's were found in the request.",
    "name_given_twice": "The request gives a name twice, so what it asks depends on who reads it.",
}


def _question(row: dict, body: "bytes | None") -> "tuple[str | None, str | None]":
    """(the question a record's request ends with, or None and why), for a list and for the record itself. Checked
    against what the record sealed: the question's own hash, or for an exchange, which has none, the whole request's."""
    if row["record_scope"] == MCP_BLOCK:
        return None, "hash_only"
    if body is None:
        return None, NO_BODY
    try:
        raw = zlib.decompress(body)
    except (zlib.error, TypeError):
        return None, "not_verified"
    if row["record_scope"] == INTERCEPTED:
        if _sha(raw) != row["request_hash"]:
            return None, "not_verified"
        try:
            text = _asked(_document(raw))
        except NameGivenTwice:
            return None, "name_given_twice"
        except (ValueError, RecursionError):
            text = None
        return (text, None) if text else (None, "no_question")
    try:
        # The canonical form ends with the question's own object. No string can hold what it starts with, because a
        # quotation mark inside a string is escaped.
        last = json.loads(raw[raw.rindex(b'{"content":'):-1])
        if last.get("role") != "user":
            return None, "no_question"
        if _sha(last["content"].encode("utf-8")) == row["query_hash"]:
            return last["content"], None
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        pass
    return None, "not_verified"


def questions(lineage, rows: list) -> dict:
    """`{lineage_id: (its question, why there is none)}` for rows of `LineageStore.page`."""
    bodies = lineage.request_bodies(r["request_hash"] for r in rows if r["record_scope"] != MCP_BLOCK)
    return {r["lineage_id"]: _question(r, bodies.get(r["request_hash"])) for r in rows}


def _split(lineage, rec, raw: bytes) -> "tuple[list, list, str | None]":
    """(the parts, the names no part shows, why there are none)."""
    scope = rec.record_scope
    if scope == MCP_BLOCK:
        text, hashed = raw.decode("utf-8"), (rec.context or {}).get("hash")
        return [_part("context", "system", text, "context.hash" if hashed else None, context_hash(text) == hashed)], [], None
    document = _document(raw)
    if scope == INTERCEPTED:
        routes = [str(a["trigger_route"]) for a in lineage.actions_for(rec.lineage_id)]
        protocol = next((p for p in (protocol_of(r.partition(":")[2]) for r in routes) if p), None)
        messages = document.get("messages") if isinstance(document, dict) else None
        if not isinstance(messages, list) or not messages or not all(isinstance(m, dict) for m in messages):
            return [], [], "it holds no list of messages"
        return (*_exchange(protocol, document), None)
    if not isinstance(document, list) or not document or not all(
            isinstance(m, dict) and isinstance(m.get("role"), str) and isinstance(m.get("content"), str) for m in document):
        return [], [], "it is not a list of messages with a role and text"
    return _console(rec, document), [], None


def _web_results(parts: list) -> bool:
    """Whether search results stand in what NEXUS added: their header is a line of its own there, which no claim's
    words can be (a stored term holds no line break)."""
    return any(f"\n\n{WEB_HEADER}\n" in p["text"] for p in parts if p["part"] in ("context", "system"))


def view(lineage, rec) -> dict:
    """One record's kept request: the exact bytes, whether they are the ones it sealed, what they cover and their
    parts. Read-only, and made anew on every call."""
    out = {
        "lineage_id": rec.lineage_id, "record_scope": None if rec.disposed else rec.record_scope or "full_turn",
        "classification": rec.classification or NOT_DECLARED,
        "accountable": rec.accountable_identity,
        "identity_mechanism": None if rec.disposed else rec.identity_mechanism or "asserted",
        "request_hash": rec.request_hash, "question": None, "question_missing": None,
        "kept": False, "reason": None, "detail": None,
        "verified": None, "why": "", "complete": None, "leaves_out": [],
        "raw": None, "raw_encoding": None, "bytes": None, "parts": [], "not_in_parts": [], "unsplit": None,
        "web_results": None,
        "contract_version": CONTRACT_VERSION,
    }
    kept = lineage.kept_request(rec.request_hash) if rec.request_hash else None
    out["question"], out["question_missing"] = _question(
        {"record_scope": rec.record_scope, "request_hash": rec.request_hash, "query_hash": rec.query_hash},
        None if kept is None else kept["body"])
    if kept is None:
        reason = absent(rec, rec.lineage_id in lineage.tombstoned())
        if out["question_missing"] == NO_BODY:
            out["question_missing"] = reason
        return {**out, "reason": reason, "detail": NOT_KEPT[reason]}
    out["kept"] = True
    if out["record_scope"] == MCP_BLOCK:
        out["leaves_out"] = [MCP_LEAVES_OUT]
    elif out["record_scope"] == INTERCEPTED and (rec.context or {}).get("hash"):
        out["leaves_out"] = [ADDED_LEAVES_OUT]
    try:
        raw = zlib.decompress(kept["body"])
    except (zlib.error, TypeError):
        return {**out, "verified": False, "why": "the kept copy cannot be read: it does not decompress"}
    out.update(bytes=len(raw), verified=_sha(raw) == rec.request_hash)
    if out["verified"]:
        out["complete"] = not out["leaves_out"]
    else:
        out["why"] = ("these bytes do not hash to the record's request_hash: this is what the copy holds now, and not "
                      "the request the record was made with")
    try:
        out.update(raw=raw.decode("utf-8"), raw_encoding="utf-8")
    except UnicodeDecodeError:
        return {**out, "raw": base64.b64encode(raw).decode("ascii"), "raw_encoding": "base64",
                "unsplit": "it is not UTF-8 text"}
    try:
        out["parts"], out["not_in_parts"], out["unsplit"] = _split(lineage, rec, raw)
    except NameGivenTwice:
        out["unsplit"] = "it gives a name twice, and two readers of it can each read another request"
    except (ValueError, RecursionError):
        out["unsplit"] = "it is not JSON"
    if out["verified"] and not out["unsplit"] and out["record_scope"] != INTERCEPTED:
        out["web_results"] = _web_results(out["parts"])
    return out
