"""UI-1 U2 and U4 (run/specs/UI-1.md): what stands out in what a record was shown, and the records to look through.

THE FLAGS are derived on each read from what is recorded and stored nowhere, by one function for a record's own view
and for the list. Each is about what the turn was given, never about a person or how well the answer reads.

THE LIST is newest first and reads at most `READ_MAX` records for one request. It says how many it read and how far
back that got, and hands on a cursor, so a match further back is never reported as no match.

THE QUEUE (UF-1) is the same list asked for `review=awaiting` and `order=oldest`: the answers nobody has reviewed whose
review would count for a claim, oldest first, each with whether its words can be read.

NO PERSON narrows, orders or counts it, and no row names one: a list of one person's work is the aggregate this
instance does not make (the just-culture line). Who answered for an answer is on the record itself.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass

from backend import answer_view
from backend import one_level as _one_level
from backend import request_view
from backend.kb import as_of as _as_of
from backend.kb.schema import SUBSTRATE_RELATIONS
from backend.kb.tiered_store import SOURCE_CLASS, UNKNOWN_CLASS
from backend.learn.labels import about_the_answer
from backend.memory.lineage import FULL_TURN, INTERCEPTED, RECORD_SCOPES

ROUTE = "/lineage/search"
CONTRACT_VERSION = 4                         # 2: `review=awaiting`, `order`, and `answer_readable` on a row of that queue
#                                              3: `record_scope` null on a disposed record's row (CM-0); the flag `all_left_out` (CM-2)
#                                              4: `review.about`, which says what the review judged (CM-4)

#: What each flag says, on the payload too, so no reader has to guess.
FLAGS = {
    "superseded_source": "a source this turn was given has been superseded; `since` counts those replaced after the "
                         "turn, and an act made at a higher level than this record's is not told here",
    "self_sourced": "every source from this instance's memory is something it made out of its own earlier turns, and "
                    "none of them came from a person or from outside; what else the turn was given is not looked at here",
    "prominence_zero": "this turn was given a source at prominence 0.00",
    "all_left_out": "memory held something on the question and a setting gave none of it a place; `n` counts the rows by the "
                    "record's `context.withheld`, and `at_least` is there on a record from before 1.5.0, which can have missed some",
    "gateway_withheld": "the reference gateway kept a web search result from the model",
}
#: Every class of source, on one side or the other (held by a test, so a new class is a decision).
FROM_OUTSIDE = frozenset({"asserted", "external", "fixture"})
OWN_MAKING = frozenset({"extraction", "consolidation", "procedural"})

#: What an accepted act on a record says of it.
SAYS = {"confirming": "right", "contradicting": "wrong", "neutral": "not_sure"}
AWAITING = "awaiting"                        # not reviewed, and a review of it would count for a claim
REVIEWS = ("none", "any", AWAITING, *SAYS.values())
ORDERS = ("newest", "oldest")

READ_MAX, READ_AT_ONCE = 1000, 500           # records one request reads (MEASURED: UI-1.md, U4), and how many at once
READ_BYTES = 32 * 1024 * 1024                # of kept requests, that words are looked for in (MEASURED, the same)
QUERY_MAX, QUESTION_SHOWN = 200, 400         # characters
NOTE = ("no filter, search or count here is by a person, and no row names one; the identity recorded as answerable is "
        "on the record itself")


class Refused(ValueError):
    """A value this list cannot be asked with, by name."""

    def __init__(self, error: str, **said) -> None:
        super().__init__(error)
        self.said = {"error": error, **said}


@dataclass(frozen=True)
class Claim:
    """What a source is now: its words and class, and when it was superseded, if it was."""
    words: str
    relation: str
    evidence_class: str
    superseded_at: "float | None"


def claims_now(conn, ids, superseded: dict, known: "dict | None" = None) -> "dict[int, Claim]":
    """The claims behind a set of records, read in pieces; one the store does not hold is absent. `superseded` is
    `one_level.superseded`'s, for the level they are shown at."""
    out = {} if known is None else known
    wanted = sorted({int(i) for i in ids if i is not None} - set(out))
    for at in range(0, len(wanted), READ_AT_ONCE):
        part = wanted[at:at + READ_AT_ONCE]
        for r in conn.execute("SELECT id, subject, relation, object, source FROM triples "
                              f"WHERE id IN ({', '.join('?' * len(part))})", part).fetchall():
            out[int(r["id"])] = Claim(f"{r['subject']} {r['relation']} {r['object']}", r["relation"],
                                      SOURCE_CLASS.get(r["source"], UNKNOWN_CLASS), superseded.get(int(r["id"])))
    return out


