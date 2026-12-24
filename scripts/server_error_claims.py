#!/usr/bin/env python3
"""How many of a store's claims were read out of an error of the model's server. It counts, and changes nothing.

    python scripts/server_error_claims.py --db data/kb.db [--json]

Until 1.3.0 an error of Ollama's (a model that is not there, a server that failed) was taken for the answer, and its
text was read for claims like any answer's. Nothing is read out of one now, unless `NEXUS_REPLY_SEPARATION=off` brings
the old reply back; but a claim made before is still in the store, and a question that shares its words can still
bring it into a prompt.

A RECORD IS KNOWN BY ITS HASH. It keeps the hash of the reply, and the text NEXUS made of such an error has been the
same since May 2026: it depends on the model's name, which the record holds, and on the status. That text is made for
every status from 400 to 599 and its hash compared with the record's, so a match is that text and not a guess. Only
Ollama's errors were taken for answers: an error status of LM Studio, OpenAI or Anthropic ended the turn with no
record, and an error inside a stream that had begun was dropped.

A CLAIM IS KNOWN BY ITS TURN. For each work unit the store links a claim to the first turn that gave it
(`triple_work_unit`). A claim is counted when every link it has leads to such a record. One that an ordinary turn of
another work unit gave too is not counted; one that an ordinary turn of the same unit gave later is, because only the
first is linked (questions asked with no work unit share one). A claim older than the links is looked for by the
error's own words, and listed apart, because words prove less than a hash.

NOT COUNTED: a claim older than the links that the extraction model put in other words; the associations
(`co_activated`) and the edges of the graph that such a turn made.

The store is a SQLite file, opened read-only (scripts/_readonly.py). Exit: 0 printed; 2 nothing was counted, and why is
said: there is no such file, it is no store, it is so old that it lacks a column read here, or another process holds it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                                      # noqa: E402
from scripts._env import load_env                                                  # noqa: E402
from scripts._readonly import ReadOnlyRefused, column_names, open_read_only, store_line, table_exists  # noqa: E402

STATUSES = range(400, 600)
WORDS = ("not found in ollama", "ollama pull", "ollama error")       # the error's own, as an extraction can repeat them
TEXT_MAX = 160


def reply_of(status: int, model: str) -> str:
    """What was taken for the answer: `backend/providers/ollama.py`'s text of an error status, as before 1.3.0."""
    error = (f"Model not found in Ollama: '{model}'. Fix: ollama pull {model}" if status == 404
             else f"Ollama error {status} for model '{model}'")
    return json.dumps({"event": "done", "error": error, "full_response": error})


def opened(path):
    return open_read_only(path)


def error_records(conn) -> tuple:
    """(how many records there are, the ones whose reply was such an error). A record with no work unit is older than
    the links: both came with the same change, and every turn asked here has had one since."""
    known, errors, n = {}, [], 0
    unit = "work_unit_id" if "work_unit_id" in column_names(conn, "lineage_records") else "NULL"
    for row in conn.execute(f"SELECT lineage_id, ts, model_id, response_hash, {unit} AS unit FROM lineage_records ORDER BY ts, lineage_id"):
        n, model = n + 1, row["model_id"]
        if model not in known:
            known[model] = {hashlib.sha256(reply_of(s, model).encode("utf-8")).hexdigest(): s for s in STATUSES}
        if row["response_hash"] in known[model]:
            errors.append({"record": row["lineage_id"], "at": row["ts"], "model": model,
                           "status": known[model][row["response_hash"]], "older": row["unit"] is None})
    return n, errors


def in_an_errors_words(row) -> bool:
    """Whether a claim read out of an answer holds the error's words, wherever they stand across its three fields."""
    said = " ".join(f"{row['subject']} {row['relation']} {row['object']}".replace("_", " ").lower().split())
    return row["source"] == "extraction" and any(words in said for words in WORDS)


