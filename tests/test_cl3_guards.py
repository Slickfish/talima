"""CL-3: the guards (run/specs/CL-3.md, Q9; run/specs/CL.md, rule 9). Each has a planted companion that plants what
the guard does not name and asserts the guard's own consequence: it names the plant.

    K1  Every use of the component the retriever was handed sits under `learned_order.enabled()`: off, the
        retriever makes no call into it. Planted: a call outside the switch; a call under another test; the
        component taken by another name outside the switch and called later.
    K2  The retriever, the loop and the stores import none of the learning code: the component is handed in.
        Who imports `backend.learn.components` or `backend.learn.fit` is answered for by name. Planted: a
        retriever that imports it; an import inside a function.
    K3  One function writes a component act: `RecalibrationStore.record_component`. (The seal marks a row's
        `sealed_block` through the governance tables' own list, which names the table and no verb.) Planted: a
        second writer in another function, and one in another file, in each of three verbs.
    K4  No feature the ranker's own output feeds: the fit and the component code name none of the record's
        tables, none of the columns `TripleStore.fire` writes and none of the record store's methods. The three
        are DERIVED (lineage.py's CREATE TABLE names, fire()'s SET list, LineageStore's public methods less the
        names every container has), never listed: the verifier's M6 found a listed set whose witness planted only
        its own members. Planted: a row's fire count by attribute and by column; a record table and a record-store
        method the old list did not name.
    K5  The freeze guard's pair table holds `learned_components` under two pairs alone: the install route's write
        and the seal's mark of `sealed_block`. Planted: the table written by `record_component` on the idle cycle.
    K6  The pages say what the confirm route runs: each sentence of CLAUDE.md's paragraph and of components.py's
        docstring that says how an artefact enters a store names the function the route awaits (derived from the
        route), and names no function of components.py the route does not reach (delta check 1: R1 left them
        naming `install`, which no production code calls). Planted: that sentence; one naming the fit instead.
WHAT IS NOT HELD
    That a call the guards do not model is seen (a `getattr` by a computed name; a statement whose table is
    named only through a placeholder, which K3's witness shows it does not see); the behaviour itself is held by
    tests/test_cl3_order.py (a component that raises when asked) and tests/test_fz_freeze.py (the trace of every
    write the database saw).
"""
from __future__ import annotations

import ast
import re

import pytest

from tests._tracked import REPO, tracked, tracked_backend

RETRIEVER = "backend/kb/retriever.py"
COMPONENT_MODULES = ("backend.learn.components", "backend.learn.fit")
ANSWERED_IMPORTERS = {
    "backend/learn/components.py": "the fit over a store, the install and the reader: it is the module, and reads fit",
    "backend/server.py": "the confirm route calls the install, and the services hand the retriever its reader",
    "backend/memory/kairos.py": "the idle cycle's fit: one candidate, in memory, behind NEXUS_LEARNED_FIT",
    "scripts/cl_fit.py": "the fit as an operator runs it: read-only, to a file",
    "scripts/cl_rank_rig.py": "the rig that measures the fit",
    "backend/learn/plausibility.py": "CL-5: the plausibility fit shares fit.py's label set and artefact text rule",
    "scripts/cl_plausibility_rig.py": "CL-5: the rig that measures the plausibility model",
}
TABLE = "learned_components"
WRITER = ("backend/kb/recalibration.py", "record_component")
# The table as a statement's target (a column of another table may share its name: the record's does).
WRITES = re.compile(rf"\b(INSERT\s+(OR\s+\w+\s+)?INTO|UPDATE|DELETE\s+FROM)\s+{TABLE}\b", re.I)
FIT_SOURCES = ("backend/learn/fit.py", "backend/learn/components.py")
LINEAGE, TIERED = "backend/memory/lineage.py", "backend/kb/tiered_store.py"
# Names every container answers to: a fit's own `dict.get` is not the record store's `get`.
CONTAINER_NAMES = frozenset(n for kind in (dict, list, set, frozenset, tuple, str, bytes) for n in dir(kind))


