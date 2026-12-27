"""CM-6 — facts from Wikidata: a person asks what a word means there, picks one meaning, and ticks what is kept.

WHAT LEAVES THIS MACHINE, AND WHEN
    `find` sends a word. `statements` sends the id of the one match that was picked. Each is one recorded request (W10b), and
    each route asks for a confirmation of its own (Law 3). `keep` sends nothing.
WHAT MAY BE STORED
    Only statements that this process was itself sent for that item, and only those a person ticked, through the gate that
    every claim passes. A client cannot hand in a statement and have it stored as Wikidata's. What was looked up is held in
    the process, `KEPT_FOR` seconds and `MOST` looks at most, and is gone with it: nothing of it is written.
WHAT IT IS BUILT ON
    The documented answers of `wbsearchentities` and of the query service. The real ones could not be reached from where
    this was built (run/specs/CM-6.md, 8); scripts/outside_check.py records them.
"""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, replace
from urllib.parse import urlsplit, urlunsplit

from backend.kb.gate import inspect_triple
from backend.kb.origins import WIKIDATA, Origin
from backend.kb.source_registry import default_registry
from backend.memory import actions as _actions          # W10b: the recorder owns the network

MATCHES, STATEMENTS = 7, 60             # what is shown at most
ASKED_FOR = 200                         # statements asked for, to be sorted here and cut to what is shown
KEPT_FOR, MOST = 1800.0, 20
WAIT = 20.0                             # seconds a service has to take a request, and to answer it
MAX_WORD = 100
WEIGHT, TIER = 0.7, 2                   # an outside fact's, as the seeder has always stored it
_ITEM = re.compile(r"Q[1-9][0-9]{0,11}")
_CODE = re.compile(r"[a-z0-9_-]{1,40}")
# What the service is told of who asks: that it is a program a person runs, and nothing of whose, or which.
AGENT = {"User-Agent": "local-memory-client/1 (a person's own look-up; httpx)", "Accept": "application/json"}


class LookRefused(ValueError):
    """`<name>: <why>` — a look this process does not hold, or something it was not shown."""

    @property
    def name(self) -> str:
        return self.args[0]

    def __str__(self) -> str:
        return ": ".join(self.args)


@dataclass(frozen=True)      # Law 1
class Match:
    id: str
    label: str
    description: str


@dataclass(frozen=True)
class Statement:
    relation: str
    object: str


@dataclass(frozen=True)
class Look:
    look: str
    at: float
    word: str
    matches: tuple = ()
    item: "Match | None" = None
    statements: tuple = ()
    action_id: "str | None" = None      # the request that found the statements, or the matches while none is picked


class Looks:
    """What this process was sent, while a person decides. Replaced, never changed."""

    def __init__(self):
        self.held: dict = {}

    def put(self, look: Look) -> Look:
        fresh = {k: v for k, v in self.held.items() if look.at - v.at < KEPT_FOR and k != look.look}
        self.held = dict([*fresh.items(), (look.look, look)][-MOST:])
        return look

    def get(self, name: str) -> Look:
        look = self.held.get(name)
        if look is None or time.time() - look.at >= KEPT_FOR:
            raise LookRefused("unknown_look", "what was looked up is no longer held here: look it up again")
        return look


def _addresses() -> tuple:
    """(where words are looked up, where statements are asked for): the registry's own host for the second."""
    asks = default_registry.get("wikidata").endpoint
    return urlunsplit((urlsplit(asks).scheme, "www.wikidata.org", "/w/api.php", "", "")), asks


def why_not(error: Exception) -> str:
    """What stopped a request, without its address and without the service's own words: the word can be in either."""
    if isinstance(error, _actions.HTTPStatusError):
        return f"it answered HTTP {error.response.status_code}"
    if isinstance(error, _actions.NOT_SENT):
        return f"it could not be reached ({type(error).__name__})"
    if isinstance(error, (_actions.HTTPError, OSError)):
        return f"no answer came of it ({type(error).__name__})"
    return "it answered with an error" + (f" ({error.code})" if error.code else "") if isinstance(error, ServiceError) else "its answer could not be read"


class ServiceError(ValueError):
    """The service answered 200 and said in the answer that it is an error, as Wikidata's API does. `code` is its name for it."""
    code = ""


def answer_of(got) -> dict:
    """A service's answer, or a ValueError: it is no JSON object, or it says that it is an error."""
    said = _actions.json_of(got)
    if not isinstance(said, dict):
        raise ValueError("no object")
    if said.get("error"):
        error, code = ServiceError(), said["error"].get("code") if isinstance(said["error"], dict) else None
        error.code = code if isinstance(code, str) and _CODE.fullmatch(code) else ""
        raise error
    return said


def listed(rows) -> list:
    """The rows of an answer's list that are rows; a ValueError where it has no list."""
    if not isinstance(rows, list):
        raise ValueError("no list")
    return [r for r in rows if isinstance(r, dict)]


