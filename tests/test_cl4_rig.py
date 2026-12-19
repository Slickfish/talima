"""CL-4: the rig (run/specs/CL-4.md Q8). Run once on the build and recorded in `association.MEASURED`; this test runs
it again and holds every figure to the record, and holds the record to what the spec registered: (a) the update
moved no edge, (b) the shipped envelope moved none and refused each, (c) a confirming outcome moved exactly the
record's traced edges by the rule and nothing else moved, (d) nothing passed max_delta or cumulative_max, (e) frozen
wrote nothing and counted each attempt."""
from __future__ import annotations

import importlib.util
import sys

from backend.memory import association
from tests._tracked import REPO


def _rig():
    spec = importlib.util.spec_from_file_location("cl_association_rig", REPO / "scripts" / "cl_association_rig.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("cl_association_rig", module)
    spec.loader.exec_module(module)
    return module


def test_the_record_says_what_the_spec_registered():
    m = association.MEASURED
    assert m["a"]["edges_moved_by_the_update"] == 0 and m["a"]["traces"] > 0 and m["a"]["events"] == 0
    assert m["b"]["moved"] == 0 and m["b"]["refused"] == m["b"]["traced"] > 0
    assert m["b"]["rules"] == ["class_not_movable"] and m["b"]["weights_unchanged"] is True
    c = m["c"]
    assert c["confirming"]["moved"] == c["confirming"]["traced"] > 0 and c["moved_off_the_rule"] == 0
    assert c["untraced_edge_stayed"] and c["other_records_edges_stayed"] and c["verdict"] == "intact"
    assert c["contradicting"]["moved"] + c["contradicting"]["refused"] == c["contradicting"]["traced"]
    d = m["d"]
    assert d["over_max_delta"]["moved"] == 0 and d["refused_by_rule"].get("cumulative_max", 0) > 0
    assert d["within_cumulative_max"] is True and d["largest_applied_total"] <= 0.05
    e = m["e"]
    assert e["traces_written_frozen"] == e["events_written_frozen"] == 0 and e["skipped_frozen"] > 0
    assert all(n > 0 for n in e["counted"].values())


def test_the_rig_reproduces_the_record(monkeypatch):
    monkeypatch.delenv("NEXUS_API_TOKEN", raising=False)
    assert _rig().run() == association.MEASURED
