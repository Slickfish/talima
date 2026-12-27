"""CL-0, CM-2: the self-extraction loop and the slots at weight 0.00, measured on the rig, and what closes them.

    python scripts/cl_loop_measure.py [--renders] [--json]

Runs the CL rig (tests/fixtures/cl_rig.py): a fixture store shaped like the two instance records the operator read
(their ids are in the private record, never in a file that ships), a stub model whose extraction returns what its
own answer states, and eight turns through
`POST /chat` on the real app, under each learning state. Everything is made in a temporary folder and nothing of
an instance is opened: the rig is not the instance (law 12), and its figures are the rig's.

It prints, per turn and in total, as 1.4.0 gave them: how many claims were injected; how many of the `extraction` class; how many were
written by an earlier turn of the same run (the loop); how many of those the later answer cited; how many slots
were filled at weight 0.00 (the record's `weight_at_injection`, the console's "prominence"), how many of those were
cited, and how many are on another subject that shares a word with the question.

`--renders` then runs the turns again, frozen, under the injection settings (backend/kb/injection.py): as 1.4.0 had them,
as they ship, each of the three rules of 1.5.0 alone, and the other values; and beside 1.4.0 it prints what each changed:
the rows injected, the slots at 0.00, the cited rows, the share of the sources that are the instance's own (what it read
out of its answers, and what learning wrote), the rows withheld, which turns' requests moved, and how many rows that a
person or an outside source stated were given before and are not given, or no longer cited. The first two are then
run on a crowded store as well (tests/fixtures/cm_rig.py), which has associations and asked words where the rig has few.

Every setting is at its default for the measurement, whatever a `.env` holds, but the ones a run names: the
figures are the rig's. The model is a stub: its answers do not change with the block, so what a real model does
with a header that says "unconfirmed" is not measured here.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                    # noqa: E402
from scripts._env import load_env                                # noqa: E402

from backend.kb.injection import ASKED_SETTING, FLOOR_SETTING, RENDER_SETTING, ZERO_SETTING     # noqa: E402
from backend.kb.source_policy import SETTING as GATEWAY_SETTING                                   # noqa: E402

SETTINGS_PREFIX = "NEXUS_"
ZERO = 0.005                         # under this the console prints prominence 0.00
OWN = ("extraction", "consolidation", "procedural")        # the classes an instance writes itself
AS_OF_140 = {RENDER_SETTING: "claim", ZERO_SETTING: "show", ASKED_SETTING: "uncapped", GATEWAY_SETTING: "off"}
BEFORE, SHIPPED = ("as of 1.4.0", AS_OF_140), ("as it ships", {})
RENDERS = (BEFORE, SHIPPED,
           ("own answers out", {**AS_OF_140, RENDER_SETTING: "omit"}),
           ("no association at 0", {**AS_OF_140, ZERO_SETTING: "hide"}),
           ("asked words capped", {**AS_OF_140, ASKED_SETTING: "capped"}),
           ("association", {**AS_OF_140, RENDER_SETTING: "association"}),
           ("floor 0.05", {**AS_OF_140, FLOOR_SETTING: "0.05"}),
           ("omit and floor 0.05", {**AS_OF_140, RENDER_SETTING: "omit", FLOOR_SETTING: "0.05"}))


def measure(state: str, settings: dict, crowded: bool = False) -> dict:
    """The rig's turns under one learning state and one set of settings: per turn figures and their totals."""
    from tests.fixtures import cl_rig, cm_rig
    rig = cm_rig if crowded else cl_rig
    saved = {name: value for name, value in os.environ.items() if name.startswith(SETTINGS_PREFIX)}
    root = Path(tempfile.mkdtemp(prefix="cl-loop-"))
    try:
        for name in saved:                      # every setting at its default: the figures are the rig's, not a .env's
            del os.environ[name]
        os.environ.update(settings)
        os.environ["NEXUS_LEARNING"] = state
        os.environ["NEXUS_CALIBRATION_LOG"] = str(root / "calibration.jsonl")
        os.environ["NEXUS_API_TOKEN"] = "cl-loop-measure"
        other = () if crowded else cl_rig.OTHER_SUBJECTS

        def other_subject(row) -> bool:
            """A row on another subject that shares a word with a question (the rig says which)."""
            return row.subject.lower() in other
        turns, records = [], []
        with rig.session(root) as live:
            for n, question in enumerate(rig.QUESTIONS, 1):
                turn, lineage_id = cl_rig.turn(live, n, question)
                turns.append(turn)
                records.append(live.services.lineage.get(lineage_id))
    finally:
        for name in [name for name in os.environ if name.startswith(SETTINGS_PREFIX)]:
            del os.environ[name]
        os.environ.update(saved)
    rows = []
    for turn, record in zip(turns, records):
        zero = [r for r in turn.injected if r.prominence < ZERO]
        own = [r for r in turn.injected if r.from_this_run and r.source == "extraction"]
        withheld = (record.context or {}).get("withheld") or {}
        rows.append({
            "turn": turn.turn, "question": turn.question, "request_hash": turn.request_hash,
            "injected": len(turn.injected),
            "extraction": sum(r.evidence_class == "extraction" for r in turn.injected),
            "self_extracted": len(own), "self_extracted_cited": sum(r.cited for r in own),
            "cited": sum(r.cited for r in turn.injected),
            "own": sum(r.evidence_class in OWN for r in turn.injected),
            "stated": sorted([r.subject, r.relation, r.object, r.cited] for r in turn.injected if r.evidence_class not in OWN),
            "zero": len(zero), "zero_cited": sum(r.cited for r in zero),
            "zero_other_subject": sum(other_subject(r) for r in zero),
            "other_subject": sum(other_subject(r) for r in turn.injected),
            "other_subject_cited": sum(r.cited for r in turn.injected if other_subject(r)),
            "top": (f"{turn.injected[0].evidence_class} {turn.injected[0].prominence:.2f}" if turn.injected else "-"),
            "shown_unconfirmed": len((record.context or {}).get("unconfirmed") or []),
            "withheld_unconfirmed": int(withheld.get("unconfirmed", 0)),
            "withheld_at_zero": int(withheld.get("at_zero", 0)),
            "withheld_under_floor": int(withheld.get("under_floor", 0)),
        })
    totals = {key: sum(row[key] for row in rows) for key in rows[0]
              if isinstance(rows[0][key], int) and key != "turn"}
    return {"state": state, "settings": dict(settings), "turns": rows, "totals": totals}


