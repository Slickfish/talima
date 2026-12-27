"""Seeders fetch from a KBSource and write Triples into the store.

Law 3 — Confirm before seeding. The async seeders never run on import; they
must be invoked explicitly with `confirmed=True` (or via UI confirmation flow
in Phase 8).
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, NamedTuple

from backend.kb.gate import BeliefRejected
from backend.kb.granularity import Granularity
from backend.kb.source_registry import KBSource, default_registry
from backend.kb.tiered_store import TripleStore
from backend.kb import outside as _outside       # CM-6: how an answer from outside is read
from backend.memory import actions as _actions   # W10b: the recorder owns the network

logger = logging.getLogger(__name__)


class SeedRefused(RuntimeError):
    """Raised when a seeder is invoked without explicit confirmation."""


class SeedResult(NamedTuple):
    """What a seed run did, including what it declined to store.

    THREE FIELDS, NOT TWO. Every seeder writes `store.add()` in a loop, and
    since Packet K `add()` RAISES `BeliefRejected` rather than returning a
    falsy id. An unguarded loop therefore aborts the whole run on the first
    refused row, and a guarded-but-silent loop is worse: it seeds four of five
    and reports success. `refusals` is the channel that makes the difference
    visible (I-6 — declared, not inferred).

    Arity changed deliberately from `(seeded, warnings)`. A caller still
    unpacking two values fails loudly with a ValueError, which is the correct
    outcome — the alternative was an optional out-parameter nobody reads.
    """
    seeded: int
    warnings: list[str]
    refusals: list[str]


_REFUSAL_CAP = 25
NAMED = 50              # the most items that Wikidata names at once, so that a second one of the same name is seen (CM-6)


def _record(refusals: list[str], scope: str, rej: BeliefRejected) -> None:
    """One line per refused row, and a log line whether or not anyone reads
    the return value — the seeders are also called from scripts."""
    logger.warning("seed refusal [%s]: %s", scope, rej)
    refusals.append(f"{scope}: {rej}")


def _kept(store: TripleStore, added: "list[tuple[int, str]]", refusals: list[str], marks) -> int:
    """How many of the rows a run added a question can be given. One that was archived stays so, however often it is brought
    in: it is told among the refusals and not counted (CM-6). `added` holds each row's id and its words."""
    left = store.left_archived([claim for claim, _row in added], marks.classification if marks else None)
    refusals.extend(f"{row}: archived" for claim, row in added if claim in left)
    return sum(claim not in left for claim, _row in added)


def _cap(refusals: list[str]) -> list[str]:
    """Truncate the *reported* list, never the count.

    The list travels through a JSON response and a source whose labels this
    store refuses wholesale would put thousands of lines in it. The tail line
    carries the real total, so `len(refusals)` can be short but the operator
    is never told a smaller number than actually happened.
    """
    if len(refusals) <= _REFUSAL_CAP:
        return refusals
    return refusals[:_REFUSAL_CAP] + [
        f"… {len(refusals) - _REFUSAL_CAP} further refusals not listed ({len(refusals)} in total)"]


def _normalise_concept(uri: str) -> str:
    # ConceptNet URIs look like "/c/en/cat/n" — strip prefix, keep label
    parts = uri.strip("/").split("/")
    return parts[2] if len(parts) >= 3 else uri


def _normalise_relation(uri: str) -> str:
    # "/r/IsA" -> "is_a"
    last = uri.strip("/").split("/")[-1]
    return "".join("_" + c.lower() if c.isupper() and i else c.lower()
                   for i, c in enumerate(last))


def _id_of(edge: dict, part: str) -> str:
    at = edge.get(part)
    said = at.get("@id") if isinstance(at, dict) else ""
    return said if isinstance(said, str) else ""


def _weight_of(edge: dict) -> float:
    """An edge's weight, ConceptNet's one to five; the usual one where it is no number."""
    said = edge.get("weight", 1.0)
    try:
        return float(said) if isinstance(said, (int, float)) else 1.0
    except OverflowError:
        return 1.0