def text_of(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def items_in(got) -> list:
    """The items that an answer of `wbsearchentities` names, each with a number that is one: it goes into the next request."""
    return [r for r in listed(answer_of(got).get("search")) if _ITEM.fullmatch(str(r.get("id")))]


def said_in(got) -> list:
    """What an answer of the query service says of an item: (what about it, what it is), each named in English."""
    found = answer_of(got).get("results")
    rows = listed(found.get("bindings") if isinstance(found, dict) else None)
    said = [tuple(text_of(r[key].get("value")) if isinstance(r.get(key), dict) else "" for key in ("propLabel", "valueLabel")) for r in rows]
    return [(relation, value) for relation, value in said if relation and value]


async def find(word: str, *, store, trigger) -> "tuple[Look, str | None]":
    """What Wikidata calls by this word: (the look, why it failed or None)."""
    lookup, _asks = _addresses()
    look = Look(str(uuid.uuid4()), time.time(), word)
    async with _actions.session(store=store, trigger=trigger, headers=AGENT, timeout=WAIT) as client:
        try:
            got = await client.get(lookup, kind="seed_wikidata", params={
                "action": "wbsearchentities", "search": word, "language": "en", "uselang": "en", "type": "item",
                "limit": MATCHES, "format": "json"})
            look = replace(look, action_id=_actions.id_of(got))
            got.raise_for_status()
            items = items_in(got)
        except (_actions.HTTPError, *_actions.NOT_SENT, OSError, ValueError) as e:
            return replace(look, action_id=look.action_id or _actions.id_of(e)), why_not(e)
    matches = tuple(Match(r["id"], text_of(r.get("label")) or r["id"], text_of(r.get("description"))) for r in items[:MATCHES])
    return replace(look, matches=matches), None


async def statements(look: Look, item: str, *, store, trigger) -> "tuple[Look, str | None]":
    """What Wikidata says of the match that was picked, in English, sorted: (the look, why it failed or None). One that
    was asked for already is not asked for again."""
    picked = next((m for m in look.matches if m.id == item), None)
    if picked is None:
        raise LookRefused("not_a_match", "that item is not one of the matches that were shown")
    if look.item == picked and look.statements:
        return look, None
    _lookup, asks = _addresses()
    query = (f"SELECT ?propLabel ?valueLabel WHERE {{ wd:{picked.id} ?prop ?value . ?propEntity wikibase:directClaim ?prop . "
             '?propEntity rdfs:label ?propLabel . FILTER(LANG(?propLabel)="en") ?value rdfs:label ?valueLabel . '
             f'FILTER(LANG(?valueLabel)="en") }} LIMIT {ASKED_FOR}')
    look = replace(look, item=picked, statements=())
    async with _actions.session(store=store, trigger=trigger, headers=AGENT, timeout=WAIT) as client:
        try:
            got = await client.get(asks, kind="seed_wikidata", params={"query": query, "format": "json"},
                                   headers={"Accept": "application/sparql-results+json"})
            look = replace(look, action_id=_actions.id_of(got))
            got.raise_for_status()
            said = said_in(got)
        except (_actions.HTTPError, *_actions.NOT_SENT, OSError, ValueError) as e:
            return replace(look, action_id=_actions.id_of(e) or look.action_id), why_not(e)
    return replace(look, statements=tuple(Statement(r, o) for r, o in sorted(set(said)))[:STATEMENTS]), None


def rows(look: Look, name: str, *, store, level: "str | None" = None) -> list:
    """Each statement as the row it would be, under the name it is to be called by: with the gate's reason where it would
    not be stored; and where it is held already, when it was last brought in (None where nobody recorded that, as for every
    claim from before 1.5.0) and whether it is archived. Of a claim that is marked above `level` nothing is said."""
    from backend.kb.origins import latest
    from backend.kb.tiered_store import classify
    out, there = [], {}
    for n, s in enumerate(look.statements):
        subject, relation, object = store.stored_form(name, s.relation, s.object)
        broken = inspect_triple(subject, relation, object, evidence_class=classify(WIKIDATA))
        held = store.conn.execute("SELECT id, archived FROM triples WHERE subject = ? AND relation = ? AND object = ? AND source = ?",
                                  (subject, relation, object, WIKIDATA)).fetchone()
        if held is not None:
            there[n] = held
        out.append({"n": n, "subject": subject, "relation": relation, "object": object, "held": None,
                    "refused": None if broken is None else dict(zip(("field", "reason"), broken.split(":", 1)))})
    ids = [int(r["id"]) for r in there.values()]
    came, told = latest(store.conn, ids), set(store.not_above(ids, level))
    for n, held in there.items():
        claim = int(held["id"])
        if claim in told:
            out[n]["held"] = {"at": came.get(claim, {}).get("at"), "archived": bool(held["archived"])}
    return out


def origin_of(look: Look) -> Origin:
    item = look.item
    return Origin(WIKIDATA, item.id, f"{item.label}: {item.description}" if item.description else item.label, look.action_id)
