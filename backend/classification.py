"""UI-0 (Amendment 14) — the protective marking on a record and on a source.

The levels are the Protective Security Policy Framework's, lowest first, and
the vocabulary is closed. Three rules, each held by
`tests/test_ui0_classification.py`:

- ABSENT IS NOT A LEVEL. Nothing declared is `None`, shown as "not declared",
  and never defaulted to the lowest: an unmarked record says that nobody
  marked it, which is a different fact from OFFICIAL or UNOFFICIAL.
- AN UNKNOWN LEVEL IS REFUSED BY NAME. `Secret`, `OFFICIAL:Sensitive` and
  `CONFIDENTIAL` are none of the six. Read as one, or skipped, each would
  file information below its marking; so `level` and `highest` raise.
- THE HIGHEST MARKING OF WHAT THE MODEL WAS SHOWN is the record's. What it
  was shown is the request, the sources injected, the concepts the block
  names and the answers its history carries.

This module imports nothing of NEXUS's: the store, the record, the loop, the
console and the interceptor all read it.
"""
from __future__ import annotations

from dataclasses import dataclass

LEVELS = ("UNOFFICIAL", "OFFICIAL", "OFFICIAL: Sensitive", "PROTECTED", "SECRET", "TOP SECRET")
#: What a surface says of a record or a source nobody marked. Not a level.
NOT_DECLARED = "not declared"
UNKNOWN = "unknown_classification"


#: `scope`'s cap: a reliability is an opaque label, and past this it is refused by name.
MAX_RELIABILITY_CHARS = 256


class MarkRefused(ValueError):
    """A marking or a grade refused by name; the message starts with the name."""


class UnknownClassification(MarkRefused):
    """A value that is none of the six levels."""

    def __init__(self, value) -> None:
        super().__init__(f"{UNKNOWN}: {str(value)[:80]!r} (one of {', '.join(LEVELS)})")
        self.value = value


class ReliabilityTooLong(MarkRefused):
    def __init__(self, got: int) -> None:
        super().__init__(f"reliability_too_long: {got} characters (at most {MAX_RELIABILITY_CHARS})")


def level(value) -> "str | None":
    """The level `value` declares, or None when it declares nothing (absent,
    or whitespace only). Anything else that is not one of the six raises."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise UnknownClassification(value)
    stripped = value.strip()
    if stripped and stripped not in LEVELS:
        raise UnknownClassification(value)
    return stripped or None


def highest(values) -> "str | None":
    """The highest level among `values`; None when none declares one."""
    declared = [LEVELS.index(v) for v in map(level, values) if v is not None]
    return LEVELS[max(declared)] if declared else None


def lowest(values) -> "str | None":
    """The lowest level among `values`; None when one of them declares none, or there are none."""
    declared = [level(v) for v in values]
    return None if not declared or None in declared else LEVELS[min(map(LEVELS.index, declared))]


def above(value: "str | None", other: "str | None") -> bool:
    """Whether `value` is a higher level than `other`; declaring none is below every level."""
    return value is not None and (other is None or LEVELS.index(value) > LEVELS.index(other))


def shown(parts: dict) -> "tuple[str | None, list[str]]":
    """What the model was shown, `{part: its level}`, as (the highest level, the parts that carry it)."""
    top = highest(parts.values())
    return top, sorted(part for part, lvl in parts.items() if lvl is not None and lvl == top)


def reliability(value) -> "str | None":
    """The grade as supplied, stripped; None when nothing was."""
    text = (value or "").strip()
    if len(value or "") > MAX_RELIABILITY_CHARS:
        raise ReliabilityTooLong(len(value))
    return text or None


@dataclass(frozen=True)
class SourceMarks:
    """What a source is admitted with, passed to `TripleStore.add()` and
    written in the claim's own transaction, so a claim is never in the store
    without the marking it was given.

    `route` names the door it was declared at, or `turn` for a claim read out
    of an answer, which takes the marking of that answer's record; then
    `lineage_id` names the record. `reliability` is the caller's grade (the
    Admiralty code, or any other), an opaque label recorded as supplied."""
    classification: "str | None" = None
    reliability: "str | None" = None
    route: str = ""
    lineage_id: "str | None" = None

    def __bool__(self) -> bool:
        return self.classification is not None or self.reliability is not None

    def declared(self, claims: int) -> dict:
        """What a route says it wrote: the marks, and on how many claims."""
        return {"classification": self.classification, "reliability": self.reliability, "claims": claims}


def marks_of(classification, grade, route: str) -> SourceMarks:
    """The marks a request declares for the claims it admits, checked; raises `MarkRefused`."""
    return SourceMarks(classification=level(classification), reliability=reliability(grade), route=route)


TURN = "turn"