async def _fetch_conceptnet(concept: str, *, limit: int, client: _actions.Session) -> list[dict]:
    src: KBSource = default_registry.get("conceptnet")
    url = f"{src.endpoint}/c/en/{concept}"
    r = await client.get(url, kind="seed_conceptnet", params={"limit": limit}, timeout=10.0,
                         target=f"{src.endpoint}/c/en/{{word}}")          # CM-6: the row holds no word that was sent
    r.raise_for_status()
    return _outside.listed(_outside.answer_of(r).get("edges"))


async def seed_conceptnet(
    concepts: list[str],
    *,
    confirmed: bool,
    store: TripleStore,
    per_concept_limit: int = 20,
    granularity: Granularity = Granularity.TOPIC,
    action_store=None,
    trigger=None,
    marks=None,
) -> SeedResult:
    """Fetch ConceptNet edges for each concept and persist as triples.

    W10b — every request is a recorded runtime action (`action_store`, the
    request's `trigger`): with no record to write, nothing is sent; a record
    that cannot be written stops the seed there (`ActionNotRecorded`, carrying
    the count seeded before it).

    Returns `SeedResult(seeded, warnings, refusals)`. `warnings` surfaces
    per-concept HTTP failures (5xx, 4xx) and network errors so the caller can
    show them to the user instead of returning a silent zero (Fix 3);
    `refusals` does the same for rows the ingest gate declined. ConceptNet is
    the likeliest of the three to produce them — it is an open crowd-sourced
    graph and its labels are not shaped for this store.
    """
    if not confirmed:
        raise SeedRefused("seed_conceptnet requires confirmed=True (Law 3)")
    if action_store is None or trigger is None:
        raise _actions.ActionNotRecorded("action_not_recorded: a ConceptNet seed with no record to write sent nothing")

    added: list[tuple[int, str]] = []
    warnings: list[str] = []   # Fix 3 — function-local so concurrent calls don't bleed
    refusals: list[str] = []
    async with _actions.session(store=action_store, trigger=trigger) as client:
        for concept in concepts:
            try:
                edges = await _fetch_conceptnet(concept, limit=per_concept_limit, client=client)
            except _actions.ActionNotRecorded as e:
                e.seeded = _kept(store, added, refusals, marks)
                raise
            except _actions.HTTPStatusError as e:
                warnings.append(
                    f"{concept}: HTTP {e.response.status_code} from ConceptNet"
                )
                continue
            except (_actions.HTTPError, OSError) as e:
                warnings.append(
                    f"{concept}: network error — {type(e).__name__}"
                )
                continue
            except ValueError as e:                     # CM-6: an answer that is none is this word's, and the others go on
                warnings.append(f"{concept}: ConceptNet failed — {_outside.why_not(e)}")
                continue
            for e in edges:
                start, end = (_normalise_concept(_id_of(e, part)) for part in ("start", "end"))
                rel = _normalise_relation(_id_of(e, "rel"))
                if not (start and end and rel):
                    continue
                weight = min(1.0, max(0.05, _weight_of(e) / 5.0))
                try:
                    claim = store.add(
                        subject=start, relation=rel, object=end,
                        weight=weight, tier=2, granularity=granularity,
                        source="conceptnet", marks=marks,
                    )
                except BeliefRejected as rej:
                    _record(refusals, concept, rej)
                    continue
                added.append((claim, f"{concept}: {start} {rel} {end}"))
    seeded = _kept(store, added, refusals, marks)
    return SeedResult(seeded, warnings, _cap(refusals))


