"""UF-3 (W13) — before learning is switched back on: what an unfreeze would do to one instance, read-only, in words.

    python scripts/unfreeze_decision.py --db data/kb.db [--days 30] [--classification OFFICIAL]

It says what learning is now, what consolidation would add and why, what the first live cycle writes, what the order of a
search is left to, the ledger of the last days of the record, which `unfreeze_after.py` holds the time after against, and the
policy in force for what a review of an answer moves, with what it has moved.
Then it answers: nothing here says not to, or DO NOT UNFREEZE with each reason. The procedure, and what each number means, is
in docs/OPERATOR_RUNBOOK.md, "The unfreeze decision". It unfreezes nothing.

THE CLAUSES (scripts/_unfreeze.py): the store's path first; read-only; not while NEXUS serves. What the first live cycle
writes is found by running the product's own four methods, live, on a copy of a SQLite store in a temporary folder, which is
deleted, also where the script is told to stop or its terminal is closed; for a postgresql:// URL no copy is made, and it says so.

Exit 0 when nothing here says not to; 1 for DO NOT UNFREEZE; 2 when it could not be read, with why; 3 when NEXUS is serving.
"""
from __future__ import annotations

import argparse
import contextlib
import os
import shutil
import signal
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                                      # noqa: E402
from scripts._env import load_env                                                 # noqa: E402
from scripts._readonly import is_url, open_read_only                              # noqa: E402
from scripts._unfreeze import (DAYS, ENOUGH, NO, OK, PROCEDURE, UNREADABLE, Refused, _when, associations,  # noqa: E402
                               between_episodes, by_settings, cannot_open, day, drawn, edges, gate, level_with_another, not_all, of_the_claims,
                               one_level, policy, run, told, turns, used_by_the_record, ways)


@contextlib.contextmanager
def _live():
    """Learning is live for this block, in this process alone: the copy's methods ask the setting."""
    was = os.environ.get("NEXUS_LEARNING")
    os.environ["NEXUS_LEARNING"] = "live"
    try:
        yield
    finally:
        os.environ.pop("NEXUS_LEARNING", None)
        if was is not None:
            os.environ["NEXUS_LEARNING"] = was


#: What ends a process at once where nothing handles it: a stop, a terminal that is closed, Windows's Ctrl-Break.
STOPS = [getattr(signal, name) for name in ("SIGTERM", "SIGHUP", "SIGBREAK") if hasattr(signal, name)]


@contextlib.contextmanager
def _told_to_stop():
    """Where the process is told to stop in this block, it ends by way of what the block has to clean up."""
    heard = [stop for stop in STOPS if signal.getsignal(stop) is not signal.SIG_IGN]                  # one that `nohup` turned off stays off
    was = [(stop, signal.signal(stop, lambda *_stop: sys.exit(UNREADABLE))) for stop in heard]
    try:
        yield
    finally:
        for stop, how in was:
            signal.signal(stop, how)


def first_live_cycle(db: str) -> dict:
    """What the first idle cycle of a live instance writes: consolidation, the tiers, the trails and the graph, by the
    product's own methods, on a copy."""
    from backend.kb.recalibration import RecalibrationStore
    from backend.kb.trails import TrailStore
    from backend.memory.graph_store import HebbianGraphStore
    from backend.memory.hippocampus import Hippocampus
    from backend.memory.neocortex import NEOCORTEX_SOURCE, Neocortex
    with _told_to_stop(), tempfile.TemporaryDirectory(prefix="unfreeze-", ignore_cleanup_errors=True) as folder, _live():
        store, kb = Path(db), Path(folder) / "kb.db"
        for beside in ("", "-wal"):                       # nothing writes the store: its file, and what stands beside it unmerged
            if store.with_name(store.name + beside).is_file():
                shutil.copyfile(store.with_name(store.name + beside), kb.with_name(kb.name + beside))
        graph, stored, neocortex, trails, moves = Hippocampus(), HebbianGraphStore(kb), Neocortex(kb), TrailStore(kb), RecalibrationStore(kb)
        try:
            stored.load_into(graph)
            neocortex.store.recalibration = moves
            rows = lambda: {t.id for t in neocortex.store.all() if t.source == NEOCORTEX_SOURCE}             # noqa: E731
            before = rows()
            neocortex.consolidate_from_hippocampus(graph)
            added, refused = len(rows() - before), neocortex.last_refusals["count"]
            tiers, laid = neocortex.store.rebalance(), trails.scan_new()
            found = {"associations": added, "refused": refused, "up": tiers["promoted"], "down": tiers["demoted"],
                     "trail_events": laid.get("events", 0), "trail_records": laid.get("records", 0), "edges": stored.save(graph)}
        finally:
            for one in (stored, neocortex, trails, moves):
                one.close()
    if Path(folder).exists():
        raise Refused(UNREADABLE, f"a copy of the store was made at {folder} and could not be deleted: delete it")
    return found