def establish_lines(found: dict) -> list:
    out = [f"== learning {found['state']}"]
    for r in found["turns"]:
        out.append(f"  turn {r['turn']}: injected {r['injected']:2d}  extraction {r['extraction']:2d}  "
                   f"self-extracted {r['self_extracted']} (cited {r['self_extracted_cited']})  "
                   f"weight 0.00 {r['zero']:2d} (cited {r['zero_cited']}, other subject {r['zero_other_subject']})  "
                   f"cited {r['cited']}  top {r['top']}")
    t = found["totals"]
    share = (100.0 * t["zero"] / t["injected"]) if t["injected"] else 0.0
    out += [f"  total: injected {t['injected']}, of the extraction class {t['extraction']}; self-extracted "
            f"{t['self_extracted']}, cited {t['self_extracted_cited']} of them",
            f"  slots at weight 0.00: {t['zero']} of {t['injected']} ({share:.0f}%); cited {t['zero_cited']}; on "
            f"another subject {t['zero_other_subject']} (rows on another subject at any weight: "
            f"{t['other_subject']}, cited {t['other_subject_cited']})"]
    return out


def render_lines(name: str, found: dict, base: dict) -> list:
    t = found["totals"]
    moved = [r["turn"] for r, b in zip(found["turns"], base["turns"]) if r["request_hash"] != b["request_hash"]]
    given = lost(found, base)
    share = f"{t['own']:3d} ({100.0 * t['own'] / t['injected']:3.0f}%)" if t["injected"] else "  0       "
    return [f"  {name:20s} injected {t['injected']:3d}  weight 0.00 {t['zero']:2d}  cited {t['cited']:2d}  the instance's own {share}  "
            f"shown unconfirmed {t['shown_unconfirmed']:2d}  withheld: unconfirmed {t['withheld_unconfirmed']:3d}, at 0.00 "
            f"{t['withheld_at_zero']:2d}, under the floor {t['withheld_under_floor']:2d}  stated: {given['stated']} before, "
            f"{given['lost']} not given now, {given['uncited']} no longer cited  requests moved at turns {moved or 'none'}"]


def lost(found: dict, base: dict) -> dict:
    """Of what a person or an outside source stated and the base was given: how many rows this was not, and how many it was
    given and did not cite where the base did."""
    out = {"stated": 0, "lost": 0, "uncited": 0}
    for now, then in zip(found["turns"], base["turns"]):
        has = {tuple(row[:3]): row[3] for row in now["stated"]}
        for *row, cited in then["stated"]:
            out["stated"] += 1
            out["lost"] += tuple(row) not in has
            out["uncited"] += bool(cited and has.get(tuple(row)) is False)
    return out


def main() -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--renders", action="store_true", help="also run the turns under each injection setting, as shipped among them")
    ap.add_argument("--json", action="store_true", help="print the figures as one JSON document after the lines")
    args = ap.parse_args()
    print("store: a temporary fixture made here (the CL rig); no instance is opened", flush=True)
    found = {"establish": [measure(state, AS_OF_140) for state in ("live", "frozen")], "renders": [], "crowded": []}
    print(f"as 1.4.0 gave them ({', '.join(f'{name}={value}' for name, value in AS_OF_140.items())})")
    for one in found["establish"]:
        for line in establish_lines(one):
            print(line)
    live, frozen = found["establish"]
    differ = [a["turn"] for a, b in zip(live["turns"], frozen["turns"]) if a["request_hash"] != b["request_hash"]]
    print(f"live against frozen: the requests differ at turns {differ or 'none'}")
    if args.renders:
        for title, crowded, arms, kept in (("each beside 1.4.0", False, RENDERS, "renders"),
                                           ("on a crowded store", True, (BEFORE, SHIPPED), "crowded")):
            print(f"== the injection settings, learning frozen ({title})")
            base = None
            for name, settings in arms:
                one = measure("frozen", settings, crowded)
                base = base or one
                found[kept].append({"name": name, **one})
                for line in render_lines(name, one, base):
                    print(line)
        print("  the model is a stub: its answers are the same under every render")
    if args.json:
        print(json.dumps(found, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