async def seed_wikidata(
    concepts: list[str],
    *,
    confirmed: bool,
    store: TripleStore,
    per_concept_limit: int = 20,
    granularity: Granularity = Granularity.TOPIC,
    action_store=None,
    trigger=None,
    marks=None,
) -> SeedResult:
    """Fetch Wikidata triples for each concept via SPARQL.

    W10b — both requests a concept takes are recorded runtime actions, as
    `seed_conceptnet`'s are: with no record to write nothing is sent, and a
    record that cannot be written stops the seed there.

    CM-6 — it no longer guesses which item a word means. Its statements are
    stored where exactly one of the first `NAMED` items that Wikidata gives for
    the word bears it, as its name, as another name of it or as its id
    (`Q308`). Where several do, and where none does, nothing is stored and the
    warning names them; the console's "Bring in facts" asks which
    (`backend/kb/outside.py`).

    Step 1: resolve concept string → QID via wbsearchentities API
    Step 2: SPARQL query for that QID's direct claims
    Step 3: parse bindings → triples → store.add()

    Returns `SeedResult` — P1/F-10 parity with seed_conceptnet: per-concept
    network failures surface as warnings instead of a silent seeded:0, and
    gate refusals surface as refusals rather than aborting the run. Wikidata
    labels are free text (`rel.lower().replace(" ", "_")[:40]` is the only
    shaping), so a refusal here is entirely reachable. The Wikidata URL is
    read from the KB source registry; the
    wbsearchentities endpoint lives on the same host so we derive it rather
    than hardcoding.
    """
    if not confirmed:
        raise SeedRefused("seed_wikidata requires confirmed=True (Law 3)")
    if action_store is None or trigger is None:
        raise _actions.ActionNotRecorded("action_not_recorded: a Wikidata seed with no record to write sent nothing")

    warnings: list[str] = []
    refusals: list[str] = []

    src: KBSource = default_registry.get("wikidata")
    # `src.endpoint` is the SPARQL endpoint, e.g.
    # https://query.wikidata.org/sparql. The wbsearchentities API lives at
    # https://www.wikidata.org/w/api.php — derive from the same scheme/host.
    from urllib.parse import urlsplit, urlunsplit
    parts = urlsplit(src.endpoint)
    api_url = urlunsplit((parts.scheme, "www.wikidata.org", "/w/api.php", "", ""))
    added: list[tuple[int, str]] = []

    async with _actions.session(
        store=action_store, trigger=trigger,
        headers={
            "User-Agent": (
                "NEXUS-Cognitive-Substrate/1.0 "
                "(https://github.com/Slickfish/talima; "
                "operator-contact@nexus.local) "
                "httpx/0.27"
            ),
            "Accept": "application/json",
        },
        timeout=15.0,
    ) as client:
        for concept in concepts:
            # Step 1 — resolve to QID
            try:
                r = await client.get(api_url, kind="seed_wikidata", params={
                    "action":   "wbsearchentities",
                    "search":   concept,
                    "language": "en",
                    "format":   "json",
                    "limit":    NAMED,
                }, timeout=15.0)
                r.raise_for_status()
                results = _outside.items_in(r)
                if not results:
                    warnings.append(f"{concept}: no Wikidata entity match")
                    continue
                word = concept.strip().casefold()
                bear_it = [m for m in results if word in (
                    _outside.text_of(m.get("label")).casefold(), m["id"].casefold(),
                    _outside.text_of(m["match"].get("text")).casefold() if isinstance(m.get("match"), dict) else "")]
                if len(bear_it) != 1:
                    named = [f"{m['id']} ({m.get('label') or 'no name'}, {m.get('description') or 'no description'})" for m in bear_it or results]
                    warnings.append(f"{concept}: " + ("several items are called that" if bear_it else "no item is called exactly that")
                                    + ", and nothing was stored: " + "; ".join(named[:7]) + (f"; and {len(named) - 7} more" if len(named) > 7 else ""))
                    continue
                qid = bear_it[0]["id"]
            except _actions.ActionNotRecorded as e:
                e.seeded = _kept(store, added, refusals, marks)
                raise
            except (_actions.HTTPError, OSError) as e:
                warnings.append(
                    f"{concept}: QID lookup failed — {type(e).__name__}")
                continue
            except ValueError as e:                     # CM-6: an answer that is none is this word's, and the others go on
                warnings.append(f"{concept}: QID lookup failed — {_outside.why_not(e)}")
                continue

            # Step 2 — SPARQL for direct claims
            sparql = f"""
            SELECT ?propLabel ?valueLabel WHERE {{
              wd:{qid} ?prop ?value .
              ?propEntity wikibase:directClaim ?prop .
              ?propEntity rdfs:label ?propLabel . FILTER(LANG(?propLabel)="en")
              ?value rdfs:label ?valueLabel . FILTER(LANG(?valueLabel)="en")
            }} LIMIT {per_concept_limit}
            """
            try:
                r = await client.get(
                    src.endpoint, kind="seed_wikidata",
                    params={"query": sparql, "format": "json"},
                    headers={"Accept": "application/sparql-results+json"},
                    timeout=15.0,
                )
                r.raise_for_status()
                said = _outside.said_in(r)
            except _actions.ActionNotRecorded as e:
                e.seeded = _kept(store, added, refusals, marks)
                raise
            except (_actions.HTTPError, OSError) as e:
                warnings.append(
                    f"{concept}: SPARQL query failed — {type(e).__name__}")
                continue
            except ValueError as e:
                warnings.append(f"{concept}: SPARQL query failed — {_outside.why_not(e)}")
                continue

            for rel, obj in said:
                rel_norm = rel.lower().replace(" ", "_")[:40]
                try:
                    claim = store.add(
                        subject=concept,
                        relation=rel_norm,
                        object=obj,
                        weight=0.7,
                        tier=2,
                        granularity=granularity,
                        source="wikidata",
                        marks=marks,
                    )
                except BeliefRejected as rej:
                    _record(refusals, concept, rej)
                    continue
                added.append((claim, f"{concept}: {concept} {rel_norm} {obj}"))

    seeded = _kept(store, added, refusals, marks)
    return SeedResult(seeded, warnings, _cap(refusals))


