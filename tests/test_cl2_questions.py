"""CL-2: the system asks (run/specs/CL-2.md; run/specs/CL.md, CL-2).

WHAT IS HELD
    The ranking: `value = rests_on * uncertainty`, exactly, in a total order (ties by claim id); the claims not
        asked about (archived, a substrate row, one no record rests on, one a person named in an accepted outcome
        within the window, one this process offered within the window), each by a planted member.
    The offer: its fields, and three bodies the real route accepts as they are: `right` confirms the claim,
        `wrong` refutes it, `not_sure` is an accepted act that labels nothing.
    Sentinel 1 (Law 3): a pass that offers, and a whole idle cycle that offers, leave every table of the store
        as it was; a click then writes one accepted outcome.
    Sentinel 2 (the window): an offer dismissed or left unanswered is not made again within the window by the
        process that made it, and is made again after it; an answered one, `not sure` included, is not made again
        within the window even by a new process (a restart), because the store remembers an answer.
    Sentinel 3 (rule 7): the ranking reads no actor: two stores that differ only in who gave each past label rank
        the same claims with the same values; and CL-0's guard reads the module's strings.
    The cap: at most the day's number in any 24 hours of the process, across cycles; a value not understood is
        the default and says so.
    The switch: off (the default), the cycle makes no call into the pass, queues nothing and its result says
        the pass did not run; a pass that raises is said on the result and the cycle completes.
    The surface: `/cortex/stats.label_questions`.
    The component: `evidence.training_means` reads no held-out act (a planted held-out label moves nothing) and
        is 0.5 for a claim with no training label.
WHAT IS NOT HELD
    What a person makes of a question. That an offer queued before a restart is shown after it: the queue is the
    process's. The order's worth: tests/test_cl2_rig.py holds the measurement.
"""
from __future__ import annotations

import asyncio
import hashlib

import pytest

from backend.learn import evidence, questions
from backend.learn import labels as ledger
from tests.fixtures import cl_worlds

DAY = 86400.0


# ---- the scene -------------------------------------------------------------------------------------------------
def scene(live) -> dict:
    """Eight claims a person can tell apart, with the records that rest on them and what has been said of them;
    then the window passes, so that nothing the scene itself said counts as a recent answer."""
    ids = {
        "a": live.claim("amber anchor", "requires", "weekly inspection"),          # 5 records, never checked
        "b": live.claim("brisk bridge", "requires", "load testing"),               # 3 records, never checked
        "c": live.claim("calm candle", "requires", "trimmed wick"),                # 6 records, confirmed twice
        "d": live.claim("dusty delta", "requires", "dredging"),                    # 3 records, never checked
        "e": live.claim("eager engine", "requires", "warm up"),                    # 9 records, archived
        "f": live.claim("faint feather", "co_activated", "glossy garden", source="hippocampus_consolidation"),   # 9, substrate
        "g": live.claim("hollow harbor", "requires", "breakwater"),                # no record
        "h": live.claim("ivory island", "requires", "ferry", source="human_assertion"),        # 2, asserted
    }
    for name, n in (("a", 5), ("b", 3), ("c", 6), ("d", 3), ("e", 9), ("f", 9), ("h", 2)):
        for _ in range(n):
            live.record([ids[name]])
    for _ in range(2):
        assert live.outcome("confirming", belief_ids=[ids["c"]]).status_code == 200
    assert live.services.store.archive("eager engine", "requires", "warm up", reason="dedup") == 1
    live.next_day(questions.QUESTION_WINDOW_DAYS + 1)
    return ids


@pytest.fixture
def live(tmp_path):
    with cl_worlds.served(tmp_path) as one:
        yield one


def due(live, asker=None, order=questions.RANKED, **more):
    """The pass, in the ranked order unless the test says otherwise (the order in force is the rig's to decide)."""
    return questions.due(live.services.store, live.services.lineage, asker or questions.Asker(),
                         now=live.clock(), order=order, **more)


def in_force(live, n: int, offered=()) -> list:
    """The first `n` claim ids the order in force puts now, the ones `offered` aside: what a cycle should queue."""
    now = live.clock()
    found = questions.eligible(live.services.store, live.services.lineage, now=now, offered=frozenset(offered))
    return [c.claim.id for c in questions.in_order(found, questions.order(), seed=questions.day_seed(now))[:n]]


def snapshot(conn) -> dict:
    """{table: a digest of its rows}: an insert, a delete or an update in any table changes it."""
    out = {}
    for table in sorted(conn.tables()):
        rows = sorted(repr(tuple(row)) for row in conn.execute(f"SELECT * FROM {table}").fetchall())
        out[table] = hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()
    return out


def width(confirmed: float, refuted: float) -> float:
    found = evidence.confidence(confirmed, refuted)
    return round(found["high"] - found["low"], 4)


# ---- the ranking -----------------------------------------------------------------------------------------------
def test_the_value_is_the_product_and_the_order_is_total(live):
    ids = scene(live)
    found = questions.eligible(live.services.store, live.services.lineage, now=live.clock())
    ranked = questions.in_order(found, questions.RANKED, seed=0)
    assert [c.claim.id for c in ranked] == [ids["a"], ids["c"], ids["b"], ids["d"], ids["h"]]
    by = {c.claim.id: c for c in ranked}
    assert (by[ids["a"]].rests_on, by[ids["a"]].uncertainty, by[ids["a"]].value) == (5, 0.9, 4.5)
    assert by[ids["c"]].uncertainty == width(2.0, 0.0) and by[ids["c"]].rests_on == 6
    assert by[ids["c"]].value == pytest.approx(6 * width(2.0, 0.0), abs=1e-9)
    assert by[ids["h"]].uncertainty == width(1.0, 0.0), "an assertion is one confirmation by claim"
    assert by[ids["b"]].value == by[ids["d"]].value == pytest.approx(2.7), "a tie, broken by the claim id"
    assert ids["b"] < ids["d"]
    assert questions.NEVER_CHECKED_WIDTH == evidence.LEVEL == 0.9