def read(paths) -> dict:
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in paths}


def sources() -> dict:
    return read(tracked_backend() + tracked("scripts/*.py"))


# ---- K1 ----------------------------------------------------------------------------------------------------------
def _is_component(node) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "components"
            and isinstance(node.value, ast.Name) and node.value.id == "self")


def _asks_the_switch(test) -> bool:
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "enabled"
               and isinstance(n.func.value, ast.Name) and n.func.value.id == "learned_order"
               for n in ast.walk(test))


def switch_problems(text: str, name: str = RETRIEVER) -> list:
    """Every read of `self.components` that is not under an `if` asking the switch, and every name it was given
    outside one."""
    tree = ast.parse(text)
    guarded: set = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and _asks_the_switch(node.test):
            guarded.update(id(n) for part in [node.test] + node.body for n in ast.walk(part))
    problems = []
    for node in ast.walk(tree):
        if _is_component(node) and isinstance(node.ctx, ast.Load) and id(node) not in guarded:
            problems.append(f"K1: {name}: line {node.lineno} reads the component outside "
                            f"`if ... learned_order.enabled()`: off, the retriever asks it nothing")
    return problems


def test_k1_the_retriever_asks_the_component_only_under_the_switch():
    text = (REPO / RETRIEVER).read_text(encoding="utf-8")
    assert switch_problems(text) == []
    uses = [n for n in ast.walk(ast.parse(text)) if _is_component(n) and isinstance(n.ctx, ast.Load)]
    assert len(uses) >= 2, "non-vacuity: the retriever does read the component it was handed"


PLANTED_OUTSIDE = '''
class R:
    def retrieve(self, scored, now):
        usefulness, learned = self.components.usefulness(scored, now)
        if learned_order.enabled():
            scored = learned_order.deal(scored, usefulness)
        return scored
'''
PLANTED_OTHER_TEST = '''
class R:
    def retrieve(self, scored, now):
        if self.components is not None and settings.semantic_slots() > 0:
            usefulness, learned = self.components.usefulness(scored, now)
        return scored
'''
PLANTED_BY_ANOTHER_NAME = '''
class R:
    def retrieve(self, scored, now):
        reader = self.components
        if learned_order.enabled():
            pass
        return reader.usefulness(scored, now) if reader else scored
'''
GUARDED = '''
class R:
    def retrieve(self, scored, now):
        if self.components is not None and learned_order.enabled():
            usefulness, learned = self.components.usefulness(scored, now)
        return scored
'''


def test_k1_witness_a_call_outside_the_switch_is_named_however_it_is_reached():
    assert switch_problems(GUARDED, "planted.py") == []
    outside = switch_problems(PLANTED_OUTSIDE, "planted.py")
    assert len(outside) == 1 and "line 4" in outside[0], outside
    other = switch_problems(PLANTED_OTHER_TEST, "planted.py")
    assert [p.split("line ")[1].split(" ")[0] for p in other] == ["4", "5"], other
    renamed = switch_problems(PLANTED_BY_ANOTHER_NAME, "planted.py")
    assert len(renamed) == 1 and "line 4" in renamed[0], renamed


# ---- K2 ----------------------------------------------------------------------------------------------------------
def importers(texts: dict) -> dict:
    """file -> the component modules it imports, anywhere in it (a function's own import too)."""
    found: dict = {}
    for name, text in texts.items():
        for node in ast.walk(ast.parse(text)):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            for module in names:
                if module in COMPONENT_MODULES:
                    found.setdefault(name, set()).add(module)
    return found


def importer_problems(texts: dict, answered: dict) -> list:
    found = importers(texts)
    return ([f"K2: {name} imports {', '.join(sorted(found[name]))} and is answered for nowhere: the learning "
             f"code is handed in, not imported" for name in sorted(set(found) - set(answered))]
            + [f"K2: {name} is answered for and imports no component module" for name in sorted(set(answered) - set(found))])


