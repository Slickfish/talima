"""UI-0 B4 (Amendment 14) — a view is bound to one level.

A view never mixes classifications. A list is over a set: every record, every
record that injected a claim, every claim held at an instant, the frames of
the turns in the event ring. When the set carries more than one level, "not
declared" counting as its own, the list is refused by name with the levels
named, and `classification=` asks for one of them. THE SET IS JUDGED, NEVER
THE PAGE: a page of one record always fits one level.

THE ASSOCIATION GRAPH CANNOT BE SPLIT. Its nodes are the words of every turn's
question and of the claims each turn retrieved, and nothing records which turn
a word came from. So what shows it (the graph, the memory column, the
curiosity list, a sealed block's hub names, a turn's frames that name what the
graph activated) is shown while every turn behind it carried one level, and
not at all once they carry more. So are the relation trails' names, laid over
every turn's claims with no turn kept. An association row of the store
(`co_activated`, `recurring_query_term`) holds the same words: it is at the
graph's level, or it is withheld and counted. The store keeps each level a
turn has carried (`turn_levels`), a marking before the turn's first word, so a
turn that left no record counts, and a restart forgets none.

A RECORD IS AT THE LEVEL ITS SOURCES ARE AT NOW. It keeps the classification it
was sealed with; a source marked higher since raises the record in every view,
with its events, its acts and its question (`records_raised`).

A STATUS IS SERVED, and withholds by name what it cannot place. The words it
does show are at one level, and it says which when that is a marking.

Where nothing is marked, a view gains two keys and changes in nothing else: it
is at "not declared", and there is no other level. This is a rule about what
is put on one screen, not access control: whoever holds the token can ask for
each level in turn. Held by `tests/test_ui0_one_level.py`.
"""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, replace

from backend.classification import LEVELS, NOT_DECLARED, UNKNOWN, above, highest
from backend.kb import as_of as _as_of
from backend.kb.recalibration import acts_on, provenance_for, supersede_acts
from backend.kb.schema import SUBSTRATE_RELATIONS
from backend.tools.search import standing_leaves

MIXED = "mixed_classification"
#: What `classification=` takes on a view: the six levels, and what nobody marked.
VALID = (*LEVELS, NOT_DECLARED)
ASK = "a view is bound to one level: ask again with classification= set to one of these"
NO_SPLIT = ("this shows the association graph, whose words come from every turn, and nothing records which turn a "
            "word came from: it is shown only while every turn carries one level")
#: The frames of a turn that name what the association graph activated or asks about.
GRAPH_FRAMES = frozenset({"graph_activating", "prediction_generated", "prediction_error", "curiosity_surfaced"})


class ViewRefused(Exception):
    """A view that cannot be shown as asked. The app answers it with
    `payload()` at `status`, in one place, so no route can forget to."""
    status = 409

    def payload(self) -> dict:
        raise NotImplementedError


class MixedClassification(ViewRefused):
    """More than one level where a view shows one."""

    def __init__(self, levels, hint: str = ASK) -> None:
        self.levels, self.hint = ordered(levels), hint
        super().__init__(f"{MIXED}: {', '.join(self.levels)} ({hint})")

    def payload(self) -> dict:
        return {"refused": MIXED, "levels": self.levels, "hint": self.hint}


class UnknownLevel(ViewRefused):
    """A level a view cannot be bound to: a client error, in the shape a marking's is."""
    status = 422

    def __init__(self, value: str) -> None:
        self.value = value
        super().__init__(f"{UNKNOWN}: {value!r} is none of {', '.join(VALID)}")

    def payload(self) -> dict:
        return {"error": UNKNOWN, "classification": self.value, "valid": list(VALID)}


@dataclass(frozen=True)
class View:
    """The one level a view shows, and the levels its set also holds."""
    level: str = NOT_DECLARED
    others: tuple = ()

    def declared(self) -> dict:
        return {"classification": self.level, "other_levels": list(self.others)}

    def covers(self, value: "str | None") -> bool:
        """Whether something marked `value` may stand beside what this view
        shows: nobody marked it, or its level is no higher (a SECRET record
        lists its OFFICIAL sources)."""
        return not above(level_of(value), level_of(self.level))


def named(value: "str | None") -> str:
    return value or NOT_DECLARED


def level_of(name: "str | None") -> "str | None":
    return None if name == NOT_DECLARED else name


def ordered(levels) -> list:
    """Each level once, lowest first, what nobody marked last."""
    return sorted({named(v) for v in levels}, key=VALID.index)


def top(levels) -> str:
    """The highest of `levels`, where "not declared" says nothing."""
    return named(highest(map(level_of, levels)))


