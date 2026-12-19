"""CL-0: the self-extraction loop and the slots at weight 0.00, measured on the rig (run/specs/CL-0.md, S1).

    python scripts/cl_loop_measure.py [--renders] [--json]

Runs the CL rig (tests/fixtures/cl_rig.py): a fixture store shaped like the two instance records the operator read
(their ids are in the private record, never in a file that ships), a stub model whose extraction returns what its
own answer states, and eight turns through
`POST /chat` on the real app, under each learning state. Everything is made in a temporary folder and nothing of
an instance is opened: the rig is not the instance (law 12), and its figures are the rig's.

It prints, per turn and in total: how many claims were injected; how many of the `extraction` class; how many were
written by an earlier turn of the same run (the loop); how many of those the later answer cited; how many slots
were filled at weight 0.00 (the record's `weight_at_injection`, the console's "prominence"), how many of those were
cited, and how many are on another subject that shares a word with the question.

`--renders` then runs the turns again under each value of the two injection settings (backend/kb/injection.py),
frozen, and prints beside the default what each changed: the rows injected, the slots at 0.00, the cited rows, the
rows withheld, and which turns' requests moved.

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

RENDER_SETTING, FLOOR_SETTING = "NEXUS_SELF_EXTRACTION_RENDER", "NEXUS_INJECTION_MIN_WEIGHT"
SETTINGS_PREFIX = "NEXUS_"
ZERO = 0.005                         # under this the console prints prominence 0.00
RENDERS = (("default", {}), ("association", {RENDER_SETTING: "association"}), ("omit", {RENDER_SETTING: "omit"}),
           ("floor 0.05", {FLOOR_SETTING: "0.05"}),
           ("omit and floor 0.05", {RENDER_SETTING: "omit", FLOOR_SETTING: "0.05"}))


def measure(state: str, settings: dict) -> dict:
    """The eight turns under one learning state and one pair of settings: per turn figures and their totals."""
    from tests.fixtures import cl_rig
    saved = {name: value for name, value in os.environ.items() if name.startswith(SETTINGS_PREFIX)}
    root = Path(tempfile.mkdtemp(prefix="cl-loop-"))
    try:
        for name in saved:                      # every setting at its default: the figures are the rig's, not a .env's
            del os.environ[name]
        os.environ.update(settings)
        os.environ["NEXUS_LEARNING"] = state
        os.environ["NEXUS_CALIBRATION_LOG"] = str(root / "calibration.jsonl")
        os.environ["NEXUS_API_TOKEN"] = "cl-loop-measure"
        other = cl_rig.OTHER_SUBJECTS

        def other_subject(row) -> bool:
            """A row on another subject that shares a word with a question (the rig says which)."""
            return row.subject.lower() in other
        turns, records = [], []
        with cl_rig.session(root) as live:
            for n, question in enumerate(cl_rig.QUESTIONS, 1):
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
            "zero": len(zero), "zero_cited": sum(r.cited for r in zero),
            "zero_other_subject": sum(other_subject(r) for r in zero),
            "other_subject": sum(other_subject(r) for r in turn.injected),
            "other_subject_cited": sum(r.cited for r in turn.injected if other_subject(r)),
            "top": (f"{turn.injected[0].evidence_class} {turn.injected[0].prominence:.2f}" if turn.injected else "-"),
            "shown_unconfirmed": len((record.context or {}).get("unconfirmed") or []),
            "withheld_unconfirmed": int(withheld.get("unconfirmed", 0)),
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
    return [f"  {name:20s} injected {t['injected']:2d}  weight 0.00 {t['zero']:2d}  cited {t['cited']:2d}  "
            f"shown unconfirmed {t['shown_unconfirmed']:2d}  withheld: unconfirmed {t['withheld_unconfirmed']:2d}, "
            f"under the floor {t['withheld_under_floor']:2d}  requests moved at turns {moved or 'none'}"]


def main() -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--renders", action="store_true", help="also run the turns under each injection setting")
    ap.add_argument("--json", action="store_true", help="print the figures as one JSON document after the lines")
    args = ap.parse_args()
    print("store: a temporary fixture made here (the CL rig); no instance is opened", flush=True)
    found = {"establish": [measure(state, {}) for state in ("live", "frozen")], "renders": []}
    for one in found["establish"]:
        for line in establish_lines(one):
            print(line)
    live, frozen = found["establish"]
    differ = [a["turn"] for a, b in zip(live["turns"], frozen["turns"]) if a["request_hash"] != b["request_hash"]]
    print(f"live against frozen: the requests differ at turns {differ or 'none'}")
    if args.renders:
        print("== the injection settings, learning frozen (each beside the default)")
        base = None
        for name, settings in RENDERS:
            one = measure("frozen", settings)
            base = base or one
            found["renders"].append({"name": name, **one})
            for line in render_lines(name, one, base):
                print(line)
        print("  the model is a stub: its answers are the same under every render")
    if args.json:
        print(json.dumps(found, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
