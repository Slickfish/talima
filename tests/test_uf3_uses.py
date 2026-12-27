"""UF-3 (W13, B-17; run/specs/UF-3.md): consolidation counts the turns that used a pair, and not the signals that crossed it.

WHAT IS HELD
    D1     What a use is, term by term, and what is none.
    D2-D3  An episode, and the gate at its two edges. The old counters, planted as the instance has them, admit nothing.
    D4-D5  The counts through a save, a load and an older table; a freeze keeps none.
    D6-D7  `/kairos/status` says since when it counts; a row that is retrieved is not used by it (B-18).
    S3     The rig's days against the figures registered before the fix, and against a model that shares no code with the
           product; every use the record says there was is counted. C-48's answer.
    Guard  What may give a value to a field that the gate or the count reads, place by place in the backend's text; and, whatever the
           text says, that the server started, used for four days and started again leaves the model's counts in the graph and in
           its table, and no association but the pairs that have them.
    Witness: a gate that reads the crossings is named by the rig's table; a second way to move what the gate reads is named in
           twenty-six forms by the first half of the guard, and in nine by the second.
WHAT IS NOT HELD
    That two terms said in one turn belong together. Any instance's figures. A writer that is put together at run time and
    that neither a start, a turn nor a cycle runs, or that leaves nothing wrong after four such days.
"""
from __future__ import annotations

import ast
import asyncio
import contextlib
import json
import re
import time

import pytest

from backend.cortex.edges import SynapticEdge
from backend.memory.graph_store import HebbianGraphStore
from backend.memory.hippocampus import Hippocampus
from backend.memory.neocortex import Neocortex
from tests._tracked import REPO, tracked_backend
from tests.fixtures import cl_rig, uf_rig

NOW = 1_700_000_000.0
HOUR = 3600.0
REGISTERED = [(0, 76, 25, 4)] * 3 + [(0, 76, 25, 4)] * 3 + [(32, 76, 25, 4), (32, 76, 25, 13), (32, 76, 25, 13)]      # days 2 to 10
BEFORE = {7: (475, 76, 25, 4), 8: (546, 40, 19, 28), 9: (566, 39, 18, 28), 10: (691, 42, 19, 28)}


def graph_of(*pairs, **counted) -> Hippocampus:
    graph = Hippocampus()
    for source, target in pairs:
        graph.add_edge(SynapticEdge(source=source, target=target, **counted))
    return graph


# ---------------------------------------------------------------- D1, what a use is

@pytest.mark.parametrize("question, answer, pair, used", [
    ("does caffeine delay fatigue?", "", ("caffeine", "fatigue"), 1),
    ("what then?", "Caffeine delays fatigue.", ("caffeine", "fatigue"), 1),
    ("what of caffeine?", "It delays fatigue.", ("caffeine", "fatigue"), 1),
    ("which programming language?", "FastAPI, in Python.", ("programming_language", "python"), 1),
    ("what of the VO2-max?", "Interval training raises it.", ("interval training", "vo2 max"), 1),
    ("what of caffeine?", "I have nothing recorded on that.", ("caffeine", "fatigue"), 0),
    ("is a catastrophe near?", "The dog sleeps.", ("cat", "dog"), 0),
    ("what of interval training?", "It helps.", ("interval training", "interval"), 0),
    ("what of nexus?", "Nexus is here.", ("nexus", "Nexus"), 0),
    ("and what of the interval", "training helps strength", ("interval training", "strength"), 0),
    ("tell me what you know of caffeine", "", ("tell", "caffeine"), 0),
    ("", "", ("caffeine", "fatigue"), 0),
], ids=["both in the question", "both in the answer", "one in each", "an underscore", "a hyphen", "one of the two", "a word inside a word",
        "a term inside the other", "one term in two spellings", "a phrase across the two texts", "a word that says nothing", "nothing said"])
def test_d1_what_is_a_use_and_what_is_not(question, answer, pair, used):
    from backend.cortex.uses import count_uses
    graph = graph_of(pair)
    assert count_uses(graph, question, answer, now=NOW) == used
    assert (graph.get_edge(*pair).uses, graph.get_edge(*pair).episodes) == (used, used)


def test_d1_a_turn_uses_a_pair_once_and_every_pair_the_graph_holds_of_what_it_says():
    from backend.cortex.uses import count_uses
    graph = graph_of(("caffeine", "fatigue"), ("fatigue", "caffeine"), ("caffeine", "sleep"), ("sleep", "recovery"))
    assert count_uses(graph, "caffeine, caffeine and fatigue?", "Caffeine delays fatigue; fatigue returns.", now=NOW) == 2
    assert {(e.source, e.target) for e in graph.edges() if e.uses} == {("caffeine", "fatigue"), ("fatigue", "caffeine")}
    assert all(e.uses <= 1 for e in graph.edges())


class _Failing(cl_rig.Stub):
    """A model server that answers a turn with an error whose words hold both terms."""

    async def stream_pieces(self, model, messages, num_ctx):
        yield "error", "caffeine delays fatigue: out of memory"


class _Thinking(cl_rig.Stub):
    """A model whose reasoning says both terms and whose answer says neither."""

    async def stream_pieces(self, model, messages, num_ctx):
        self.calls += 1
        if self.calls % 2:
            yield "thinking", "caffeine delays fatigue, so"
            yield "content", "I cannot say."
        else:
            yield "content", "[]"