def test_k2_who_imports_the_component_code_is_answered_for_and_the_retriever_is_not_among_them():
    texts = sources()
    assert importer_problems(texts, ANSWERED_IMPORTERS) == []
    assert RETRIEVER not in importers(texts)
    assert not [name for name in importers(texts) if tuple(name.split("/")[:2]) in {("backend", "loop"),
                                                                                     ("backend", "kb")}]
    retriever_imports = {n.module for n in ast.walk(ast.parse(texts[RETRIEVER]))
                         if isinstance(n, ast.ImportFrom) and n.module}
    assert not [m for m in retriever_imports if m.startswith("backend.learn")], retriever_imports


def test_k2_witness_a_retriever_that_imports_the_component_is_named():
    texts = sources()
    planted = {**texts, RETRIEVER: texts[RETRIEVER] + "\nfrom backend.learn import components\n"}
    problems = importer_problems(planted, ANSWERED_IMPORTERS)
    assert len(problems) == 1 and RETRIEVER in problems[0] and "backend.learn.components" in problems[0], problems
    planted = "/".join(("backend", "loop", "planted.py"))
    inside = {**texts, planted: "def deal(rows):\n    import backend.learn.fit as f\n    return f\n"}
    problems = importer_problems(inside, ANSWERED_IMPORTERS)
    assert len(problems) == 1 and planted in problems[0] and "backend.learn.fit" in problems[0]


# ---- K3 ----------------------------------------------------------------------------------------------------------
def _functions(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def writers(texts: dict) -> set:
    """(file, function) of every function holding a string that writes the table: a write verb and the table's
    name in one string constant (an f-string's pieces are read joined)."""
    found = set()
    for name, text in texts.items():
        if TABLE not in text:
            continue
        for function in _functions(ast.parse(text)):
            for node in ast.walk(function):
                pieces = []
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    pieces = [node.value]
                elif isinstance(node, ast.JoinedStr):
                    pieces = ["".join(v.value for v in node.values
                                      if isinstance(v, ast.Constant) and isinstance(v.value, str))]
                if any(WRITES.search(piece) for piece in pieces):
                    found.add((name, function.name))
    return found


def test_k3_the_table_has_one_writer():
    assert writers(sources()) == {WRITER}


def test_k3_witness_a_second_writer_is_named_in_each_verb():
    texts = sources()
    for verb, statement in (("INSERT", "INSERT INTO learned_components (version) VALUES (?)"),
                            ("UPDATE", "UPDATE learned_components SET artefact = ? WHERE version = ?"),
                            ("DELETE", "DELETE FROM learned_components WHERE version = ?")):
        planted = {**texts, "backend/learn/planted.py":
                   f"def tidy(conn, v):\n    conn.execute({statement!r}, (v,))\n"}
        assert writers(planted) == {WRITER, ("backend/learn/planted.py", "tidy")}, verb
    same_file = texts[WRITER[0]] + "\n\ndef rewrite(conn):\n    conn.execute(f\"UPDATE {'learned_components'} SET x = 1\")\n"
    joined = texts[WRITER[0]] + "\n\ndef rewrite(conn, t):\n    conn.execute(f\"UPDATE learned_components SET {t} = 1\")\n"
    assert writers({**texts, WRITER[0]: joined}) == {WRITER, (WRITER[0], "rewrite")}
    assert writers({**texts, WRITER[0]: same_file}) == {WRITER}, "a table named only through a placeholder is not seen: said in the header"


# ---- K4 ----------------------------------------------------------------------------------------------------------
def fed_by_the_ranker(texts: dict) -> dict:
    """What the ranker's own output feeds, derived: a claim ranked higher is injected into more records and fired
    more, so the record's tables, the columns `fire` writes and the record store's reads all carry its echo."""
    lineage = texts[LINEAGE]
    tables = set(re.findall(r"CREATE TABLE IF NOT EXISTS\s+(\w+)", lineage))
    store = next(n for n in ast.parse(lineage).body if isinstance(n, ast.ClassDef) and n.name == "LineageStore")
    methods = {n.name for n in store.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
               and not n.name.startswith("_")} - CONTAINER_NAMES
    triple_store = next(n for n in ast.parse(texts[TIERED]).body if isinstance(n, ast.ClassDef)
                        and n.name == "TripleStore")
    fire = next(n for n in triple_store.body if isinstance(n, ast.FunctionDef) and n.name == "fire")
    columns = set()
    for node in ast.walk(fire):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            update = re.search(r"\bUPDATE\s+triples\s+SET\s+(.*?)\s+WHERE\b", node.value, re.I | re.S)
            if update:
                columns |= set(re.findall(r"(\w+)\s*=", update.group(1)))
    return {"table": tables, "column": columns, "method": methods}


def fed_problems(texts: dict) -> list:
    fed = fed_by_the_ranker(texts)
    words = fed["table"] | fed["column"]            # SQL names: read in a string as whole words
    names = words | fed["method"]                    # and any of the three as an attribute or a name
    problems = []
    for name in FIT_SOURCES:
        tree = ast.parse(texts[name])
        docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                      if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
                      and node.body and isinstance(node.body[0], ast.Expr)
                      and isinstance(node.body[0].value, ast.Constant)}
        for node in ast.walk(tree):
            said = set()
            if isinstance(node, ast.Attribute) and node.attr in names:
                said.add(node.attr)
            elif isinstance(node, ast.Name) and node.id in names:
                said.add(node.id)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                said |= {w for w in words if re.search(rf"\b{w}\b", node.value)}
            for word in sorted(said):
                problems.append(f"K4: {name}: line {node.lineno} names `{word}`: a claim ranked higher earns "
                                f"more of it, and a fit that read it would learn its own echo")
    return problems