def seed_offline_fixture(
    store: TripleStore,
    *,
    confirmed: bool,
    granularity: Granularity = Granularity.TOPIC,
    marks=None,
) -> SeedResult:
    """Tiny offline fixture so tests + first-run UX work without network.
    Mirrors the shape of ConceptNet output.

    Returns a `SeedResult` like the other two, though its ten rows are
    hardcoded and pass the gate today. That is the reason to report rather
    than the reason to skip: if a future gate rule refuses one of them, the
    fixture would otherwise shrink silently and every caller that trusts the
    returned count would keep agreeing with itself.
    """
    if not confirmed:
        raise SeedRefused("seed_offline_fixture requires confirmed=True (Law 3)")

    fixture = [
        ("cat", "is_a", "mammal", 0.95),
        ("cat", "capable_of", "purr", 0.7),
        ("dog", "is_a", "mammal", 0.95),
        ("dog", "capable_of", "bark", 0.85),
        ("python", "is_a", "programming_language", 0.9),
        ("python", "used_for", "machine_learning", 0.8),
        ("fastapi", "is_a", "web_framework", 0.85),
        ("fastapi", "used_for", "api_serving", 0.8),
        ("ollama", "is_a", "model_server", 0.9),
        ("ollama", "hosts", "deepseek_r1", 0.7),
    ]
    added: list[tuple[int, str]] = []
    refusals: list[str] = []
    for s, r, o, w in fixture:
        try:
            claim = store.add(
                subject=s, relation=r, object=o, weight=w,
                tier=1, granularity=granularity, source="offline_fixture", marks=marks,
            )
        except BeliefRejected as rej:
            _record(refusals, "offline_fixture", rej)
            continue
        added.append((claim, f"offline_fixture: {s} {r} {o}"))
    seeded = _kept(store, added, refusals, marks)
    return SeedResult(seeded, [], _cap(refusals))


def seed_conceptnet_sync(*args, **kwargs) -> SeedResult:
    """Synchronous wrapper. Returns the same `SeedResult` as the async
    function (Fix 3)."""
    return asyncio.run(seed_conceptnet(*args, **kwargs))