def bind(levels, selector: "str | None" = None, *, hint: str = ASK) -> View:
    """The view over a set that carries `levels`: the level asked for, or the
    only one there is. Raises when there are several and none was asked for,
    and for a level that is none."""
    held, want = ordered(levels), (selector or "").strip()
    if want and want not in VALID:
        raise UnknownLevel(selector)
    if not want and len(held) > 1:
        raise MixedClassification(held, hint)
    chosen = want or (held[0] if held else NOT_DECLARED)
    return View(chosen, tuple(lvl for lvl in held if lvl != chosen))


def pick(items, levels, selector: "str | None") -> tuple:
    """`items` bound to one level by `levels`, one beside each: (those shown,
    the view, how many were withheld because their level cannot be told)."""
    levels = list(levels)
    view = bind([lvl for lvl in levels if lvl is not None], selector)
    return [i for i, lvl in zip(items, levels) if lvl == view.level], view, levels.count(None)


def counted(key: str, n: int) -> dict:
    """A count, said only when there is something to count."""
    return {key: n} if n else {}


# ---------- the turns, and the graph their words are in ----------

#: The entries of the event ring made so far by the turn whose frames this task is making (`turn_frames`).
CURRENT: "ContextVar[list | None]" = ContextVar("turn_entries", default=None)


def turn_levels(services) -> list:
    """Every level a turn here has carried, so every level the association graph may hold the words of: what the store
    has kept of each since its first word, and the records', for an instance older than that."""
    return ordered([*services.store.turn_levels(), *services.lineage.levels()])


def graph_view(services) -> View:
    """The level the association graph is shown at. Raises when there are several."""
    return bind(turn_levels(services), hint=NO_SPLIT)


def graph_level(services) -> "str | None":
    """The graph's one level; None when it has several, and nothing of it is shown."""
    levels = turn_levels(services)
    return None if len(levels) > 1 else (levels or [NOT_DECLARED])[0]


def nothing_marked(services) -> bool:
    """No turn and no claim carries a marking, so everything is at one level."""
    return not services.store.marked() and graph_level(services) == NOT_DECLARED


def event_name(frame: str) -> str:
    return frame.split("\n", 1)[0].removeprefix("event: ")


async def turn_frames(services, declared: "str | None", frames):
    """A turn's `(frame, state)` pairs. A frame that names what the graph
    activated comes back empty unless every turn so far carried the one level
    this turn is known to carry (its request's and its history's), and is
    counted."""
    at = top([named(declared), named(services.state.history_classification)])
    CURRENT.set([])
    try:
        async for frame, state in frames:
            if event_name(frame) in GRAPH_FRAMES and graph_level(services) != at:
                services.frames_withheld += 1
                frame = ""
            yield frame, state
    finally:
        CURRENT.set(None)


def hold_cards(services, declared: "str | None") -> list:
    """Take out of the queue the cards about a claim marked above this turn,
    before the turn drains it. The caller puts them back when the turn ends:
    each waits for a turn at its own level."""
    waiting = services.pending_alerts
    about = [p.get("belief_id") if isinstance(p, dict) else None for p in waiting]
    if not any(bid is not None for bid in about):
        return []
    marks = services.store.marks_in_force(about)
    at = View(top([named(declared), named(services.state.history_classification)]))
    held = [p for p, bid in zip(waiting, about) if not at.covers(marks.get(bid, {}).get("classification"))]
    waiting[:] = [p for p in waiting if not any(p is h for h in held)]
    return held


# ---------- the lists ----------

def claim_level(marked: "str | None", association: bool, graph: "str | None") -> "str | None":
    """One claim's level: its own marking, and for an association row the
    graph's too, whichever is higher. None when it cannot be told."""
    if not association:
        return named(marked)
    return None if graph is None else top([named(marked), graph])


def claim_levels(services, relations: dict) -> dict:
    """`{claim id: its level, or None}` for `{claim id: its relation}`."""
    marks = services.store.marks_in_force(relations)
    rows = {bid: rel in SUBSTRATE_RELATIONS for bid, rel in relations.items()}
    graph = graph_level(services) if any(rows.values()) else NOT_DECLARED
    return {bid: claim_level(marks.get(bid, {}).get("classification"), row, graph) for bid, row in rows.items()}


