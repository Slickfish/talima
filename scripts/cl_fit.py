"""CL-3: fit the two learned components on a store's confirmed labels, and write them to a file (run/specs/CL-3.md,
Q2 and Q3; run/specs/CL.md, rules 1, 2, 6).

    python scripts/cl_fit.py --db data/kb.db --out candidate.json [--seed 0] [--json]

THE STORE IS OPENED READ-ONLY AND NOTHING IS WRITTEN TO IT. A fit reads the training labels (the confirmed acts,
less the held-out ones), each labelled claim's stored weight, age and vector, and writes two artefacts to `--out`:
a projection over the claims' vectors (when enough labelled claims have one) and a usefulness scorer. An artefact
is numbers, ids and closed names: no claim's text is in it.

REFUSED, having written no file: a store that is not there; a ledger that does not verify (a claim row whose act
nobody confirmed); under 100 training labels. Printed first, after the store's line.

NOT CHECKED HERE: whether each act's row still recomputes (the governance verifier writes its tables on opening a
store, and this script opens one read-only). The install recomputes them, and refuses the artefact if one does not.

WHAT THE FILE IS FOR. Installing is a confirmed act on the running instance, and the only way an artefact enters
a store: `POST /governance/components/confirm` with `{version, artefact, artefact_hash, reason, confirmed: true}`,
the projection first and then the scorer. The instance grades the scorer on its held-out labels by the evaluation
harness and installs it only if it reads more than the margin over what is in force; this script reads no
held-out label and prints no such figure. Installed, it orders nothing until NEXUS_LEARNED_RANKING=on.

Exit: 0 the file was written; 2 refused.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                    # noqa: E402
from scripts._env import load_env                                # noqa: E402
from scripts._readonly import open_read_only, store_line         # noqa: E402


def document(candidate) -> dict:
    """What `--out` holds: the two artefacts, each with the hash an install must be given, and their labels."""
    from backend.learn import fit
    made = {"scorer": candidate.scorer, "projection": candidate.projection,
            "hashes": {"scorer": fit.artefact_hash(candidate.scorer),
                       "projection": None if candidate.projection is None
                       else fit.artefact_hash(candidate.projection)},
            "labels": {"count": candidate.labels.count, "digest": candidate.labels.digest,
                       "acts": len(candidate.labels.act_ids), "split_seed": candidate.labels.split_seed},
            "no_projection": candidate.no_projection}
    return made


def lines(doc: dict) -> list:
    out = [f"fitted on {doc['labels']['count']} training labels of {doc['labels']['acts']} acts "
           f"(digest {doc['labels']['digest'][:12]}); no held-out label was read"]
    if doc["projection"] is None:
        out.append(f"projection: none ({doc['no_projection']})")
    else:
        p = doc["projection"]
        out.append(f"projection {p['version']}: {p['k']} x {p['dim']}, fitted on {p['examples']} labelled claims "
                   f"that have a vector; sha256 {doc['hashes']['projection']}")
    s = doc["scorer"]
    out.append(f"scorer {s['version']}: {len(s['features'])} features ({', '.join(s['features'])}), fitted on "
               f"{s['examples']} labelled claims; sha256 {doc['hashes']['scorer']}")
    out.append("to install: POST /governance/components/confirm {version, artefact, artefact_hash, reason, "
               "confirmed: true}, the projection first; the instance grades the scorer on its held-out labels "
               "and installs it only if it reads over what is in force by more than the margin")
    return out


def main() -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True, help="the store's kb.db; opened read-only")
    ap.add_argument("--out", required=True, help="the file the two artefacts are written to")
    ap.add_argument("--seed", type=int, default=0, help="the fit's seed: the same labels and seed give the same bytes; "
                                                         "an install refuses any seed but 0 (not_the_ledger_fit)")
    ap.add_argument("--json", action="store_true", help="print the document after the lines")
    args = ap.parse_args()

    print(store_line(args.db), flush=True)                   # law 15: the store first
    if not Path(args.db).is_file():
        print(f"REFUSED: {args.db} is not a file")
        return 2
    out = Path(args.out)
    if out.exists():
        print(f"REFUSED: {out} exists; an artefact file is written once and never over another")
        return 2
    from backend.kb.recalibration import ComponentRefused
    from backend.learn import components
    from backend.store import as_database
    db = as_database(open_read_only(args.db))
    try:
        candidate = components.fit_candidate(db, seed=args.seed)
    except ComponentRefused as e:
        print(f"REFUSED: {e.rule}: {e.detail}")
        return 2
    finally:
        db.close()
    doc = document(candidate)
    out.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    for line in lines(doc):
        print(line)
    print(f"written: {out}")
    if args.json:
        print(json.dumps(doc, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
