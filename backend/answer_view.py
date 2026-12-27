"""UF-1 (run/specs/UF-1.md, W1): an answer's words, read back for whoever reviews the answer.

THE RECORD HOLDS NONE OF THEM. It holds the answer's sha256, so words found elsewhere are the answer's if they hash to
it, whoever kept them. They are looked for in three places, in this order, and the first that hash to it are given:

    kept            the copy kept beside this record while NEXUS_KEEP_ANSWERS was on, and no other record's
    later_request   the next requests kept of the conversation, which carry its earlier answers (CHANGE A), at the
                    record's own level: a higher turn's is not read, and nothing here says that there is one
    capture         the labelling file NEXUS_CITATION_CAPTURE writes

A copy kept beside the record whose words do not hash to it is given as that, `verified` false, and never as the answer.
Where there are no words at all, `reason` is one of a closed list. Read-only, and made anew on every call.

AN ERROR IS NO ANSWER. Before 1.3.0 an error of Ollama's was taken for the answer (Ruling 22 ended it), and the record holds
the hash of its text. That text is made of the status and the model alone, so it can be made again, and where it has the hash
the record holds, no answer came: `server_error` is the status, what was said, and the text itself, for whoever would check.
"""
from __future__ import annotations

import hashlib
import json
import zlib
from functools import lru_cache

from backend.eval import citation_capture
from backend.loop.history import HISTORY_ANSWER_CAP_CHARS, WRAPPER_RE
from backend.memory.capture_settings import KEEP_ANSWERS_SETTING, keep_answers_enabled
from backend.memory.lineage import FULL_TURN, INTERCEPTED, MCP_BLOCK

CONTRACT_VERSION = 2                    # 2: `server_error`; and `record_scope` and `hash_of` null on a disposed record (CM-0)
LATER_READ = 8                          # requests of the conversation that are looked in, from the next one on
NOTHING = hashlib.sha256(b"").hexdigest()

# Why there are no words to show: closed, each with the sentence a person reads.
NO_WORDS = {
    "disposed": "The record was disposed of, and the copy kept beside it was deleted, if there was one. The record's "
                "tombstone says when and why. Its words can still stand in the requests kept of later turns of the "
                "conversation, for as long as those are kept, and in the citation capture's file, if that was on.",
    "no_answer": "No answer came, so there are no words to show.",
    "exchange": "What came back to the application is told by the exchange's own entry, by its hash alone.",
    "hash_only": "The client sent its answer to this instance, which kept its hash alone.",
    "too_long": f"The answer is longer than {HISTORY_ANSWER_CAP_CHARS:,} characters: a request kept of a later turn would hold "
                "its beginning alone, and a part of a text cannot be checked against the hash of the whole.",
    "not_kept": "The record holds their hash, and no request kept since, at this record's level, carries them.",
}
NOT_THE_ANSWER = ("these words do not hash to what the record holds: the copy or the record was changed. Where the record is "
                  "sealed and verifies, it was the copy")


def sealed_hash(rec) -> "str | None":
    """The hash the record holds of what the model gave back: the answer's, or before C-38 the whole reply's."""
    return rec.answer_hash or rec.response_hash


ERROR_STATUSES = range(400, 600)


def error_reply(status: int, model: str) -> str:
    """What was taken for the answer: `backend/providers/ollama.py`'s text of an error status, as before 1.3.0."""
    error = (f"Model not found in Ollama: '{model}'. Fix: ollama pull {model}" if status == 404
             else f"Ollama error {status} for model '{model}'")
    return json.dumps({"event": "done", "error": error, "full_response": error})


@lru_cache(maxsize=256)
def _errors_of(model: str) -> dict:
    return {hashlib.sha256(error_reply(s, model).encode("utf-8", "surrogatepass")).hexdigest(): s for s in ERROR_STATUSES}


def error_status(record_scope: "str | None", model: str, digest: "str | None") -> "int | None":
    """The status of the error whose text has this hash, or None: a console turn's alone, for no other door's reply was
    this instance's own to take wrongly."""
    return _errors_of(model).get(digest) if (record_scope or FULL_TURN) == FULL_TURN else None


def server_error(rec) -> "dict | None":
    """The error that was taken for this record's answer, proven by the hash the record holds, or None."""
    status = error_status(rec.record_scope, rec.model_id, sealed_hash(rec))
    if status is None:
        return None
    reply = error_reply(status, rec.model_id)
    return {"status": status, "said": json.loads(reply)["error"], "reply": reply}