class _Inline(cl_rig.Stub):
    """The same from a server that leaves the reasoning in the answer's own stream, between its tags."""

    async def stream_pieces(self, model, messages, num_ctx):
        self.calls += 1
        yield "content", "<think>caffeine delays fatigue, so</think>I cannot say." if self.calls % 2 else "[]"


def test_d1_a_turn_that_retrieved_nothing_says_its_words_all_the_same(tmp_path):
    """Found by the model below: the stage that moves the weights does not run on such a turn, and the count sat in it."""
    with cl_rig.session(tmp_path) as live:
        graph = live.services.hippocampus
        graph.add_edge(SynapticEdge(source="resting heart rate", target="recovery time"))
        said, _lid = cl_rig.turn(live, 1, "and what does it reduce?")
        assert said.injected == () and "hebbian_update" not in said.frames, "non-vacuity"
    assert graph.get_edge("resting heart rate", "recovery time").uses == 1


def test_d1_an_mcp_clients_turn_counts_when_its_answer_is_recorded_and_once(tmp_path, monkeypatch):
    """The two-call turn: nothing at `nexus_retrieve`, for nobody has answered; at `nexus_record`, what the question and the
    client's own answer said; and nothing where the record could not be written, until it is."""
    from backend.mcp.mcp_server import NexusRuntime, RecordNotWritten
    monkeypatch.delenv("NEXUS_API_TOKEN", raising=False)
    monkeypatch.setenv("NEXUS_LEARNING", "live")

    async def turns() -> list:
        run = NexusRuntime.open(root=tmp_path / "mcp", owner="o")
        graph, seen = run.services.hippocampus, []
        graph.add_edge(SynapticEdge(source="caffeine", target="fatigue"))
        asked = await run.retrieve("what of coffee?")
        seen.append(graph.get_edge("caffeine", "fatigue").uses)
        await run.record(asked.retrieval_id, "Caffeine delays fatigue.", model="m")
        seen.append(graph.get_edge("caffeine", "fatigue").uses)
        asked = await run.retrieve("does caffeine delay fatigue?")
        with monkeypatch.context() as full:
            full.setattr(run.services.lineage, "record_turn", lambda **_turn: (_ for _ in ()).throw(OSError("no space left")))
            with pytest.raises(RecordNotWritten):
                await run.record(asked.retrieval_id, "It does.", model="m")
        seen.append(graph.get_edge("caffeine", "fatigue").uses)
        await run.record(asked.retrieval_id, "It does.", model="m")
        return [*seen, graph.get_edge("caffeine", "fatigue").uses]
    assert asyncio.run(turns()) == [0, 1, 1, 2]


@pytest.mark.parametrize("stub", [_Failing, _Thinking, _Inline])
def test_d1_an_errors_words_and_a_models_reasoning_use_nothing(tmp_path, stub):
    with cl_rig.session(tmp_path, stub=stub()) as live:
        graph = live.services.hippocampus
        graph.add_edge(SynapticEdge(source="caffeine", target="fatigue"))
        cl_rig._frames(live.client.post("/chat", headers=live.bearer, json={"message": "what should be drunk?"}))
        assert live.services.lineage.count() == 1 and graph.get_edge("caffeine", "fatigue").uses == 0
        cl_rig._frames(live.client.post("/chat", headers=live.bearer, json={"message": "does caffeine delay fatigue?"}))
        assert graph.get_edge("caffeine", "fatigue").uses == 1, "what was asked was said, whatever came back"


# ---------------------------------------------------------------- D2 and D3, episodes and the gate

def _used(uses: int, episodes: int, **more) -> SynapticEdge:
    """An edge used `uses` times over `episodes` half days, by the clock."""
    edge = SynapticEdge(source="caffeine", target="endurance", weight=0.6, **more)
    for i in range(uses):
        edge.mark_used(NOW + min(i, episodes - 1) * 12 * HOUR + i)
    assert (edge.uses, edge.episodes) == (uses, episodes)
    return edge


def _promoted(tmp_path, *edges) -> list:
    graph = Hippocampus()
    for edge in edges:
        graph.add_edge(edge)
    neocortex = Neocortex(tmp_path / "kb.db")
    try:
        n = neocortex.consolidate_from_hippocampus(graph)
        rows = [(t.subject, t.relation, t.object) for t in neocortex.store.all()]
        assert n == len(rows)
        return rows
    finally:
        neocortex.close()


def test_d2_an_episode_is_a_use_half_a_day_after_the_last_counted_one(monkeypatch):
    edge = SynapticEdge(source="a", target="b")
    opened = [edge.mark_used(NOW + hours * HOUR) for hours in (0, 1, 11.99, 12, 23, 24, 100)]
    assert opened == [True, False, False, True, False, True, True] and (edge.uses, edge.episodes) == (7, 4)
    assert (edge.first_used_at, edge.last_episode_at) == (NOW, NOW + 100 * HOUR)
    monkeypatch.setenv("NEXUS_REFRACTORY_HOURS", "0")
    assert edge.mark_used(NOW + 100 * HOUR) is True, "the window is E.2's setting, read when it is used"


