"""CL-4: the guards (run/specs/CL-4.md Q9; run/specs/CL.md rule 9). Each has a planted companion that plants a
member of what the guard forbids that its source does not name, and asserts the guard names it.

    G1  The writers: a statement that writes `association_traces` lives in `AssociationStore.lay_traces` alone, and
        one that writes `association_events` in `AssociationStore.move` alone (the seal's backfill names its table
        through a variable and is the seal's); `backend/memory/association.py` writes no other table. Read by AST
        over every tracked backend file: any string or f-string that opens with a write verb once its leading SQL
        comments are taken off, and names either table, in any case. In `association.py` only `move` sets an edge's
        weight (any `.weight` in a store position, `setattr`, or a mutator of the edge derived from `edges.py`),
        writes the graph (a method of the hippocampus that writes it, derived from `hippocampus.py`, or a networkx
        writer called through the hippocampus at any depth, through attributes, subscripts and calls, the hippocampus
        a root name or not), or persists edges.
    G2  The freeze first: in `lay_traces` and `move`, an `if` whose test is `learning_frozen()` alone or in an `or`
        (so frozen always takes it), whose body only counts (`record_skip`), sets local values and returns, comes
        before the first statement that executes SQL, sets a `.weight`, or calls anything through the store's
        handles (`conn`, `graph_store`, `recal`, `hippocampus`), at any depth below `self`.
    G3  The switch: every call that lays traces or moves edges (`.lay_traces(`, `.move(` with a `lineage_id`), in
        any tracked backend file but the store's own, sits in the body of an `if` (never its else) whose test asks
        the same receiver's `.on()`, never negated.
    G4  The seal: every table a running RecalibrationStore creates with `record_hash` and `sealed_block` is named in
        `unsealed()`, in `mark_sealed()` and in `verify_governance_records()`, read in their code (a docstring or a
        bare string names nothing): derived from the running store through `conn.tables()` and `conn.columns()`, so
        the DDL's module, case, form and backend do not matter.
WHAT IS NOT HELD
    A write through a table name computed at run time (the seal's own backfill is one, by design); a receiver
    re-bound between its `.on()` and its call; a weight set through an alias of the edge's class; a node's state set
    through the node's own methods (`relax`: activation, which no store keeps); a handle reached through a local
    alias (`g = self.hippocampus.graph; g.add_edge(...)`). The behaviour
    itself: tests/test_cl4_association.py and tests/test_cl4_freeze.py.
"""
from __future__ import annotations

import ast
import re

from tests._tracked import REPO, tracked_backend

ASSOC = "backend/memory/association.py"
RECAL = "backend/kb/recalibration.py"
LOOP = "backend/loop/agentic_loop.py"
SERVER = "backend/server.py"
WRITE_VERBS = ("INSERT", "UPDATE", "DELETE", "REPLACE")
OWNERS = {"association_traces": "lay_traces", "association_events": "move"}


def text(path: str) -> str:
    return (REPO / path).read_text(encoding="utf-8")


def _said(node) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str))
    return None


def _functions(tree):
    """(innermost function name or "<module>", node) for every node."""
    out = []

    def walk(node, owner):
        for child in ast.iter_child_nodes(node):
            name = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else owner
            out.append((name, child))
            walk(child, name)
    walk(tree, "<module>")
    return out


# ---- G1 -------------------------------------------------------------------------------------------------------------
def _sql_head(said: str) -> str:
    """A statement with its leading whitespace and SQL comments (`-- ...` lines, `/* ... */`) taken off."""
    return re.sub(r"^(?:\s+|--[^\n]*(?:\n|$)|/\*.*?\*/)*", "", said, flags=re.S)


def edge_mutators() -> set:
    """The methods of an edge that set its weight, derived from backend/cortex/edges.py."""
    cls = next(n for n in ast.parse(text("backend/cortex/edges.py")).body
               if isinstance(n, ast.ClassDef) and n.name == "SynapticEdge")
    out = set()
    for f in cls.body:
        if isinstance(f, ast.FunctionDef) and any(_sets_weight(n) for n in ast.walk(f)):
            out.add(f.name)
    return out


def _sets_weight(node) -> bool:
    """`<x>.weight` in a store or delete position (any assignment target, a tuple's member, a loop or `with`
    target, `del`), or `setattr(<x>, "weight", ...)`."""
    if isinstance(node, ast.Attribute) and node.attr == "weight" and isinstance(node.ctx, (ast.Store, ast.Del)):
        return True
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "setattr"
            and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and node.args[1].value == "weight")


