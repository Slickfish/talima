"""CL-2: which claims a person is asked about (run/specs/CL-2.md; run/specs/CL.md, CL-2).

The binding constraint of the learning track is labels, and a label costs a person a moment. So the system asks,
a few times a day, about the claims where one answer would matter most:

    value = rests_on * uncertainty

`rests_on` is the number of records that injected the claim (the recall's count: how many answers rest on it), and
`uncertainty` the width of CL-1's 90% interval, 0.90 for a claim nobody has checked. Highest first, ties by claim
id: a total order, at the precision the offer shows.

WHO IS NOT ASKED ABOUT. An archived claim. A substrate row (an association, not a claim). A claim no record rests
on. A claim a person named in an accepted outcome within the window (`QUESTION_WINDOW_DAYS`), whatever they said
of it: "not sure" is an answer, and the store remembers it. A claim this process offered within the window: what
was offered and not answered is remembered by the process alone (`Asker`), because an offer writes nothing, so a
restart forgets it and may ask again.

THE CAP AND THE WINDOW ARE ABOUT WHAT A PERSON IS SHOWN. A question is shown when a turn bridges the queue. While
one this process queued still waits there, the host queues no more, and the waiting ones' time is kept at now,
by each idle cycle that finds them waiting and by the turn that shows them (a machine that slept ran no cycle):
with nobody at the console for a month, the next turn brings the day's few, each once.

AN OFFER WRITES NOTHING (Law 3). `due` reads; the host queues each question it returns as `kb_pressure_alert
{type: label_question}`, and each carries the three request bodies for `POST /outcome/confirm`: `right`
(confirming), `wrong` (contradicting), `not_sure` (neutral: an accepted act that labels nothing). A click is the
confirmation and the act is the route's, with its actor fields. `magnitude` is 0: an answer is evidence, and
whether evidence should move a weight is CL-3's measured question.

THE ORDER IS A SETTING, AND WHAT THE RIG SHOWED IS WEAK (`NEXUS_LABEL_QUESTIONS_ORDER`; `ranked` | `random`). Its
default, `ranked`, is what the pre-registered run gave by its rule (`MEASURED`; scripts/cl_question_rig.py,
worlds 1 to 40, run once on 7 December 2026: ranked less random +0.0585, standard error 0.0194, over 37 worlds).
A replication four times that size, made afterwards at the review's finding and registered nowhere
(`REPLICATION`: worlds 41 to 200), did not reproduce it: +0.0052, standard error 0.0102, over 155 worlds, which by
the same rule alone would have shipped the random order. Over all 192 scored worlds the difference is +0.0155,
standard error 0.0091. So the rig does not show that the ranked order's labels are worth more than the random
order's by the margin, and it does not show that they are worth less; which order asks is the operator's to
choose. These are a rig's figures, of worlds drawn from a seed; no instance was measured.

NO ACTOR IS READ (rule 7). The ranking reads the ledger's labels, which carry none, and the references of the
accepted outcomes; nothing here counts, weighs or orders by who answered.

Off by default (`NEXUS_LABEL_QUESTIONS`): the idle cycle then makes no call into this module.
"""
from __future__ import annotations

import bisect
import hashlib
import os
from dataclasses import dataclass

from backend.kb.schema import SUBSTRATE_RELATIONS
from backend.learn import evidence
from backend.learn import labels as ledger

CONTRACT_VERSION = 1                    # of `GET /outcome/questions` (UF-1)
SETTING = "NEXUS_LABEL_QUESTIONS"
CAP_SETTING = "NEXUS_LABEL_QUESTIONS_PER_DAY"
ON, OFF = "on", "off"
DEFAULT_PER_DAY, MAX_PER_DAY = 5, 50
QUESTION_WINDOW_DAYS = 7
DAY = 86400.0
NEVER_CHECKED_WIDTH = evidence.LEVEL            # the prior's own interval: nothing is known
RANKED, RANDOM = "ranked", "random"
ALERT_TYPE = "label_question"
ENDPOINT = "/outcome/confirm"
EVENT_TYPE = "label_question"
ANSWERS = (("right", "confirming"), ("wrong", "contradicting"), ("not_sure", "neutral"))
NOTE = ("an offer writes nothing; what this process offered and nobody answered is remembered by the process "
        "alone, so a restart may ask again; an answer is remembered by the store")

