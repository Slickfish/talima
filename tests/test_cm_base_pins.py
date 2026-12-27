"""CM: the base's request-hash pins, captured before any CM code (Amendment 16, run/specs/CM.md, binding rules: law 4).

WHAT IS HELD
    P1  The crowded store's six turns (tests/fixtures/cm_rig.py), one by one through `POST /chat`, with every setting this
        track touches at its v1.4.0 value (`cm_rig.V140`), in four positions: learning `frozen`; learning `live`; the
        `association` render, which goes on working; and the semantic and trail channels on. Per turn the request's hash
        and what it was given, by kind of row; and the store's rows by source.
    P2  The pin holds what it is for. The two crowded questions are given the model's own earlier answers and neither of the
        two better rows (B-60), unless the semantic channel is on, which finds each; two associations worth 0.00 hold
        places, and more asked-again words than the associations' cap allows; each channel, alone, gives a row that the
        words do not find; and the searched question's request carries what the search found.
    P3  The searched question asked as 1.5.0's console asks it, which names its words (CM-6), gives the base's request.
    Witnesses (each plants what the pins do not name, and asserts that they fail): a line added to the system message moves
        every hash; and each setting, away from its v1.4.0 value, moves the turns it is about and no other. (Under a floor
        the crowds' turns were not among them until CM-1, whose cut no longer goes by the weight as it was stored.)
    Captured by `capture()` below on the base (`tests/_cm_base_pins.json` names the commit), three times under
    PYTHONHASHSEED 0, 1 and 12345: the captures agreed.
WHAT IS NOT HELD
    The bytes of `omit`, of a floor, or of the gateway switched on: this track changes what the first two find, and v1.4.0's
    bytes for the third are W5's pins. That a record written before CM still verifies: tests/test_tb_golden.py and
    tests/test_w16_s7_old_records_verify.py. A turn over MCP: tests/test_mcp2_build.py.
"""
from __future__ import annotations

import json

import pytest

from tests._tracked import REPO
from tests.fixtures import cl_rig, cm_rig

PIN = REPO / "tests" / "_cm_base_pins.json"
TOKEN = "cm-base-pin-token"
POSITIONS = {
    "frozen": {"NEXUS_LEARNING": "frozen"},
    "live": {"NEXUS_LEARNING": "live"},
    "association": {"NEXUS_LEARNING": "frozen", "NEXUS_SELF_EXTRACTION_RENDER": "association"},
    "channels": {"NEXUS_LEARNING": "frozen"},
}


def capture(root, monkeypatch, position: str, names_the_words: bool = False, **other) -> dict:
    """One position's six turns. `other` is a setting to move away from v1.4.0's value: the witnesses' part."""
    for name, value in {**cm_rig.V140, "NEXUS_API_TOKEN": TOKEN, "NEXUS_CALIBRATION_LOG": str(root / "calibration.jsonl"),
                        **POSITIONS[position], **other}.items():
        monkeypatch.setenv(name, value)
    asked = cm_rig.answered_search(monkeypatch)
    with cm_rig.session(root) as live:
        if position == "channels":
            cm_rig.switch_channels_on(live, monkeypatch)
        turns = [cm_rig.turn(live, n, question, names_the_words=names_the_words)[0] for n, question in enumerate(cm_rig.QUESTIONS, 1)]
    assert asked == [cm_rig.LATEST], "one search, and the words the person confirmed"
    return {"request_hashes": [t.request_hash for t in turns], "given": [cm_rig.given(t) for t in turns],
            "store_rows_by_source": cl_rig.store_shape(root)}


def pin() -> dict:
    return json.loads(PIN.read_text(encoding="utf-8"))["positions"]


@pytest.mark.parametrize("position", POSITIONS)
def test_p1_the_six_turns_give_the_base_capture(tmp_path, monkeypatch, position):
    """A pin of unchanged behaviour passes on the base by construction; its failures are the witnesses below."""
    want, got = pin()[position], capture(tmp_path, monkeypatch, position)
    assert len(set(want["request_hashes"])) == len(cm_rig.QUESTIONS), "six requests, no two alike"
    assert got == want


@pytest.mark.parametrize("gateway", ["off", "on"])
def test_p3_a_search_for_the_questions_own_words_is_the_bases_however_it_is_asked_for(tmp_path, monkeypatch, gateway):
    """1.4.0's console confirmed the question and asked it again. 1.5.0's names the words to search for on every search, and where
    nobody changed them the request is the same. With the gateway on, the two ways are held to each other."""
    (tmp_path / "named").mkdir()
    (tmp_path / "asked").mkdir()
    got = capture(tmp_path / "named", monkeypatch, "frozen", names_the_words=True, NEXUS_REFERENCE_GATEWAY=gateway)
    assert got == (pin()["frozen"] if gateway == "off" else capture(tmp_path / "asked", monkeypatch, "frozen", NEXUS_REFERENCE_GATEWAY=gateway))