def search_of(searches: list, gateway: "dict | None") -> "dict | None":
    """The web search made for an answer (`LineageStore.searches_for`): what became of the last there was, and whether
    the model was shown what it found. `shown` is None where nothing says how many results there were: the reference
    gateway was off, and it alone counts them."""
    if not searches and not gateway:
        return None
    state, status = (searches[-1]["state"], searches[-1]["status"]) if searches else ("completed", None)
    answered = str(status).startswith("2")                                    # where no answer came it is an error's name
    return {"state": state, "status": status, "shown": gateway["admitted"] > 0 if gateway else None if answered else False}


def use_tested(record_scope: "str | None", injected, disposed: bool) -> "bool | None":
    """Whether anything looked for its sources' words in the answer. The interceptor adds sources and looks for none; a
    disposed record no longer says its door, so there only a source that was found used does."""
    if disposed:
        return True if any(i.get("cited") for i in injected) else None
    return record_scope != INTERCEPTED


def flags_of(injected, ts: float, gateway: "dict | None", claims: "dict[int, Claim]", search: "dict | None",
             context: "dict | None" = None, *, higher: bool = False) -> list:
    """What stands out in what one record was shown, each with how many of how many. `higher`: whether a turn or a claim here has
    carried a level above the one this is told at, where a count that an earlier release made over every level is not told."""
    ids = [int(i["belief_id"]) for i in injected if i.get("belief_id") is not None]
    out = []

    def flag(name: str, which: list, **more) -> None:
        if which:
            out.append({"flag": name, "n": len(which), "of": len(ids), **more, "belief_ids": which})
    replaced = {b: claims[b].superseded_at for b in ids if b in claims and claims[b].superseded_at is not None}
    flag("superseded_source", [b for b in ids if b in replaced], since=sum(1 for at in replaced.values() if at > ts))
    from_the_web = search is not None and search["shown"] is not False
    if not from_the_web and all(b in claims and claims[b].evidence_class in OWN_MAKING for b in ids):
        flag("self_sourced", ids)
    flag("prominence_zero", [int(i["belief_id"]) for i in injected if i.get("belief_id") is not None
                             and i.get("weight_at_injection") is not None and f"{i['weight_at_injection']:.2f}" == "0.00"])
    left_out, whole = sum(((context or {}).get("withheld") or {}).values()), bool((context or {}).get("withheld_of"))
    if left_out and not ids and (whole or not higher):
        out.append({"flag": "all_left_out", "n": left_out, "of": left_out, **({} if whole else {"at_least": True})})
    if gateway and gateway.get("withheld"):
        out.append({"flag": "gateway_withheld", "n": gateway["withheld"], "of": gateway["admitted"] + gateway["withheld"],
                    "by_rule": gateway["by_rule"]})
    return out


ANSWER_ALONE, ANSWER_AND_CLAIMS = "answer", "answer and claims"     # CM-4: what a review judged; the second is every review before it


def reviews(conn) -> "dict[str, dict]":
    """`{lineage_id: what the latest accepted act on that record says}`, and what that act judged. An act on claims reviews no
    record, also when it names the record they were shown in, and neither does a supersede, which says a claim was replaced."""
    acts: dict = {}
    for r in conn.execute("SELECT event_id, ts, direction, references_json FROM outcome_events "
                          "WHERE accepted = 1 AND recall_count IS NULL").fetchall():
        about = json.loads(r["references_json"] or "{}") or {}
        named = None if about.get("belief_ids") else about.get("lineage_id")
        if named and r["direction"] in SAYS:
            acts.setdefault(str(named), []).append((float(r["ts"]), str(r["event_id"]), SAYS[r["direction"]],
                                                    ANSWER_ALONE if about_the_answer(about) else ANSWER_AND_CLAIMS))
    return {lid: {"state": max(said)[2], "n": len(said), "at": max(said)[0], "about": max(said)[3]} for lid, said in acts.items()}