# The measurement the order rests on (run/specs/CL-2.md, Q6): the one run of scripts/cl_question_rig.py, worlds 1
# to 40, on 7 December 2026. The script prints these and says whether a later run matches them;
# tests/test_cl2_rig.py holds the rule to them and re-runs two worlds to the digit.
MEASURED: dict = {
    "script": "scripts/cl_question_rig.py", "date": "2026-12-07", "worlds": 40, "computed": 37, "void": False,
    "rule": ("over the worlds whose exam holds a pair, the mean of (ranked arm's score less random arm's score); "
             "ranked ships if it exceeds 0.01; under 20 such worlds the measurement is void; otherwise the random "
             "order ships"),
    "margin": 0.01, "start": 0.5981, "ranked": 0.659, "random": 0.6005, "difference": 0.0585,
    "standard_error": 0.0194, "ranked_better_in": 25, "random_better_in": 8,
    "own_store": {"worlds": 39, "ranked": 0.6769, "random": 0.6321},
    "ships": RANKED,
}
# NOT the registered measurement: the same script on the next 160 seeds, run on 7 December 2026 after the
# registered run, because the review found that run's difference did not hold outside its 40 worlds. It is
# recorded so that the registered figure is never read alone. The registered figures above are left as run.
REPLICATION: dict = {
    "script": "scripts/cl_question_rig.py --worlds 41-200", "date": "2026-12-07", "registered": False,
    "seeds": "41-200", "worlds": 160, "computed": 155,
    "start": 0.6539, "ranked": 0.6794, "random": 0.6742, "difference": 0.0052, "standard_error": 0.0102,
    "ranked_better_in": 80, "random_better_in": 70,
    "ships_by_the_rule_alone": RANDOM,
    "all_worlds": {"seeds": "1-200", "computed": 192, "difference": 0.0155, "standard_error": 0.0091},
    "reading": ("the registered difference did not reproduce: the replication cannot tell the two orders apart, "
                "and over all 192 scored worlds the difference is under two standard errors"),
}
ORDER = MEASURED["ships"]               # the default of the order setting: the registered run's outcome
ORDER_SETTING = "NEXUS_LABEL_QUESTIONS_ORDER"


@dataclass(frozen=True)
class Candidate:
    claim: object                   # the store's row
    rests_on: int
    evidence: object                # CL-1's `Evidence`

    @property
    def uncertainty(self) -> float:
        """The width of the claim's interval, read when it is asked for (an interval is costly: `first`)."""
        said = self.evidence.confidence
        return round(said["high"] - said["low"], 4) if said else NEVER_CHECKED_WIDTH

    @property
    def value(self) -> float:
        return round(self.rests_on * self.uncertainty, 4)


def _switch() -> tuple:
    value = os.environ.get(SETTING, "").strip().lower()
    return (value, True) if value in (ON, OFF) else (OFF, not value)


def _cap() -> tuple:
    raw = os.environ.get(CAP_SETTING, "").strip()
    if not raw:
        return DEFAULT_PER_DAY, True
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_PER_DAY, False
    return (value, True) if 0 <= value <= MAX_PER_DAY else (DEFAULT_PER_DAY, False)


def _order() -> tuple:
    value = os.environ.get(ORDER_SETTING, "").strip().lower()
    return (value, True) if value in (RANKED, RANDOM) else (ORDER, not value)


def enabled() -> bool:
    return _switch()[0] == ON


def order() -> str:
    """The order the questions are asked in, now: the operator's setting, the registered run's outcome by default."""
    return _order()[0]


def per_day() -> int:
    return _cap()[0]