GRAPH_MUTATORS = ("add_", "remove_", "clear", "update")     # networkx's writers, by name


def graph_writers(source: "str | None" = None) -> set:
    """The methods of the hippocampus that write its graph, derived from backend/memory/hippocampus.py: one that calls
    a writer of `self.graph`, sets an attribute of anything but itself (an edge's weight, a node's state), calls an
    edge's mutator, or calls another such method of its own."""
    cls = next(n for n in ast.parse(source if source is not None else text("backend/memory/hippocampus.py")).body
               if isinstance(n, ast.ClassDef) and n.name == "Hippocampus")
    methods = {f.name: f for f in cls.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
    mutators = edge_mutators()

    def writes(f, known) -> bool:
        for n in ast.walk(f):
            if _sets_weight(n) or (isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del))
                                   and not (isinstance(n.value, ast.Name) and n.value.id == "self")):
                return True
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
                continue
            holder, attr = n.func.value, n.func.attr
            if (isinstance(holder, ast.Attribute) and holder.attr == "graph" and isinstance(holder.value, ast.Name)
                    and holder.value.id == "self" and attr.startswith(GRAPH_MUTATORS)):
                return True
            if attr in mutators or (isinstance(holder, ast.Name) and holder.id == "self" and attr in known):
                return True
        return False
    known: set = set()
    while True:
        more = {name for name, f in methods.items() if name not in known and writes(f, known)}
        if not more:
            return known
        known |= more


PERSISTS = ("save", "save_edges")       # the graph store's writers of hebbian_edges


def writer_problems(sources: dict) -> list:
    problems = []
    for path, source in sorted(sources.items()):
        tree = ast.parse(source)
        pieces = {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}
        for owner, node in _functions(tree):
            said = None if id(node) in pieces else _said(node)
            if said is None or not _sql_head(said).upper().startswith(WRITE_VERBS):
                continue
            for table, allowed in OWNERS.items():
                if re.search(rf"\b{table}\b", said, re.I) and (path, owner) != (ASSOC, allowed):
                    problems.append(f"G1: {path}: {owner} writes {table} (line {node.lineno}); only "
                                    f"AssociationStore.{allowed} may")
            if path == ASSOC and not any(re.search(rf"\b{t}\b", said, re.I) for t in OWNERS):
                problems.append(f"G1: {ASSOC}: {owner} writes another table (line {node.lineno})")
    mutators, writers = edge_mutators(), graph_writers()
    for owner, node in _functions(ast.parse(sources.get(ASSOC, ""))):
        if owner == "move":
            continue
        if _sets_weight(node):
            problems.append(f"G1: {ASSOC}: {owner} sets an edge's weight (line {node.lineno}); only move may")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in mutators:
            problems.append(f"G1: {ASSOC}: {owner} sets an edge's weight through {node.func.attr} "
                            f"(line {node.lineno}); only move may")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and (
                node.func.attr in writers or (node.func.attr.startswith(GRAPH_MUTATORS)
                                              and "hippocampus" in _on_the_way(node.func))):
            problems.append(f"G1: {ASSOC}: {owner} writes the graph through {node.func.attr} (line {node.lineno}); "
                            f"only move may")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in PERSISTS:
            problems.append(f"G1: {ASSOC}: {owner} persists edges through {node.func.attr} (line {node.lineno}); "
                            f"only move may")
    return problems


def backend_sources() -> dict:
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked_backend()
            if p.suffix == ".py"}


def test_g1_only_the_two_store_methods_write_the_two_tables():
    sources = backend_sources()
    assert writer_problems(sources) == []
    tree = ast.parse(sources[ASSOC])
    writes = {owner for owner, node in _functions(tree)
              if _sql_head(_said(node) or "").upper().startswith(WRITE_VERBS)}
    assert writes == {"lay_traces", "move"}, writes


