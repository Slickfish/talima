"""CL-0: the label ledger (run/specs/CL-0.md, G1 and G2; run/specs/CL.md, rule 1).

A label is what a confirmed act says about one claim. The acts are the ones the store already keeps:

    outcome     an accepted outcome whose direction is confirming or contradicting (`outcome_events`), for each
                claim it resolved: the claims are the rows of `recalibration_events` that carry its id as
                `outcome_ref`, one for every claim, applied or refused, whatever the envelope permits. A verdict on
                a whole answer (CM-4: `about: answer`) resolves none, and is no label
    supersede   the same act where the sealed selector says so (`recall_count IS NOT NULL`, A-3)
    assertion   a claim row whose source is the human one: the act is the row, and nothing else records it
    archival    an archival event, either direction

NOTHING HERE WRITES AND NOTHING IS STORED. The ledger is read from those rows on every call, so it has no copy
that could drift. What can be wrong is in the rows it reads, and `verify_labels()` names it.

WHAT A LABEL SAYS. `confirmed` and `refuted` are about the claim: a person said the answer that rested on it was
right or wrong, replaced it, or stated it. `archived` and `unarchived` are about retrieval and count for neither.
`via` says how the act reached the claim: `claim` when the act named it, `record` when the act named a lineage
record and the claim is one that record injected and did not mark uncited (the outcome route's fan-out rule). A
label by record is weaker evidence than one by claim, and a reader that counts them says which it counted.

NO ACTOR IS READ (rule 7): no query here selects, groups or orders by who gave a label.

THE HELD-OUT SET (G2). One act in five: the first eight bytes of `sha256("cl-split-1:" + act id)`, as a
big-endian number, `% 5 == 0`. Fixed by a committed seed, by act and not by claim, so every label an act gave
falls on one side. `training_labels()` never returns one; `held_out_labels()` is called by the evaluation harness
alone; a fit declares the act ids it read to `assert_no_held_out`, which refuses a set that holds one. What is
held out is held out of FITS: `labels()` returns every label, and the counts, a claim's evidence, the renders
and the question ranking read it.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Iterable

from backend.kb.assertion import HUMAN_SOURCE
from backend.store import Database, is_row

CONFIRMED, REFUTED, ARCHIVED, UNARCHIVED = "confirmed", "refuted", "archived", "unarchived"
OUTCOME, SUPERSEDE, ASSERTION, ARCHIVAL = "outcome", "supersede", "assertion", "archival"
KINDS = (OUTCOME, SUPERSEDE, ASSERTION, ARCHIVAL)
ABOUT_THE_CLAIM = (CONFIRMED, REFUTED)            # the labels a fit or a count may use; an archival is neither
BY_CLAIM, BY_RECORD = "claim", "record"
DIRECTION_LABEL = {"confirming": CONFIRMED, "contradicting": REFUTED}      # neutral labels nothing
# CM-4: what an outcome judges, said in its references. One that names a record and says that it is about the answer is a
# person's verdict on the whole answer: no label, and no claim row. One that names a record and says nothing of the kind is
# what it was before CM-4: a verdict on the answer and on every claim the answer used, in one word.
ABOUT, THE_ANSWER = "about", "answer"
ASSERTION_ACT = "assertion:"

SPLIT_SEED = "cl-split-1"                          # committed before any fit (economy rule 9); never changed
SPLIT_MODULUS = 5
MIN_USABLE = 100                                   # under this, every report says so first (run/specs/CL.md, CL-0)


def about_the_answer(references: "dict | None") -> bool:
    return (references or {}).get(ABOUT) == THE_ANSWER


@dataclass(frozen=True)
class Label:
    claim_id: int
    label: str
    act_id: str
    ts: float
    kind: str
    via: str


class HeldOutLeak(Exception):
    """A fit declared an act of the held-out set among those it read."""


def held_out(act_id: str) -> bool:
    digest = hashlib.sha256(f"{SPLIT_SEED}:{act_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % SPLIT_MODULUS == 0


def assert_no_held_out(act_ids: Iterable[str]) -> None:
    leaked = sorted({a for a in act_ids if held_out(a)})
    if leaked:
        raise HeldOutLeak(f"{len(leaked)} act(s) of the held-out set were read by a fit, the first {leaked[0]!r}")


def _value(row, name: str, index: int):
    return row[name] if is_row(row) else row[index]


# A driver bounds the parameters of one statement (32,766 in SQLite as Python ships it on Windows, 65,535 in
# Postgres), and a caller may ask about every claim of a store. Past this many ids the list is not sent: the
# read is made without it and narrowed afterwards, or made in pieces.
MAX_IDS_IN_STATEMENT = 500


def _in(ids: "list[int]") -> str:
    return ", ".join("?" for _ in ids)


def labels(conn: Database, *, claim_ids: "Iterable[int] | None" = None, until: "float | None" = None) -> list:
    """Every label, oldest first, in one total order: (time, act id, claim id). `claim_ids` narrows to those
    claims; `until` to acts dated on or before it. One label for an act and a claim, however often the act named
    the claim."""
    ids = None if claim_ids is None else sorted({int(i) for i in claim_ids})
    if ids == []:
        return []
    wanted = None
    if ids is not None and len(ids) > MAX_IDS_IN_STATEMENT:
        wanted, ids = set(ids), None            # read without the list; narrowed where the labels are returned
    found: dict = {}

    def keep(label: Label) -> None:
        found.setdefault((label.act_id, label.claim_id), label)

    if conn.has_table("outcome_events") and conn.has_table("recalibration_events"):
        sql = ("SELECT o.event_id AS event_id, o.ts AS ts, o.direction AS direction, "
               "o.references_json AS references_json, o.recall_count AS recall_count, r.belief_id AS belief_id "
               "FROM outcome_events o JOIN recalibration_events r ON r.outcome_ref = o.event_id "
               "WHERE o.accepted = 1")
        params: list = []
        if ids is not None:
            sql += f" AND r.belief_id IN ({_in(ids)})"
            params += ids
        if until is not None:
            sql += " AND o.ts <= ?"
            params.append(float(until))
        for row in conn.execute(sql, params).fetchall():
            supersede = _value(row, "recall_count", 4) is not None
            label = REFUTED if supersede else DIRECTION_LABEL.get(_value(row, "direction", 2))
            if label is None:
                continue
            refs = json.loads(_value(row, "references_json", 3) or "{}")
            keep(Label(int(_value(row, "belief_id", 5)), label, str(_value(row, "event_id", 0)),
                       float(_value(row, "ts", 1)), SUPERSEDE if supersede else OUTCOME,
                       BY_CLAIM if refs.get("belief_ids") else BY_RECORD))

    if conn.has_table("triples"):
        sql, params = "SELECT id AS id, created_at AS created_at FROM triples WHERE source = ?", [HUMAN_SOURCE]
        if ids is not None:
            sql += f" AND id IN ({_in(ids)})"
            params += ids
        if until is not None:
            sql += " AND created_at <= ?"
            params.append(float(until))
        for row in conn.execute(sql, params).fetchall():
            claim = int(_value(row, "id", 0))
            keep(Label(claim, CONFIRMED, f"{ASSERTION_ACT}{claim}", float(_value(row, "created_at", 1) or 0.0),
                       ASSERTION, BY_CLAIM))

    if conn.has_table("archival_events"):
        sql, params = ("SELECT event_id AS event_id, ts AS ts, belief_id AS belief_id, direction AS direction "
                       "FROM archival_events WHERE 1 = 1"), []
        if ids is not None:
            sql += f" AND belief_id IN ({_in(ids)})"
            params += ids
        if until is not None:
            sql += " AND ts <= ?"
            params.append(float(until))
        for row in conn.execute(sql, params).fetchall():
            keep(Label(int(_value(row, "belief_id", 2)),
                       ARCHIVED if _value(row, "direction", 3) == "archived" else UNARCHIVED,
                       str(_value(row, "event_id", 0)), float(_value(row, "ts", 1)), ARCHIVAL, BY_CLAIM))

    every = sorted(found.values(), key=lambda l: (l.ts, l.act_id, l.claim_id))
    return every if wanted is None else [label for label in every if label.claim_id in wanted]


def fan_out(conn: Database, act_ids: Iterable[str]) -> dict:
    """act id -> the number of claims that outcome labelled: its claim rows, counted once a claim. An act that
    named a record labels every claim the record injected and did not mark uncited (the route's rule), so this is
    how far one such act's evidence is spread."""
    acts = sorted({str(a) for a in act_ids})
    if not acts or not conn.has_table("recalibration_events"):
        return {}
    claims: dict = {}
    for start in range(0, len(acts), MAX_IDS_IN_STATEMENT):
        some = acts[start:start + MAX_IDS_IN_STATEMENT]
        sql = "SELECT outcome_ref AS outcome_ref, belief_id AS belief_id FROM recalibration_events"
        sql += f" WHERE outcome_ref IN ({_in(some)})"
        for row in conn.execute(sql, some).fetchall():
            claims.setdefault(str(_value(row, "outcome_ref", 0)), set()).add(int(_value(row, "belief_id", 1)))
    return {act: len(found) for act, found in claims.items()}


def asked_since(conn: Database, since: float) -> set:
    """The claims a person named in an accepted outcome dated after `since`, whatever its direction: the act's
    own `belief_ids`. `neutral` too: "not sure" is an answer, though it labels nothing. An outcome that named a
    record is not an answer about each claim the record rested on. CL-2's memory of what was answered."""
    if not conn.has_table("outcome_events"):
        return set()
    out: set = set()
    for row in conn.execute("SELECT references_json AS references_json FROM outcome_events "
                            "WHERE accepted = 1 AND ts > ?", (float(since),)).fetchall():
        for claim in json.loads(_value(row, "references_json", 0) or "{}").get("belief_ids") or []:
            try:
                out.add(int(claim))
            except (TypeError, ValueError):
                continue
    return out


def training_labels(conn: Database, **narrow) -> list:
    """The labels a fit may read: those about the claim, less the held-out acts."""
    return [l for l in labels(conn, **narrow) if l.label in ABOUT_THE_CLAIM and not held_out(l.act_id)]


def held_out_labels(conn: Database, **narrow) -> list:
    """The evaluation harness's alone (tests/test_cl0_guards.py names every caller)."""
    return [l for l in labels(conn, **narrow) if l.label in ABOUT_THE_CLAIM and held_out(l.act_id)]


def confirmed_claims(conn: Database, claim_ids: Iterable[int]) -> set:
    """The claims among `claim_ids` whose last label about the claim is `confirmed`: a person said so, by claim or
    by a record that rested on it, and nobody has refuted it since. A display's read, not a fit's: it reads the
    held-out acts too, and nothing may be fitted on what it returns."""
    last: dict = {}
    for label in labels(conn, claim_ids=claim_ids):
        if label.label in ABOUT_THE_CLAIM:
            last[label.claim_id] = label.label
    return {claim for claim, verdict in last.items() if verdict == CONFIRMED}


def confirmed_answers(conn: Database) -> set:
    """CM-1 — `confirmed_claims` asked of every claim an outcome ever labelled: only an outcome confirms a claim that no person
    stated. A display's read, as that one is."""
    if not conn.has_table("recalibration_events"):
        return set()
    rows = conn.execute("SELECT DISTINCT belief_id AS belief_id FROM recalibration_events").fetchall()
    return confirmed_claims(conn, [int(_value(row, "belief_id", 0)) for row in rows]) if rows else set()


def counts(conn: Database) -> dict:
    """What a surface says about the ledger: how many labels, of which kind and which verdict, how many a fit may
    read and how many are held out. Counted from the ledger on every call; never by who gave them."""
    every = labels(conn)
    usable = [l for l in every if l.label in ABOUT_THE_CLAIM]
    held = sum(1 for l in usable if held_out(l.act_id))
    by_kind = {kind: sum(1 for l in every if l.kind == kind) for kind in KINDS}
    by_label = {name: sum(1 for l in every if l.label == name)
                for name in (CONFIRMED, REFUTED, ARCHIVED, UNARCHIVED)}
    return {"total": len(every), "by_kind": by_kind, "by_label": by_label,
            "by_claim": sum(1 for l in usable if l.via == BY_CLAIM),
            "by_record": sum(1 for l in usable if l.via == BY_RECORD),
            "usable": len(usable), "training": len(usable) - held, "held_out": held,
            "acts": len({l.act_id for l in every}), "claims": len({l.claim_id for l in usable}),
            "split": f"one act in {SPLIT_MODULUS}, seed {SPLIT_SEED}",
            "under_minimum": len(usable) < MIN_USABLE, "minimum": MIN_USABLE}


GOVERNANCE_TABLES = ("outcome_events", "recalibration_events", "archival_events")


def verify_labels(conn: Database, *, governance: "dict | None" = None) -> dict:
    """The ledger against the acts it is read from. Names: an accepted outcome that says something and resolved
    no claim (`act_without_claims`), a verdict on a whole answer apart, which resolves none; a claim row that carries
    an outcome's id where no such outcome was accepted (`label_without_act`); an outcome that named its claims, or
    judged an answer and none, and has a claim row for one it did not name (`claim_not_named_by_act`); a label on a claim the store does not hold (`claim_missing`); and, given the
    governance verifier's result, an act whose row no longer recomputes (`act_does_not_recompute`). Read-only."""
    problems: list = []
    acts = 0
    if conn.has_table("outcome_events") and conn.has_table("recalibration_events"):
        outcomes = {str(_value(r, "event_id", 0)): r for r in conn.execute(
            "SELECT event_id AS event_id, direction AS direction, references_json AS references_json, "
            "accepted AS accepted, recall_count AS recall_count FROM outcome_events").fetchall()}
        resolved: dict = {}
        for r in conn.execute("SELECT outcome_ref AS outcome_ref, belief_id AS belief_id FROM recalibration_events "
                              "WHERE outcome_ref <> ''").fetchall():
            resolved.setdefault(str(_value(r, "outcome_ref", 0)), set()).add(int(_value(r, "belief_id", 1)))
        for act_id, row in sorted(outcomes.items()):
            says = _value(row, "recall_count", 4) is not None or _value(row, "direction", 1) in DIRECTION_LABEL
            if not _value(row, "accepted", 3) or not says:
                continue
            acts += 1
            refs = json.loads(_value(row, "references_json", 2) or "{}")
            verdict = about_the_answer(refs)
            if act_id not in resolved:
                if not verdict:
                    problems.append({"problem": "act_without_claims", "act_id": act_id})
                continue
            named = {int(i) for i in (refs.get("belief_ids") or [])}
            for claim in sorted(resolved[act_id] - named) if named or verdict else ():
                problems.append({"problem": "claim_not_named_by_act", "act_id": act_id, "claim_id": claim})
        for act_id in sorted(resolved):
            if act_id not in outcomes or not _value(outcomes[act_id], "accepted", 3):
                problems.append({"problem": "label_without_act", "act_id": act_id,
                                 "claims": sorted(resolved[act_id])})
    every = labels(conn)
    held = ({int(_value(r, "id", 0)) for r in conn.execute("SELECT id AS id FROM triples").fetchall()}
            if conn.has_table("triples") else set())
    for label in every:
        if label.claim_id not in held:
            problems.append({"problem": "claim_missing", "act_id": label.act_id, "claim_id": label.claim_id})
    for failure in ((governance or {}).get("row") or {}).get("failures", []):
        if failure.get("table") in GOVERNANCE_TABLES:
            problems.append({"problem": "act_does_not_recompute", "table": failure["table"],
                             "act_id": str(failure.get("key"))})
    return {"ok": not problems, "labels": len(every), "acts_checked": acts + sum(1 for l in every if l.kind != OUTCOME
                                                                                and l.kind != SUPERSEDE),
            "problems": problems, "governance_checked": governance is not None}