def test_k4_no_feature_the_rankers_own_output_feeds():
    texts = sources()
    assert fed_problems(texts) == []
    fed = fed_by_the_ranker(texts)
    print({kind: sorted(found) for kind, found in fed.items()})
    assert fed["column"] == {"fire_count", "last_fired"}, "non-vacuity: what fire() writes"
    assert {"lineage_records", "lineage_injections", "record_commitments"} <= fed["table"]
    assert {"records_resting_on", "injection_counts", "records_injecting"} <= fed["method"]
    assert not fed["method"] & {"get", "count"}, "a container's own names are not the record store's"


def test_k4_witness_a_feature_read_from_the_fire_count_is_named_by_attribute_and_by_column():
    texts = sources()
    by_attribute = {**texts, FIT_SOURCES[1]: texts[FIT_SOURCES[1]] +
                    "\n\ndef more_features(t):\n    return (t.weight, float(t.fire_count))\n"}
    found = fed_problems(by_attribute)
    assert len(found) == 1 and "`fire_count`" in found[0], found
    by_column = {**texts, FIT_SOURCES[0]: texts[FIT_SOURCES[0]] +
                 "\n\nEXTRA = 'SELECT id, last_fired FROM triples'\n"}
    found = fed_problems(by_column)
    assert len(found) == 1 and "`last_fired`" in found[0] and FIT_SOURCES[0] in found[0], found


def test_k4_witness_a_record_table_and_a_record_store_method_no_list_named_are_named():
    """The verifier's M6: the old list named five words and its witness planted two of them. These two plants are
    members of the class that no list in this file names: a table of the record's DDL and a method of its store."""
    texts = sources()
    by_table = {**texts, FIT_SOURCES[1]: texts[FIT_SOURCES[1]] +
                "\n\nCOMMITTED = 'SELECT COUNT(*) FROM record_commitments WHERE lineage_id = ?'\n"}
    found = fed_problems(by_table)
    assert len(found) == 1 and "`record_commitments`" in found[0], found
    by_method = {**texts, FIT_SOURCES[1]: texts[FIT_SOURCES[1]] +
                 "\n\ndef rested_on(lineage, claim):\n    return len(lineage.records_injecting(claim))\n"}
    found = fed_problems(by_method)
    assert len(found) == 1 and "`records_injecting`" in found[0], found
    container = {**texts, FIT_SOURCES[1]: texts[FIT_SOURCES[1]] +
                 "\n\ndef weight_of(rows, claim):\n    return rows.get(claim, 0.0)\n"}
    assert fed_problems(container) == [], "a dict's own get is not the record store's"


