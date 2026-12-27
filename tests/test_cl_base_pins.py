"""CL — the base's pins, captured before any CL code (Amendment 13; run/specs/CL.md, rule 4: each part ships
behind a setting whose off position is the request, the record and the store as before).

WHAT IS HELD
    P1  The request. The CL rig's eight turns (tests/fixtures/cl_rig.py), one by one through `POST /chat`, give the
        request hashes captured on the base, under each learning state: `live`, the code's default, and `frozen`,
        how an instance runs (law 12). No CL setting exists on the base; a part that adds one keeps these with it
        unset.
    P2  The record. The fields of each turn's lineage record that carry a value are the base's: a record written
        with no learned component installed is today's (rule 3).
    P3  The store. After the eight turns, its live rows by source are the base's: with every part off, nothing
        more is written.
    Witnesses (each plants what its pin does not name, and asserts the pin fails): a line added to the system
        message moves every request hash; the zero-weight rows left out of retrieval move the hashes of exactly
        the turns that inject one; a record that carries one field more is named by P2; a turn that writes one row
        more is named by P3.
    Captured by `capture()` below, the function the pins run, on the base (`tests/_cl_base_pins.json` names the
    commit), three times under PYTHONHASHSEED 0, 1 and 12345: the captures agreed.
WHAT IS NOT HELD
    A request shape the eight turns do not make (a search, an image, a model override), or a store larger than a
    few dozen rows. The record's hash itself: it covers the turn's time and id. The instance: the rig is not one.
"""
from __future__ import annotations

import json

import pytest

from tests._tracked import REPO
from tests.fixtures import cl_rig

PIN = REPO / "tests" / "_cl_base_pins.json"
STATES = ("live", "frozen")
TOKEN = "cl-base-pins-token"


def capture(root, monkeypatch, state: str) -> dict:
    """One learning state's capture: the eight turns' request hashes, each record's carried fields, the store's rows
    by source, and which turns injected a zero-weight row."""
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(root / "calibration.jsonl"))
    monkeypatch.setenv("NEXUS_LEARNING", state)
    turns = cl_rig.run(root)
    return {"request_hashes": [t.request_hash for t in turns],
            "record_fields": [list(t.record_fields) for t in turns],
            "store_rows_by_source": cl_rig.store_shape(root),
            "turns_injecting_a_zero_weight_row": [t.turn for t in turns if t.zero_prominence]}


def pin() -> dict:
    return json.loads(PIN.read_text(encoding="utf-8"))


@pytest.mark.memory_as_of("1.4.0")
@pytest.mark.parametrize("state", STATES)
def test_p1_p2_p3_the_eight_turns_give_the_base_capture(tmp_path, monkeypatch, state):
    """The literals were captured on the base by this function, before any CL code. A pin of unchanged behaviour
    passes on the base by construction; its failures are the witnesses below."""
    want, got = pin()["states"][state], capture(tmp_path, monkeypatch, state)
    for n, (a, e) in enumerate(zip(got["request_hashes"], want["request_hashes"]), 1):
        print(f"P1 {state} turn {n}: {a} {'==' if a == e else '!='} {e}")
    assert len(want["request_hashes"]) == len(cl_rig.QUESTIONS) == len(set(want["request_hashes"])), "eight requests"
    assert got["request_hashes"] == want["request_hashes"]
    assert got["record_fields"] == want["record_fields"]
    assert got["store_rows_by_source"] == want["store_rows_by_source"]
    assert want["turns_injecting_a_zero_weight_row"], "non-vacuity: the rig's store fills slots at weight 0.00"


def test_p1_the_two_learning_states_are_two_captures():
    """Frozen is not live with a flag: reinforcement by citation is stopped, so later requests differ."""
    states = pin()["states"]
    assert states["live"]["request_hashes"] != states["frozen"]["request_hashes"]
    assert states["live"]["request_hashes"][0] == states["frozen"]["request_hashes"][0], "the first turn is the same"


@pytest.mark.memory_as_of("1.4.0")
def test_p1_witness_a_planted_system_line_moves_every_hash(tmp_path, monkeypatch):
    from backend.loop import agentic_loop
    monkeypatch.setattr(agentic_loop, "STABLE_SYSTEM_PREFIX",
                        agentic_loop.STABLE_SYSTEM_PREFIX + "\nA planted extra system line.")
    want = pin()["states"]["live"]["request_hashes"]
    got = capture(tmp_path, monkeypatch, "live")["request_hashes"]
    assert [n for n, (a, e) in enumerate(zip(got, want), 1) if a != e] == list(range(1, len(want) + 1))
    with pytest.raises(AssertionError):
        assert got == want


@pytest.mark.memory_as_of("1.4.0")
def test_p1_witness_the_zero_weight_rows_left_out_moves_the_turns_that_inject_one(tmp_path, monkeypatch):
    """What CL-0 measures and may change: a slot filled at weight 0.00. With such rows left out of retrieval the
    pin fails on the turns that injected one, so the pin reads what is injected, not only the prefix."""
    from backend.kb.retriever import TripleRetriever
    real = TripleRetriever.retrieve

    def without_zero_weight(self, *args, **kwargs):
        return [hit for hit in real(self, *args, **kwargs) if hit.score >= 0.005]
    monkeypatch.setattr(TripleRetriever, "retrieve", without_zero_weight)
    want = pin()["states"]["frozen"]
    got = capture(tmp_path, monkeypatch, "frozen")["request_hashes"]
    moved = [n for n, (a, e) in enumerate(zip(got, want["request_hashes"]), 1) if a != e]
    print(f"\nP1 witness: leaving the zero-weight rows out moved turns {moved}")
    assert moved and set(want["turns_injecting_a_zero_weight_row"]) <= set(moved), (moved, want)
    with pytest.raises(AssertionError):
        assert got == want["request_hashes"]


@pytest.mark.memory_as_of("1.4.0")
def test_p2_witness_a_record_that_carries_one_field_more_is_named(tmp_path, monkeypatch):
    """A learned component's version on the record, as rule 3 will add it, written with nothing installed."""
    from backend.memory import lineage
    real_get = lineage.LineageStore.get

    def get_with_the_planted_field(self, lineage_id):
        record = real_get(self, lineage_id)
        object.__setattr__(record, "record_scope", "planted")       # a field the console's records leave empty
        return record
    monkeypatch.setattr(lineage.LineageStore, "get", get_with_the_planted_field)
    want, got = pin()["states"]["live"], capture(tmp_path, monkeypatch, "live")
    assert got["request_hashes"] == want["request_hashes"], "the request is the base's: only the record moved"
    with pytest.raises(AssertionError):
        assert got["record_fields"] == want["record_fields"]
    assert all("record_scope" in fields for fields in got["record_fields"])


def test_p3_witness_a_turn_that_writes_one_row_more_is_named(tmp_path, monkeypatch):
    """A write the base does not make: one more row, from a source the rig does not use, after the turns."""
    want, got = pin()["states"]["live"], capture(tmp_path, monkeypatch, "live")
    assert got["store_rows_by_source"] == want["store_rows_by_source"], "non-vacuity: the run itself is the base's"
    from backend.kb.granularity import Granularity
    from backend.kb.tiered_store import TripleStore
    store = TripleStore(tmp_path / "kb.db")
    store.add(subject="planted subject", relation="improves", object="planted object", weight=0.5, tier=2,
              granularity=Granularity.TOPIC, source="offline_fixture")
    store.close()
    with pytest.raises(AssertionError):
        assert cl_rig.store_shape(tmp_path) == want["store_rows_by_source"]