class Asker:
    """What this process has offered, and when: the cap's memory and the window's. Nothing of it is stored."""

    def __init__(self):
        self._offers: list = []                 # (instant, claim id), oldest first

    def note(self, claim_id: int, now: float) -> None:
        self._offers.append((float(now), int(claim_id)))
        horizon = float(now) - QUESTION_WINDOW_DAYS * DAY
        self._offers = [(ts, claim) for ts, claim in self._offers if ts > horizon]

    def still_waiting(self, claim_ids, now: float) -> None:
        """These offers are still in the queue, shown to nobody yet: their time is now. So the window and the
        day's cap run from when a question last waited (about when a person was shown it), not from when it
        was queued; a question shown after a month's wait is not put again the next day."""
        waiting = {int(claim) for claim in claim_ids}
        self._offers = [(float(now) if claim in waiting else ts, claim) for ts, claim in self._offers]

    def offered_since(self, since: float) -> frozenset:
        return frozenset(claim for ts, claim in self._offers if ts > since)

    def in_order_offered(self, since: float) -> list:
        """The claims offered since an instant, each once, the one offered longest ago first, and those offered
        together in the order they were."""
        return list(dict.fromkeys(claim for ts, claim in sorted(self._offers, key=lambda o: o[0]) if ts > since))

    def in_the_last_day(self, now: float) -> int:
        return sum(1 for ts, _claim in self._offers if ts > now - DAY)

    def room(self, now: float, cap: int) -> int:
        return max(0, int(cap) - self.in_the_last_day(now))


def eligible(store, lineage, *, now: float, offered=frozenset()) -> list:
    """Every claim that may be asked about now, in no order. A candidate's value is read when it is asked for."""
    rests_on = lineage.injection_counts()
    if not rests_on:
        return []
    answered = ledger.asked_since(store.conn, now - QUESTION_WINDOW_DAYS * DAY)
    rows = [row for row in store.all()
            if not row.archived and row.relation not in SUBSTRATE_RELATIONS and rests_on.get(row.id, 0) > 0
            and row.id not in answered and row.id not in offered]
    known = evidence.evidence_for(store.conn, [row.id for row in rows])
    return [Candidate(claim=row, rests_on=rests_on[row.id], evidence=known[row.id]) for row in rows]


def in_order(candidates: list, order: str, *, seed) -> list:
    """`ranked`: highest value first, ties by claim id. `random`: by a digest of the seed and the claim id, which
    is the same on every machine and reads nothing of the claim."""
    if order == RANKED:
        return sorted(candidates, key=lambda c: (-c.value, c.claim.id))
    if order == RANDOM:
        return sorted(candidates, key=lambda c: (hashlib.sha256(f"{seed}:{c.claim.id}".encode("utf-8")).digest(),
                                                 c.claim.id))
    raise ValueError(f"an order is {RANKED!r} or {RANDOM!r}, not {order!r}")


def first(candidates: list, n: int, order: str, *, seed) -> list:
    """The first `n` of the order, reading as few intervals as that takes. The random order reads none to order.
    The ranked one takes the claims by the records that rest on them, most first, and stops when the next cannot
    enter: a value is the records times a width, and a width is under 1, so a claim fewer records rest on than
    the n-th value so far is behind every one of the n."""
    if n <= 0:
        return []
    if order != RANKED:
        return in_order(candidates, order, seed=seed)[:n]
    best: list = []                             # (-value, claim id, candidate): the n best so far, in order
    for candidate in sorted(candidates, key=lambda c: (-c.rests_on, c.claim.id)):
        if len(best) == n and candidate.rests_on < -best[-1][0]:
            break
        bisect.insort(best, (-candidate.value, candidate.claim.id, candidate))
        del best[n:]
    return [candidate for _value, _claim, candidate in best]


def answers(claim_id: int) -> dict:
    """The three request bodies for the endpoint, as a click sends them."""
    return {name: {"event_type": EVENT_TYPE, "decision": name, "direction": direction,
                   "references": {"belief_ids": [int(claim_id)]}, "magnitude": 0.0, "confirmed": True}
            for name, direction in ANSWERS}