# ---- K5 ----------------------------------------------------------------------------------------------------------
def frozen_pair_problems(pairs: dict) -> list:
    mine = sorted(key for key in pairs if key[0] == TABLE)
    want = sorted([(TABLE, "route:governance_components_confirm", "recalibration.record_component"),
                   (TABLE, "cycle", "recalibration.mark_sealed")])
    return [] if mine == want else [f"K5: `{TABLE}` is written under frozen by {mine}, not by the install route "
                                    f"and the seal's mark alone"]


def test_k5_the_freeze_table_holds_the_component_acts_under_the_install_route_alone():
    from tests.test_fz_freeze import PERMITTED_UNDER_FROZEN
    assert frozen_pair_problems(PERMITTED_UNDER_FROZEN) == []
    planted = {**PERMITTED_UNDER_FROZEN, (TABLE, "cycle", "recalibration.record_component"): ("planted", "planted")}
    assert len(frozen_pair_problems(planted)) == 1
    assert len(frozen_pair_problems({k: v for k, v in PERMITTED_UNDER_FROZEN.items() if k[0] != TABLE})) == 1


# ---- K6 ----------------------------------------------------------------------------------------------------------
SERVER, CONFIRM = "backend/server.py", "governance_components_confirm"
INTO_THE_STORE = ("the only way an artefact enters a store", "AN ARTEFACT ENTERS THE STORE BY")
CL3_HEAD = "**A learned ranker is an artefact, installed by a confirmed act,"


def awaited_by_the_route(server_text: str) -> set:
    route = next(n for n in ast.walk(ast.parse(server_text))
                 if isinstance(n, ast.AsyncFunctionDef) and n.name == CONFIRM)
    return {n.value.func.attr for n in ast.walk(route) if isinstance(n, ast.Await) and isinstance(n.value, ast.Call)
            and isinstance(n.value.func, ast.Attribute) and isinstance(n.value.func.value, ast.Name)
            and n.value.func.value.id == "_components"}