def test_g1_witness_a_write_elsewhere_another_table_and_a_weight_set_outside_move_are_named():
    sources = backend_sources()
    for path, plant, what in (
            (LOOP, "\n\ndef planted(conn):\n    conn.execute('insert into association_traces VALUES (1)')\n",
             "planted writes association_traces"),
            (SERVER, "\n\ndef planted(conn, t):\n    conn.execute(f'  DELETE FROM association_events WHERE x = {t}')\n",
             "planted writes association_events"),
            (ASSOC, "\n\ndef planted(conn):\n    conn.execute('UPDATE triples SET weight = 0')\n",
             "planted writes another table"),
            (ASSOC, "\n\ndef planted(edge):\n    edge.weight = 1.0\n", "planted sets an edge's weight")):
        found = writer_problems({**sources, path: sources[path] + plant})
        assert len(found) == 1 and what in found[0], (what, found)


# ---- G2 -------------------------------------------------------------------------------------------------------------
STORE_HANDLES = ("conn", "graph_store", "recal", "hippocampus")   # a call through any of these is a write for G2


def _executes(node) -> bool:
    """A statement that executes SQL, sets a `.weight`, or calls anything through one of the store's handles."""
    for n in ast.walk(node):
        if _sets_weight(n):
            return True
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
            continue
        if n.func.attr in ("execute", "executemany", "executescript"):
            return True
        root, chain = _receiver(n.func)
        if root == "self" and any(name in STORE_HANDLES for name in chain):
            return True
    return False


def _receiver(func) -> tuple:
    """A method call's receiver, followed back to its root through attributes, subscripts and calls: (`self` or
    another name or None, the attribute names on the way), so `self.hippocampus.graph.edges[a, b].update` is ("self",
    ["hippocampus", "graph", "edges"]) and `self.hippocampus.get_edge(a, b).strengthen` is ("self", ["hippocampus",
    "get_edge"]) (delta check 3)."""
    chain, holder = [], func.value
    while isinstance(holder, (ast.Attribute, ast.Subscript, ast.Call)):
        if isinstance(holder, ast.Attribute):
            chain.append(holder.attr)
            holder = holder.value
        elif isinstance(holder, ast.Subscript):
            holder = holder.value
        else:
            holder = holder.func
    return (holder.id if isinstance(holder, ast.Name) else None), list(reversed(chain))


def _on_the_way(func) -> tuple:
    """Every name a call passes through to its receiver, the root included (a parameter named `hippocampus`)."""
    root, chain = _receiver(func)
    return (root, *chain)


def _the_call(test, is_call) -> bool:
    """Whether an `if`'s test is the call itself, or an `and` with the call among its terms: never negated."""
    if is_call(test):
        return True
    return isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And) and any(is_call(v) for v in test.values)


def _frozen(n) -> bool:
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "learning_frozen" and not n.args


def _calls_only(node, allowed: tuple) -> bool:
    """Every call under the node is a call of a plain name in `allowed`."""
    return all(isinstance(n.func, ast.Name) and n.func.id in allowed
               for n in ast.walk(node) if isinstance(n, ast.Call))


def _counts_and_returns(stmt) -> bool:
    """`record_skip(...)`; an assignment to a local name or a local's item; or `return`: nothing else is called."""
    if isinstance(stmt, ast.Expr):
        return (isinstance(stmt.value, ast.Call) and isinstance(stmt.value.func, ast.Name)
                and stmt.value.func.id == "record_skip" and _calls_only(stmt, ("record_skip", "len")))
    if isinstance(stmt, ast.Assign):
        return (all(isinstance(t, ast.Name) or (isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name))
                    for t in stmt.targets) and _calls_only(stmt, ("len",)))
    return isinstance(stmt, ast.Return) and _calls_only(stmt, ("len",))


def _asks_the_freeze(stmt) -> bool:
    """`if learning_frozen():` (or an `or` with it among its terms, so frozen always takes the branch), whose body
    counts, sets local values and returns, and does nothing else."""
    if not isinstance(stmt, ast.If):
        return False
    test = stmt.test
    asked = _frozen(test) or (isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or)
                              and any(_frozen(v) for v in test.values))
    return (asked and all(_counts_and_returns(s) for s in stmt.body) and isinstance(stmt.body[-1], ast.Return)
            and any(isinstance(s, ast.Expr) for s in stmt.body))