def offer(candidate: Candidate, order: str) -> dict:
    """One question's own fields: what the host's alert carries beside its event, type, action and domain (the
    host writes those as a literal, where the contract's guards read every queued payload)."""
    row, said = candidate.claim, candidate.evidence.to_dict()
    said.pop("rule", None)
    return {"endpoint": ENDPOINT, "belief_id": row.id, "subject": row.subject, "relation": row.relation,
            "object": row.object, "source": row.source, "rests_on": candidate.rests_on, "evidence": said,
            "order": order, "answers": answers(row.id)}


def day_seed(now: float) -> int:
    return int(float(now) // DAY)


def due(store, lineage, asker: Asker, *, now: float, cap: "int | None" = None, order: "str | None" = None,
        seed=None) -> list:
    """The offers to make now: at most what the day's cap leaves, in the order in force. Reads; writes nothing,
    and notes nothing: the host notes an offer once it is queued (`Asker.note`)."""
    room = asker.room(now, per_day() if cap is None else cap)
    if room <= 0:
        return []
    order = order or _order()[0]
    found = eligible(store, lineage, now=now, offered=asker.offered_since(now - QUESTION_WINDOW_DAYS * DAY))
    chosen = first(found, room, order, seed=day_seed(now) if seed is None else seed)
    return [offer(candidate, order) for candidate in chosen]


def still_open(store, lineage, asker: "Asker | None", *, now: float) -> list:
    """UF-1 — the questions this process put within the window that nobody has answered since, the one put longest ago
    first: each as `due` would offer it now. Reads, and puts none: what was never offered is not here, so the day's cap
    and the switch hold for this too."""
    since = now - QUESTION_WINDOW_DAYS * DAY
    asked = asker.in_order_offered(since) if asker is not None else []
    if not asked:
        return []
    answered = ledger.asked_since(store.conn, since)
    rows = [row for row in (store.get_by_id(claim) for claim in asked if claim not in answered)
            if row is not None and not row.archived]
    rests_on = lineage.injection_counts()
    known = evidence.evidence_for(store.conn, [row.id for row in rows])
    return [offer(Candidate(claim=row, rests_on=rests_on.get(row.id, 0), evidence=known[row.id]), order()) for row in rows]


def leave_out_settled(store, waiting: list, *, now: float) -> None:
    """CM-0 — take out of the queue, in place, the cards whose question somebody answered while they waited there, by the
    rule `still_open` reads the open ones with, and those whose claim is archived or gone. Reads nothing when none waits."""
    cards = [p for p in waiting if isinstance(p, dict) and p.get("type") == ALERT_TYPE and p.get("belief_id") is not None]
    if not cards:
        return
    answered, settled = ledger.asked_since(store.conn, now - QUESTION_WINDOW_DAYS * DAY), []
    for card in cards:
        row = None if card["belief_id"] in answered else store.get_by_id(card["belief_id"])
        if row is None or row.archived:
            settled.append(card)
    waiting[:] = [p for p in waiting if not any(p is card for card in settled)]


def declaration(asker: "Asker | None", *, now: float) -> dict:
    """The switch, the cap, the window, the order in force with its measurement, and what this process has
    offered: for a status surface (I-6)."""
    switch, switch_ok = _switch()
    cap, cap_ok = _cap()
    asked_in, order_ok = _order()
    return {"setting": SETTING, "in_force": switch, "understood": switch_ok, "values": [ON, OFF],
            "per_day": {"setting": CAP_SETTING, "in_force": cap, "understood": cap_ok,
                        "values": f"a whole number from 0 to {MAX_PER_DAY}"},
            "window_days": QUESTION_WINDOW_DAYS,
            "order": {"setting": ORDER_SETTING, "in_force": asked_in, "understood": order_ok,
                      "values": [RANKED, RANDOM], "registered": MEASURED, "replication": REPLICATION},
            "offered_by_this_process": {
                "in_the_last_24_hours": asker.in_the_last_day(now) if asker is not None else 0,
                "within_the_window": (len(asker.offered_since(now - QUESTION_WINDOW_DAYS * DAY))
                                      if asker is not None else 0)},
            "endpoint": ENDPOINT, "note": NOTE}