@pytest.mark.parametrize("uses, episodes, admitted", [(7, 3, 1), (6, 3, 0), (7, 2, 0), (40, 2, 0), (8, 4, 1)])
def test_d3_the_gate_takes_seven_uses_over_three_episodes_and_no_less(tmp_path, monkeypatch, uses, episodes, admitted):
    monkeypatch.delenv("NEXUS_LEARNING", raising=False)
    assert _promoted(tmp_path, _used(uses, episodes)) == [("caffeine", "co_activated", "endurance")] * admitted


def test_d3_the_counters_an_instance_holds_from_before_admit_nothing(tmp_path, monkeypatch):
    """The commonest point on the operator's store: 19 crossings over 5 half days, and nobody said the two words."""
    monkeypatch.delenv("NEXUS_LEARNING", raising=False)
    crossed = [SynapticEdge(source=f"term {i}", target="caffeine", weight=0.9, fire_count=19, recurrence_count=5) for i in range(20)]
    assert _promoted(tmp_path, *crossed) == []


# ---------------------------------------------------------------- D4 and D5, what is kept

def test_d4_the_counts_are_kept_and_never_fall_under_a_stale_view(tmp_path, monkeypatch):
    monkeypatch.delenv("NEXUS_LEARNING", raising=False)
    store = HebbianGraphStore(tmp_path / "kb.db")
    graph = Hippocampus()
    graph.add_edge(_used(8, 3, fire_count=2, recurrence_count=1))
    store.save(graph)
    store.save(graph_of(("caffeine", "endurance"), uses=2, episodes=1, first_used_at=NOW + 9, last_episode_at=NOW + 9))
    store.save(graph_of(("caffeine", "endurance")))
    back = Hippocampus()
    assert store.load_into(back) == 1
    edge = back.get_edge("caffeine", "endurance")
    assert (edge.uses, edge.episodes, edge.first_used_at) == (8, 3, NOW)
    assert edge.last_episode_at == NOW + 24 * HOUR + 2 and (edge.fire_count, edge.recurrence_count) == (2, 1)
    store.close()


@pytest.mark.sqlite_only("an instance's older table is made with its own DDL in a SQLite file; Postgres gains the columns by the same statements")
def test_d4_an_older_table_opens_with_its_counters_as_they_were_and_no_use(tmp_path):
    import sqlite3
    conn = sqlite3.connect(tmp_path / "kb.db")
    conn.execute("CREATE TABLE hebbian_edges (source TEXT NOT NULL, target TEXT NOT NULL, weight REAL NOT NULL DEFAULT 0.5, fire_count INTEGER "
                 "NOT NULL DEFAULT 0, recurrence_count INTEGER NOT NULL DEFAULT 0, last_counted_at REAL NOT NULL DEFAULT 0.0, last_seen REAL NOT "
                 "NULL DEFAULT 0.0, demoted INTEGER NOT NULL DEFAULT 0, activation_type TEXT NOT NULL DEFAULT 'excitatory', decay_per_day REAL NOT "
                 "NULL DEFAULT 0.02, PRIMARY KEY (source, target))")
    conn.execute("INSERT INTO hebbian_edges (source, target, weight, fire_count, recurrence_count) VALUES ('caffeine', 'endurance', 0.7, 19, 5)")
    conn.commit()
    conn.close()
    for _again in range(2):
        store = HebbianGraphStore(tmp_path / "kb.db")
        graph = Hippocampus()
        store.load_into(graph)
        edge = graph.get_edge("caffeine", "endurance")
        assert (edge.fire_count, edge.recurrence_count, edge.weight) == (19, 5, 0.7), "nothing is rewritten"
        assert (edge.uses, edge.episodes, edge.first_used_at, edge.last_episode_at) == (0, 0, 0.0, 0.0)
        store.close()


def test_d4_an_edge_that_compaction_makes_carries_no_use():
    """Nobody said its two ends together, whatever the two edges it stands for were used for."""
    from backend.loop.compaction import graph_collapse
    graph = Hippocampus()
    for source, target in (("caffeine", "endurance"), ("endurance", "sleep")):
        graph.add_edge(SynapticEdge(source=source, target=target, weight=0.4, uses=9, episodes=4, recurrence_count=4))
    assert graph_collapse(graph) == 1
    made = graph.get_edge("caffeine", "sleep")
    assert (made.uses, made.episodes, made.recurrence_count) == (0, 0, 4)


# ---------------------------------------------------------------- D6 and D7, on the real app

@pytest.mark.memory_as_of("1.4.0")
def test_d5_and_d6_the_status_says_since_when_it_counts_and_a_freeze_keeps_none(tmp_path, monkeypatch):
    def counting(live):
        return live.client.get("/kairos/status", headers=live.bearer).json()["counting"]

    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    with cl_rig.session(tmp_path) as live:
        nothing = counting(live)
        assert (nothing["since"], nothing["pairs_used"], nothing["pairs_that_clear"]) == (None, 0, 0)
        assert (nothing["uses_needed"], nothing["episodes_needed"], nothing["kept"]) == (7, 3, False)
        cl_rig.turn(live, 1, "what is nexus?")
        assert counting(live)["pairs_used"] > 0 and "kept nowhere" in counting(live)["display"]
        base = time.time.base
    monkeypatch.setenv("NEXUS_LEARNING", "live")
    with cl_rig.session(tmp_path, base=base, fresh=False) as live:
        assert counting(live)["since"] is None, "what a frozen process counted went with it"
        before = time.time()
        cl_rig.turn(live, 1, "what is nexus?")
        said = counting(live)
        assert said["kept"] is True and before < said["since"] < time.time() and said["pairs_used"] > 0
        assert said["display"].startswith("counting uses since 2023-11-14") and ", 0 of them often enough" in said["display"]
        graph = live.services.hippocampus
        graph.add_edge(_used(7, 3))
        graph.add_edge(SynapticEdge(source="a crane", target="a pump", uses=9, episodes=2, first_used_at=NOW))
        assert counting(live)["pairs_that_clear"] == 1 and ", 1 of them often enough" in counting(live)["display"], "by both, or not at all"
        graph.graph.remove_edges_from([("caffeine", "endurance"), ("a crane", "a pump")])
    with cl_rig.session(tmp_path, base=base + 60, fresh=False) as live:
        assert counting(live)["since"] == said["since"] and counting(live)["pairs_used"] == said["pairs_used"], "kept through a restart"


