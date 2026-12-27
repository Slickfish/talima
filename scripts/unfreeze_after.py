"""UF-3 (W13) — after learning was switched back on: what it did to one instance, beside the days before, read-only.

    python scripts/unfreeze_after.py --db data/kb.db [--days 30] [--since 2026-12-28T09:00:00+08:00] [--classification OFFICIAL]

It finds the last unfreeze in the record, the live turns that follow a frozen one (`--since` names another moment, and then
everything here is counted from that), and puts the ledger of that time beside the `--days` (30) of the record up to the last
frozen turn, which is the baseline that `unfreeze_decision.py` prints. It compares them a turn, so the two need not be as long.
It lists what learning wrote since the last frozen turn; then it answers: nothing here says to go back; LOOK, where a figure
fell or rose, or a row was made at fewer episodes than are asked, and a person must say why; or GO BACK, where what was written
is not what the gate allows. The procedure is in docs/OPERATOR_RUNBOOK.md, "The unfreeze decision".

THE CLAUSES (scripts/_unfreeze.py): the store's path first; read-only; not while NEXUS serves. The two ledgers are of one level;
where the store holds several, the words of the associations are not printed, because nothing says at which level a pair was
said.

Exit 0 when nothing here says to go back; 1 for LOOK and for GO BACK; 2 when it could not be read, with why, or when the
record holds no unfreeze; 3 when NEXUS is serving.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                                      # noqa: E402
from scripts._env import load_env                                                 # noqa: E402
from scripts._unfreeze import (DAYS, ENOUGH, GO_BACK, NO, OK, PROCEDURE, UNREADABLE, Refused, _when, associations,  # noqa: E402
                               by_settings, cannot_open, counted, drawn, edges, gate, level_with_another, not_all, of_a_side, of_the_claims,
                               one_level, run, told, turns, ways)
from scripts._readonly import is_url, open_read_only                              # noqa: E402
from scripts.unit_ledger import _instant, _plain                                  # noqa: E402

FELL = 0.8                                       # provisional: on the rig the old count cost 45 to 49 per cent of the claims shown
REVIEWS = 10                                     # that say right or wrong, on each side, before the two are compared
LISTED = 20


def written_since(conn, moment: float) -> dict:
    """The rows learning has made since `moment`, which is the last frozen turn, so that those of the first cycle are among them,
    which runs before anybody asks, or the one that was named: each association with what the count of its pair's uses stands
    at, and the words of the questions asked often."""
    from backend.memory.neocortex import NEOCORTEX_SOURCE
    count = associations(conn)
    made = conn.execute("SELECT subject, object FROM triples WHERE source = ? AND created_at > ? ORDER BY id", (NEOCORTEX_SOURCE, moment)).fetchall()
    asked = conn.execute("SELECT COUNT(*) AS n FROM triples WHERE source = 'procedural_promotion' AND created_at > ?", (moment,)).fetchone()["n"]
    return {"associations": [(r["subject"], r["object"], *count.get((r["subject"], r["object"]), (0, 0))) for r in made], "asked_often": asked}


def _the_unfreeze(seen: dict, named: "float | None") -> dict:
    """`turns()`'s own, or the one that `--since` names: the turns from then on, and what stood before."""
    if named is not None:
        return {"after": math.nextafter(named, -math.inf), "since": named, "until": seen["again"] if (seen["again"] or named) > named else None}
    if seen["unfrozen"] is None:
        raise Refused(UNREADABLE, "the record holds no unfreeze: no turn in it was live after a frozen one. Switch learning on, use it, and run "
                                  "this again, or name the moment with --since")
    return seen["unfrozen"]


def _a_turn(side: dict, what: str) -> float:
    return side[what] / side["turns"] if side["turns"] else 0.0


