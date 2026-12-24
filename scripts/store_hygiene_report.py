"""UF-4 — what a store holds that it should not, in classes read from the record, and what the script cannot tell. Read-only.

    python scripts/store_hygiene_report.py --db data/kb.db [--json]

Three classes of live row, each known by the record and never by how its text looks:

  1  read out of an error of the model's server: every turn the store links the claim to holds the hash of such an error's
     text as its reply (scripts/server_error_claims.py, which also prints their words)
  2  known only from this instance's own answers: read out of them, where no row from a person or from outside has the same
     words and no confirmed act stands behind it. What was said in a question is not looked at
  3  associations: rows that say two terms kept company, which a turn is given beside its claims

For each it says how many there are, how many turns were given one, how many a sealed record says were used, or leaves it
unsaid (the two archival scripts leave those, I-4), and what it cannot tell. A class it can tell a part of only is "at least";
one it can tell nothing of is "cannot be told", and never a zero. Then it says what scripts/archive_pregate.py would do, by
running that script's own plan. Nothing here says that a row is false, or that it should go: that is a person's to say, one
act at a time (Law 3).

THE CLAUSES. The store's path is the first line; it is opened read-only (scripts/_readonly.py) and nothing is written. The
counts are over every level, and no claim's words are printed. Exit 0 with a report; 2 when it could not be read, with why.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio, to_whoever_reads                    # noqa: E402
from scripts._env import load_env                                                  # noqa: E402
from scripts._readonly import _redact_text, is_url, open_read_only, store_exists, store_line  # noqa: E402

ERROR, OWN_WORD, ASSOCIATION = "server_error", "own_word", "association"
READ_FROM_ANSWERS = "extraction"                 # the source of a claim read out of an answer, and of nothing else
AT_ONCE, NONE = 500, frozenset()
NAMES = {ERROR: "READ OUT OF AN ERROR OF THE MODEL'S SERVER", OWN_WORD: "KNOWN ONLY FROM THIS INSTANCE'S OWN ANSWERS",
         ASSOCIATION: "ASSOCIATIONS, GIVEN BESIDE CLAIMS"}
KNOWN = {
    ERROR: "every turn the store links it to holds the hash of an error's text as its reply",
    OWN_WORD: "it was read out of an answer, no row from a person or from outside has the same words, and no confirmed act stands behind it",
    ASSOCIATION: "its relation, which says that two terms kept company and claims nothing",
}


def _words(row) -> tuple:
    """A claim's three terms, whatever their case or spacing: what a person typed and a model wrote are one claim."""
    return tuple(" ".join(str(row[part]).replace("_", " ").casefold().split()) for part in ("subject", "relation", "object"))


def _by(rows) -> dict:
    out = defaultdict(set)
    for r in rows:
        out[r["a"]].add(r["b"])
    return dict(out)                                             # no longer one that a lookup adds to