@pytest.mark.memory_as_of("1.4.0")
def test_d7_a_row_that_is_retrieved_is_not_used_by_that(tmp_path, monkeypatch):
    """B-18: the search finds `training` by `train`, so the row comes back turn after turn, and crosses its own edge."""
    monkeypatch.setenv("NEXUS_LEARNING", "live")
    with cl_rig.session(tmp_path) as live:
        for _ in range(8):
            time.time.base += 13 * HOUR
            said, _lid = cl_rig.turn(live, 1, "train recover?")
        shown = [(row.subject, row.relation, row.object) for row in said.injected]
        edge = live.services.hippocampus.get_edge("training", "recovery")
    assert ("training", "co_activated", "recovery") in shown and edge.fire_count >= 7 and edge.recurrence_count >= 3, "non-vacuity"
    assert (edge.uses, edge.episodes) == (0, 0)


# ---------------------------------------------------------------- S3, the rig's days

@pytest.mark.memory_as_of("1.4.0")
def test_s3_the_rigs_days_are_the_ones_registered_before_the_fix(tmp_path, monkeypatch):
    model, seen = uf_rig.Model(), {}

    def then(live):
        graph = live.services.hippocampus
        seen["product"] = {(e.source, e.target): (e.uses, e.episodes) for e in graph.edges() if e.uses}
        seen["rows"] = {(t.subject, t.object) for t in live.services.store.all() if t.source == "hippocampus_consolidation"}
        seen["cited"], held = {}, {t.id: t for t in live.services.store.all()}
        for lid in [lid for day in days_so_far for lid in day.records]:
            used = {held[item["belief_id"]] for item in live.services.lineage.get(lid).injected if item["cited"]}
            for pair in {(t.subject, t.object) for t in used}:                 # two claims may say two things of one pair
                seen["cited"][pair] = seen["cited"].get(pair, 0) + 1

    days_so_far = []
    real = uf_rig.day
    monkeypatch.setattr(uf_rig, "day", lambda live, mode, *a: [d := real(live, mode, *a), days_so_far.append(d) if mode == "live" else None][0])
    days = uf_rig.frozen_then_live(tmp_path, monkeypatch, model=model, then=then)
    assert [d.row for d in days[1:]] == REGISTERED
    assert days[4].moved == (17, 14), "what the first live cycle moves is not this fix's"
    assert seen["product"] == {pair: (model.uses[pair], model.episodes[pair]) for pair in model.uses}
    assert len(model.clear()) == 32 and set(model.clear()) <= seen["rows"] and len(seen["rows"]) == 34, "two were seeded"
    two = {p: n for p, n in seen["cited"].items() if not set(uf_rig.words(p[0])) <= set(uf_rig.words(p[1])) and not set(uf_rig.words(p[1])) <= set(uf_rig.words(p[0]))}
    assert len(two) > 5 and all(seen["product"][pair][0] >= n for pair, n in two.items()), "every use the record tells of is counted"


@pytest.mark.memory_as_of("1.4.0")
def test_witness_a_gate_that_counts_crossings_is_named_by_the_rigs_table(tmp_path, monkeypatch):
    from backend.memory import neocortex
    monkeypatch.setattr(neocortex, "clears", lambda edge, uses, episodes: edge.fire_count >= uses and edge.recurrence_count >= episodes)
    days = uf_rig.frozen_then_live(tmp_path, monkeypatch)
    differ = {n: d.row for n, d in enumerate(days, 1) if n > 1 and d.row != REGISTERED[n - 2]}
    assert differ == BEFORE, "the defect as it was measured before the fix"


def _function(source: str, name: str):
    return next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == name)


def read_by_the_gate(sources: dict) -> set:
    """What `clears` reads of an edge, and what the edge's own count reads of it to move that: derived, so that a gate or a count
    that comes to read another field is guarded for that one."""
    of_it = lambda f: {n.attr for n in ast.walk(f) if isinstance(n, ast.Attribute) and getattr(n.value, "id", None) == f.args.args[0].arg}    # noqa: E731
    return of_it(_function(sources["backend/memory/neocortex.py"], "clears")) | of_it(_function(sources["backend/cortex/edges.py"], "mark_used"))