def test_who_is_not_asked_archived_substrate_and_unrested(live):
    ids = scene(live)
    asked = {c.claim.id for c in questions.eligible(live.services.store, live.services.lineage, now=live.clock())}
    assert ids["e"] not in asked, "an archived claim is not asked about"
    assert ids["f"] not in asked, "a substrate row is an association, not a claim"
    assert ids["g"] not in asked, "no answer rests on it: one label would matter to nothing"
    assert asked == {ids[n] for n in "abcdh"}


def test_the_random_order_is_the_same_claims_in_an_order_of_the_seed(live):
    scene(live)
    found = questions.eligible(live.services.store, live.services.lineage, now=live.clock())
    one, again, other = (questions.in_order(found, questions.RANDOM, seed=s) for s in (3, 3, 4))
    assert [c.claim.id for c in one] == [c.claim.id for c in again]
    assert sorted(c.claim.id for c in one) == sorted(c.claim.id for c in found)
    assert [c.claim.id for c in one] != [c.claim.id for c in other], "another seed, another order"
    assert [c.claim.id for c in one] != [c.claim.id for c in questions.in_order(found, questions.RANKED, seed=3)]
    with pytest.raises(ValueError):
        questions.in_order(found, "alphabetical", seed=0)


# ---- the offer -------------------------------------------------------------------------------------------------
def test_the_offer_says_the_claim_what_rests_on_it_and_what_is_known(live):
    ids = scene(live)
    first, second = due(live, cap=2)
    assert first["belief_id"] == ids["a"] and second["belief_id"] == ids["c"]
    assert sorted(first) == ["answers", "belief_id", "endpoint", "evidence", "object", "order", "relation",
                             "rests_on", "source", "subject"]
    assert {k: first[k] for k in ("endpoint", "subject", "relation", "object", "source", "rests_on", "order")} == {
        "endpoint": "/outcome/confirm", "subject": "amber anchor", "relation": "requires",
        "object": "weekly inspection", "source": "extraction", "rests_on": 5, "order": "ranked"}
    assert first["evidence"]["state"] == "never checked" and first["evidence"]["confidence"] is None
    assert "rule" not in first["evidence"], "the rule's text is the surface's to carry once, not every card's"
    assert second["evidence"]["confirmations"] == 2 and second["evidence"]["confidence"]["mean"] == 0.75
    assert sorted(first["answers"]) == ["not_sure", "right", "wrong"]
    for name, direction in (("right", "confirming"), ("wrong", "contradicting"), ("not_sure", "neutral")):
        body = first["answers"][name]
        assert body == {"event_type": "label_question", "decision": name, "direction": direction,
                        "references": {"belief_ids": [ids["a"]]}, "magnitude": 0.0, "confirmed": True}


def test_each_answer_is_accepted_by_the_route_as_it_is_and_not_sure_labels_nothing(live):
    ids = scene(live)
    offers = {o["belief_id"]: o for o in due(live, cap=5)}
    conn = live.services.store.conn
    before = len(ledger.labels(conn))
    for claim, answer in ((ids["a"], "right"), ("b", "wrong"), ("d", "not_sure")):
        claim = ids[claim] if isinstance(claim, str) else claim
        resp = live.post(offers[claim]["endpoint"], offers[claim]["answers"][answer])
        assert resp.status_code == 200, resp.text
    said = {(l.claim_id, l.label, l.via) for l in ledger.labels(conn) if l.kind == ledger.OUTCOME}
    assert (ids["a"], ledger.CONFIRMED, ledger.BY_CLAIM) in said
    assert (ids["b"], ledger.REFUTED, ledger.BY_CLAIM) in said
    assert not [l for l in ledger.labels(conn) if l.claim_id == ids["d"]], "not sure is an act that labels nothing"
    assert len(ledger.labels(conn)) == before + 2
    events = conn.execute("SELECT direction, accepted, event_type FROM outcome_events "
                          "WHERE event_type = 'label_question' ORDER BY ts").fetchall()
    assert [(r[0], int(r[1]), r[2]) for r in events] == [("confirming", 1, "label_question"),
                                                         ("contradicting", 1, "label_question"),
                                                         ("neutral", 1, "label_question")]
    known = evidence.evidence_for(conn, [ids["a"], ids["b"], ids["d"]])
    assert known[ids["a"]].confidence["mean"] == 0.6667 and known[ids["b"]].confidence["mean"] == 0.3333
    assert known[ids["d"]].state == "never checked"


# ---- sentinel 1: an offer writes nothing until confirmed --------------------------------------------------------
def test_sentinel_a_pass_that_offers_writes_nothing_and_a_click_writes_one_act(live):
    scene(live)
    conn = live.services.store.conn
    before = snapshot(conn)
    asker = questions.Asker()
    offers = due(live, asker)
    for offer in offers:
        asker.note(offer["belief_id"], live.clock())
    assert len(offers) == 5 and snapshot(conn) == before, "five questions offered, and no row of any table moved"
    acts = int(conn.execute("SELECT COUNT(*) FROM outcome_events").fetchone()[0])
    assert live.post(offers[0]["endpoint"], offers[0]["answers"]["right"]).status_code == 200
    assert int(conn.execute("SELECT COUNT(*) FROM outcome_events WHERE accepted = 1").fetchone()[0]) == acts + 1
    assert snapshot(conn) != before


def test_sentinel_an_unconfirmed_click_is_refused_and_labels_nothing(live):
    ids = scene(live)
    offer = due(live, cap=1)[0]
    resp = live.post(offer["endpoint"], {**offer["answers"]["right"], "confirmed": False})
    assert resp.status_code == 422 and resp.json()["recorded"] is True
    conn = live.services.store.conn
    assert not [l for l in ledger.labels(conn) if l.claim_id == ids["a"]]
    assert ids["a"] not in ledger.asked_since(conn, 0.0), "a refused act is recorded, and is no answer"
    assert due(live, cap=1)[0]["belief_id"] == ids["a"], "so the question is still to be put"


