"""UF — the base's request-hash pins, captured before any UF code (Amendment 15, run/specs/UF.md, binding rules: law 4).

WHAT IS HELD
    V1  The CL rig's eight turns (tests/fixtures/cl_rig.py), one by one through `POST /chat`, under learning `live` and
        `frozen`, by CL's own `capture()` (tests/test_cl_base_pins.py): the request hashes, each record's carried
        fields, the store's rows by source.
    V2  The same eight turns with the idle cycle run after each (`POST /kairos/cycle`), as an instance in use runs it:
        the request hashes and the store's rows by source. UF-3 changes what that cycle admits; a part that moves one
        of these says which and why, and under `frozen` none may move.
    Witnesses (each plants what its pin does not name, and asserts the pin fails): a line added to the system message
        moves every request hash; a cycle that writes one claim of its own moves V2.
    Captured by `capture()` below on the base (`tests/_uf_base_pins.json` names the commit), three times under
    PYTHONHASHSEED 0, 1 and 12345: the captures agreed.
WHAT IS NOT HELD
    That a record written before UF still verifies: tests/test_tb_golden.py (G2b), tests/test_w16_s7_old_records_verify.py
    and the LS literal hold that. A request the eight turns do not make. A promotion: eight turns leave every counter of the
    association graph under its threshold, so V2 holds what the cycle does short of one (the graph's decay, which the next
    request shows).
"""
from __future__ import annotations

import json

import pytest

from tests._tracked import REPO
from tests.fixtures import cl_rig
from tests.test_cl_base_pins import STATES, TOKEN
from tests.test_cl_base_pins import capture as chat_capture

PIN = REPO / "tests" / "_uf_base_pins.json"


def cycled_capture(root, monkeypatch, state: str) -> dict:
    """The eight turns, each followed by the idle cycle an instance runs."""
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(root / "calibration.jsonl"))
    monkeypatch.setenv("NEXUS_LEARNING", state)
    hashes = []
    with cl_rig.session(root) as live:
        for n, question in enumerate(cl_rig.QUESTIONS, 1):
            hashes.append(cl_rig.turn(live, n, question)[0].request_hash)
            cycle = live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer)
            assert cycle.status_code == 200 and not cycle.json().get("skipped"), cycle.text
    return {"request_hashes": hashes, "store_rows_by_source": cl_rig.store_shape(root)}


def capture(root, monkeypatch) -> dict:
    """The whole base capture, under each learning state."""
    states = {}
    for state in STATES:
        for kind in ("turns", "cycled"):
            (root / state / kind).mkdir(parents=True)
        states[state] = {"turns": chat_capture(root / state / "turns", monkeypatch, state),
                         "cycled": cycled_capture(root / state / "cycled", monkeypatch, state)}
    return states


def pin() -> dict:
    return json.loads(PIN.read_text(encoding="utf-8"))["states"]


@pytest.mark.memory_as_of("1.4.0")
@pytest.mark.parametrize("state", STATES)
def test_v1_the_eight_turns_give_the_base_capture(tmp_path, monkeypatch, state):
    """A pin of unchanged behaviour passes on the base by construction; its failures are the witnesses below."""
    want, got = pin()[state]["turns"], chat_capture(tmp_path, monkeypatch, state)
    assert len(want["request_hashes"]) == len(cl_rig.QUESTIONS) == len(set(want["request_hashes"])), "eight requests"
    assert got == want


@pytest.mark.memory_as_of("1.4.0")
@pytest.mark.parametrize("state", STATES)
def test_v2_the_eight_turns_with_the_idle_cycle_after_each_give_the_base_capture(tmp_path, monkeypatch, state):
    want, got = pin()[state]["cycled"], cycled_capture(tmp_path, monkeypatch, state)
    assert len(set(want["request_hashes"])) == len(cl_rig.QUESTIONS)
    assert got == want


@pytest.mark.memory_as_of("1.4.0")
def test_v1_witness_a_planted_system_line_moves_every_hash(tmp_path, monkeypatch):
    from backend.loop import agentic_loop
    monkeypatch.setattr(agentic_loop, "STABLE_SYSTEM_PREFIX",
                        agentic_loop.STABLE_SYSTEM_PREFIX + "\nA planted extra system line.")
    want, got = pin()["frozen"]["turns"], chat_capture(tmp_path, monkeypatch, "frozen")
    assert all(a != e for a, e in zip(got["request_hashes"], want["request_hashes"]))
    with pytest.raises(AssertionError):
        assert got == want


@pytest.mark.memory_as_of("1.4.0")
def test_v2_witness_a_cycle_that_writes_a_claim_of_its_own_moves_the_pin(tmp_path, monkeypatch):
    from backend.memory import kairos
    from backend.kb.tiered_store import Granularity
    real = kairos.KairosProcess._run_cycle_body

    async def planted(self, *args, **more):
        self.neocortex.store.add(subject="zone 2 training", relation="supports", object="planted recovery", weight=0.95, tier=0,
                       granularity=Granularity.TOPIC, source="wikidata")
        return await real(self, *args, **more)
    monkeypatch.setattr(kairos.KairosProcess, "_run_cycle_body", planted)
    want, got = pin()["frozen"]["cycled"], cycled_capture(tmp_path, monkeypatch, "frozen")
    assert got["request_hashes"][0] == want["request_hashes"][0], "the first turn comes before any cycle"
    assert got["store_rows_by_source"] != want["store_rows_by_source"]
    with pytest.raises(AssertionError):
        assert got == want