def test_p2_the_pin_holds_the_crowds_and_the_worthless_places():
    at = {question: n for n, question in enumerate(cm_rig.QUESTIONS[:5])}
    for position in POSITIONS:
        given = pin()[position]["given"]
        crowded = [given[at[question]] for question in (cm_rig.KESTREL, cm_rig.HARBOUR)]
        if position == "channels":      # the index is asked for more than the words found, and it finds the better row
            assert [(c["extraction"], c.get("external", 0) + c.get("asserted", 0)) for c in crowded] == [(19, 1)] * 2
        else:
            assert [c.get("extraction") for c in crowded] == [20, 20], "every place is the model's own earlier answers'"
        assert given[at[cm_rig.CAFFEINE]]["associations at 0.00"] == 2, "two places held by rows worth nothing"
        assert given[at[cm_rig.CAFFEINE]]["recurring_query_term"] == 7 > 20 // 5, "over the associations' cap"


@pytest.mark.parametrize("slots, row", [
    ({"semantic": 0, "trail": 0}, None),
    ({"semantic": 5, "trail": 0}, ("qtc interval", "shortened_by", "exercise")),
    ({"semantic": 0, "trail": 5}, ("beetroot", "raises", "nitric oxide")),
])
def test_p2_each_channel_gives_a_row_that_the_words_do_not_find(tmp_path, monkeypatch, slots, row):
    for name, value in {**cm_rig.V140, "NEXUS_API_TOKEN": TOKEN, "NEXUS_LEARNING": "frozen"}.items():
        monkeypatch.setenv(name, value)
    with cm_rig.session(tmp_path) as live:
        cm_rig.switch_channels_on(live, monkeypatch, **slots)
        turned = cm_rig.turn(live, 1, cm_rig.HEART)[0]
    told = {(r.subject, r.relation, r.object) for r in turned.injected}
    assert ("beetroot", "improves", "endurance") in told
    assert row in told if row else len(told) == 1, told


def test_p2_the_searched_question_carries_what_the_search_found(tmp_path, monkeypatch):
    """The web's part is in the request's own words, which a hash does not show."""
    for name, value in {**cm_rig.V140, "NEXUS_API_TOKEN": TOKEN, "NEXUS_LEARNING": "frozen"}.items():
        monkeypatch.setenv(name, value)
    cm_rig.answered_search(monkeypatch)
    stub = cm_rig.Stub()
    with cm_rig.session(tmp_path, stub=stub) as live:
        cm_rig.turn(live, 1, cm_rig.LATEST)
        cm_rig.turn(live, 2, cm_rig.KESTREL)
    searched, unsearched = (request[0]["content"] for request in stub.requests)
    assert cm_rig.RESULTS[0]["content"] in searched and cm_rig.RESULTS[0]["content"] not in unsearched


def test_p1_witness_a_planted_system_line_moves_every_hash(tmp_path, monkeypatch):
    from backend.loop import agentic_loop
    monkeypatch.setattr(agentic_loop, "STABLE_SYSTEM_PREFIX",
                        agentic_loop.STABLE_SYSTEM_PREFIX + "\nA planted extra system line.")
    want, got = pin()["frozen"], capture(tmp_path, monkeypatch, "frozen")
    assert all(a != e for a, e in zip(got["request_hashes"], want["request_hashes"]))
    with pytest.raises(AssertionError):
        assert got == want


@pytest.mark.parametrize("setting, value, moved", [
    ("NEXUS_SELF_EXTRACTION_RENDER", "omit", {1, 2, 3, 5, 6}),
    ("NEXUS_INJECTION_MIN_WEIGHT", "0.01", {1, 2, 3, 5, 6}),      # on the base 3 and 5: CM-1's cut goes by what a row is worth now
    ("NEXUS_REFERENCE_GATEWAY", "on", {1, 2, 3, 4, 5, 6}),
    ("NEXUS_ASSOCIATIONS_AT_ZERO", "hide", {1, 2, 3, 5, 6}),       # CM-2: with any rule in force the search is CM-1's
    ("NEXUS_ASKED_WORDS", "capped", {1, 2, 3, 5, 6}),
])
def test_p1_witness_each_setting_away_from_its_value_moves_the_pin(tmp_path, monkeypatch, setting, value, moved):
    """Were a setting read nowhere on this store, the pin would hold whatever became of it. The turns are those the setting
    is about: the first of them, whatever the history then carries."""
    want, got = pin()["frozen"], capture(tmp_path, monkeypatch, "frozen", **{setting: value})
    changed = {n for n, (a, e) in enumerate(zip(got["request_hashes"], want["request_hashes"]), 1) if a != e}
    assert changed == moved, (changed, got["given"])