def body(args) -> int:
    from backend import ledger
    from backend.kb.as_of import AsOfRefused
    from backend.kb.injection import RENDER_SETTING
    from backend.memory.neocortex import DEFAULT_RECURRENCE_THRESHOLD
    from backend.store import as_database
    try:
        named = _instant(args.since)
    except AsOfRefused as e:
        raise Refused(UNREADABLE, e.payload().get("reason") or str(e)) from None
    conn = as_database(open_read_only(args.db, url_ok=True))
    view = one_level(conn, args.classification, hosted=is_url(args.db))
    try:
        if not counted(conn):
            raise Refused(UNREADABLE, "this version has not opened this store yet, so no use was ever counted in it: start its instance once")
        seen, (need, apart) = turns(conn), gate()
        it = _the_unfreeze(seen, named)
        after = ledger.read(conn, view, since=it["since"], until=it["until"])
        before = ledger.read(conn, view, since=it["after"] - args.days * 86400.0, until=it["since"])
        made, graph, level = written_since(conn, it["after"]), edges(conn), level_with_another(conn)
        given = [drawn(conn, it["after"] - args.days * 86400.0, it["since"]), drawn(conn, it["since"], it["until"])]
        mixed_before, mixed_after = not_all(seen, True, it["after"] - args.days * 86400.0, it["since"]), not_all(seen, False, it["since"], it["until"])
    finally:
        conn.close()
    least = min(apart, DEFAULT_RECURRENCE_THRESHOLD)                             # a row does not say what was asked when it was made
    unused = sum(1 for row in made["associations"] if row[2] < need)                    # no setting lowers that
    early = sum(1 for row in made["associations"] if row[2] >= need and row[3] < least)
    short = sum(1 for row in made["associations"] if row[3] < apart) if apart > least else 0
    then, since = of_a_side(before["totals"]), of_a_side(after["totals"])
    print(f"\n1. THE UNFREEZE: {_when(it['since'])}" + ("" if named is None else ", as you named it")
          + (f", until {_when(it['until'])}, when it was frozen again" if it["until"] is not None else "")
          + f"; beside it the {args.days:g} day(s) up to the last turn before, at the level {view.level}")
    print("\n2. BEFORE AND AFTER")
    print("\n".join([*told("BEFORE", before), *told("AFTER", after)]))
    print(f"   your claims, a turn: shown {_a_turn(then, 'shown'):.2f} before and {_a_turn(since, 'shown'):.2f} after; "
          f"used {_a_turn(then, 'used'):.2f} before and {_a_turn(since, 'used'):.2f} after")
    print("\n3. WHAT LEARNING WROTE SINCE " + ("THE LAST FROZEN TURN" if named is None else "THE MOMENT YOU NAMED")
          + (", over every level" if view.others else ""))
    print(f"   associations: {len(made['associations'])}, of which {unused + early} without the {need} uses over {least} episodes"
          + (", the less of what NEXUS ships with and your settings ask" if by_settings() else " that the gate asks")
          + (f"; {short} of them have not the {apart} episodes that your settings ask today: a row may be older than a setting" if short else ""))
    if view.others and made["associations"]:
        print("      not listed: this store holds turns at several levels, and nothing says at which a pair was said")
    for subject, object_, uses, episodes in made["associations"][:LISTED] if not view.others else ():
        print(f"      {_plain(subject)} / {_plain(object_)}: {uses} use(s) over {episodes} episode(s)")
    if len(made["associations"]) > LISTED and not view.others:
        print(f"      …and {len(made['associations']) - LISTED} more")
    print(f"   words of questions asked often: {made['asked_often']}")
    print(f"   pairs of terms used at all: {graph['used']}, {graph['used_enough']} of them often enough to become an association")
    claims, held = of_the_claims(level)
    print(f"\n4. LEFT TO THE ORDER OF WRITING (C-48): {level[0]} of {claims}, level with another in tier and {level[2]}.{held}")
    back, look, few = [], [], []
    if unused:
        back.append(f"{unused} association(s) were made of pairs nobody used {need} times: something other than the count of uses is letting them through")
    if early:
        look.append(f"{early} association(s) were made of pairs used over fewer than {least} episodes: right only if NEXUS_RECURRENCE_THRESHOLD was lower "
                    "then. If it never was, something other than the count of uses is letting them through: go back")
    for name, said in (("before", before), ("after", after)):
        if not said["reconciliation"]["agrees"]:
            back.append(f"the ledger of the time {name} cannot be believed: counted a second way it differs by {said['reconciliation']['differences']}")
    if then["judged"] < ENOUGH:
        few.append(f"the time before has {then['judged']} turn(s) whose sources were judged")
    if since["turns"] < ENOUGH:
        few.append(f"the time after has {since['turns']} turn(s)")
    one_way = len(set(given[0]) | set(given[1])) < 2
    for what in ("shown", "used") if not few and one_way else ():
        if _a_turn(since, what) < FELL * _a_turn(then, what):
            look.append(f"claims {what} fell from {_a_turn(then, what):.2f} a turn to {_a_turn(since, what):.2f}")
    said_of = [(side["wrong"], side["wrong"] + side["right"]) for side in (then, since)]
    if min(n for _wrong, n in said_of) >= REVIEWS and said_of[1][0] / said_of[1][1] > said_of[0][0] / said_of[0][1]:
        look.append(f"reviews that say wrong rose from {said_of[0][0]} of {said_of[0][1]} to {said_of[1][0]} of {said_of[1][1]}")
    print("\nANSWER: " + ("GO BACK" if back else "LOOK before you go on" if look else f"nothing here says to go back. The procedure is in {PROCEDURE}"))
    for reason in [*back, *look]:
        print(f"   - {reason}")
    if back:
        print(f"   To go back: {GO_BACK}" if it["until"] is None else "   Learning is frozen again already; the runbook's step 6 says what else going back is")
    if mixed_before:
        print(f"   The time before is not of frozen days alone: {mixed_before} were live, so what learning does may be in both. Name fewer --days")
    if mixed_after:
        print(f"   The time after is not of live days alone: {mixed_after} were frozen, and may hide what the live ones did. Name a later moment, or none: "
              "it is then the last unfreeze")
    if cannot_open():
        print(f"   {cannot_open()}")
    if not one_way:
        print(f"   What was shown and used does not compare: before, {ways(given[0]) or 'none'}; after, {ways(given[1]) or 'none'} ({RENDER_SETTING}; "
              "1.5.0 changed its default). A fall can be that, and not what learning did. Name fewer --days, so that both are of one way")
    if few:
        print(f"   Too few to compare what was shown and used: {' and '.join(few)}, and {ENOUGH} are needed on each side")
    if min(n for _wrong, n in said_of) < REVIEWS:
        print(f"   Too few reviews to compare: {said_of[0][1]} before and {said_of[1][1]} after say right or wrong, and {REVIEWS} are needed on each side")
    return NO if back or look else OK


def main(argv=None) -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="data/kb.db", help="the store's kb.db, or a postgresql:// URL")
    ap.add_argument("--days", type=float, default=DAYS, help=f"how many days of the record up to the last frozen turn are the time before ({DAYS:g})")
    ap.add_argument("--since", help="the unfreeze, an instant with its offset, where the record does not say it")
    ap.add_argument("--classification", help="the level of the two ledgers, where the store holds several")
    return run("unfreeze_after", ap.parse_args(argv), body)


if __name__ == "__main__":
    raise SystemExit(main())