def _folded(node) -> str:
    """The text a string expression comes to, with `{}` where a part of it is known at run time only."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else "{}"
    if isinstance(node, ast.JoinedStr):
        return "".join(map(_folded, node.values))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _folded(node.left) + _folded(node.right)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return _folded(node.left)
    return "{}"


def what_moves_the_gate(sources: dict) -> dict:
    """{(path, place, how): how often}: what in the backend's text can give one of those fields a value. `written`: an attribute or a
    key of that name is assigned, by whatever statement. `handed`: a call is given it by name, or a new edge by position or
    unpacked, or an edge is copied under other terms. `keyed`: a dict holds it. `quoted`: its name stands in quotes, for
    whatever is given names. `set`: a statement that writes names it, or the graph's table, in however many pieces. A place is
    the function, or outside one the name that is assigned. What is put together at run time is not seen here."""
    fields, found = read_by_the_gate(sources), {}
    writes = re.compile(rf"(?is)\b(?:update|insert|replace|alter)\b.*\b(?:hebbian_edges|{'|'.join(sorted(fields))})\b")

    def how(n) -> "str | None":
        if isinstance(n, (ast.Attribute, ast.Subscript)) and isinstance(n.ctx, ast.Store):
            if (n.attr if isinstance(n, ast.Attribute) else getattr(n.slice, "value", None)) in fields:
                return "written"
        if isinstance(n, ast.Call):
            called, named = getattr(n.func, "id", getattr(n.func, "attr", "")), {k.arg for k in n.keywords}
            unnamed = len(n.args) > 3 or any(isinstance(a, ast.Starred) for a in n.args) or None in named
            if named & fields or called == "SynapticEdge" and unnamed or called == "replace" and {"source", "target"} <= named:
                return "handed"
        if isinstance(n, ast.Dict) and any(getattr(k, "value", None) in fields for k in n.keys if k is not None):
            return "keyed"
        if isinstance(n, ast.Constant) and n.value in fields:
            return "quoted"
        if isinstance(n, (ast.Constant, ast.JoinedStr, ast.BinOp)) and writes.search(_folded(n)):
            return "set"
        return None

    def read(node, path, place) -> None:
        for child in ast.iter_child_nodes(node):
            at = place
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                at = child.name
            elif not place and isinstance(child, ast.Assign):
                at = getattr(child.targets[0], "id", "")
            said = how(child)
            if said:
                found[path, at, said] = found.get((path, at, said), 0) + 1
            if said != "set":                                                  # its pieces are no further statements
                read(child, path, at)
    for path, text in sources.items():
        tree = ast.parse(text)
        for doc in [n for n in ast.walk(tree) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)]:
            doc.value = ast.Constant(value=None)                               # a docstring sets nothing
        read(tree, path, "")
    return found


def who_names(sources: dict, name: str) -> list:
    """Every function, or a module itself, that holds this name: called, handed on, imported or in quotes."""
    out = set()
    for path, text in sources.items():
        tree = ast.parse(text)
        functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for n in ast.walk(tree):
            said = [a.asname or a.name for a in n.names if a.name == name] if isinstance(n, ast.ImportFrom) else \
                [x for x in (getattr(n, "id", None), getattr(n, "attr", None), getattr(n, "value", None)) if x == name]
            if said and isinstance(n, ast.ImportFrom):
                out |= {(path, f"as {said[0]}")} if said[0] != name else set()                 # another name for it would hide who calls it
            elif said:
                around = [f for f in functions if f.lineno <= n.lineno <= f.end_lineno]
                out.add((path, min(around, key=lambda f: f.end_lineno - f.lineno).name if around else ""))
    return sorted(out)


def held_to_one_count(sources: dict) -> None:
    """The gate's fields are moved by the edge's own method, and kept and read back by the graph's store, each in as many places
    as are answered for; that method is asked by the count alone, and the count by the turn alone."""
    moved, answered = what_moves_the_gate(sources), {at: n for at, (n, _why) in MAY_MOVE_IT.items()}
    assert moved == answered, {at: (moved.get(at, 0), answered.get(at, 0)) for at in {*moved, *answered} if moved.get(at) != answered.get(at)}
    keeps = next(_folded(n.value) for n in ast.parse(sources["backend/memory/graph_store.py"]).body
                 if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "_UPSERT_SQL")
    kept = dict(re.findall(r"(\w+) = (.*?)(?=, \w+ = |$)", " ".join(keeps.partition("DO UPDATE SET")[2].split())))
    assert {field: kept.get(field) for field in read_by_the_gate(sources)} == KEPT_AS
    asks = who_names(sources, "mark_used")
    assert [path for path, _name in asks] == ["backend/cortex/uses.py"], asks
    assert who_names(sources, asks[0][1]) == [("backend/loop/agentic_loop.py", "complete_turn")], who_names(sources, asks[0][1])


KEPT_AS = {
    **{field: f"MAX(hebbian_edges.{field}, excluded.{field})" for field in ("uses", "episodes", "last_episode_at")},
    "first_used_at": "CASE WHEN hebbian_edges.first_used_at = 0.0 OR excluded.first_used_at = 0.0 THEN MAX(hebbian_edges.first_used_at, "
                     "excluded.first_used_at) ELSE MIN(hebbian_edges.first_used_at, excluded.first_used_at) END",
}
MAY_MOVE_IT = {
    ("backend/cortex/edges.py", "mark_used", "written"): (4, "the count of one turn, of an episode, and since when"),
    ("backend/memory/graph_store.py", "_UPSERT_SQL", "set"): (1, "the one statement that keeps a graph, as KEPT_AS says"),
    ("backend/memory/graph_store.py", "load_into", "handed"): (1, "a kept graph read back as it was"),
    ("backend/memory/graph_store.py", "load_into", "quoted"): (4, "the same, each field of a row by its name"),
    ("backend/memory/graph_store.py", "_migrate", "quoted"): (4, "an older table's new columns, at 0 (`test_d4…older_table`)"),
    ("backend/memory/graph_store.py", "_migrate", "set"): (1, "the statement that adds them"),
    ("backend/intercept/protocols.py", "_facts", "handed"): (1, "no edge: the tool uses of an application's answer, under the same word"),
    ("backend/kb/assertion.py", "_PLAIN_VERBS", "quoted"): (1, "no edge: the verb of a statement, as in \"NEXUS uses Ollama\" (CM-3)"),
}


def test_guard_the_gates_counts_are_moved_in_one_place_and_by_the_turn():
    held_to_one_count({p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked_backend()})


_CROSSED = "                edge.mark_fired(now, refractory_seconds=refractory_seconds)\n"
_NEW_EDGE = "edge = SynapticEdge(source=trace.source, target=trace.target, weight=after)"
_PROPAGATION, _IDLE, _KEEPS = "backend/cortex/propagation.py", "backend/memory/kairos.py", "backend/memory/graph_store.py"


@pytest.mark.parametrize("path, old, new", [
    (_PROPAGATION, _CROSSED, _CROSSED + "                edge.uses += 1\n"),
    (_PROPAGATION, _CROSSED, _CROSSED + "                edge.episodes, edge.last_fired = 3, now\n"),
    (_PROPAGATION, _CROSSED, _CROSSED + "                setattr(edge, 'episodes', edge.episodes + 1)\n"),
    (_PROPAGATION, _CROSSED, _CROSSED + "                vars(edge)['uses'] = 7\n"),
    (_PROPAGATION, _CROSSED, _CROSSED + "                vars(edge).update({'uses': edge.fire_count})\n"),
    (_PROPAGATION, _CROSSED, _CROSSED + "                vars(edge).update(uses=edge.fire_count)\n"),
    (_PROPAGATION, _CROSSED, _CROSSED + "                hippocampus.add_edge(type(edge)(**{**vars(edge), 'uses': 9, 'episodes': 4}))\n"),
    (_PROPAGATION, _CROSSED, _CROSSED + "                SynapticEdge.mark_used(edge, now)\n"),
    (_PROPAGATION, _CROSSED, _CROSSED + "                getattr(edge, 'mark_used')(now)\n"),
    ("backend/memory/association.py", _NEW_EDGE, _NEW_EDGE[:-1] + ", uses=7, episodes=3)"),
    ("backend/memory/association.py", _NEW_EDGE, "edge = SynapticEdge(trace.source, trace.target, after, 0.02, 0.5, 0.1, kind, now, 9, now, 4, False, 9, 4)"),
    ("backend/memory/association.py", _NEW_EDGE, "edge = SynapticEdge(**known)"),
    (_IDLE, "", "\n\ndef _mend(conn):\n    conn.execute('UPDATE hebbian_edges SET uses = fire_count')\n"),
    (_IDLE, "", "\n\ndef _seed(conn):\n    conn.execute('INSERT OR REPLACE INTO hebbian_edges (source, target, uses, episodes) VALUES (?, ?, 9, 4)', ('a', 'b'))\n"),
    (_IDLE, "", "\n\ndef _swap(conn):\n    conn.execute('INSERT OR REPLACE INTO hebbian_edges SELECT * FROM another')\n"),
    (_IDLE, "", "\n\ndef _forget(graph):\n    for edge in graph.edges():\n        edge.last_episode_at = 0.0\n"),
    (_IDLE, "", "\n\ndef _put(edge):\n    write(edge, 'uses', 9)\n"),
    (_PROPAGATION, _CROSSED, _CROSSED + "                for edge.uses in (9,):\n                    pass\n"),
    ("backend/memory/association.py", _NEW_EDGE, "edge = dataclasses.replace(another, source=trace.source, target=trace.target, weight=after)"),
    (_IDLE, "", "\n\nGRAPH = 'hebbian_edges'\n\n\ndef _mend(conn):\n    conn.execute(f'UPDATE {GRAPH} SET uses = 9')\n"),
    (_IDLE, "", "\n\ndef _mend(conn):\n    conn.execute('UPDATE hebbian_edges ' + 'SET uses = 9')\n"),
    (_KEEPS, "", "\n\n_MEND = 'UPDATE hebbian_edges SET uses = MAX(uses, fire_count)'\n"),
    (_KEEPS, "        uses             = MAX(hebbian_edges.uses, excluded.uses),\n", "        uses             = MAX(hebbian_edges.uses, excluded.fire_count),\n"),
    (_KEEPS, "            hippocampus.add_edge(edge)\n", "            edge.uses = max(edge.uses, edge.fire_count)\n            hippocampus.add_edge(edge)\n"),
    (_IDLE, "", "\n\ndef _mend(graph):\n    from backend.cortex.uses import count_uses as again\n    again(graph, '', '')\n"),
    (_IDLE, "", "\n\ndef _mend(graph):\n    from backend.cortex import uses\n    uses.count_uses(graph, '', '')\n"),
], ids=["written to", "one of two written", "set by its name", "set in its own dict", "its dict given a dict", "its dict given the name", "a copy made with a dict",
        "the class's method", "the method in quotes", "a new edge that has them", "a new edge that has them by position", "a new edge out of a dict",
        "a statement", "a row put in with them", "a table filled from another", "the instant an episode is counted from", "a helper given the name",
        "a loop's target", "a copy of another pair's edge", "a statement on a table named elsewhere", "a statement in two pieces", "a second statement beside the one that keeps them",
        "that one, keeping another", "a kept edge changed as it is read", "the count under another name", "a second caller of the count"])
def test_witness_a_second_way_to_move_them_fails_the_guard(path, old, new):
    """The three guards that stood here before let 24 of these through, and 15, and 5: the first knew the method's name, the
    second answered for a module, and the third did not know what an episode is counted from."""
    sources = {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked_backend()}
    assert not old or sources[path].count(old) == 1, "the plant has one place"
    planted = {**sources, path: sources[path].replace(old, new) if old else sources[path] + new}
    ast.parse(planted[path])
    with pytest.raises(AssertionError):
        held_to_one_count(planted)


def held_to_the_texts(root, monkeypatch) -> None:
    """The server as it runs: started, so that its scheduler's own first cycle runs; four live days of `/chat`, each with the same
    questions before an idle cycle and an hour after it, and some of the questions on the first day alone; stopped, and
    started again after two. After each start and each stop, what the graph holds, what its table holds and which pairs are
    associations are the model's, which reads the texts and nothing else. So whatever else moves them in a start, a turn or
    a cycle is seen by what it leaves, if that is wrong at one of these moments."""
    monkeypatch.setenv("NEXUS_STARTUP_PROBE", "off")
    monkeypatch.setenv("NEXUS_LEARNING", "live")
    model, at, seeded = uf_rig.Model(), {}, None
    for fresh in (True, False):
        with cl_rig.session(root, fresh=fresh, **at) as live:
            seeded = _associated(live) if fresh else seeded
            with live.client:
                _until(lambda: live.client.get("/kairos/status", headers=live.bearer).json()["last_cycle"])               # noqa: B023
                _as_the_model(live, model, seeded, "after a start")
                for day in range(2):
                    for _half in range(2):
                        time.time.base += HOUR
                        for question in cl_rig.QUESTIONS[:None if fresh and not day else -3]:
                            time.time.base += uf_rig.MINUTE
                            cl_rig.turn(live, 1, question)
                            model.turn(live.services.hippocampus, question, uf_rig.answer_to(question), time.time())
                        assert not live.client.post("/kairos/cycle?force_snapshot=false", headers=live.bearer).json()["skipped"]
                    time.time.base += cl_rig.DAY
            _as_the_model(live, model, seeded, "after a stop")
            at = {"base": time.time.base}
    assert 10 < len(model.clear()) <= len(model.uses) - 5, "non-vacuity: many have become one, and some that were used have not"
    assert max(model.uses.values()) >= 2 * max(model.episodes.values()) == 8, "and a day is one episode, on both sides of a cycle"


def _associated(live) -> set:
    return {(t.subject, t.object) for t in live.services.store.all() if t.relation == "co_activated"}


def _as_the_model(live, model, seeded: set, when: str) -> None:
    told = {pair: (model.uses[pair], model.episodes[pair]) for pair in model.uses}
    assert {(e.source, e.target): (e.uses, e.episodes) for e in live.services.hippocampus.edges() if e.uses or e.episodes} == told, f"in the graph, {when}"
    kept = live.services.graph_store.conn.execute("SELECT source, target, uses, episodes FROM hebbian_edges WHERE uses > 0 OR episodes > 0").fetchall()
    assert {(r["source"], r["target"]): (r["uses"], r["episodes"]) for r in kept} == told, f"in its table, {when}"
    assert _associated(live) == seeded | set(model.clear()), f"another pair has become an association, {when}"


def _until(said, seconds: float = 30.0) -> None:
    end = time.monotonic() + seconds
    while not said():
        assert time.monotonic() < end, "it did not come"
        time.sleep(0.02)


def test_guard_what_a_start_a_turn_and_a_cycle_leave_is_what_the_texts_say(tmp_path, monkeypatch):
    held_to_the_texts(tmp_path, monkeypatch)


def _around(monkeypatch, of, name, after) -> None:
    """`of.name` as it is, and then `after(what it was asked with)`."""
    real = getattr(of, name)

    def both(*given, **named):
        out = real(*given, **named)
        after(*given)
        return out
    monkeypatch.setattr(of, name, both)


def _mends(monkeypatch) -> None:
    def mend(store, _graph) -> None:
        store.conn.execute("UPDATE hebbian_edges SET uses = fire_count, episodes = recurrence_count")
        store.conn.commit()
    _around(monkeypatch, HebbianGraphStore, "save", mend)


def _reads_one_more(monkeypatch) -> None:
    def more(_store, graph) -> None:
        for edge in graph.edges():
            edge.uses += bool(edge.uses)
    _around(monkeypatch, HebbianGraphStore, "load_into", more)


def _counts_twice(monkeypatch) -> None:
    from backend.loop import agentic_loop
    count = agentic_loop.count_uses
    _around(monkeypatch, agentic_loop, "count_uses", lambda *turn: count(*turn))


def _forgets_the_last_episode(monkeypatch) -> None:
    from backend.kb.tiered_store import TripleStore
    graphs = []
    _around(monkeypatch, HebbianGraphStore, "save", lambda _store, graph: graphs.append(graph))
    _around(monkeypatch, TripleStore, "rebalance", lambda _store: [setattr(edge, "last_episode_at", 0.0) for graph in graphs[-1:] for edge in graph.edges()])


def _makes_rows_of_its_own(source) -> "callable":
    def plant(monkeypatch) -> None:
        from backend.kb.gate import BeliefRejected
        from backend.kb.tiered_store import Granularity

        def promote(neocortex, graph) -> None:
            for edge in graph.edges():
                if edge.fire_count >= 7:
                    with contextlib.suppress(BeliefRejected):
                        neocortex.store.add(subject=edge.source, relation="co_activated", object=edge.target, weight=0.5, tier=1, granularity=Granularity.TURN,
                                            source=source)
        _around(monkeypatch, Neocortex, "consolidate_from_hippocampus", promote)
    return plant


_LESS = {"threshold": 1, "recurrence_threshold": 1}


def _the_cycle_asks_for_less(monkeypatch) -> None:
    real = Neocortex.consolidate_from_hippocampus
    monkeypatch.setattr(Neocortex, "consolidate_from_hippocampus", lambda neocortex, graph, **_: real(neocortex, graph, **_LESS))


def _the_scheduler_asks_for_less(monkeypatch) -> None:
    from backend.memory.kairos import KairosProcess
    real = KairosProcess.run

    async def run(kairos) -> None:
        kairos.neocortex.consolidate_from_hippocampus(kairos.hippocampus, **_LESS)
        await real(kairos)
    monkeypatch.setattr(KairosProcess, "run", run)


def _the_start_asks_for_less(monkeypatch) -> None:
    from backend.memory.kairos import KairosProcess
    _around(monkeypatch, KairosProcess, "start", lambda kairos: kairos.neocortex.consolidate_from_hippocampus(kairos.hippocampus, **_LESS))


LEFT = {
    "a second statement where the graph is kept": _mends, "a kept edge read back with one more": _reads_one_more, "the turn counted twice": _counts_twice,
    "a cycle that forgets the last episode": _forgets_the_last_episode, "a second gate": _makes_rows_of_its_own("hippocampus_consolidation"),
    "a second gate under another source": _makes_rows_of_its_own("procedural_promotion"), "a cycle that asks for less": _the_cycle_asks_for_less,
    "a scheduler that asks for less": _the_scheduler_asks_for_less, "a start that asks for less": _the_start_asks_for_less,
}


@pytest.mark.parametrize("plant", LEFT.values(), ids=LEFT)
def test_witness_what_else_moves_them_is_seen_by_what_it_leaves(tmp_path, monkeypatch, plant):
    """Each brings back what the count replaced, or its like, by whatever means."""
    plant(monkeypatch)
    with pytest.raises(AssertionError):
        held_to_the_texts(tmp_path, monkeypatch)


# ---------------------------------------------------------------- C-48

@pytest.mark.memory_as_of("1.4.0")
@pytest.mark.parametrize("claims, hours", [(40, 0), (100, 6)], ids=["of one age", "six hours apart"])
def test_c48_a_search_takes_the_oldest_of_the_level_ones_and_a_live_cycle_moves_which_those_are(tmp_path, monkeypatch, claims, hours):
    """CE's rig: more claims of one weight than there are places, a question a day that matches them all, and the cycle's
    tiers each night, and no claim said again. What is shown is the first twenty by tier, stored weight and id, frozen and live.
    Frozen, none of the three moves then, so they are the oldest on every day. Live, the longest unused fall a tier first: of one age they all fall
    together, and the same are shown; six hours apart, younger claims take the places of older ones on the second day, and
    the used ones stay."""
    from tests.fixtures.ce_rig import CERig, RigClock
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    shown: dict = {}
    for mode in ("frozen", "live"):
        monkeypatch.setenv("NEXUS_LEARNING", mode)
        clock = RigClock()
        rig = CERig(tmp_path / mode, pairs=0, answer_chars=800, kb_lines=claims, user_chars=76, clock=clock)
        ids = sorted(t.id for t in rig.store.all())
        for n, one in enumerate(ids if hours else ()):
            made = clock.base - (len(ids) - n) * hours * HOUR
            rig.store.conn.execute("UPDATE triples SET created_at = ?, last_fired = ? WHERE id = ?", (made, made, one))
        rig.store.conn.commit()
        for _day in range(5):
            clock.base += cl_rig.DAY
            first = [t.id for t in sorted(rig.store.all(), key=lambda t: (t.tier, -t.weight, t.id))[:20]]
            row = rig.run_one()
            assert set(row.injected_ids) == set(first), mode
            shown.setdefault(mode, []).append(set(first))
            with rig.clocked():
                rig.store.rebalance(now=time.time())
        used = {t.id for t in rig.store.all() if t.fire_count}
        rig.close()
    assert all(day == set(ids[:20]) for day in shown["frozen"]), "the oldest, and always the same"
    assert len(used) == 5 and all(used <= day for day in shown["live"])
    if hours:
        assert shown["live"][0] == set(ids[:20]) and shown["live"][1] & set(ids[:20]) == used, "all but the used gave way to younger ones"
    else:
        assert shown["live"] == shown["frozen"]