def reached_from(components_text: str, awaited: set) -> set:
    """What the route reaches in components.py: the functions it awaits, and those they call or hand on by name
    (`asyncio.to_thread(reproduce, work)`), to a fixed point."""
    functions = {n.name: n for n in ast.parse(components_text).body
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    reached = set(awaited)
    while True:
        more = {c.id for name in reached if name in functions for c in ast.walk(functions[name])
                if isinstance(c, ast.Name) and isinstance(c.ctx, ast.Load) and c.id in functions} - reached
        if not more:
            return reached
        reached |= more


def install_page_problems(texts: dict) -> list:
    awaited = awaited_by_the_route(texts[SERVER])
    reached = reached_from(texts[FIT_SOURCES[1]], awaited)
    public = {n.name for n in ast.parse(texts[FIT_SOURCES[1]]).body
              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    pages = {FIT_SOURCES[1]: ast.get_docstring(ast.parse(texts[FIT_SOURCES[1]]))}
    if "CLAUDE.md" in texts:                    # the public snapshot holds no CLAUDE.md (run/public/build_public.py)
        claude = texts["CLAUDE.md"]
        pages["CLAUDE.md"] = claude[claude.index(CL3_HEAD):].split("\n\n")[0]
    problems = []
    for page, said in pages.items():
        sentences = [s for s in re.split(r"(?<=[.;])\s+", " ".join(said.split())) if any(m in s for m in INTO_THE_STORE)]
        if not sentences:
            problems.append(f"K6: {page} says nothing of how an artefact enters a store")
        for sentence in sentences:
            named = {w for w in re.findall(r"`(?:components\.)?(\w+)`", sentence) if w in public}
            if not awaited & named:
                problems.append(f"K6: {page}: a sentence on how an artefact enters a store names none of "
                                f"{sorted(awaited)}, which the confirm route awaits")
            for name in sorted(named - reached):
                problems.append(f"K6: {page}: a sentence on how an artefact enters a store names `{name}`, which the "
                                f"confirm route does not reach")
    return problems


def install_texts() -> dict:
    """The route, the module, and CLAUDE.md where the tree holds it (the public snapshot does not)."""
    return read([REPO / SERVER, REPO / FIT_SOURCES[1]] + [REPO / "CLAUDE.md" for _held in tracked("CLAUDE.md")])


def test_k6_the_pages_name_what_the_confirm_route_runs():
    texts = install_texts()
    assert awaited_by_the_route(texts[SERVER]) == {"install_async"}, "non-vacuity: derived from the route"
    assert {"install_steps", "reproduce"} <= reached_from(texts[FIT_SOURCES[1]], {"install_async"})
    assert install_page_problems(texts) == []


def test_k6_witness_a_page_naming_install_or_the_fit_as_the_way_in_is_named():
    """Each planted sentence is named on each page the tree holds: the module's docstring always, CLAUDE.md where
    the tree holds it (v1.2.0's trial snapshot: this test indexed CLAUDE.md and failed there)."""
    texts = install_texts()
    opening = '"""CL-3: where a fit meets a store'
    assert texts[FIT_SOURCES[1]].count(opening) == 1
    for planted, name in (("**`components.install` is the only way an artefact enters a store**, called by the route.",
                           "install"),
                          ("`components.fit_candidate` is the only way an artefact enters a store.", "fit_candidate")):
        plants = {FIT_SOURCES[1]: texts[FIT_SOURCES[1]].replace(opening, '"""' + planted + " CL-3: where a fit meets a store", 1)}
        if "CLAUDE.md" in texts:
            claude = texts["CLAUDE.md"]
            start = claude.index(CL3_HEAD)
            paragraph = claude[start:].split("\n\n")[0]
            plants["CLAUDE.md"] = claude[:start] + paragraph + " " + planted + claude[start + len(paragraph):]
        for page, planted_text in plants.items():
            found = install_page_problems({**texts, page: planted_text})
            assert f"K6: {page}: a sentence on how an artefact enters a store names `{name}`, which the confirm " \
                   f"route does not reach" in found, (page, found)


def test_claude_md_is_read_only_where_git_tracks_it(tmp_path, monkeypatch):
    """v1.2.0's verifier (must-fix 6) and its first delta check (M4): whether CLAUDE.md is read was decided by a file
    of that name lying in the tree, so a public checkout holding a contributor's own untracked CLAUDE.md failed these
    tests. Git decides, and git is asked: a temporary index without CLAUDE.md, the file left on disk."""
    import os
    from tests import _proc
    if not (REPO / "CLAUDE.md").is_file() or not tracked("CLAUDE.md"):
        pytest.skip("this tree neither holds nor tracks a CLAUDE.md to hide from git")
    index = tmp_path / "index"
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    for argv in (["git", "read-tree", "HEAD"], ["git", "rm", "--cached", "-q", "CLAUDE.md"]):
        done = _proc.run(argv, cwd=REPO, env=env, timeout=60, capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
        assert done.returncode == 0, (argv, done.stderr)
    monkeypatch.setenv("GIT_INDEX_FILE", str(index))
    assert not tracked("CLAUDE.md") and tracked("docs/CONTRACTS.md"), "git, asked, no longer tracks CLAUDE.md"
    held = install_texts()
    assert "CLAUDE.md" not in held and FIT_SOURCES[1] in held, sorted(held)