def freeze_problems(source: str) -> list:
    tree = ast.parse(source)
    store = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "AssociationStore"), None)
    if store is None:
        return ["G2: no AssociationStore"]
    problems = []
    for name in ("lay_traces", "move"):
        method = next((n for n in store.body if isinstance(n, ast.FunctionDef) and n.name == name), None)
        if method is None:
            problems.append(f"G2: no AssociationStore.{name}")
            continue
        asked = early = False
        for stmt in method.body:
            if _asks_the_freeze(stmt):
                asked = True
            if _executes(stmt) and not asked:
                problems.append(f"G2: AssociationStore.{name} executes (line {stmt.lineno}) before it asks the "
                                f"freeze, counts and returns")
                early = True
                break
        if not asked and not early:
            problems.append(f"G2: AssociationStore.{name} never asks the freeze")
    return problems


def test_g2_both_writers_ask_the_freeze_before_they_execute():
    assert freeze_problems(text(ASSOC)) == []


def test_g2_witness_a_write_before_the_question_and_another_question_are_named():
    source = text(ASSOC)
    ask = '''        if learning_frozen():
            record_skip("AssociationStore.lay_traces", len(rows))
            return 0
'''
    assert source.count(ask) == 1
    early = source.replace(ask, '''        self.conn.execute("SELECT 1")
''' + ask, 1)
    found = freeze_problems(early)
    assert len(found) == 1 and "lay_traces executes" in found[0], found
    other = source.replace(ask, ask.replace("learning_frozen()", "not enabled()"), 1)
    found = freeze_problems(other)
    assert len(found) == 1 and "lay_traces executes" in found[0], found


# ---- G3 -------------------------------------------------------------------------------------------------------------
def _is_association_call(node) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and (node.func.attr == "lay_traces"
                 or (node.func.attr == "move" and any(k.arg == "lineage_id" for k in node.keywords))))


def _guarded_by_on(call, parents: dict) -> bool:
    """Whether the call sits in the body (never the else) of an `if` whose test asks the same receiver's `.on()`,
    never negated."""
    receiver = ast.unparse(call.func.value)

    def on(n) -> bool:
        return (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "on"
                and ast.unparse(n.func.value) == receiver)
    child = call
    while id(child) in parents:
        node = parents[id(child)]
        if isinstance(node, ast.If) and any(child is b for b in node.body) and _the_call(node.test, on):
            return True
        child = node
    return False


def switch_problems(sources: dict) -> list:
    problems = []
    for path, source in sorted(sources.items()):
        if path == ASSOC:
            continue
        tree = ast.parse(source)
        parents = {id(c): n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
        for node in ast.walk(tree):
            if _is_association_call(node) and not _guarded_by_on(node, parents):
                problems.append(f"G3: {path}: line {node.lineno} calls {ast.unparse(node.func)} outside an `if` "
                                f"that asks {ast.unparse(node.func.value)}.on()")
    return problems


def test_g3_the_turn_and_the_route_ask_the_switch_first():
    sources = backend_sources()
    assert switch_problems(sources) == []
    calls = [(p, n.lineno) for p, s in sources.items() if p != ASSOC
             for n in ast.walk(ast.parse(s)) if _is_association_call(n)]
    assert {p for p, _l in calls} == {LOOP, SERVER}, calls


def test_g3_witness_a_call_outside_the_switch_or_under_another_test_is_named():
    sources = backend_sources()
    for plant in ("\n\ndef planted(store, lid, pairs):\n    return store.lay_traces(lid, pairs)\n",
                  "\n\ndef planted(store, lid):\n    if store is not None:\n"
                  "        return store.move(lineage_id=lid, direction='confirming', magnitude=1.0, outcome_ref='', "
                  "actor=None)\n",
                  "\n\ndef planted(store, other, lid, pairs):\n    if other.on():\n"
                  "        return store.lay_traces(lid, pairs)\n"):
        found = switch_problems({**sources, LOOP: sources[LOOP] + plant})
        assert len(found) == 1 and "outside an `if`" in found[0], (plant, found)


# ---- G4 -------------------------------------------------------------------------------------------------------------
def store_sealed_tables(folder, plant: "str | None" = None) -> set:
    """The tables a running RecalibrationStore creates that carry both `record_hash` and `sealed_block`: derived from
    the DDL it executes, in whatever module and whatever case it is written, on the backend the run uses. `plant` is
    a statement run through the store's own connection first (the witnesses' way of adding a table)."""
    from pathlib import Path

    from backend.kb.recalibration import RecalibrationStore
    store = RecalibrationStore(Path(folder) / "kb.db")
    try:
        if plant:
            store.conn.execute(plant)
            store.conn.commit()
        return _sealed_in(store.conn)
    finally:
        store.conn.close()


def _sealed_in(conn) -> set:
    """Through the store's API (`tables()`, `columns()`), never `sqlite_master` or `PRAGMA`, which the Postgres
    dialect refuses by name."""
    return {t for t in conn.tables() if {"record_hash", "sealed_block"} <= {c.name for c in conn.columns(t)}}


def _code_only(fn) -> str:
    """A function's code: its unparse without any string standing alone as a statement (its docstring, or one in a
    nested body), which names a table and queries nothing."""
    import copy
    fn = copy.deepcopy(fn)
    for node in ast.walk(fn):
        for field, value in ast.iter_fields(node):
            if isinstance(value, list) and value and all(isinstance(v, ast.stmt) for v in value):
                kept = [s for s in value if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
                                                 and isinstance(s.value.value, str))]
                setattr(node, field, kept or [ast.Pass()])
    return ast.unparse(fn)


