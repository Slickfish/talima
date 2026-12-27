"""CL-0: a store that holds every kind of confirmed act (run/specs/CL-0.md, S4).

Built on the CL rig's store and clock, through the routes a person uses. What each act labelled is taken from the
route's own response (the claims an outcome resolved; the claim an assertion stored) and returned as EXPECTED, so a
test compares the label ledger with what the routes said they did, not with a second reading of the same tables.

THE ACTS, in order: four of the rig's turns; a confirming outcome that names turn 1's record and a contradicting
one that names turn 2's (the fan-out: every claim the record injected and did not mark uncited); outcomes that name
one claim each, confirming and contradicting in turn; a neutral outcome and an unconfirmed one (each labels
nothing); a supersede, sent with a neutral direction so that the selector and not the direction is what labels;
an assertion through `POST /kb/assert/confirm`; an archival, and an archival taken back. The seed's own human
assertions are acts too: the row is the act.

IDS ARE COUNTED, NOT DRAWN. Inside the block `uuid.uuid4` counts from one, so an act's id, and with it the side of
the held-out split the act falls on, is the same on every run and on every platform.
"""
from __future__ import annotations

import contextlib
import uuid
from pathlib import Path

from tests import _as_of
from tests.fixtures import cl_rig

ASSERTED = "nexus was written for one operator"
SINGLE_OUTCOMES = 16                       # outcomes that name one claim each: enough for both sides of the split


@contextlib.contextmanager
def counted_ids():
    real, state = uuid.uuid4, {"n": 0}

    def counted() -> uuid.UUID:
        state["n"] += 1
        return uuid.UUID(int=state["n"])
    uuid.uuid4 = counted
    try:
        yield
    finally:
        uuid.uuid4 = real


@contextlib.contextmanager
def acts(root: Path):
    """The store with its acts, served for the block: {"live", "expected", "silent", "turns"}. `expected` is a set
    of (claim id, label, kind, via, act id); `silent` the ids of the acts that label nothing."""
    from backend.kb.assertion import HUMAN_SOURCE
    expected: set = set()
    silent: list = []
    with counted_ids(), cl_rig.session(root) as live:
        store = live.services.store

        def outcome(direction: str, references: dict, *, confirmed: bool = True, notes: str = "") -> dict:
            resp = live.client.post("/outcome/confirm", headers=live.bearer, json={
                "event_type": "review", "decision": "approved" if direction == "confirming" else "rejected",
                "direction": direction, "references": references, "magnitude": 0.05, "notes": notes,
                "confirmed": confirmed})
            assert resp.status_code == (200 if confirmed else 422), resp.text
            return resp.json()

        def resolved(body: dict) -> list:
            return [row["belief_id"] for row in body["applied"] + body["refused"]]

        for triple in store.all():                                   # the seed's assertions: the row is the act
            if triple.source == HUMAN_SOURCE:
                expected.add((triple.id, "confirmed", "assertion", "claim", f"assertion:{triple.id}"))
        with _as_of.held("1.4.0"):                                    # each is given answers of its own, for a review to fan out to
            turns = [cl_rig.turn(live, n, question) for n, question in enumerate(cl_rig.QUESTIONS[:4], 1)]

        body = outcome("confirming", {"lineage_id": turns[0][1]})
        expected |= {(claim, "confirmed", "outcome", "record", body["event_id"]) for claim in resolved(body)}
        body = outcome("contradicting", {"lineage_id": turns[1][1]})
        expected |= {(claim, "refuted", "outcome", "record", body["event_id"]) for claim in resolved(body)}

        claims = sorted(t.id for t in store.all() if t.source == "extraction")[:SINGLE_OUTCOMES]
        for n, claim in enumerate(claims):
            direction = "confirming" if n % 2 == 0 else "contradicting"
            body = outcome(direction, {"belief_ids": [claim]})
            expected.add((claim, "confirmed" if n % 2 == 0 else "refuted", "outcome", "claim", body["event_id"]))

        silent.append(outcome("neutral", {"belief_ids": [claims[0]]})["event_id"])
        silent.append(outcome("confirming", {"belief_ids": [claims[1]]}, confirmed=False)["event_id"])

        body = outcome("neutral", {"belief_ids": [claims[2]]}, notes=f"superseded_by: {claims[3]}")
        assert "recall_count" in body, body
        expected.add((claims[2], "refuted", "supersede", "claim", body["event_id"]))

        resp = live.client.post("/kb/assert/confirm", headers=live.bearer,
                                json={"sentence": ASSERTED, "confirmed": True})
        assert resp.status_code == 200 and resp.json()["stored"] >= 1, resp.text
        for belief in resp.json()["beliefs"]:
            if "belief_id" in belief:
                expected.add((belief["belief_id"], "confirmed", "assertion", "claim",
                              f"assertion:{belief['belief_id']}"))

        gone = store.get_by_id(claims[4])
        back = store.get_by_id(claims[5])
        for triple in (gone, back):
            assert store.archive(triple.subject, triple.relation, triple.object, source=triple.source,
                                 reason="a duplicate of another row") == 1
        assert store.unarchive(back.subject, back.relation, back.object, source=back.source) == 1
        for row in store.conn.execute("SELECT event_id, belief_id, direction FROM archival_events").fetchall():
            expected.add((int(row[1]), row[2], "archival", "claim", str(row[0])))

        yield {"live": live, "expected": expected, "silent": silent, "turns": turns}
