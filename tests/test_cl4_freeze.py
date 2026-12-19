"""CL-4: the freeze (run/specs/CL-4.md Q6, S4). With the switch on, a live turn and a live outcome write CL-4's
three learning pairs; frozen, the same turn and outcome write none of them, and every attempt is counted under the
method that did not write. The pairs are traced by FZ-2's own machinery (`tests/_fz_trace.py`): (table, host, the
store method that issued the statement)."""
from __future__ import annotations

from collections import Counter

from tests._fz_trace import CL4_LEARNING_PAIRS, WriteTrace, classify
from tests.test_cl4_association import _outcome, _rig, _turn


def test_live_writes_the_three_pairs_and_frozen_writes_none(tmp_path, monkeypatch):
    from backend.learning import skipped_writes
    tr = WriteTrace()
    tr.__enter__()
    try:
        svc, client = _rig(tmp_path, monkeypatch, "on")
        first, _f = _turn(client)
        _outcome(client, first)
        live = Counter(tr.pairs())
        second, _f = _turn(client)                         # live: traces for the frozen outcome to find
        monkeypatch.setenv("NEXUS_LEARNING", "frozen")
        skips = dict(skipped_writes()["by_method"])
        before = Counter(tr.pairs())
        _turn(client)
        frozen_resp = _outcome(client, second).json()["association"]
        frozen = Counter(tr.pairs()) - before
    finally:
        tr.__exit__(None, None, None)
    print(f"\nCL-4 pairs live: {sorted((p, live[p]) for p in CL4_LEARNING_PAIRS)}")
    assert set(CL4_LEARNING_PAIRS) <= set(live), sorted(set(CL4_LEARNING_PAIRS) - set(live))
    assert not set(frozen) & set(CL4_LEARNING_PAIRS), sorted(set(frozen) & set(CL4_LEARNING_PAIRS))
    assert frozen_resp["skipped_frozen"] == frozen_resp["traced"] > 0
    after = skipped_writes()["by_method"]
    for method in ("AssociationStore.lay_traces", "AssociationStore.move"):
        assert after.get(method, 0) > skips.get(method, 0), method
    assert all(classify(p) == "learning" for p in CL4_LEARNING_PAIRS)


def test_off_the_turn_and_the_outcome_write_none_of_the_three(tmp_path, monkeypatch):
    tr = WriteTrace()
    tr.__enter__()
    try:
        svc, client = _rig(tmp_path, monkeypatch, "off")
        lineage_id, _f = _turn(client)
        _outcome(client, lineage_id)
    finally:
        tr.__exit__(None, None, None)
    assert not set(tr.pairs()) & set(CL4_LEARNING_PAIRS)