def cycle(live, monkeypatch, value="on"):
    """One idle cycle of the real process with the switch at `value`; (the result, what it queued)."""
    monkeypatch.setenv(questions.SETTING, value)
    kairos = live.services.kairos
    kairos.session_ended()
    start = len(live.services.pending_alerts)
    result = asyncio.run(kairos.run_one_cycle(force_snapshot=False))
    return result, [dict(p) for p in live.services.pending_alerts[start:]]


def row_counts(conn) -> dict:
    return {table: int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in sorted(conn.tables())}


def test_sentinel_an_idle_cycle_that_offers_adds_no_row_a_cycle_that_does_not_offer_would_not(tmp_path, monkeypatch):
    """The control is the same cycle with the switch off, on the same scene: the cycle's own writes (its seal, its
    persist) are in both, so any row the offer added would stand out in the count of its table."""
    found = {}
    for value in ("on", "off"):
        (tmp_path / value).mkdir()
        with cl_worlds.served(tmp_path / value) as live:
            ids = scene(live)
            conn = live.services.store.conn
            labels_before, expected = ledger.labels(conn), in_force(live, 5)
            result, queued = cycle(live, monkeypatch, value)
            asked = [p for p in queued if p.get("type") == "label_question"]
            assert result.skipped is False and result.label_questions_error == ""
            assert ledger.labels(conn) == labels_before, "no label was written by a cycle, offering or not"
            found[value] = (row_counts(conn), result.label_questions, [p["belief_id"] for p in asked])
            if value == "on":
                assert found[value][2] == expected and sorted(expected) == sorted(ids[n] for n in "abcdh")
                assert all(p["event"] == "kb_pressure_alert" and p["order"] == questions.ORDER for p in asked)
                first = asked[0]
                assert (first["type"], first["action"], first["domain"]) == (questions.ALERT_TYPE, "proposed", "kb")
                own = questions.due(live.services.store, live.services.lineage, questions.Asker(),
                                    now=live.clock(), cap=1)[0]
                assert {k: v for k, v in first.items() if k not in ("event", "type", "action", "domain")} == own, \
                    "the queued alert is the question's own fields and the four the host adds, nothing else"
    assert found["on"][1] == 5 and found["off"][1] is None and found["off"][2] == []
    assert found["on"][0] == found["off"][0], "table by table, the cycle that offered left the rows of the one that did not"
    assert found["on"][0]["outcome_events"] == 2 and found["on"][0]["triples"] == 8


def around_the_pass(live, monkeypatch, value="on"):
    """One real idle cycle, with every table's digest taken when the pass begins and again when the cycle's next
    step begins (the graph's persist, which follows the pass): between the two the host only queues and notes.
    ({"before": ..., "after": ...}, the result, what was queued)"""
    conn, taken = live.services.store.conn, {}
    graph = live.services.kairos.graph_store
    real_enabled, real_save = questions.enabled, graph.save

    def enabled_():                             # the pass's first call, once a cycle: nothing of it has run yet
        taken.setdefault("before", snapshot(conn))
        return real_enabled()

    def save_(*a, **k):
        taken.setdefault("after", snapshot(conn))
        return real_save(*a, **k)
    with monkeypatch.context() as patched:
        patched.setattr(questions, "enabled", enabled_)
        patched.setattr(graph, "save", save_)
        result, queued = cycle(live, monkeypatch, value)
    return taken, result, queued


def test_sentinel_inside_a_real_cycle_the_offers_change_no_row_of_any_table(live, monkeypatch):
    """Row counts miss an update in place (a counter bumped, a clock reset): this compares every table's rows."""
    scene(live)
    taken, result, queued = around_the_pass(live, monkeypatch)
    assert result.label_questions == 5 and len([p for p in queued if p.get("type") == "label_question"]) == 5
    assert taken["before"] == taken["after"] and len(taken["before"]) >= 10


def test_witness_a_host_that_writes_as_it_queues_is_seen_by_the_digest_and_not_by_a_count(live, monkeypatch):
    scene(live)
    kairos, conn = live.services.kairos, live.services.store.conn
    queue, counts = kairos.notify_ui, row_counts(conn)

    async def writes_then_queues(payload):
        if payload.get("type") == "label_question":           # the claim's counter, bumped before anyone clicks
            conn.execute("UPDATE triples SET fire_count = fire_count + 1 WHERE id = ?", (payload["belief_id"],))
            conn.commit()
        await queue(payload)
    monkeypatch.setattr(kairos, "notify_ui", writes_then_queues)
    taken, result, _queued = around_the_pass(live, monkeypatch)
    moved = sorted(table for table in taken["before"] if taken["before"][table] != taken["after"][table])
    assert result.label_questions == 5 and moved == ["triples"]
    assert row_counts(conn)["triples"] == counts["triples"], "no row came or went: a count alone would have passed"


def test_sentinel_a_cycle_that_finds_questions_waiting_changes_no_row_either(live, monkeypatch):
    """The other branch of the pass: questions still wait for a turn, none is added, their time is kept."""
    scene(live)
    first, _queued = cycle(live, monkeypatch)
    assert first.label_questions == 5
    live.next_day(1)
    taken, result, queued = around_the_pass(live, monkeypatch)
    assert result.label_questions == 0 and not [p for p in queued if p.get("type") == "label_question"]
    assert taken["before"] == taken["after"] and len(taken["before"]) >= 10


