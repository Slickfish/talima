"""CM-6 — do the three outside services answer NEXUS from this computer? Run once, on your own PC.

    python scripts/outside_check.py

NEXUS's web search and its facts from Wikidata were built where none of these services could be reached, on their documented
answers. This asks the real ones, by the product's own code, and says what NEXUS makes of what comes back.

WHAT LEAVES YOUR COMPUTER, AND WHEN
    Nothing until you type yes, and it asks for each service by itself. The words are fixed: "creatine" to your own search engine
    (which asks public ones for it) and to ConceptNet, "mercury" and the number of its first match to Wikidata.
WHAT IT WRITES
    One file in the folder you run it from, outside-check-<time>.json: what each service answered, and what NEXUS read of it.
    Nothing of yours is in it. Your own store is never opened: a scratch store is made in a temporary folder and deleted.

Exit 0 when every service you said yes to answered and was understood, 1 when one was not, 2 when it could not run.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                                      # noqa: E402
from scripts._env import load_env                                                 # noqa: E402

LONGEST = 200_000               # of one answer, kept


def _yes(question: str) -> bool:
    try:
        return input(f"{question} Type yes: ").strip().lower() == "yes"
    except EOFError:
        return False


class Kept:
    """What came back, as it came: every request goes through the product's recorder, and this stands behind it."""

    def __init__(self):
        from backend.memory import actions
        self.actions, self.real, self.answers = actions, actions.recorded_get, []

    async def _get(self, store, *, kind, url, params=None, **more):
        one = {"kind": kind, "address": self.actions.target_of(url), "asked": {k: str(v) for k, v in (params or {}).items()}}
        self.answers.append(one)
        try:
            got = await self.real(store, kind=kind, url=url, params=params, **more)
        except Exception as e:
            one["failed"] = type(e).__name__
            raise
        one.update(status=got.status_code, type=got.headers.get("content-type", ""), body=got.text[:LONGEST])
        return got

    def __enter__(self):
        self.actions.recorded_get = self._get
        return self

    def __exit__(self, *_exc):
        self.actions.recorded_get = self.real


async def the_engine(store, trigger) -> "tuple[bool, dict]":
    from backend.tools.search import ELSEWHERE, READY, WebSearchTool
    tool = WebSearchTool(store=store)
    state = await tool.engine_state(trigger=trigger)
    print(f"   at {tool.base_url}: {state}")
    if state not in (READY, ELSEWHERE):
        print("   Set one up first: docs/SEARCH_SETUP.md. Nothing was searched for.")
        return False, {"engine": state}
    if not _yes('   Search there for "creatine"?'):
        return True, {"engine": state, "searched": False}
    found = await tool.search("creatine", confirmed=True, trigger=trigger)
    print(f"   {len(found)} result(s)" + (f"; the first: {found[0].title}" if found else f": {found.why} {'; '.join(found.silent)}"))
    return bool(found), {"engine": state, "searched": True, "results": [r.to_dict() for r in found], "why_none": found.why, "silent": list(found.silent)}


async def wikidata(store, trigger, triples) -> "tuple[bool, dict]":
    from backend.kb import outside
    look, why = await outside.find("mercury", store=store, trigger=trigger)
    print(f"   {len(look.matches)} match(es)" + (f"; it failed: {why}" if why else ""))
    for match in look.matches:
        print(f"      {match.id}  {match.label}: {match.description}")
    read = {"matches": [m.__dict__ for m in look.matches], "failed": why}
    if not look.matches:
        return False, read
    look, why = await outside.statements(look, look.matches[0].id, store=store, trigger=trigger)
    rows = outside.rows(look, look.item.label, store=triples) if look.statements else []
    print(f"   it says {len(rows)} thing(s) of {look.item.id}" + (f"; it failed: {why}" if why else ""))
    for row in rows[:5]:
        print(f"      {row['subject']} {row['relation']} {row['object']}" + (f"   (refused: {row['refused']['reason']})" if row["refused"] else ""))
    return bool(rows), {**read, "statements": rows, "failed": why}


async def conceptnet(store, trigger) -> "tuple[bool, dict]":
    from backend.kb import seeder
    from backend.memory import actions
    async with actions.session(store=store, trigger=trigger) as client:
        try:
            edges = await seeder._fetch_conceptnet("creatine", limit=5, client=client)
        except (actions.HTTPError, OSError, ValueError) as e:
            print(f"   it gave no answer: {type(e).__name__}")
            return False, {"failed": type(e).__name__}
    print(f"   {len(edges)} edge(s)")
    return bool(edges), {"edges": len(edges)}


async def check() -> int:
    from backend.kb.tiered_store import TripleStore
    from backend.memory.actions import Trigger
    from backend.memory.lineage import LineageStore
    made = {"about": "scripts/outside_check.py: what the outside services answered, and what was read of it", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "platform": sys.platform, "read": {}}
    good = True
    with tempfile.TemporaryDirectory(prefix="outside-check-", ignore_cleanup_errors=True) as folder, Kept() as kept:
        triples, lineage = TripleStore(Path(folder) / "kb.db"), LineageStore(Path(folder) / "kb.db")
        try:
            trigger = Trigger(route="scripts/outside_check.py")
            for name, what, ask in (
                    ("search engine", "Your own search engine. It is asked whether it is there; no word is sent for that.", lambda: the_engine(lineage, trigger)),
                    ("wikidata", 'Wikidata. Two requests: the word "mercury", and the number of its first match.', lambda: wikidata(lineage, trigger, triples)),
                    ("conceptnet", 'ConceptNet, at api.conceptnet.io. One request: the word "creatine".', lambda: conceptnet(lineage, trigger))):
                print(f"\n{what}")
                if not _yes("   Ask it?"):
                    print("   Not asked.")
                    made["read"][name] = "not asked"
                    continue
                answered, made["read"][name] = await ask()
                good = good and answered
        finally:
            triples.close()
            lineage.close()
        made["answers"] = kept.answers
    out = Path.cwd() / f"outside-check-{time.strftime('%Y%m%dT%H%M%S')}.json"
    out.write_text(json.dumps(made, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nWhat came back is in {out}\n" + ("Every service that was asked answered, and was understood." if good else "One or more gave nothing that could be used: the file says which."))
    return 0 if good else 1


def main(argv=None) -> int:
    force_utf8_stdio()
    load_env()
    argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                            epilog=__doc__.split("\n\n", 2)[2]).parse_args(argv)
    return asyncio.run(check())


if __name__ == "__main__":
    raise SystemExit(main())