def would_add(conn) -> int:
    """The same first figure without a copy: the pairs that clear the count of uses, and that the gate for claims lets in,
    whose association is not in the store."""
    from backend.kb.gate import inspect_triple
    from backend.kb.tiered_store import classify
    from backend.memory.neocortex import NEOCORTEX_SOURCE
    need, apart = gate()
    there = {(r["subject"], r["object"]) for r in conn.execute("SELECT subject, object FROM triples WHERE source = ?", (NEOCORTEX_SOURCE,))}
    return sum(1 for (a, b), (uses, episodes) in associations(conn).items() if uses >= need and episodes >= apart and (a, b) not in there
               and inspect_triple(a, "co_activated", b, evidence_class=classify(NEOCORTEX_SOURCE)) is None)


def _points(found: list, one: str) -> str:
    return "; ".join(f"{n} pair(s) at {a} {one}(s) over {b} episode(s)" for a, b, n in found) or "none"


def _moved(moved: dict, acts: int) -> str:
    if not acts:
        return "it has moved nothing"
    up, down = [by for by in moved.values() if by > 0], [-by for by in moved.values() if by < 0]
    return (f"it has moved {len(moved)} claim(s) in {acts} act(s): {len(up)} up by {round(sum(up), 4):g}, {len(down)} down by {round(sum(down), 4):g}")