def test_witness_a_host_that_writes_while_questions_wait_or_before_it_asks_is_seen(live, monkeypatch):
    """Two more places a host could write unseen by a digest taken at `due`: in the branch that finds questions
    waiting (where `due` is never called), and between the switch's read and `due`."""
    scene(live)
    kairos, conn = live.services.kairos, live.services.store.conn
    asker = kairos.label_asker
    cycle(live, monkeypatch)
    live.next_day(1)
    real_waiting = asker.still_waiting

    def waits_and_writes(claim_ids, now):
        real_waiting(claim_ids, now)
        conn.execute("UPDATE triples SET fire_count = fire_count + 1")
        conn.commit()
    monkeypatch.setattr(asker, "still_waiting", waits_and_writes)
    taken, result, _queued = around_the_pass(live, monkeypatch)
    assert result.label_questions == 0
    assert [t for t in taken["before"] if taken["before"][t] != taken["after"][t]] == ["triples"]
    monkeypatch.setattr(asker, "still_waiting", real_waiting)
    live.services.pending_alerts.clear()                    # a turn showed them; the next day's are due
    live.next_day(1)
    real_due = questions.due

    def writes_then_asks(*a, **k):
        conn.execute("UPDATE triples SET last_fired = last_fired + 1")
        conn.commit()
        return real_due(*a, **k)
    monkeypatch.setattr(questions, "due", writes_then_asks)
    taken, result, _queued = around_the_pass(live, monkeypatch)
    assert [t for t in taken["before"] if taken["before"][t] != taken["after"][t]] == ["triples"]


def test_witness_a_write_after_the_last_question_is_noted_is_seen_too(live, monkeypatch):
    """The last place a host could write unseen: after the final note, before the pass block ends."""
    scene(live)
    kairos, conn = live.services.kairos, live.services.store.conn
    asker = kairos.label_asker
    real_note, seen = asker.note, []

    def note_then_write(claim_id, now):
        real_note(claim_id, now)
        seen.append(claim_id)
        if len(seen) == 5:                                  # the fifth and last of the day
            conn.execute("UPDATE triples SET last_fired = last_fired + 1 WHERE id = ?", (claim_id,))
            conn.commit()
    monkeypatch.setattr(asker, "note", note_then_write)
    taken, result, _queued = around_the_pass(live, monkeypatch)
    assert result.label_questions == 5
    assert [t for t in taken["before"] if taken["before"][t] != taken["after"][t]] == ["triples"]


# ---- the cap is on what a person is shown ------------------------------------------------------------------------
def waiting(live) -> list:
    return [p["belief_id"] for p in live.services.pending_alerts if p.get("type") == "label_question"]


def test_sentinel_with_nobody_at_the_console_the_questions_wait_and_no_more_are_queued(live, monkeypatch):
    """A month of idle cycles with no turn: the day's two wait, nothing is queued beside them, and no claim is
    queued twice. They reach a person at the next turn, and only then may the next day's be queued."""
    scene(live)
    monkeypatch.setenv(questions.CAP_SETTING, "2")
    first, _ = cycle(live, monkeypatch)
    opening = waiting(live)
    assert first.label_questions == 2 and len(opening) == 2
    for day in range(1, 31):
        live.next_day(1)
        result, _ = cycle(live, monkeypatch)
        assert result.label_questions == 0 and waiting(live) == opening, day
    said = live.get("/cortex/stats").json()["label_questions"]
    assert said["waiting_in_the_queue"] == 2
    resp = live.post("/chat", {"message": "hello"})
    assert resp.status_code == 200
    shown = [line for line in resp.text.splitlines() if line.startswith("data: ") and "label_question" in line]
    assert len(shown) == 2 and waiting(live) == [], "the turn bridged the two that waited"
    assert live.get("/cortex/stats").json()["label_questions"]["waiting_in_the_queue"] == 0
    live.next_day(1)
    after, _ = cycle(live, monkeypatch)
    assert after.label_questions == 2 and not set(waiting(live)) & set(opening), \
        "two more, and other claims: the two shown yesterday are within their window, though queued a month ago"


@pytest.mark.parametrize("asleep_days, why", [(2, "the day's cap"), (8, "the window")])
def test_sentinel_a_turn_that_shows_questions_queued_before_a_sleep_stamps_them(live, monkeypatch, asleep_days, why):
    """The machine sleeps with the process alive: no idle cycle runs, so nothing refreshes the waiting questions'
    time, and the first thing after the wake is a turn. That turn shows them, so it is the turn that stamps them.
    Unstamped, the cycle a few minutes later would queue the day's number again (after two days asleep: two
    more claims, twice the cap in five minutes; after eight: the same two claims, shown twice)."""
    scene(live)
    monkeypatch.setenv(questions.CAP_SETTING, "2")
    first, _ = cycle(live, monkeypatch)
    opening = waiting(live)
    assert first.label_questions == 2 and len(opening) == 2
    live.next_day(asleep_days)                               # asleep: no cycle in between
    resp = live.post("/chat", {"message": "hello"})
    assert resp.status_code == 200
    shown = [line for line in resp.text.splitlines() if line.startswith("data: ") and "label_question" in line]
    assert len(shown) == 2 and waiting(live) == []
    live.clock.base += 300.0                                 # five minutes later
    after, _ = cycle(live, monkeypatch)
    assert after.label_questions == 0 and waiting(live) == [], why
    live.next_day(1)
    later, _ = cycle(live, monkeypatch)
    assert later.label_questions == 2 and not set(waiting(live)) & set(opening), \
        "a day after they were shown: the next two, and neither of the two shown"


def test_the_window_and_the_day_run_from_when_a_question_last_waited():
    asker = questions.Asker()
    asker.note(7, 0.0)
    asker.note(8, 0.0)
    asker.still_waiting([7], 20 * DAY)                       # 7 waited in the queue for twenty days; 8 was bridged
    assert asker.offered_since(20 * DAY - 1.0) == frozenset({7})
    assert asker.in_the_last_day(20 * DAY + 3600.0) == 1 and asker.room(20 * DAY + 3600.0, 2) == 1
    assert asker.offered_since(0.0 - 1.0) == frozenset({7, 8})
    asker.still_waiting([], 30 * DAY)
    assert asker.offered_since(25 * DAY) == frozenset(), "nothing waits: no time moves"