def report(conn) -> dict:
    from backend.kb.schema import SUBSTRATE_RELATIONS
    from backend.kb.tiered_store import SOURCE_CLASS
    from backend.learn.labels import confirmed_claims
    from backend.memory.lineage import TOMBSTONE_MARK, sealed_cited_belief_ids
    from backend.traces import FROM_OUTSIDE, OWN_MAKING
    from scripts.archive_pregate import plan
    from scripts.server_error_claims import found
    live, class_of, said_outside = {}, {}, set()
    for r in conn.execute("SELECT id, subject, relation, object, source, archived FROM triples ORDER BY id").fetchall():
        class_of[r["id"]] = SOURCE_CLASS.get(r["source"])
        if class_of[r["id"]] in FROM_OUTSIDE:                    # archived or not: somebody said it
            said_outside.add(_words(r))
        if not r["archived"]:
            live[r["id"]] = r
    linked, indexed = conn.has_table("triple_work_unit"), conn.has_table("lineage_injections")
    turns_of = _by(conn.execute("SELECT triple_id AS a, lineage_id AS b FROM triple_work_unit WHERE lineage_id IS NOT NULL").fetchall()) if linked else {}
    injected = conn.execute("SELECT belief_id AS a, lineage_id AS b FROM lineage_injections").fetchall() if indexed else []
    given_in, shown = _by(injected), _by([{"a": r["b"], "b": r["a"]} for r in injected])
    marks = conn.execute("SELECT lineage_id, response_hash = ? AS disposed FROM lineage_records", (TOMBSTONE_MARK,)).fetchall()
    recorded, disposed = {r["lineage_id"] for r in marks}, {r["lineage_id"] for r in marks if r["disposed"]}

    read_out = [i for i, r in live.items() if r["source"] == READ_FROM_ANSWERS and r["relation"] not in SUBSTRATE_RELATIONS]
    confirmed = {c for at in range(0, len(read_out), AT_ONCE) for c in confirmed_claims(conn, read_out[at:at + AT_ONCE])}
    errors = found(conn)
    failed = {e["record"] for e in errors["records"]}
    ids = {
        ERROR: sorted(c["claim"] for c in errors["claims"] if c["live"]),
        OWN_WORD: [i for i in read_out if i not in confirmed and _words(live[i]) not in said_outside],
        ASSOCIATION: [i for i, r in live.items() if r["relation"] in SUBSTRATE_RELATIONS],
    }
    echoes = [i for i in ids[OWN_WORD] if i in turns_of and all(
        turn in shown and all(class_of.get(c) in OWN_MAKING for c in shown[turn]) for turn in turns_of[i])]
    # Nobody can place a live claim that no answer on record gave, unless every turn it names was an error: it may be one's.
    placed, answered = set(ids[ERROR]), recorded - disposed - failed
    nobodys = [i for i in read_out if i not in placed and answered.isdisjoint(turns_of.get(i, NONE))]
    if nobodys and not placed:
        ids[ERROR] = None
    exempt, _counts = sealed_cited_belief_ids(conn)
    would = plan(conn)
    archive, spared = set(would["candidate_ids"]), set(would["exempt_ids"])
    classes = {name: None if members is None else {
        "live": len(members), "ids": members, "exempt": sum(i in exempt for i in members),
        "given_in": len(set().union(*(given_in.get(i, ()) for i in members))) if indexed else None,
        "pregate": {"archive": sum(i in archive for i in members), "exempt": sum(i in spared for i in members),
                    "not_touched": sum(i not in archive and i not in spared for i in members)}}
        for name, members in ids.items()}
    return {
        "live_rows": len(live), "linked": linked, "turns_given_a_source": len(shown) if indexed else None, "classes": classes,
        "class_1_is_whole": not nobodys,
        "own_word_in_class_1": None if ids[ERROR] is None else len(set(ids[ERROR]) & set(ids[OWN_WORD])),
        "own_word_from_own_sources": len(echoes) if linked and indexed else None,
        "by_relation": dict(sorted(Counter(live[i]["relation"] for i in ids[ASSOCIATION]).items())),
        "cannot_tell": {
            "names_no_turn": sum(i not in turns_of for i in read_out),
            "names_no_turn_and_holds_an_errors_words": sum(c["live"] for c in errors["by_words"]),
            "error_records_older_than_the_links": errors["older_records"],
            "its_turn_was_disposed_of": sum(bool(turns_of.get(i, NONE) & disposed) for i in nobodys),
            "its_turn_has_no_record": sum(i in turns_of and not turns_of[i] & disposed for i in nobodys),
            "a_source_not_known_here": sum(class_of[i] is None for i in live)},
        "archive_pregate": {"judged": would["live_rows_judged"], "archive": would["candidates"], "exempt": would["exempt_sealed_cited"]},
    }


def _class(n: int, name: str, was: dict, more: list, untold: list) -> list:
    said = was["classes"][name]
    untold = [f"   cannot tell: {what}" for what in untold]
    if said is None:
        return ["", f"{n}. {NAMES[name]}: cannot be told", *untold]
    given = ("in how many turns one was given as a source is not known" if said["given_in"] is None
             else f"given as a source, one or more at a time, in {said['given_in']} of the {was['turns_given_a_source']} turns that were given any")
    part = "at least " if name == ERROR and not was["class_1_is_whole"] else ""
    return ["", f"{n}. {NAMES[name]}: {part}{said['live']}", f"   known by: {KNOWN[name]}", *(f"   {what}" for what in more), f"   {given}",
            f"   {said['exempt']} of them a sealed record says were used, or leaves it unsaid: the archival scripts leave those (I-4)", *untold]