def found(conn) -> dict:
    """The records whose reply was an error, the claims read out of them, and the claims in an error's words that no
    turn is on record for."""
    from backend.memory.lineage import sealed_cited_belief_ids
    n, errors = error_records(conn)
    of_an_error, links, given = {e["record"] for e in errors}, defaultdict(set), None
    if table_exists(conn, "triple_work_unit"):
        for row in conn.execute("SELECT triple_id, lineage_id FROM triple_work_unit"):
            links[row["triple_id"]].add(row["lineage_id"])
    if table_exists(conn, "lineage_injections"):
        given = {row["belief_id"]: row["n"] for row in
                 conn.execute("SELECT belief_id, COUNT(*) AS n FROM lineage_injections GROUP BY belief_id")}
    left, _counts = sealed_cited_belief_ids(conn)            # used, or left unsaid: a record older than the flag
    claims, by_words = [], []
    for row in conn.execute("SELECT id, subject, relation, object, source, archived, created_at FROM triples ORDER BY id"):
        if links.get(row["id"]):
            kind = claims if links[row["id"]] <= of_an_error else None
        else:
            kind = by_words if in_an_errors_words(row) else None
        if kind is not None:
            kind.append({"claim": row["id"], "text": f"{row['subject']} | {row['relation']} | {row['object']}",
                         "live": not row["archived"], "made": row["created_at"],
                         "given_in": None if given is None else given.get(row["id"], 0), "left": row["id"] in left})
    return {"records_read": n, "records": errors, "claims": claims, "by_words": by_words,
            "older_records": sum(e["older"] for e in errors)}


def day(at: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(at))


def plain(text: str) -> str:
    """The text in quotes, cut where it is long, each character that Python does not call printable as its code."""
    shown = "".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii") for c in text[:TEXT_MAX])
    return f'"{shown}"' + (f" (the first {TEXT_MAX} of {len(text)} characters)" if len(text) > TEXT_MAX else "")


def listed(rows: list) -> list:
    return [f"  #{r['claim']}  {plain(r['text'])}  {'live' if r['live'] else 'archived'}, made {day(r['made'])}, "
            + ("in how many turns it was given as a source is not known" if r["given_in"] is None
               else f"given as a source in {r['given_in']} turn(s)")
            + (", and a sealed record says that it was used, or leaves it unsaid" if r["left"] else "") for r in rows]


def lines(was: dict) -> list:
    records, absent = was["records"], sum(r["status"] == 404 for r in was["records"])
    out = [f"records whose reply was an error of Ollama's: {len(records)} of {was['records_read']}"
           + (f" (a model that was not there {absent}, another status {len(records) - absent}; {day(records[0]['at'])} "
              f"to {day(records[-1]['at'])}, UTC); {was['older_records']} of them older than the links from a claim to its "
              f"turn" if records else "")]
    for rows, what in ((was["claims"], "claims linked to them"),
                       (was["by_words"], "claims in such an error's words, with no turn on record")):
        live = sum(r["live"] for r in rows)
        out += [f"{what}: {live} live, {len(rows) - live} archived"] + listed(rows)
    held = sum(r["live"] and r["left"] for r in was["claims"] + was["by_words"])
    return out + [f"live ones that an archival pass would leave, because a sealed record says they were used or leaves it unsaid: {held}",
                  "nothing was changed: this script reads the store and has no option that writes"]


def main() -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True, help="the instance's kb.db; opened read-only")
    ap.add_argument("--json", action="store_true", help="print the same as one JSON document after the lines")
    args = ap.parse_args()

    print(store_line(args.db), flush=True)                                          # law 15: the store first
    conn = None
    try:
        conn = opened(args.db)
        if not table_exists(conn, "lineage_records") or not table_exists(conn, "triples"):
            print("REFUSED: this file holds no `lineage_records` table, or no `triples`: it is not a store with records")
            return 2
        was = found(conn)
    except ReadOnlyRefused as refused:                                              # a database's URL, its secrets left out
        print(f"REFUSED: {refused}")
        return 2
    except sqlite3.DatabaseError as failed:
        print(f"REFUSED: {failed}" if Path(args.db).is_file() else f"REFUSED: {args.db} is not a file")
        if "no such column" in str(failed):
            print("an older version left this store as it is: start this one on it once, which brings it up to date, and count again")
        return 2
    finally:
        if conn is not None:
            conn.close()
    print("\n".join(lines(was)))
    if args.json:
        print(json.dumps(was, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