# ---- sentinel 2: the window -------------------------------------------------------------------------------------
def test_sentinel_an_unanswered_offer_is_not_made_again_within_the_window_and_is_after_it(live):
    ids = scene(live)
    asker = questions.Asker()
    first = due(live, asker, cap=2)
    for offer in first:
        asker.note(offer["belief_id"], live.clock())
    assert [o["belief_id"] for o in first] == [ids["a"], ids["c"]]
    live.next_day(2)                                        # the cap's day has passed; the window has not
    second = due(live, asker, cap=2)
    assert [o["belief_id"] for o in second] == [ids["b"], ids["d"]], "the two offered are not offered again"
    for offer in second:
        asker.note(offer["belief_id"], live.clock())
    live.next_day(1)                                        # day 3: all four are within their window
    assert [o["belief_id"] for o in due(live, asker, cap=2)] == [ids["h"]], \
        "the process remembers every offer of the window, not the last day's"
    live.next_day(questions.QUESTION_WINDOW_DAYS - 2)        # day 8: past the first two's window, not the second two's
    third = due(live, asker, cap=2)
    assert [o["belief_id"] for o in third] == [ids["a"], ids["c"]], "after the window the question may be put again"


def test_sentinel_an_answered_question_is_not_put_again_within_the_window_even_after_a_restart(live):
    ids = scene(live)
    offers = {o["belief_id"]: o for o in due(live, cap=5)}
    for name, answer in (("a", "right"), ("c", "not_sure")):
        assert live.post("/outcome/confirm", offers[ids[name]]["answers"][answer]).status_code == 200
    live.next_day(2)
    fresh = questions.Asker()                                # a restart: nothing offered is remembered
    again = [o["belief_id"] for o in due(live, fresh, cap=5)]
    assert ids["a"] not in again, "answered: the store remembers"
    assert ids["c"] not in again, "not sure is an answer too, and it is remembered though it labels nothing"
    assert again == [ids["b"], ids["d"], ids["h"]]
    live.next_day(questions.QUESTION_WINDOW_DAYS)
    later = [o["belief_id"] for o in due(live, fresh, cap=5)]
    assert ids["a"] in later and ids["c"] in later, "after the window both may be asked about again"


def test_an_outcome_that_named_a_record_is_not_an_answer_about_each_claim_it_rested_on(live):
    ids = scene(live)
    lineage_id = live.record([ids["a"], ids["b"]])
    assert live.outcome("confirming", lineage_id=lineage_id).status_code == 200
    conn = live.services.store.conn
    assert ledger.asked_since(conn, 0.0) == {ids["c"]}, "only the claim a person named itself (the scene's two)"
    assert ledger.asked_since(conn, live.clock() - DAY) == set(), "the record's outcome named no claim itself"
    assert {ids["a"], ids["b"]} <= {o["belief_id"] for o in due(live, cap=5)}


# ---- sentinel 3: no actor --------------------------------------------------------------------------------------
def test_sentinel_the_ranking_is_the_same_whoever_gave_each_past_label(tmp_path):
    found = []
    for folder, actors in (("one", ("alice", "alice", "alice")), ("two", ("bob", "carol", "lims-system"))):
        (tmp_path / folder).mkdir()
        with cl_worlds.served(tmp_path / folder) as live:
            ids = scene(live)
            for (name, direction), actor in zip((("a", "confirming"), ("b", "contradicting"), ("d", "confirming")),
                                                actors):
                more = {"actor_id": actor, **({"actor_role": "source_system"} if actor == "lims-system" else {})}
                assert live.outcome(direction, belief_ids=[ids[name]], **more).status_code == 200
            live.next_day(questions.QUESTION_WINDOW_DAYS + 1)
            ranked = questions.in_order(questions.eligible(live.services.store, live.services.lineage,
                                                           now=live.clock()), questions.RANKED, seed=0)
            found.append([(c.claim.subject, c.rests_on, c.uncertainty, c.value) for c in ranked])
            who = {r[0] for r in live.services.store.conn.execute("SELECT actor_id FROM outcome_events").fetchall()}
            assert set(actors) <= who, "the acts do carry their actors: the ranking is what does not read them"
    assert found[0] == found[1] and len(found[0]) == 5


# ---- the cap ---------------------------------------------------------------------------------------------------
def test_the_cap_holds_over_any_24_hours_of_the_process(live, monkeypatch):
    scene(live)
    monkeypatch.setenv(questions.CAP_SETTING, "2")
    opening = in_force(live, 2)
    first, queued = cycle(live, monkeypatch)
    assert first.label_questions == 2
    assert [p["belief_id"] for p in queued if p.get("type") == "label_question"] == opening
    assert live.post("/chat", {"message": "hello"}).status_code == 200      # a turn: the two are shown
    assert waiting(live) == [], "the cap is exercised on its own: nothing waits in the queue"
    second, queued = cycle(live, monkeypatch)
    assert second.label_questions == 0 and not [p for p in queued if p.get("type") == "label_question"]
    live.next_day(0.9)
    third, _ = cycle(live, monkeypatch)
    assert third.label_questions == 0, "22 hours on, the day's two are still within 24 hours"
    live.next_day(0.2)
    following = in_force(live, 2, offered=opening)
    fourth, queued = cycle(live, monkeypatch)
    assert fourth.label_questions == 2 and not set(following) & set(opening)
    assert [p["belief_id"] for p in queued if p.get("type") == "label_question"] == following


@pytest.mark.parametrize("raw, value, understood", [("", 5, True), ("3", 3, True), ("0", 0, True), ("50", 50, True),
                                                    ("51", 5, False), ("-1", 5, False), ("many", 5, False),
                                                    ("2.5", 5, False)])
def test_a_cap_that_is_not_understood_is_the_default_and_says_so(monkeypatch, raw, value, understood):
    monkeypatch.setenv(questions.CAP_SETTING, raw)
    assert questions.per_day() == value
    said = questions.declaration(questions.Asker(), now=0.0)["per_day"]
    assert (said["in_force"], said["understood"]) == (value, understood)


