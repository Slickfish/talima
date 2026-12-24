"""UF-3 (W13, B-17; run/specs/UF-3.md D1): when a turn has used a pair of the association graph.

THE DEFECT THIS REPLACES. Consolidation's gate read two counters that every signal moved when it crossed an edge, and a signal
crosses an edge because one of its ends was reached. So the counters rose with what is near, whether or not anyone said both
words: on the operator's store 44,547 stored edges cleared a gate meant for what a person comes back to on three separate
days. The crossings are still counted, under their old names, and decide nothing.

WHAT A USE IS. Each of the two terms stands as whole words in the question or in the answer the model gave: both in one of
them, or one in each (the record's own test for `cited`, backend/kb/citation.py, asked of the question too). Each term must
say something, and neither may be part of the other: `interval training`, said once, is one term and not also `interval`. A
phrase that begins in the question and ends in the answer was said in neither. An error's words and a model's reasoning are
no answer, and the caller hands in none. The test reads the letters a to z and digits, as the record's does, so a term in
another script is never counted.

WHAT IT DOES NOT SAY. That the two belong together: a use is company, not meaning.
"""
from __future__ import annotations

import time

from backend.cortex.edges import _default_refractory_seconds
from backend.kb.citation import said, words


def two_terms(a: str, b: str) -> bool:
    """Neither one's words are all in the other's."""
    a, b = set(words(a)), set(words(b))
    return not (a <= b or b <= a)


def count_uses(graph, question: str, answer: str, *, now: "float | None" = None) -> int:
    """Count one turn on every edge `graph` holds whose two terms the turn said; how many there were. An episode is E.2's: a
    use half a day (`NEXUS_REFRACTORY_HOURS`) or more after the last counted one."""
    now, window = time.time() if now is None else now, _default_refractory_seconds()
    terms, n = said(graph.nodes, question, answer), 0
    for source in terms:
        for target, edge in graph.outgoing(source):
            if target in terms and two_terms(source, target):
                edge.mark_used(now, refractory_seconds=window)
                n += 1
    return n