UNREVIEWED = {"state": "none", "n": 0, "at": None, "about": None}


# ---------- the list ----------

def _place(cursor: str) -> "tuple[float, str] | None":
    if not cursor:
        return None
    ts, _, lineage_id = cursor.partition("~")
    try:
        at = float(ts)
    except ValueError:
        at = math.nan
    if not math.isfinite(at) or not lineage_id:
        raise Refused("unknown_cursor", cursor=cursor)
    return at, lineage_id


def _one_of(name: str, value: str, valid) -> "str | None":
    if value and value not in valid:
        raise Refused(f"unknown_{name}", **{name: value}, valid=list(valid))
    return value or None


def _instant(text: str) -> "float | None":
    return _as_of.resolve_instant(text)["ts"] if text.strip() else None


@dataclass(frozen=True)
class Asked:
    """What a list is asked for, every value checked."""
    words: tuple
    flag: "str | None"
    review: "str | None"
    columns: dict
    before: "tuple[float, str] | None"
    limit: int
    oldest_first: bool = False


def asked(*, q: str, flag: str, review: str, record_scope: str, scope: str, work_unit: str, model: str, since: str,
          until: str, cursor: str, limit: int, order: str = "") -> Asked:
    if len(q) > QUERY_MAX:
        raise Refused("query_too_long", chars=len(q), max=QUERY_MAX)
    return Asked(tuple(q.lower().split()), _one_of("flag", flag, ("any", *FLAGS)), _one_of("review", review, REVIEWS),
                 {"record_scope": _one_of("record_scope", record_scope, RECORD_SCOPES), "scope": scope or None,
                  "work_unit": work_unit or None, "model": model or None, "since": _instant(since),
                  "until": _instant(until)}, _place(cursor), max(1, min(int(limit), 100)),
                 _one_of("order", order, ORDERS) == "oldest")


def page(services, view, want: Asked) -> dict:
    """The records `want` asks for at `view`'s level, in the order it asks for, as far as one request reads."""
    lineage, conn = services.lineage, services.store.conn
    said, claims, disposed, higher = reviews(conn), {}, lineage.tombstoned(), bool(_one_level.higher_levels(services, view))
    superseded = _one_level.superseded(services, view)
    rows, read, weighed, last, more, full = [], 0, 0, want.before, True, False
    while more and not full and len(rows) < want.limit and read < READ_MAX:
        size = min(READ_AT_ONCE, READ_MAX - read)
        batch = [dict(r) for r in lineage.page(level=view.level, before=last, limit=size, oldest_first=want.oldest_first,
                                               **want.columns)]
        more = len(batch) == size
        if want.words:
            fit = _fit(batch, READ_BYTES - weighed) or (0 if read else 1)     # one is read whatever it weighs
            full = fit < len(batch)
            more, batch = more or full, batch[:fit]
            weighed += sum(row["raw_bytes"] or 0 for row in batch)
        for row in batch:
            row["injected"] = json.loads(row["injected_json"] or "[]")
            row["gateway"] = json.loads(row["reference_gateway"]) if row["reference_gateway"] else None
        claims_now(conn, (i.get("belief_id") for row in batch for i in row["injected"]), superseded, claims)
        kept = _kept_words(lineage, batch, claims) if want.words else None
        searches = lineage.searches_for(row["lineage_id"] for row in batch)
        for at, row in enumerate(batch, 1):
            last, read = (float(row["ts"]), row["lineage_id"]), read + 1
            row["search"] = search_of(searches.get(row["lineage_id"], []), row["gateway"])
            row["flags"] = flags_of(row["injected"], float(row["ts"]), row["gateway"], claims, row["search"],
                                    json.loads(row["context_json"]) if row["context_json"] and not row["injected"] else None, higher=higher)
            row["review"] = said.get(row["lineage_id"], UNREVIEWED)
            row["awaiting"] = awaits(row, row["lineage_id"] in disposed, claims)
            if _wanted(want, row, kept):
                rows.append(row)
                if len(rows) == want.limit:
                    more = more or at < len(batch)
                    break
    questions = request_view.questions(lineage, rows)
    return {
        "records": [{**_shown(row, questions[row["lineage_id"]], lineage, disposed),
                     **(_readable(services, row) if want.review == AWAITING else {})} for row in rows],
        "read": read, "read_limit": READ_MAX, "read_limit_bytes": READ_BYTES, "read_back_to": last[0] if read else None,
        "next": f"{last[0]!r}~{last[1]}" if more else None,
        "flag_meaning": FLAGS, "note": NOTE, "contract_version": CONTRACT_VERSION, **view.declared(),
    }