def came(lineage, rec) -> bool:
    """CM-4 — whether an answer came that a person could judge: not where the record is disposed of, where nothing or an
    error came back, or where an application's exchange was answered with a status that carries no answer."""
    if rec.disposed or sealed_hash(rec) == NOTHING or server_error(rec) is not None:
        return False
    if rec.record_scope != INTERCEPTED:
        return True
    sent = [a for a in lineage.actions_for(rec.lineage_id) if a["kind"] == "model_exchange" and a["evidence_class"] == "runtime"]
    return not any(a["state"] == "completed" and not str(a["status"] or "").startswith("2") for a in sent)


def _is(words: str, digest: str) -> bool:
    return hashlib.sha256(words.encode("utf-8", "surrogatepass")).hexdigest() == digest


def _earlier_answers(body: bytes):
    """Every earlier answer a kept request carries whole. One that was cut is not here: its copy says that it was."""
    try:
        messages = json.loads(zlib.decompress(body))
    except (zlib.error, TypeError, ValueError, RecursionError):         # TypeError: the store holds it as text
        return
    for m in messages if isinstance(messages, list) else ():
        if isinstance(m, dict) and m.get("role") == "assistant" and isinstance(m.get("content"), str):
            wrapped = WRAPPER_RE.match(m["content"])
            if wrapped is None:
                yield m["content"]                              # the history before CHANGE A, or under its rollback
            elif wrapped.group(2) == "0":
                yield wrapped.group(5)


def find(lineage, rec, *, level: str) -> "tuple[str | None, str | None, str | None]":
    """(where the answer's words were found, the words, the later record whose request carries them), or three Nones."""
    digest = sealed_hash(rec)
    kept = lineage.kept_answer(rec.lineage_id)
    if kept is not None:
        words = _text(kept["body"])
        if words is not None and _is(words, digest):
            return "kept", words, None
    if (rec.record_scope or FULL_TURN) == FULL_TURN:
        for later, body in lineage.later_requests(rec, level=level, limit=LATER_READ):
            for words in _earlier_answers(body):
                if _is(words, digest):
                    return "later_request", words, later
    words = citation_capture.answer_of(rec.lineage_id)
    if words is not None and _is(words, digest):
        return "capture", words, None
    return None, None, None


def _text(body: bytes) -> "str | None":
    try:
        return zlib.decompress(body).decode("utf-8", "backslashreplace")
    except (zlib.error, TypeError):
        return None


def why_none(rec, disposed: bool) -> str:
    """The one reason, of the closed list, that a record's answer has no words to show."""
    if disposed:
        return "disposed"
    if rec.record_scope == INTERCEPTED:
        return "exchange"
    if sealed_hash(rec) == NOTHING or server_error(rec) is not None:
        return "no_answer"
    if rec.record_scope == MCP_BLOCK:
        return "hash_only"
    return "too_long" if (rec.answer_chars or 0) > HISTORY_ANSWER_CAP_CHARS else "not_kept"


def readable(lineage, rec, *, level: str) -> bool:
    """Whether the answer's own words can be shown, for a list."""
    if rec.record_scope == INTERCEPTED or sealed_hash(rec) == NOTHING or server_error(rec) is not None:
        return False
    return find(lineage, rec, level=level)[0] is not None


def view(lineage, rec, *, level: str) -> dict:
    """One record's answer: its words where they are held, whether they hash to what the record holds, or why there
    are none."""
    disposed, error = rec.disposed, server_error(rec)
    out = {
        "lineage_id": rec.lineage_id, "record_scope": None if disposed else rec.record_scope or FULL_TURN,
        "hash": None if disposed else sealed_hash(rec), "hash_of": None if disposed else "answer" if rec.answer_hash else "reply",
        "kept": False, "held_in": None, "carried_by": None, "words": None, "verified": None, "why": "",
        "reason": None, "detail": None, "server_error": error,
        "keep_answers": {"setting": KEEP_ANSWERS_SETTING, "in_force": "on" if keep_answers_enabled() else "off"},
        "contract_version": CONTRACT_VERSION,
    }
    if disposed or error is not None or rec.record_scope == INTERCEPTED or out["hash"] == NOTHING:
        reason = why_none(rec, disposed)
        return {**out, "reason": reason, "detail": NO_WORDS[reason]}
    held_in, words, later = find(lineage, rec, level=level)
    if held_in is not None:
        return {**out, "kept": True, "held_in": held_in, "carried_by": later, "words": words, "verified": True}
    kept = lineage.kept_answer(rec.lineage_id)
    if kept is not None:
        words = _text(kept["body"])
        return {**out, "kept": True, "held_in": "kept", "words": words, "verified": False,
                "why": NOT_THE_ANSWER if words is not None else "The copy kept beside the record does not decompress."}
    reason = why_none(rec, disposed)
    return {**out, "reason": reason, "detail": NO_WORDS[reason]}