def seal_problems(source: str, tables: set) -> list:
    tree = ast.parse(source)
    store = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "RecalibrationStore")
    bodies = {n.name: _code_only(n) for n in store.body if isinstance(n, ast.FunctionDef)}
    problems = []
    for table in sorted(tables):
        for method in ("unsealed", "mark_sealed", "verify_governance_records"):
            if not re.search(rf"\b{table}\b", bodies.get(method, "")):
                problems.append(f"G4: {table} carries a seal and is not named in {method}()")
    return problems


def test_g4_every_sealed_table_the_store_creates_is_in_the_seal_and_the_verifier(tmp_path):
    tables = store_sealed_tables(tmp_path)
    assert seal_problems(text(RECAL), tables) == []
    assert {"association_events", "recalibration_events", "learned_components", "record_tombstones"} <= tables
    assert len(tables) == 9, sorted(tables)


def test_g4_witness_a_sealed_table_the_store_creates_and_the_seal_does_not_name_is_named(tmp_path):
    """A table the store's DDL creates with both columns, in lower case and without IF NOT EXISTS, is derived from
    the running store and named in each of the three places it is missing."""
    tables = store_sealed_tables(tmp_path)
    planted = store_sealed_tables(tmp_path, "create table planted_events (event_id text primary key, "
                                            "record_hash text not null, sealed_block integer)")
    assert planted - tables == {"planted_events"}
    found = seal_problems(text(RECAL), planted)
    assert len(found) == 3 and all("planted_events" in f for f in found), found
    dropped = text(RECAL).replace('''                           ("association_events", "event_id")):''',
                                  '''                           ):''', 1)
    assert dropped != text(RECAL)
    found = seal_problems(dropped, tables)
    assert found == ["G4: association_events carries a seal and is not named in mark_sealed()"], found


# ---- R1: the verifier's plain members, each named once ----------------------------------------------------------
def test_g1_witness_every_way_of_writing_a_weight_or_a_table_outside_the_two_methods_is_named():
    """CL-4's verifier: G1 read only `edge.weight = ...` and an SQL string that opens with its verb. An augmented or
    annotated assignment, setattr, the edge's own mutators, a persist of edges, and a statement behind an SQL comment
    all passed."""
    sources = backend_sources()
    for plant in ("\n\ndef planted(edge):\n    edge.weight += 0.1\n",
                  "\n\ndef planted(edge):\n    edge.weight: float = 1.0\n",
                  "\n\ndef planted(edge):\n    setattr(edge, 'weight', 1.0)\n",
                  "\n\ndef planted(edge):\n    edge.strengthen(1.0)\n",
                  "\n\ndef planted(self, edge):\n    self.graph_store.save_edges([edge])\n",
                  "\n\ndef planted(conn):\n    conn.execute('-- tidy\\nDELETE FROM association_traces')\n"):
        found = writer_problems({**sources, ASSOC: sources[ASSOC] + plant})
        assert len(found) == 1 and "planted" in found[0], (plant, found)


def test_g2_witness_an_inverted_question_and_a_write_through_a_store_handle_first_are_named():
    """CL-4's verifier: `if not learning_frozen(): ...; return` passed as the question, and a persist through
    `self.graph_store` before the question was not read as a write."""
    source = text(ASSOC)
    ask = '''        if learning_frozen():
            record_skip("AssociationStore.lay_traces", len(rows))
            return 0
'''
    assert source.count(ask) == 1
    inverted = source.replace(ask, ask.replace("if learning_frozen():", "if not learning_frozen():"), 1)
    found = freeze_problems(inverted)
    assert len(found) == 1 and "lay_traces" in found[0], found
    early = source.replace(ask, "        self.graph_store.save_edges(rows)\n" + ask, 1)
    found = freeze_problems(early)
    assert len(found) == 1 and "lay_traces" in found[0], found