# ---- the order is the operator's ---------------------------------------------------------------------------------
def test_the_order_is_a_setting_whose_default_is_the_registered_runs(live, monkeypatch):
    """The registered run gave the ranked order and a larger replication did not reproduce its difference, so the
    order is the operator's to choose: a setting, read on every cycle, said on the surface and on each question."""
    ids = scene(live)
    monkeypatch.delenv(questions.ORDER_SETTING, raising=False)
    assert questions.ORDER_SETTING == "NEXUS_LABEL_QUESTIONS_ORDER"
    assert questions.order() == questions.ORDER == questions.MEASURED["ships"] == "ranked"
    for raw, value, understood in (("random", "random", True), (" Ranked ", "ranked", True), ("", "ranked", True),
                                   ("alphabetical", "ranked", False)):
        monkeypatch.setenv(questions.ORDER_SETTING, raw)
        said = questions.declaration(questions.Asker(), now=0.0)["order"]
        assert (questions.order(), said["in_force"], said["understood"]) == (value, value, understood), raw
        assert said["setting"] == questions.ORDER_SETTING and said["values"] == ["ranked", "random"]
        assert said["registered"] == questions.MEASURED and said["replication"] == questions.REPLICATION
    monkeypatch.setenv(questions.ORDER_SETTING, "random")
    expected = in_force(live, 5)
    result, queued = cycle(live, monkeypatch)
    asked = [p for p in queued if p.get("type") == "label_question"]
    assert result.label_questions == 5 and [p["belief_id"] for p in asked] == expected
    assert all(p["order"] == "random" for p in asked)
    ranked = [ids[n] for n in "acbdh"]
    assert sorted(expected) == sorted(ranked) and expected != ranked, "the same claims, in the day's own order"
    assert live.get("/cortex/stats").json()["label_questions"]["order"]["in_force"] == "random"


# ---- the switch ------------------------------------------------------------------------------------------------
def test_off_is_the_default_and_the_cycle_makes_no_call_into_the_pass(live, monkeypatch):
    scene(live)

    def never(*a, **k):
        raise AssertionError("the pass was called with the switch off")
    monkeypatch.setattr(questions, "due", never)
    monkeypatch.setattr(questions, "eligible", never)
    kairos = live.services.kairos
    for state in ("unset", "off"):
        monkeypatch.delenv(questions.SETTING, raising=False)
        if state == "off":
            monkeypatch.setenv("NEXUS_LABEL_QUESTIONS", "off")       # the rollback's own literal
        assert questions.enabled() is False, state
        kairos.session_ended()
        start = len(live.services.pending_alerts)
        result = asyncio.run(kairos.run_one_cycle(force_snapshot=False))
        assert result.skipped is False and result.label_questions is None, state
        assert result.label_questions_error == "", state
        assert not [p for p in live.services.pending_alerts[start:] if p.get("type") == "label_question"], state
    for value in ("off", "OFF", "yes", "1", ""):
        monkeypatch.setenv(questions.SETTING, value)
        assert questions.enabled() is False, value
    monkeypatch.setenv(questions.SETTING, " On ")
    assert questions.enabled() is True


def test_under_the_freeze_the_system_still_asks_and_an_answer_is_still_an_act(live, monkeypatch):
    """Law 12: nothing here unfreezes an instance. Asking is a read and an answer is a confirmed act, which the
    freeze leaves live; the freeze is as it was afterwards, and has refused nothing on their account."""
    scene(live)
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    before = live.get("/cortex/stats").json()["learning"]
    assert before["state"] == "frozen"
    result, queued = cycle(live, monkeypatch)
    asked = [p for p in queued if p.get("type") == "label_question"]
    assert result.label_questions == 5 and len(asked) == 5 and result.label_questions_error == ""
    assert live.post(asked[0]["endpoint"], asked[0]["answers"]["wrong"]).status_code == 200
    mine = [(l.label, l.via) for l in ledger.labels(live.services.store.conn, claim_ids=[asked[0]["belief_id"]])
            if l.kind == ledger.OUTCOME]
    assert mine == [(ledger.REFUTED, ledger.BY_CLAIM)]
    after = live.get("/cortex/stats").json()["learning"]
    assert after["state"] == "frozen" and after.get("since") == before.get("since")


def test_a_pass_that_raises_is_said_on_the_result_and_the_cycle_completes(live, monkeypatch):
    scene(live)

    def broken(*a, **k):
        raise RuntimeError("the index is not there")
    monkeypatch.setattr(questions, "due", broken)
    result, queued = cycle(live, monkeypatch)
    assert result.skipped is False and result.cycle_error == "", "the cycle is not lost to its last optional pass"
    assert result.label_questions is None
    assert result.label_questions_error == "RuntimeError: the index is not there"
    assert not [p for p in queued if p.get("type") == "label_question"]


def test_a_question_that_could_not_be_queued_is_not_remembered_as_offered(live, monkeypatch):
    """The note follows the queue: a question nobody was shown must stay askable, and must not use up the day."""
    scene(live)
    kairos = live.services.kairos

    async def refuse(payload):
        raise RuntimeError("the queue is closed")
    queue = kairos.notify_ui
    monkeypatch.setattr(kairos, "notify_ui", refuse)
    result, queued = cycle(live, monkeypatch)
    assert result.label_questions is None and result.label_questions_error == "RuntimeError: the queue is closed"
    assert kairos.label_asker.in_the_last_day(live.clock()) == 0 and not queued
    monkeypatch.setattr(kairos, "notify_ui", queue)
    again, queued = cycle(live, monkeypatch)
    assert again.label_questions == 5 and len([p for p in queued if p.get("type") == "label_question"]) == 5


def test_a_process_with_no_console_bound_says_the_pass_did_not_run_and_why(live, monkeypatch):
    scene(live)
    monkeypatch.setattr(live.services.kairos, "notify_ui", None)
    result, queued = cycle(live, monkeypatch)
    assert result.skipped is False and result.label_questions is None
    assert result.label_questions_error == "no store, record or console is bound to this process"
    assert not queued