def act_levels(services, abouts: list, *, words: bool = False) -> list:
    """What each act is at, for `(the claims it is about, the record it names or "")`: the highest level of them all.
    Nothing says what a record that is not here was at. What a person wrote with it in hand (`words`) is then at none;
    that they acted on the claims is at the claims' own level, so that one they replaced is not told as in force."""
    if nothing_marked(services):
        return [NOT_DECLARED] * len(abouts)
    marks = services.store.marks_in_force(set().union(*(claims for claims, _ in abouts)))
    records = services.lineage.levels_of({record for _, record in abouts if record})
    return [None if words and record and record not in records else
            top([named(records.get(record)), *(named(marks.get(i, {}).get("classification")) for i in claims)])
            for claims, record in abouts]


def superseded(services, view: View, ts: float = float("inf")) -> dict:
    """`{claim id: when it was first superseded}` on or before `ts`, by the acts `view` covers. That a claim nobody
    marked is no longer so can be what a SECRET answer says: an act on that answer is at its level, and below it the
    claim reads as it did. Said on every record there (`higher_levels`), whether or not there is such an act."""
    acts = supersede_acts(services.store.conn, ts)
    levels = act_levels(services, [(a.claims, a.lineage_id) for a in acts]) if acts else []
    return _as_of.supersede_times([a for a, lvl in zip(acts, levels) if view.covers(lvl)])


def untold(services, claim_ids, view: View) -> frozenset:
    """The acts on these claims that `view` does not cover, by id: what is counted of a claim there leaves them out."""
    acts = acts_on(services.store.conn, claim_ids)
    levels = act_levels(services, [(a.claims, a.lineage_id) for a in acts]) if acts else []
    return frozenset(a.event_id for a, lvl in zip(acts, levels) if not view.covers(lvl))


def higher_levels(services, view: View) -> list:
    """The levels above `view` that a turn here has carried or a claim here is marked with."""
    return [lvl for lvl in ordered([*turn_levels(services), *services.store.levels_marked()]) if not view.covers(lvl)]


def held_claims(services, ts: float, selector: "str | None", *, limit: int, offset: int, **filters) -> tuple:
    """As-of, bound to one level: (the page, the total, what the answer says of its level)."""
    conn, graph = services.store.conn, graph_level(services)
    groups = _as_of.groups_held(conn, ts, **filters)
    levels = [claim_level(g["marked"], g["association"], graph) for g in groups]
    shown, view, _ = pick(groups, levels, selector)
    rows, total = _as_of.held_at(conn, ts, limit=limit, offset=offset, **filters,
                                 groups=None if len(shown) == len(groups) else shown,
                                 superseded=superseded(services, view, ts))
    return rows, total, {**view.declared(), **counted("withheld_associations",
                                                      sum(g["n"] for g, lvl in zip(groups, levels) if lvl is None))}


def recall(services, belief_id: int, selector: "str | None", *, limit: int, offset: int) -> dict:
    """The recall's parts, bound to one level: the records that injected the
    claim, and the claim itself unless it is marked above the view."""
    triple = services.store.get_by_id(belief_id)
    own = None if triple is None else claim_levels(services, {triple.id: triple.relation})[triple.id]
    levels = services.lineage.levels_injecting(belief_id)
    view = bind(levels or ([own] if own is not None else []), selector)
    rows, total = services.lineage.records_injecting(belief_id, limit=limit, offset=offset, level=view.level)
    shown = triple is not None and own is not None and view.covers(own)
    claim = {"subject": triple.subject, "relation": triple.relation, "object": triple.object,
             "source": triple.source, "archived": bool(getattr(triple, "archived", False))} if shown else None
    return {"belief_id": belief_id, "resolved": triple is not None, "claim": claim,
            **({"claim_withheld": own or MIXED} if triple is not None and not shown else {}),
            "records": rows, "total": total, "limit": limit, "offset": offset, **view.declared()}


def provenance(services, belief_id: int, selector: "str | None") -> dict:
    """What moved one claim's weight, bound to one level. What a person wrote
    is at the highest level of what they wrote about: the claim, the others
    they named with it, and the record; an act on a record that is not here is
    at none, withheld and counted. The weights are the claim's, whichever acts
    are shown."""
    trace = provenance_for(services.store, services.recalibration, belief_id=belief_id)
    acts = [*trace.steps, *trace.refused]
    about = [(a.outcome.references or {}) if a.outcome is not None else {} for a in acts]
    levels = act_levels(services, [({belief_id, *map(int, refs.get("belief_ids") or ())}, str(refs.get("lineage_id") or ""))
                                   for refs in about] or [({belief_id}, "")], words=True)
    shown, view, withheld = pick(acts, levels, selector) if acts else ([], bind(levels, selector), 0)
    return {**replace(trace, steps=tuple(a for a in shown if a.applied),
                      refused=tuple(a for a in shown if not a.applied)).to_dict(),
            **view.declared(), **counted("withheld_acts", withheld)}