def _fit(batch: list, room: int) -> int:
    """How many of these records, from the first, have kept requests that weigh `room` bytes or less together."""
    for at, row in enumerate(batch):
        room -= row["raw_bytes"] or 0
        if room < 0:
            return at
    return len(batch)


def _kept_words(lineage, batch: list, claims: dict) -> dict:
    """`{lineage_id: the words it can be found by}`: its question's, its sources', its unit's and its model's. An
    association row is no claim. None is marked above this view: a record is at the level its sources are at now."""
    words = {bid: c.words for bid, c in claims.items() if c.relation not in SUBSTRATE_RELATIONS}
    questions = request_view.questions(lineage, batch)
    return {row["lineage_id"]: " ".join([
        questions[row["lineage_id"]][0] or "", row["work_unit_id"] or "", row["model_id"] or "",
        *(words.get(i.get("belief_id"), "") for i in row["injected"])]).lower() for row in batch}


def awaits(row: dict, disposed: bool, held: dict) -> bool:
    """Whether nobody has reviewed this answer and a review of it would count: the outcome route counts one for each
    claim the record injected and did not mark uncited, of those the store holds (`held`: `claims_now`'s). There must be
    an answer to judge: a disposed record's is gone, and a turn that got none back, or an error in its place, has none."""
    return (row["review"]["state"] == "none" and not disposed and row["said_hash"] != answer_view.NOTHING
            and answer_view.error_status(row["record_scope"], row["model_id"], row["said_hash"]) is None
            and any(i.get("belief_id") is not None and int(i["belief_id"]) in held and i.get("cited") is not False
                    for i in row["injected"]))


def _readable(services, row: dict) -> dict:
    """Whether the answer of a record in the queue can be read, which a review made in earnest needs."""
    rec = services.lineage.get(row["lineage_id"])
    return {"answer_readable": answer_view.readable(services.lineage, rec, level=_one_level.in_force(services, rec))}


def _wanted(want: Asked, row: dict, kept: "dict | None") -> bool:
    if want.flag and not any(want.flag in ("any", f["flag"]) for f in row["flags"]):
        return False
    state = row["review"]["state"]
    if want.review == AWAITING:
        if not row["awaiting"]:
            return False
    elif want.review and not (state != "none" if want.review == "any" else state == want.review):
        return False
    return kept is None or all(w in kept[row["lineage_id"]] or row["lineage_id"].startswith(w) for w in want.words)


def _used(row: dict, disposed: bool) -> "int | None":
    """How many of its sources the answer used; None where nobody looked, where the record does not say of each, as the
    first builds' do not, or where an error stood in the answer's place: what was looked through was the error's words."""
    said = [i.get("cited") for i in row["injected"]]
    if None in said or not use_tested(row["record_scope"], row["injected"], disposed):
        return None
    return None if answer_view.error_status(row["record_scope"], row["model_id"], row["said_hash"]) is not None else sum(map(bool, said))


def _shown(row: dict, question: tuple, lineage, disposed) -> dict:
    (text, missing), gone = question, row["lineage_id"] in disposed
    if missing == request_view.NO_BODY:
        missing = request_view.absent(lineage.get(row["lineage_id"]), gone)
    return {
        "lineage_id": row["lineage_id"], "ts": row["ts"],
        "question": None if text is None else text[:QUESTION_SHOWN], "question_chars": None if text is None else len(text),
        "question_missing": missing, "model_id": row["model_id"], "record_scope": None if gone else row["record_scope"] or FULL_TURN,
        "scope": row["scope"], "work_unit_id": row["work_unit_id"], "sealed": row["sealed_block"] is not None,
        "sources": len(row["injected"]), "cited": _used(row, gone), "web_search": row["search"],
        "disposed": gone, "flags": row["flags"], "review": row["review"],
    }