def test_an_aborted_cycle_says_the_pass_did_not_run(live, monkeypatch):
    scene(live)

    async def lost(force_snapshot):
        raise RuntimeError("lost")
    monkeypatch.setattr(live.services.kairos, "_run_cycle_body", lost)
    result, _ = cycle(live, monkeypatch)
    assert result.skipped is True and result.label_questions is None


# ---- the surface -----------------------------------------------------------------------------------------------
def test_the_surface_says_the_switch_the_cap_the_window_the_order_and_what_was_offered(live, monkeypatch):
    scene(live)
    off = live.get("/cortex/stats").json()["label_questions"]
    assert off["in_force"] == "off" and off["setting"] == "NEXUS_LABEL_QUESTIONS" and off["understood"] is True
    assert off["per_day"] == {"setting": "NEXUS_LABEL_QUESTIONS_PER_DAY", "in_force": 5, "understood": True,
                              "values": "a whole number from 0 to 50"}
    assert off["window_days"] == 7 and off["order"]["in_force"] == questions.ORDER
    assert off["order"]["registered"] == questions.MEASURED and off["order"]["replication"] == questions.REPLICATION
    assert off["offered_by_this_process"] == {"in_the_last_24_hours": 0, "within_the_window": 0}
    assert "restart" in off["note"] and off["endpoint"] == "/outcome/confirm"
    cycle(live, monkeypatch)
    on = live.get("/cortex/stats").json()["label_questions"]
    assert on["in_force"] == "on" and on["offered_by_this_process"] == {"in_the_last_24_hours": 5,
                                                                         "within_the_window": 5}
    status = live.get("/kairos/status").json()["last_cycle"]
    assert status["label_questions"] == 5 and status["label_questions_error"] == ""
    monkeypatch.setenv(questions.SETTING, "sometimes")
    odd = live.get("/cortex/stats").json()["label_questions"]
    assert (odd["in_force"], odd["understood"]) == ("off", False)


# ---- the component the rig grades ------------------------------------------------------------------------------
def held_out_act(prefix: str) -> str:
    return next(f"{prefix}-{n}" for n in range(1000) if ledger.held_out(f"{prefix}-{n}"))


def training_act(prefix: str) -> str:
    return next(f"{prefix}-{n}" for n in range(1000) if not ledger.held_out(f"{prefix}-{n}"))


def plant_outcome(live, act_id: str, direction: str, claim_id: int) -> None:
    """An accepted outcome with a chosen act id, by the store's own two methods (the route draws its id)."""
    from backend.kb.recalibration import EnvelopeViolation, apply_outcome
    recal = live.services.recalibration
    recal.record_outcome(event_type="review", decision="reviewed", direction=direction,
                         references={"belief_ids": [claim_id]}, event_id=act_id)
    try:
        apply_outcome(live.services.store, recal, belief_id=claim_id, delta=0.0, outcome_ref=act_id)
    except EnvelopeViolation:
        pass                                    # the refusal is recorded with the act's id: the claim row exists


def test_the_component_reads_no_held_out_act_and_is_the_priors_mean_with_none(live):
    ids = scene(live)
    conn = live.services.store.conn
    a, b, g = ids["a"], ids["b"], ids["g"]
    plant_outcome(live, training_act("fit"), "confirming", a)
    plant_outcome(live, held_out_act("exam"), "contradicting", a)
    plant_outcome(live, held_out_act("exam2"), "contradicting", b)
    means = evidence.training_means([a, b, g], conn)
    assert means[a] == pytest.approx(2.0 / 3.0), "one training confirmation; the held-out refutation is not read"
    assert means[b] == 0.5, "its only label is held out: nothing a fit may read"
    assert means[g] == 0.5, "no label at all"
    shown = evidence.evidence_for(conn, [a])[a]
    assert (shown.confirmations, shown.refutations) == (1, 1), "the display reads both; the component does not"
    assert set(means) == {a, b, g}


def test_the_component_weighs_a_label_by_record_as_cl1_does(live):
    ids = scene(live)
    conn = live.services.store.conn
    lineage_id = live.record([ids["a"], ids["b"], ids["d"]])
    for _ in range(40):                                      # until one such act falls in the training split
        resp = live.outcome("contradicting", lineage_id=lineage_id)
        assert resp.status_code == 200
        if not ledger.held_out(resp.json()["event_id"]):
            break
    training = [l for l in ledger.training_labels(conn, claim_ids=[ids["b"]])]
    means = evidence.training_means([ids["b"]], conn)
    assert means[ids["b"]] == pytest.approx(1.0 / (2.0 + len(training) / 3.0))


# ---- at an instance's scale ------------------------------------------------------------------------------------
class Counting:
    """A store connection that notes the most parameters any one statement carried."""

    def __init__(self, conn):
        self.conn, self.most, self.statements = conn, 0, 0

    def execute(self, sql, params=()):
        self.statements += 1
        self.most = max(self.most, len(params))
        return self.conn.execute(sql, params)

    def __getattr__(self, name):
        return getattr(self.conn, name)


def many(live, n: int) -> list:
    """`n` claims, each rested on by its own number of records (1 to 4), some named by outcomes of both kinds."""
    ids = [live.claim(f"claim {cl_worlds.ADJECTIVES[i % 12]} {cl_worlds.NOUNS[i // 12 % 10]} part {i // 120}",
                      "requires", f"object {cl_worlds.NOUNS[i % 10]} {i // 10 % 12} of {i // 120}") for i in range(n)]
    assert len(set(ids)) == n
    for i, claim in enumerate(ids):
        for _ in range(1 + i % 4):
            live.record([claim])
    for i in range(0, n, 7):
        assert live.outcome("confirming" if i % 3 else "contradicting", belief_ids=[ids[i]]).status_code == 200
    for start in range(0, n - 5, 53):
        lineage_id = live.record(ids[start:start + 5])
        assert live.outcome("confirming" if start % 2 else "contradicting", lineage_id=lineage_id).status_code == 200
    live.next_day(questions.QUESTION_WINDOW_DAYS + 1)
    return ids


