"""UF-3's rig (run/specs/UF-3.md S1.5 and S3): days of an instance's use, on CL's rig (tests/fixtures/cl_rig.py).

A day is that rig's eight questions through `POST /chat`, a minute apart (the pace matters: an edge carries a signal once in
half a second, so turns that follow one another at the rig's own microsecond would hide the defect this rig exists to show),
then one idle cycle, then the night. Learning is frozen or live for the whole of a day.

THE MODEL is a second, independent account of what a turn used (`Model`): whole words compared as lists, over the fixed texts
of the rig and the pairs the graph holds, with none of the product's own counting. The spec's prediction was made with it on
the code as it stood before the fix, and the tests hold the product to it.
"""
from __future__ import annotations

import collections
import re
import time
from dataclasses import dataclass

from tests.fixtures import cl_rig

MINUTE = 60.0
HALF_DAY = 12 * 3600.0
_WORD = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Day:
    mode: str
    admitted: int               # what the cycle's gate promoted
    shown: dict                 # {evidence class: places it held, over the day's turns}
    used: dict                  # the same, of the ones the answers used
    moved: tuple                # (claims the cycle moved up a tier, claims it moved down)
    records: tuple              # the day's lineage ids

    @property
    def row(self) -> tuple:
        """The spec's table: (admitted, claims shown, claims used, associations shown). What an answer's own question
        pattern left (`procedural`) is neither a claim nor an association of two terms, and is left out of both."""
        told = lambda counted: sum(n for of, n in counted.items() if of not in ("consolidation", "procedural"))    # noqa: E731
        return self.admitted, told(self.shown), told(self.used), self.shown.get("consolidation", 0)


def answer_to(question: str) -> str:
    return cl_rig.ANSWERS.get(question, (cl_rig.NOTHING, []))[0]


def words(text: str) -> list:
    return _WORD.findall(text.lower())


def says(text: str, term: str) -> bool:
    told, wanted = words(text), words(term)
    return bool(wanted) and any(told[i:i + len(wanted)] == wanted for i in range(len(told) - len(wanted) + 1))


class Model:
    """D1 and D2 again, in another way: `turn` counts, `clear` lists the pairs that have what the gate asks."""

    def __init__(self) -> None:
        self.uses, self.episodes, self.last = collections.Counter(), collections.Counter(), {}

    def turn(self, graph, question: str, answer: str, now: float) -> None:
        from backend.kb.gate import FILLER_TOKENS, NULL_LITERALS
        silent = FILLER_TOKENS | NULL_LITERALS
        for edge in graph.edges():
            pair, (a, b) = (edge.source, edge.target), (set(words(edge.source)), set(words(edge.target)))
            if a <= b or b <= a or a <= silent or b <= silent:
                continue
            if all(says(question, term) or says(answer, term) for term in pair):
                self.uses[pair] += 1
                if pair not in self.last or now - self.last[pair] >= HALF_DAY:
                    self.episodes[pair] += 1
                    self.last[pair] = now

    def clear(self) -> list:
        return sorted(pair for pair in self.uses if self.uses[pair] >= 7 and self.episodes[pair] >= 3)


def day(live, mode: str, monkeypatch, model: "Model | None" = None) -> Day:
    monkeypatch.setenv("NEXUS_LEARNING", mode)
    shown, used, records = collections.Counter(), collections.Counter(), []
    for question in cl_rig.QUESTIONS:
        time.time.base += MINUTE                                             # the rig's clock, installed as `time.time`
        said, lineage_id = cl_rig.turn(live, 1, question)
        records.append(lineage_id)
        for row in said.injected:
            shown[row.evidence_class] += 1
            used[row.evidence_class] += row.cited
        if model is not None:
            model.turn(live.services.hippocampus, question, answer_to(question), time.time())
    cycle = live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).json()
    assert not cycle["skipped"], cycle
    time.time.base += cl_rig.DAY
    return Day(mode, cycle["edges_promoted"], dict(shown), {k: n for k, n in used.items() if n},
               (cycle["rebalanced"]["promoted"], cycle["rebalanced"]["demoted"]), tuple(records))


def frozen_then_live(root, monkeypatch, *, frozen: int = 4, live: int = 6, model: "Model | None" = None, then=None) -> list:
    """`frozen` days, a restart, `live` days; `then(session)` runs before the live store is left. The days, in order."""
    out = []
    with cl_rig.session(root) as first:
        out += [day(first, "frozen", monkeypatch) for _ in range(frozen)]
        base = time.time.base
    with cl_rig.session(root, base=base, fresh=False) as second:
        out += [day(second, "live", monkeypatch, model) for _ in range(live)]
        if then is not None:
            then(second)
    return out