def body(args) -> int:
    from backend import ledger
    from backend.kb.recalibration import is_trial, permits
    from backend.store import as_database
    from backend.kb.injection import RENDER_SETTING
    from backend.learning import LIVE, learning_declaration
    conn = as_database(open_read_only(args.db, url_ok=True))
    view = one_level(conn, args.classification, hosted=is_url(args.db))
    try:
        need, apart = gate()
        now, seen, graph, used, level = learning_declaration(), turns(conn), edges(conn), used_by_the_record(conn), level_with_another(conn)
        since = None if seen["last"] is None else seen["last"] - args.days * 86400.0
        said, clear, given = ledger.read(conn, view, since=since), would_add(conn) if is_url(args.db) else 0, drawn(conn, since, None)
        in_force, installed, moved, acts = policy(conn)
    finally:
        conn.close()
    cycle = None if is_url(args.db) else first_live_cycle(args.db)
    added = clear if cycle is None else cycle["associations"]
    print("\n1. LEARNING NOW")
    print(f"   by your settings: {now['display']}"
          + ("" if os.environ.get("NEXUS_LEARNING") else ", because NEXUS_LEARNING is not set (an MCP client's own folder is frozen where it is not)"))
    print(f"   by the record: {seen['records']} turn(s) from {day(seen['first'])} to {day(seen['last'])}, {seen['frozen']} of them marked frozen"
          + (f", from {_when(seen['frozen_from'])} to {_when(seen['frozen_to'])}" if seen["frozen"] else ""))
    print("\n2. WHAT CONSOLIDATION WOULD ADD")
    print(f"   pairs of terms in the association graph: {graph['pairs']}")
    print(f"   let through by the old count, of signals that crossed a pair: {graph['crossed_enough']} (an unfreeze would have added up to so many, "
          "before 1.4.0; the count is kept and decides nothing)")
    print(f"      the most usual: {_points(graph['crossings'], 'crossing')}")
    print(f"   let through by the count of uses, which decides now ({need} turns that said both terms, over {apart} episodes "
          f"{between_episodes() / 3600:g} hours apart{by_settings()}): {graph['used_enough']}")
    print(f"      used at all: {graph['used']}; the most usual: {_points(graph['uses'], 'use')}")
    print(f"   what the record's own flags say of such a count: {used['claims']} claim(s) were ever used, {used['enough']} of them that often")
    print("\n3. WHAT THE FIRST LIVE CYCLE WRITES")
    if cycle is None:
        print(f"   not run: a copy is made of a SQLite store only. By the pairs that clear the count of uses and are no association yet: {clear}")
    else:
        print("   (found by running it on a copy, which is deleted)")
        print(f"   associations added: {cycle['associations']}" + (f"; refused at the gate for claims: {cycle['refused']}" if cycle["refused"] else ""))
        print(f"   rows moved to another tier, claims and associations: {cycle['up'] + cycle['down']} ({cycle['up']} up, {cycle['down']} down): from then on "
              "they are shown sooner, or later")
        print(f"   trails laid between relations: {cycle['trail_events']} event(s), of {cycle['trail_records']} turn(s) that the freeze held back")
        print(f"   pairs of the graph saved: {cycle['edges']}, and again after every turn")
    print("\n4. WHAT THE ORDER OF A SEARCH IS LEFT TO (C-48)")
    claims, held = of_the_claims(level)
    print(f"   {level[0]} of {claims} stand level with another in tier and {level[2]}, which is the order a search reads them in.{held}")
    print("   Among those the one written first is taken first. While learning is frozen a claim moves up only where an answer, a person or a seed")
    print("   run says it again. Once it is live every cycle sets the tiers by how far each claim has faded: one read out of an answer falls within days of its")
    print("   last use, one from an outside source within months, and a person's in most of a year. So younger claims come forward, and used ones stay")
    print(f"\n5. THE BASELINE: the last {args.days:g} day(s) of the record, at the level {view.level}. unfreeze_after.py holds the time after against it")
    print("\n".join(told("ALL", said)))
    print("\n6. THE POLICY IN FORCE, for what a review of an answer moves. An unfreeze does not change it")
    print(f"   {in_force['version']}" + (", the compiled default" if not installed else ", which is a trial's name: it stays in force until another is "
          "installed, and\n   python scripts/acceptance_governed_adaptation.py --put-back puts back the one before it" if is_trial(in_force["version"]) else ""))
    print(f"   it {permits(in_force)}; {_moved(moved, acts)}")
    why = []
    if now["state"] == LIVE:
        why.append("your settings say that learning is live already: there is nothing to decide. scripts/unfreeze_after.py says what it did")
    if not said["reconciliation"]["agrees"]:
        why.append(f"the baseline cannot be believed: counted a second way it differs by {said['reconciliation']['differences']} (scripts/unit_ledger.py)")
    if not_all(seen, True, since, None):
        why.append(f"the baseline is not of frozen days alone: {not_all(seen, True, since, None)} are not marked frozen, so what learning does may be in it "
                   "already. Name fewer --days, or use it frozen for longer")
    if len(given) > 1:
        why.append(f"the baseline was not drawn from memory in one way: {ways(given)} ({RENDER_SETTING}; 1.5.0 changed its default). What "
                   "was shown under one does not compare with what was shown under the other. Name fewer --days, or use it as it is for longer")
    if said["totals"]["records_judged"] < ENOUGH:
        why.append(f"there is nothing to compare with later: {said['totals']['records_judged']} record(s) of the window were shown a source whose use was "
                   f"judged, and {ENOUGH} are needed. Use it frozen a while longer, or name more --days")
    if cannot_open():
        why.append(cannot_open())
    if added:
        why.append(f"the first cycle would add {added} association(s), and on an instance that has been frozen it should add none: find out what counted their uses first")
    print("\nANSWER: " + (f"nothing here says not to. The procedure is in {PROCEDURE}" if not why else "DO NOT UNFREEZE"))
    print("\n".join(f"   - {reason}" for reason in why), end="\n" if why else "")
    return NO if why else OK


def main(argv=None) -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="data/kb.db", help="the store's kb.db, or a postgresql:// URL")
    ap.add_argument("--days", type=float, default=DAYS, help=f"how many of the record's last days are the baseline ({DAYS:g})")
    ap.add_argument("--classification", help="the level of the baseline, where the store holds several")
    return run("unfreeze_decision", ap.parse_args(argv), body)


if __name__ == "__main__":
    raise SystemExit(main())