def test_no_statement_of_the_ledger_carries_a_long_list_of_ids(live):
    """A store's driver bounds the parameters of one statement (32,766 in SQLite as Python ships it on Windows,
    65,535 in Postgres), and the pass asks about every claim a record rests on. So a long list of ids is never put
    in a statement: past `MAX_IDS_IN_STATEMENT` the ledger reads without the list and narrows afterwards."""
    ids = many(live, 620)
    conn = live.services.store.conn
    counting = Counting(conn)
    wide = ledger.labels(counting, claim_ids=ids)
    acts = {label.act_id for label in wide}
    spread = ledger.fan_out(counting, acts | {f"absent-{n}" for n in range(700)})
    known = evidence.evidence_for(counting, ids)
    means = evidence.training_means(ids, counting)
    assert counting.most <= ledger.MAX_IDS_IN_STATEMENT == 500, counting.most
    narrow = [label for chunk in range(0, len(ids), 100) for label in ledger.labels(conn, claim_ids=ids[chunk:chunk + 100])]
    assert sorted(wide, key=lambda l: (l.ts, l.act_id, l.claim_id)) == sorted(narrow, key=lambda l: (l.ts, l.act_id, l.claim_id))
    assert wide == ledger.labels(conn, claim_ids=ids), "the same labels, in the same order, by either path"
    assert spread == ledger.fan_out(conn, acts) and len(known) == len(means) == 620
    assert {label.claim_id for label in ledger.labels(conn, claim_ids=ids[:600])} <= set(ids[:600]), "narrowed"
    assert ledger.labels(conn, claim_ids=ids[:600]) == [l for l in ledger.labels(conn) if l.claim_id in set(ids[:600])]


def test_the_pass_reads_a_large_store_without_reading_every_claims_interval(live, monkeypatch):
    """Two economies, each counted. The interval of a pair of weights is computed once (many claims carry the
    same pair); and the pass asks for the intervals of the claims that could be among the first n, not of all."""
    many(live, 620)
    store, lineage = live.services.store, live.services.lineage
    asked, quantiles = {"n": 0}, {"n": 0}
    real_confidence, real_quantile = evidence.confidence, evidence.beta_quantile

    def confidence(confirmed, refuted):
        asked["n"] += 1
        return real_confidence(confirmed, refuted)

    def quantile(p, a, b):
        quantiles["n"] += 1
        return real_quantile(p, a, b)
    monkeypatch.setattr(evidence, "confidence", confidence)
    monkeypatch.setattr(evidence, "beta_quantile", quantile)
    evidence.interval.cache_clear()
    now = live.clock()
    found = questions.eligible(store, lineage, now=now)
    assert asked["n"] == 0, "listing the claims that may be asked about reads no interval"
    exact = questions.in_order(found, questions.RANKED, seed=0)
    labelled = sum(1 for c in found if c.evidence.confirmations or c.evidence.refutations)
    pairs = {(c.evidence.weight["confirmed"], c.evidence.weight["refuted"]) for c in found} - {(0.0, 0.0)}
    assert asked["n"] >= len(found) == 620 and labelled > 100
    assert quantiles["n"] == 2 * len(pairs) < labelled, "an interval for each pair of weights, not for each claim"
    for n in (1, 2, 5, 9, 50):
        asked["n"] = 0
        offers = questions.due(store, lineage, questions.Asker(), now=now, cap=n, order=questions.RANKED)
        assert [o["belief_id"] for o in offers] == [c.claim.id for c in exact[:n]], n
        assert [o["rests_on"] for o in offers] == [c.rests_on for c in exact[:n]]
        assert asked["n"] < len(found) / 2, (n, asked["n"], len(found))
    asked["n"] = 0
    shuffled = questions.due(store, lineage, questions.Asker(), now=now, cap=5, order=questions.RANDOM, seed=3)
    assert asked["n"] == 5, "the random order reads no interval to order; each of the five offered is shown its own"
    assert [o["belief_id"] for o in shuffled] == [
        c.claim.id for c in questions.in_order(found, questions.RANDOM, seed=3)[:5]]


def test_the_first_n_of_the_ranked_order_is_the_exact_orders_on_stores_drawn_from_a_seed(tmp_path):
    """The pass stops reading intervals once no claim left could enter the first n (a value is at most the number
    of records that rest on the claim). On drawn stores, with ties, it gives the exact order's first n."""
    import random
    for seed in (1, 2, 3):
        rng = random.Random(f"cl2-first-{seed}")
        (tmp_path / str(seed)).mkdir()
        with cl_worlds.served(tmp_path / str(seed)) as live:
            ids = [live.claim(f"{cl_worlds.ADJECTIVES[i % 12]} {cl_worlds.NOUNS[i // 12]}", "requires", f"thing {i % 7}")
                   for i in range(48)]
            for claim in ids:
                for _ in range(rng.choice((1, 1, 2, 2, 2, 3, 5, 8))):
                    live.record([claim])
            for claim in rng.sample(ids, 20):
                for _ in range(rng.choice((1, 1, 2, 4))):
                    assert live.outcome(rng.choice(("confirming", "contradicting")), belief_ids=[claim]).status_code == 200
            live.next_day(questions.QUESTION_WINDOW_DAYS + 1)
            store, lineage, now = live.services.store, live.services.lineage, live.clock()
            exact = questions.in_order(questions.eligible(store, lineage, now=now), questions.RANKED, seed=0)
            assert len({c.value for c in exact}) < len(exact), "the draw has ties: the tie-break is exercised"
            for n in (1, 3, 5, 10, 48, 60):
                got = questions.due(store, lineage, questions.Asker(), now=now, cap=n, order=questions.RANKED)
                assert [o["belief_id"] for o in got] == [c.claim.id for c in exact[:n]], (seed, n)
            for order in (questions.RANKED, questions.RANDOM):
                assert questions.first(exact, 0, order, seed=seed) == [] == questions.first(exact, -2, order, seed=seed)
                assert questions.first([], 3, order, seed=seed) == []
            assert questions.due(store, lineage, questions.Asker(), now=now, cap=0, order=questions.RANKED) == []