def test_g3_witness_a_call_in_the_else_branch_or_under_a_negated_switch_is_named():
    """CL-4's verifier: the ancestor walk took an `if`'s else branch as its body, and a negated `.on()` as the
    switch."""
    sources = backend_sources()
    for plant in ("\n\ndef planted(_assoc, lid, pairs):\n    if _assoc.on():\n        pass\n    else:\n"
                  "        _assoc.lay_traces(lid, pairs)\n",
                  "\n\ndef planted(_assoc, lid, pairs):\n    if not _assoc.on():\n        _assoc.lay_traces(lid, pairs)\n"):
        found = switch_problems({**sources, LOOP: sources[LOOP] + plant})
        assert len(found) == 1 and "outside an `if`" in found[0], (plant, found)


def test_g4_witness_a_sealed_table_the_store_creates_outside_the_two_modules_is_derived(tmp_path):
    """CL-4's verifier: G4 read two listed modules, so record_tombstones (its DDL in backend/memory/record_schema.py,
    created by the store) was never derived: dropping it from mark_sealed passed."""
    source = text(RECAL)
    dropped = source.replace('''                           ("record_tombstones", "event_id"),\n''', "", 1)
    assert dropped != source
    found = seal_problems(dropped, store_sealed_tables(tmp_path))
    assert found == ["G4: record_tombstones carries a seal and is not named in mark_sealed()"], found


# ---- R2: delta check 1's plain members, each named once -----------------------------------------------------------
def test_g1_witness_a_tuple_target_a_graph_writer_and_a_table_in_capitals_are_named():
    """Delta check 1 (M3): a weight set in a tuple assignment, an edge added through the graph's own writer, and a
    write naming its table in capitals all passed G1."""
    sources = backend_sources()
    for plant in ("\n\ndef planted(edge):\n    edge.weight, edge.fire_count = 1.0, 0\n",
                  "\n\ndef planted(self):\n    self.hippocampus.add_edge(SynapticEdge(source='a', target='b', weight=1.0))\n",
                  "\n\ndef planted(conn):\n    conn.execute('DELETE FROM ASSOCIATION_TRACES')\n",
                  "\n\ndef planted(self):\n    self.hippocampus.prune_below(0.5)\n"):
        found = writer_problems({**sources, ASSOC: sources[ASSOC] + plant})
        assert len(found) == 1 and "planted" in found[0], (plant, found)


def test_g1_witness_a_hippocampus_method_that_only_calls_a_writer_is_a_writer():
    """The derivation's fixed point: a method of the hippocampus whose one write is a call of another writer is a
    writer; one that only reads is not."""
    source = text("backend/memory/hippocampus.py")
    anchor = "    def relax_all(self) -> None:\n"
    assert source.count(anchor) == 1
    planted = source.replace(anchor, "    def planted_wrapper(self, edge):\n        self.add_edge(edge)\n\n"
                                     "    def planted_reader(self, s, t):\n        return self.get_edge(s, t)\n\n"
                                     + anchor, 1)
    found = graph_writers(planted)
    assert "planted_wrapper" in found and "planted_reader" not in found, sorted(found)
    assert "planted_wrapper" not in graph_writers()


def test_g2_witness_a_freeze_and_another_condition_a_write_in_the_frozen_branch_and_a_graph_write_first_are_named():
    """Delta check 1 (M4): `if learning_frozen() and self.strict:` passed as the question (frozen alone did not
    refuse), a write inside the frozen branch passed, and a write through the graph before the question passed."""
    source = text(ASSOC)
    ask = '''        if learning_frozen():
            record_skip("AssociationStore.lay_traces", len(rows))
            return 0
'''
    assert source.count(ask) == 1
    for planted in (source.replace(ask, ask.replace("if learning_frozen():", "if learning_frozen() and self.strict:"), 1),
                    source.replace(ask, ask.replace("            return 0\n",
                                                    "            self.conn.execute(\"DELETE FROM association_traces\")\n"
                                                    "            return 0\n"), 1),
                    source.replace(ask, "        self.hippocampus.add_edge(rows[0])\n" + ask, 1),
                    source.replace(ask, "        planted_edge.weight = 1.0\n" + ask, 1),
                    source.replace(ask, ask.replace('            record_skip("AssociationStore.lay_traces", len(rows))\n',
                                                    ""), 1),
                    source.replace(ask, ask.replace("            return 0\n",
                                                    "            gone = self.conn.execute(\"DELETE FROM association_traces\")\n"
                                                    "            return 0\n"), 1)):
        assert planted != source
        found = freeze_problems(planted)
        assert len(found) == 1 and "lay_traces" in found[0], found