def lines(was: dict) -> list:
    untold, would = was["cannot_tell"], was["archive_pregate"]
    both, own_sources = was["own_word_in_class_1"], was["own_word_from_own_sources"]
    out = [f"live rows: {was['live_rows']}, over every level; what is archived already is not counted, and no words are shown"]
    if untold["a_source_not_known_here"]:
        out.append(f"of a source this version does not know, and so in no class by it: {untold['a_source_not_known_here']}")
    no_turn = (f"{untold['names_no_turn']} live claim(s) read out of answers name no turn; {untold['names_no_turn_and_holds_an_errors_words']} of them hold "
               "an error's own words, and scripts/server_error_claims.py lists those")
    out += _class(1, ERROR, was, [], [
        *([] if was["linked"] else ["this store links no claim to its turn"]),
        *([f"{untold['error_records_older_than_the_links']} record(s) of such an error are older than the links, so which claims they gave is on no record"]
          if untold["error_records_older_than_the_links"] and untold["names_no_turn"] else []),
        no_turn, f"{untold['its_turn_was_disposed_of']} name a turn whose record was disposed of, and the hash of its reply with it",
        *([f"{untold['its_turn_has_no_record']} name a turn that has no record"] if untold["its_turn_has_no_record"] else []),
        "whether a later turn of the same work unit said one of them too, since only the first is linked",
        "which associations such a turn made"])
    out += _class(2, OWN_WORD, was, [
        "how many are in class 1 too cannot be told" if both is None else f"in class 1 too: {'' if was['class_1_is_whole'] else 'at least '}{both}",
        "how many came from an answer given nothing but the instance's own making cannot be told" if own_sources is None else
        f"read out of an answer whose sources in this store were all of the instance's own making: {own_sources}"], [
        "whether any of them is true, or where the model had it from",
        "whether a person has said the same in other words, or in a question: what was asked is not looked at"])
    out += _class(3, ASSOCIATION, was, ["by relation: " + (", ".join(f"{k} {n}" for k, n in was["by_relation"].items()) or "none")],
                  ["whether two terms that kept company belong together"])
    out += ["", f"WHAT scripts/archive_pregate.py WOULD DO, by its own plan: of {would['judged']} live rows it would archive {would['archive']}, which the gate "
            f"refuses today, and leave {would['exempt']} that it refuses and a sealed record used"]
    for n, name in enumerate(NAMES, 1):
        said = was["classes"][name]
        out.append(f"   class {n}: " + ("cannot be told" if said is None else
                   f"archive {said['pregate']['archive']}, leave {said['pregate']['exempt']} as exempt, not touch {said['pregate']['not_touched']}, which the gate admits"))
    return [*out, "   It judges each row by the gate's rules and knows nothing of these classes; for associations there is",
            "   scripts/archive_consolidation.py. Each is a dry run unless it is given --confirm.",
            "", "nothing was changed: this script reads the store and has no option that writes"]


def main(argv=None) -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="data/kb.db", help="the store's kb.db, or a postgresql:// URL")
    ap.add_argument("--json", action="store_true", help="the same as one JSON document, with the ids of each class")
    return to_whoever_reads(_told, ap.parse_args(argv))


def _told(args) -> int:
    from backend.store import as_database
    try:
        print(store_line(args.db), flush=True)
        there, why = store_exists(args.db)
        if not there:
            print(f"store_hygiene_report: {why}")
            return 2
        conn = as_database(open_read_only(args.db, url_ok=True))
        try:
            lacks = [table for table in ("triples", "lineage_records") if not conn.has_table(table)]
            if lacks:
                print(f"store_hygiene_report: this store has no {' and no '.join(lacks)} table that can be read, so there is nothing to report on")
                return 2
            was = report(conn)
        finally:
            conn.close()
        print(json.dumps(was, indent=1) if args.json else "\n".join(lines(was)))
        return 0
    except Exception as e:                                       # noqa: BLE001 — said in words, whatever it was
        why = " ".join(str(e).split()) or type(e).__name__
        print(f"store_hygiene_report: it could not be read: {_redact_text(why, args.db) if is_url(args.db) else why} ({type(e).__name__})")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
