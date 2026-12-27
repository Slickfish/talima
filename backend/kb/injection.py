"""What may fill a slot of the prompt, and how a self-extracted claim is shown (CL-0, G4; CM-1; CM-2).

Four settings. The first three have a value that gives back what v1.4.0 did, and with the three of them set, and no floor, the
request and the record are its bytes (run/specs/CM-2.md):

  NEXUS_SELF_EXTRACTION_RENDER   omit | claim | association
      A claim of the `extraction` class is one the model's own answer left in the store. `omit` (the default since
      1.5.0) gives it no slot, unless its last label is `confirmed`: a person confirmed it, by claim or by a record that
      rested on it, and nobody has refuted it since. `association` keeps its slot and shows an unconfirmed one under its own
      header, as unconfirmed. `claim`, the rollback, shows each as a claim.
  NEXUS_ASSOCIATIONS_AT_ZERO     hide | show
      An association is a row that learning wrote, of words said together or asked again (`SUBSTRATE_RELATIONS`). `hide` (the
      default) gives none that is worth 0.00 a slot: under 0.005, which the console prints as 0.00.
  NEXUS_ASKED_WORDS              capped | uncapped
      `capped` (the default) holds the words of questions asked before (`recurring_query_term`) to the fifth of the slots that
      `co_activated` rows have, the two together. `uncapped` counts them as claims.
  NEXUS_INJECTION_MIN_WEIGHT     a number from 0 to 1; default 0
      Above 0, a row whose weight at injection (the record's `weight_at_injection`, the console's "prominence")
      is under it fills no slot.

What a setting leaves out is left out BEFORE the search is cut (CM-1, run/specs/CM-1.md), on each of its three paths: a row
that will not be shown takes no place from one that will. `Rule` is that decision, made once for a retrieval, and None where
no setting changes what v1.4.0 gave. None changes a weight or the citation test: a row shown as unconfirmed can still be
marked cited, so under `association` the answer's repetition still marks it; only `omit` and the floor take a row out of
that loop.

Read at call time. A value that is not understood is the default, and `declaration()` says so (I-6).
"""
from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass, field

from backend.kb.schema import SUBSTRATE_RELATIONS

RENDER_SETTING = "NEXUS_SELF_EXTRACTION_RENDER"
ZERO_SETTING = "NEXUS_ASSOCIATIONS_AT_ZERO"
ASKED_SETTING = "NEXUS_ASKED_WORDS"
FLOOR_SETTING = "NEXUS_INJECTION_MIN_WEIGHT"
CLAIM, ASSOCIATION, OMIT = "claim", "association", "omit"
# Each setting's values, the default first (run/specs/CM.md, ruling 1; CM-2).
RENDERS = (OMIT, CLAIM, ASSOCIATION)
HIDE, SHOW = AT_ZERO_VALUES = ("hide", "show")
CAPPED, UNCAPPED = ASKED_VALUES = ("capped", "uncapped")
SELF_EXTRACTED_CLASS = "extraction"
ZERO = 0.005                    # what is worth less is printed as 0.00
UNDER_FLOOR, AT_ZERO, UNCONFIRMED = "under_floor", "at_zero", "unconfirmed"     # why a row is left out, in the order they are asked
MATCHES = "matches"             # what `withheld` counts: every live row that holds one of the words searched by (CONTRACTS)


def _choice(setting: str, values: tuple) -> tuple:
    """(the value in force, whether what was written was understood): the first where nothing is, or nothing known."""
    value = os.environ.get(setting, "").strip().lower()
    return (value, True) if value in values else (values[0], not value)


def _floor() -> tuple:
    raw = os.environ.get(FLOOR_SETTING, "")
    if not raw.strip():
        return 0.0, True
    try:
        value = float(raw.strip())
    except ValueError:
        return 0.0, False
    return (value, True) if math.isfinite(value) and 0.0 <= value <= 1.0 else (0.0, False)


def self_extraction_render() -> str:
    return _choice(RENDER_SETTING, RENDERS)[0]


def associations_in_force() -> dict:
    """The rules on associations that v1.4.0 did not have, by the name the record gives them: nothing at both rollbacks."""
    at_zero, asked = _choice(ZERO_SETTING, AT_ZERO_VALUES)[0], _choice(ASKED_SETTING, ASKED_VALUES)[0]
    return {**({AT_ZERO: at_zero} if at_zero == HIDE else {}), **({"asked_words": asked} if asked == CAPPED else {})}


def injection_min_weight() -> float:
    return _floor()[0]


def declaration() -> dict:
    """The four settings as they are read now, and whether each value was understood: for a status surface."""
    def said(setting: str, values: tuple) -> dict:
        in_force, understood = _choice(setting, values)
        return {"setting": setting, "in_force": in_force, "understood": understood, "values": list(values)}
    floor, floor_ok = _floor()
    return {"self_extraction": said(RENDER_SETTING, RENDERS),
            "associations_at_zero": said(ZERO_SETTING, AT_ZERO_VALUES),
            "asked_words": said(ASKED_SETTING, ASKED_VALUES),
            "min_weight": {"setting": FLOOR_SETTING, "in_force": floor, "understood": floor_ok,
                           "values": "a number from 0 to 1"}}


def own_answer(row) -> bool:
    """Whether a row is shown apart under `association` as a claim the model's own answer left in the store. One in an
    association's words stands among the associations there, whatever its source (CL-0)."""
    from backend.kb.tiered_store import classify
    return row.relation not in SUBSTRATE_RELATIONS and classify(row.source) == SELF_EXTRACTED_CLASS


