"""CL-3: what a learned scorer may move in retrieval's order (run/specs/CL-3.md, Q5 and Q6).

THE LINE. Retrieval's order is `(tier, -effective prominence, id)`: tier first, and inside a tier the evidence
class's arrival scale decides before anything else does. W.1 drew the line that similarity adds nothing to that
order, so that a model's paraphrase cannot pass a person's assertion however like the question it is. A learned
scorer is held to the same line by construction: `deal` moves a row only inside its RUN, the consecutive rows
around it that are scored claims of its own (tier, evidence class). A row of another tier or class ends a run, so
whatever the scores, two rows of different groups keep the order retrieval gave them. (CL-3's first deal moved a
row among every position its group held, which put an extracted claim above a person's assertion that outranked
it: the verifier's M1. Dealing inside a run is the fix.)

WHAT IS NOT MOVED. A substrate row (`co_activated`, `recurring_query_term`: an association, not a claim) and a
row the scorer gave no score keep their positions, and each ends a run: nothing is dealt past them either.

THE SWITCH. `NEXUS_LEARNED_RANKING=off` is the default and the kill switch: off, the retriever makes no call into
the component it was given, whatever is installed. This module holds the switch and the deal and nothing else: no
fit, no ledger, no artefact. The scores come from `backend/learn/components.py`, which the retriever does not
import: it is handed a component, or none.
"""
from __future__ import annotations

import os

from backend.kb.schema import SUBSTRATE_RELATIONS

SETTING = "NEXUS_LEARNED_RANKING"
ON = "on"


def enabled() -> bool:
    return (os.environ.get(SETTING) or "").strip().lower() == ON


def group_of(triple) -> "tuple | None":
    """A row's group: its own tier and evidence class. None for a substrate row, which is dealt nowhere."""
    if triple.relation in SUBSTRATE_RELATIONS:
        return None
    return (triple.tier, triple.source)


def runs(scored: list, usefulness: dict) -> list:
    """The positions a row may be dealt among: maximal runs of consecutive positions whose rows are scored claims
    of one group. A substrate row, an unscored row and a row of another group each end a run."""
    out: list = []
    previous = None
    for position, rt in enumerate(scored):
        group = group_of(rt.triple) if rt.triple.id in usefulness else None
        if group is not None and group == previous:
            out[-1].append(position)
        elif group is not None:
            out.append([position])
        previous = group
    return out


def deal(scored: list, usefulness: dict) -> list:
    """`scored` (retrieval's rows, in its order) with the rows of each run dealt again among the run's positions:
    highest usefulness first, ties by the order they had. A new list."""
    out = list(scored)
    for positions in runs(scored, usefulness):
        ranked = sorted(positions, key=lambda p: -float(usefulness[scored[p].triple.id]))    # stable: ties keep order
        for position, source in zip(positions, ranked):
            out[position] = scored[source]
    return out
