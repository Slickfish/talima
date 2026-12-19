"""CL-0 (run/specs/CL-0.md, G4): what may fill a slot of the prompt, and how a self-extracted claim is shown.

Two settings, each off at its default, and off is the base's bytes (run/specs/CL.md, rule 4):

  NEXUS_SELF_EXTRACTION_RENDER   claim | association | omit
      A claim of the `extraction` class is one the model's own answer left in the store. `claim` (the default)
      shows it as a claim, as before. `association` keeps its slot and shows it under its own header, as
      unconfirmed, unless its last label is `confirmed`: a person confirmed it, by claim or by a record that
      rested on it, and nobody has refuted it since. `omit` gives an unconfirmed one no slot.
  NEXUS_INJECTION_MIN_WEIGHT     a number from 0 to 1; default 0
      Above 0, a row whose weight at injection (the record's `weight_at_injection`, the console's "prominence")
      is under it fills no slot.

Both are applied to the ranked candidates BEFORE the slot cut, so the slots go to the rows that remain. Neither
changes the order, a weight or the citation test: a row shown as unconfirmed can still be marked cited, so under
`association` the answer's repetition still marks it; only `omit` and the floor take a row out of that loop.

Read at call time. A value that is not understood is the default, and `declaration()` says so (I-6).
"""
from __future__ import annotations

import math
import os

RENDER_SETTING = "NEXUS_SELF_EXTRACTION_RENDER"
FLOOR_SETTING = "NEXUS_INJECTION_MIN_WEIGHT"
CLAIM, ASSOCIATION, OMIT = "claim", "association", "omit"
RENDERS = (CLAIM, ASSOCIATION, OMIT)
SELF_EXTRACTED_CLASS = "extraction"


def _render() -> tuple:
    raw = os.environ.get(RENDER_SETTING, "")
    value = raw.strip().lower()
    return (value, True) if value in RENDERS else (CLAIM, not value)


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
    return _render()[0]


def injection_min_weight() -> float:
    return _floor()[0]


def declaration() -> dict:
    """The two settings as they are read now, and whether each value was understood: for a status surface."""
    render, render_ok = _render()
    floor, floor_ok = _floor()
    return {"self_extraction": {"setting": RENDER_SETTING, "in_force": render, "understood": render_ok,
                                "values": list(RENDERS)},
            "min_weight": {"setting": FLOOR_SETTING, "in_force": floor, "understood": floor_ok,
                           "values": "a number from 0 to 1"}}


def apply(scored: list, store) -> tuple:
    """(the ranked rows that may fill a slot, what was withheld by rule or None, the ids to show as unconfirmed).
    At both defaults: the list itself, None and nothing, and no query is made."""
    render, floor = self_extraction_render(), injection_min_weight()
    if render == CLAIM and floor <= 0.0:
        return scored, None, frozenset()
    from backend.kb.schema import SUBSTRATE_RELATIONS
    from backend.kb.tiered_store import classify
    withheld = {"under_floor": 0, "unconfirmed": 0}
    kept = scored
    if floor > 0.0:
        kept = [rt for rt in scored if rt.score >= floor]
        withheld["under_floor"] = len(scored) - len(kept)
    unconfirmed: frozenset = frozenset()
    if render != CLAIM:
        from backend.learn import labels as ledger
        own = [rt.triple.id for rt in kept if classify(rt.triple.source) == SELF_EXTRACTED_CLASS
               and rt.triple.relation not in SUBSTRATE_RELATIONS]
        confirmed = ledger.confirmed_claims(store.conn, own)
        unconfirmed = frozenset(claim for claim in own if claim not in confirmed)
        if render == OMIT:
            kept = [rt for rt in kept if rt.triple.id not in unconfirmed]
            withheld["unconfirmed"] = len(unconfirmed)
            unconfirmed = frozenset()
    return kept, withheld, unconfirmed


def context_keys(withheld, unconfirmed) -> dict:
    """What the lineage record's `context` block carries when a setting is not at its default, and nothing when
    both are: so `derive_block` can rebuild the block, and a row given no slot is said, not silent."""
    render, floor = self_extraction_render(), injection_min_weight()
    keys: dict = {}
    if render != CLAIM:
        keys["self_extraction"] = render
    if render == ASSOCIATION:
        keys["unconfirmed"] = sorted(unconfirmed)
    if floor > 0.0:
        keys["min_weight"] = floor
    if keys:
        keys["withheld"] = dict(withheld or {"under_floor": 0, "unconfirmed": 0})
    return keys