@dataclass(frozen=True)
class Rule:
    """What the settings leave out of one retrieval, at one instant, and which rows have a turn at its places. What is known
    of each source is asked once and kept for the retrieval: a search asks of every row that holds a word."""
    omit: bool
    floor: float
    confirmed: frozenset                # the own-answer claims a person confirmed
    now: float
    at_zero: bool = False               # whether an association worth 0.00 is left out (CM-2)
    shared: tuple = ("co_activated",)   # the relations that hold at most a fifth of the places, together
    _sources: dict = field(default_factory=dict, compare=False, repr=False)

    def _source(self, source: str) -> tuple:
        from backend.kb.tiered_store import arrival_scale, classify, decay_rate_for_source
        if source not in self._sources:
            self._sources[source] = (decay_rate_for_source(source), arrival_scale(source), classify(source) == SELF_EXTRACTED_CLASS)
        return self._sources[source]

    def worth(self, row) -> float:
        """The row's prominence at this instant: `Triple.current_weight`, of a `Match` too."""
        from backend.kb.tiered_store import weight_now
        return weight_now(row.weight, row.last_fired, self._source(row.source)[0], self.now)

    def standing(self, row, adjustment: float = 0.0) -> float:
        """What the row is worth to ranking at this instant: `effective_prominence`."""
        from backend.kb.tiered_store import standing
        return standing(self.worth(row), self._source(row.source)[1], adjustment)

    def unconfirmed(self, row) -> bool:
        """Whether the row was read out of the model's own answer and no person has confirmed it: by where it is from, and one in
        an association's words too, which the prompt shows the model and an answer can repeat (CM-2). Learning writes under other
        sources."""
        return self._source(row.source)[2] and row.id not in self.confirmed

    def why(self, row) -> "str | None":
        """Why this row (a `Triple`, or a `Match`) is left out, or None."""
        if self.floor > 0.0 and self.worth(row) < self.floor:
            return UNDER_FLOOR
        if self.at_zero and row.relation in SUBSTRATE_RELATIONS and self.worth(row) < ZERO:
            return AT_ZERO
        return UNCONFIRMED if self.omit and self.unconfirmed(row) else None

    def has_a_turn(self, row) -> bool:
        """Whether a word that finds the row may give it a place by turn (`retriever.given_places`): what a person or an outside
        source stated, or a person confirmed. What learning writes and what the model answered before repeat the question's
        words, and are given what the turns leave."""
        return row.relation not in SUBSTRATE_RELATIONS and not self.unconfirmed(row)


def rule(store) -> "Rule | None":
    """The rule in force, or None where every setting gives what v1.4.0 gave: then nothing is read here."""
    omit, floor, associations = self_extraction_render() == OMIT, injection_min_weight(), associations_in_force()
    if not omit and floor <= 0.0 and not associations:
        return None
    from backend.learn import labels as ledger
    return Rule(omit, floor, frozenset(ledger.confirmed_answers(store.conn)), time.time(), at_zero=AT_ZERO in associations,
                shared=SUBSTRATE_RELATIONS if "asked_words" in associations else Rule.shared)


def withheld_by(rule: "Rule | None", counted: "dict | None") -> "dict | None":
    """The record's `withheld`: how many live rows that hold one of the words searched by each setting left out. None where
    every setting gives what v1.4.0 gave and nothing was asked, and where the question holds no word to search by (`counted` is
    None): nothing was looked at, and a zero would say that something was. Zeros where a setting in force leaves nothing out.
    `at_zero` is there while its rule is."""
    if counted is None or (rule is None and self_extraction_render() == CLAIM):
        return None
    asked = (UNDER_FLOOR, *((AT_ZERO,) if rule is not None and rule.at_zero else ()), UNCONFIRMED)
    return {reason: counted.get(reason, 0) for reason in asked}


def shown_apart(scored: list, store) -> frozenset:
    """The ids to show as unconfirmed: under `association`, the own-answer claims no person confirmed. No query is made
    otherwise."""
    if self_extraction_render() != ASSOCIATION:
        return frozenset()
    from backend.learn import labels as ledger
    own = [rt.triple.id for rt in scored if own_answer(rt.triple)]
    confirmed = ledger.confirmed_claims(store.conn, own)
    return frozenset(claim for claim in own if claim not in confirmed)


def context_keys(withheld, unconfirmed, up_to: "str | None" = None) -> dict:
    """What the lineage record's `context` block carries where a setting changes what v1.4.0 gave, and nothing where none
    does: so `derive_block` can rebuild the block, and a row given no slot is said, not silent. `associations` names the rules on
    associations that are in force. `withheld` is None where nothing was searched by, and `withheld_of` says what it counts: a
    record without it, from before 1.5.0, counted the candidates the search had kept (at most 80, and those of the two channels), over
    every level. `withheld_up_to` is the level that the count goes up to, where the store holds a claim marked above it: the record
    can come to stand above that level later, and the count does not."""
    render, floor, associations = self_extraction_render(), injection_min_weight(), associations_in_force()
    keys: dict = {}
    if render != CLAIM:
        keys["self_extraction"] = render
    if render == ASSOCIATION:
        keys["unconfirmed"] = sorted(unconfirmed)
    if associations:
        keys["associations"] = associations
    if floor > 0.0:
        keys["min_weight"] = floor
    if keys:
        keys["withheld"] = None if withheld is None else dict(withheld)
        keys["withheld_of"] = MATCHES
        if up_to is not None and withheld is not None:
            keys["withheld_up_to"] = up_to
    return keys