def test_g1_g2_witness_a_graph_write_one_attribute_deeper_than_the_handle_is_named():
    """Delta check 2 (MF2): `self.hippocampus.graph.add_edge(...)` before the freeze in `move` passed G2, which read
    only a call made directly on a handle; `self.hippocampus.graph.remove_edge(...)` in `lay_traces` passed G1."""
    source = text(ASSOC)
    ask = '''        if learning_frozen():
            record_skip("AssociationStore.move", len(traces))
'''
    assert source.count(ask) == 1
    early = source.replace(ask, "        self.hippocampus.graph.add_edge('a', 'b')\n" + ask, 1)
    found = freeze_problems(early)
    assert len(found) == 1 and "AssociationStore.move executes" in found[0], found
    anchor = "        ts = time.time() if now is None else float(now)\n"
    assert source.count(anchor) == 1
    sources = backend_sources()
    late = source.replace(anchor, anchor + "        self.hippocampus.graph.remove_edge('a', 'b')\n", 1)
    found = writer_problems({**sources, ASSOC: late})
    assert len(found) == 1 and "lay_traces writes the graph through remove_edge" in found[0], found
    assert freeze_problems(late) == []


def test_g1_g2_witness_a_graph_write_through_a_subscript_a_call_or_a_parameter_is_named():
    """Delta check 3 (must-fix 1): the receiver walk stopped at the first subscript, so a write through networkx's own
    views (`graph.edges[a, b]`, `graph[a][b]`, the hippocampus's idiom) passed G1 and G2; and G1 did not count a
    `hippocampus` that is the root name (a parameter)."""
    source = text(ASSOC)
    ask = '''        if learning_frozen():
            record_skip("AssociationStore.move", len(traces))
'''
    assert source.count(ask) == 1
    for plant in ("        self.hippocampus.graph.edges['a', 'b']['edge'].strengthen(1.0)\n",
                  "        self.hippocampus.graph['a']['b'].update(edge=None)\n",
                  "        self.hippocampus.get_edge('a', 'b').strengthen(1.0)\n"):
        found = freeze_problems(source.replace(ask, plant + ask, 1))
        assert len(found) == 1 and "AssociationStore.move executes" in found[0], (plant, found)
    anchor = "        ts = time.time() if now is None else float(now)\n"
    assert source.count(anchor) == 1
    sources = backend_sources()
    for planted, what in (
            (source.replace(anchor, anchor + "        self.hippocampus.graph.edges['a', 'b'].update(edge=None)\n", 1),
             "lay_traces writes the graph through update"),
            (source + "\n\ndef planted(hippocampus):\n    hippocampus.graph.remove_edge('a', 'b')\n",
             "planted writes the graph through remove_edge"),
            # networkx answers `get_edge_data` with the edge's live attribute dict: a write through a call.
            (source.replace(anchor, anchor + "        self.hippocampus.graph.get_edge_data('a', 'b').update(edge=None)\n",
                            1), "lay_traces writes the graph through update")):
        found = writer_problems({**sources, ASSOC: planted})
        assert len(found) == 1 and what in found[0], (what, found)


def test_g4_witness_a_table_named_only_in_a_docstring_is_not_in_the_seal(tmp_path):
    """Delta check 1 (M5): G4 matched the method's whole text, docstring included, so removing a table's query from
    unsealed() passed while its docstring still named the table."""
    source = text(RECAL)
    query = '''            ("SELECT event_id AS k, record_hash FROM refused_requests "
             "WHERE sealed_block IS NULL", "event_id"),
'''
    assert source.count(query) == 1
    found = seal_problems(source.replace(query, "", 1), store_sealed_tables(tmp_path))
    assert found == ["G4: refused_requests carries a seal and is not named in unsealed()"], found