def in_force(services, rec) -> str:
    """The level one record's own answer is at. Its classification was the
    highest of what the model was shown, and is sealed; a source of it marked
    since is among the words shown now, so the highest of the two is said."""
    marks = services.store.marks_in_force([i["belief_id"] for i in rec.injected if i.get("belief_id") is not None])
    return top([named(rec.classification), *(named(m.get("classification")) for m in marks.values())])


def settle(services, entry: dict) -> dict:
    """An entry of the event ring, with the id of the record it belongs to:
    None until its turn's `done`, the last frame, names that for every entry
    of the turn; None for one made outside a turn."""
    turn, entry["record"] = CURRENT.get(), None
    if turn is not None:
        turn.append(entry)
        if entry["event"] == "done" and entry["data"].get("lineage_id"):
            for one in turn:
                one["record"] = entry["data"]["lineage_id"]
    return entry


def recent_events(services, selector: "str | None", since: float) -> dict:
    """The event ring, bound to one level. A turn's events are at the level its
    record is at now, and at none until the record is written: what the turn is
    shown can still raise it. The frames that name what the graph activated are
    at none while the turns carry several levels."""
    ring, plain, graph = list(services.recent_events), nothing_marked(services), graph_level(services)
    levels = {} if plain else services.lineage.levels_of(e["record"] for e in ring if e.get("record"))

    def at(entry) -> "str | None":
        if plain:
            return NOT_DECLARED
        if graph is None and entry["event"] in GRAPH_FRAMES or entry.get("record") not in levels:
            return None
        return named(levels[entry["record"]])
    shown, view, withheld = pick(ring, map(at, ring), selector)
    return {"events": [{k: v for k, v in e.items() if k != "record"} for e in shown if e["timestamp"] > since],
            **view.declared(), **counted("withheld_events", withheld)}


def pending_queries(services, selector: "str | None" = None, *, own: "str | None" = None) -> dict:
    """The questions waiting for a search, each at the level of the turn that
    asked it; one no record holds is at none once anything is marked. With
    `own`, the question a caller has just said yes or no to: the answer is
    bound to that one's level, "not declared" when no record holds it, and is
    never refused, for the choice is made already."""
    queries = standing_leaves(services.search_consents)
    asked, plain = services.lineage.levels_asked({*queries, *([own] if own else [])}), nothing_marked(services)

    def at(query) -> "str | None":
        if query in asked:
            return top(named(v) for v in asked[query])
        return NOT_DECLARED if plain or query == own else None
    shown, view, withheld = pick(queries, map(at, queries), at(own) if own else selector)
    return {"pending": shown, **view.declared(), **counted("withheld_queries", withheld)}


def unit_events(services, work_unit: "str | None", selector: "str | None", limit: int) -> dict:
    """A unit's closes and reopens (every unit's when none is named), each at
    the highest level of the records it names; one that names none is at "not
    declared". What the consistency check says of another level's is counted."""
    events, said = services.work_units.events(work_unit), services.work_units.verify_events()
    names = [[*(e["lineage_ids"] if isinstance(e["lineage_ids"], list) else ()), e["asserted_on"]] for e in events]
    levels = services.lineage.levels_of(i for ids in names for i in ids if i)
    shown, view, _ = pick(events, [top(named(levels.get(i)) for i in ids) for ids in names], selector)
    if view.others:
        ours = {e["event_id"] for e in shown} | {e["work_unit_id"] for e in shown}
        kept = [p for p in said["problems"] if ours & {p.get("event_id"), p.get("work_unit_id")}]
        said = {**said, "problems": kept, **counted("problems_withheld", len(said["problems"]) - len(kept))}
    return {"events": shown[-limit:], "total": len(shown), "consistency": said, **view.declared()}


def review_pairs(services, candidates: list, flagged: "list | None", selector: "str | None") -> dict:
    """The near-duplicate pairs and the claims flagged as reversed, one view
    over both. A pair takes the higher marking of its two claims."""
    relations = {side["id"]: side["relation"] for c in candidates for side in (c["triple_a"], c["triple_b"])}
    relations = {**{f["belief_id"]: f.get("relation", "") for f in flagged or ()}, **relations}
    levels = claim_levels(services, relations)

    def of_pair(c) -> "str | None":
        sides = [levels[c["triple_a"]["id"]], levels[c["triple_b"]["id"]]]
        return None if None in sides else top(sides)
    items = [("pair", c, of_pair(c)) for c in candidates] + [("claim", f, levels[f["belief_id"]]) for f in flagged or ()]
    shown, view, withheld = pick(items, [lvl for _, _, lvl in items], selector)
    return {**({"reversed": [i for kind, i, _ in shown if kind == "claim"]} if flagged is not None else {}),
            "candidates": [i for kind, i, _ in shown if kind == "pair"],
            **view.declared(), **counted("withheld_pairs", withheld)}


def open_questions(services, offers: list, selector: "str | None") -> dict:
    """The questions about claims that nobody has answered (UF-1), at one level: each is at its claim's."""
    levels = claim_levels(services, {o["belief_id"]: o["relation"] for o in offers})
    shown, view, withheld = pick(offers, [levels[o["belief_id"]] for o in offers], selector)
    return {"questions": shown, **view.declared(), **counted("withheld_questions", withheld)}


def unindexed_sample(services, selector: "str | None", n: int = 10) -> dict:
    """The first few claims no question can reach by meaning, at one level.
    With several and none asked for, the counts beside it still answer: the
    sample is withheld and the levels are named."""
    index = services.semantic
    if index is None or nothing_marked(services):
        rows, view, withheld = ([] if index is None else index.unindexed(limit=n)), bind([], selector), 0
        shown = rows if view.level == NOT_DECLARED else []
    else:
        rows = index.unindexed(limit=services.store.count())
        levels = claim_levels(services, services.store.relations_of(i for i, _ in rows))
        try:
            shown, view, withheld = pick(rows, [levels[i] for i, _ in rows], selector)
        except MixedClassification as e:
            return {"sample_unindexed": None, "sample_unindexed_withheld": MIXED, "levels": e.levels, "hint": e.hint}
    return {"sample_unindexed": [{"triple_id": i, "surface": s} for i, s in shown[:n]],
            **view.declared(), **counted("withheld_associations", withheld)}


# ---------- a status that carries a few such words ----------

def withhold(said: dict, keys) -> dict:
    """`said`, with what it holds under each of `keys` withheld by name."""
    held = [k for k in keys if said.get(k)]
    return {**said, **dict.fromkeys(held), **{f"{k}_withheld": MIXED for k in held}}


def at_level(level: "str | None") -> dict:
    """The one level a status shows its words at, said when it is a marking: where nothing is marked, a status is what
    it was."""
    return {} if level in (None, NOT_DECLARED) else {"classification": level}


def hub_names(services, block: "dict | None") -> dict:
    """A sealed block as `/chain/status` shows it: its hubs are the graph's words."""
    level = graph_level(services)
    if block and block.get("fingerprint") and level is None:
        block = {**block, "fingerprint": withhold(block["fingerprint"], ["top_hub_nodes"])}
    return {"latest_block": block, **at_level(level)}


def trails(services) -> dict:
    """The relation trails' status. A trail joins the relations of a turn's
    claims and keeps no turn, so its pairs' names go the way of the graph's
    words; the counts stay."""
    said, level = services.trails.status(), graph_level(services)
    if level is None:
        said = withhold(said, [k for k, v in said.items() if isinstance(v, list)])
    return {**said, **at_level(level)}


#: What a cycle's result may say in words while the turns carry several levels, and why each quotes nothing of a turn's.
#: Every other field that is not a number is withheld by name: a refusal quotes the claim it refused, an error may
#: quote whatever raised it, and a field added later is withheld until someone answers for it here.
CYCLE_SAYS = {
    "skipped_reason": "one of two words", "snapshot_skipped_reason": "one of five words",
    "governance_skipped_reason": "one of a closed set", "sealed_block_kind": "one of two words",
    "curiosity_placement": "one of two words", "dedup_skipped_reason": "the provider's own reason, a constant",
    "semantic_index_skipped_reason": "the same", "snapshot_path": "a file named by its time",
    "archive_block_hash": "a hash", "rebalanced": "counts, by tier and by rule",
    "refusal_by_reason": "counts, by the gate's rule",
}


def cycle(services, said: "dict | None") -> "dict | None":
    """An idle cycle's result. A cycle works over every turn's words, so its texts are the graph's."""
    if said is None:
        return None
    level = graph_level(services)
    if level is None:
        said = withhold(said, [k for k, v in said.items() if k not in CYCLE_SAYS and not isinstance(v, (int, float))])
    return {**said, **at_level(level)}


def declaration(services) -> dict:
    """The `/cortex/stats.classification` block, derived on every read."""
    levels = turn_levels(services)
    return {"levels": levels, "graph_shown": len(levels) < 2, "frames_withheld": services.frames_withheld,
            "note": ("levels: what this instance's turns carry, `not declared` as its own. A list over several is "
                     "refused (mixed_classification) until one is asked for; the association graph is shown only "
                     "while there is one. frames_withheld counts, since this process started, the frames a turn's "
                     "stream left out for that reason")}
