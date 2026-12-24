"""AR (advice recall), A-1 and A-2 — the just-culture guards.

NEXUS never aggregates by person. A surface that returns per-person rows
declares that it does, in its payload, in docs/CONTRACTS.md, and in its ratchet
classification. Two guards, both DERIVED:

  T9   nothing in the backend groups, counts, ranks or orders by a person
       field — in SQL-string form and in Python form, by AST over EVERY
       module of it, read whole, whether or not a route reaches the code —
       except what authority surfaces alone lead to (`Mentions`). Until
       UF-1 it read each route's endpoint and one call level under it;
  T10  every exposed read whose response carries a person field carries
       all three declarations — found by CALLING every GET route on a
       populated fixture and walking the JSON for a population member,
       because a response is what a consumer receives and a static reading
       of it guesses.

THE POPULATION IS DERIVED, NOT LISTED (`person_field_population`):
  1. every column in the live DDL whose name ends `_by`;
  2. every field the actor vocabulary module defines, as `actor_<field>`;
  3. every DDL column or request-model field whose name begins `accountable`.
A new person field is covered without an edit here. Non-vacuity: the
population and the surface count are printed by the tests.

EXISTING HITS ARE EXEMPTED, NOT FIXED, in this packet: each is named with
the reason `pre-existing, recorded for the register`, and each exemption is
pinned by a test that fails when the hit disappears, so the list cannot
rot. The companions plant a column name that this module's guard source
never mentions — in SQL (T9c), in Python (T9d), and as an undeclared
per-person route (T10c); T9e derives the planted name from the companions
and asserts it occurs nowhere else in this file.

T9 READS FORMS, AND PROVES NOTHING OF A FORM IT DOES NOT KNOW. Those it
knows are the ones planted below, and no more is claimed. Some that it is
known not to see are planted too: a member read through more than one name;
a field whose name is put together at run time; a field, or a key, handed
to a function that counts by whatever it is given; a function that gives a
place in a table or a test; an order that a class gives its own objects;
rows passed over by hand; a statement whose list of parts is added to; and
a library's call that is no form.

What T9 shows is *not computed here*. It does not show *not derivable*:
a consumer can group the recall's rows in one line. That is why the
declaration exists.
"""
from __future__ import annotations

import ast
import dataclasses
import functools
import inspect
import os
import re
import sqlite3
import tempfile
import textwrap
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from tests._tracked import tracked_backend
from tests.fixtures.advice_recall_fixture import build
from tests.test_bind_conditional_routes import PER_PERSON_ROWS

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "just-culture-token"
H = {"Authorization": f"Bearer {TOKEN}"}

# B-40 — THE WORK/AUTHORITY CLAUSE (Fable, 30 September). Aggregates of
# cognition, turns, citations or units by the person doing the work are
# forbidden. Governed acts are attributable to their actor by construction;
# surfaces over them are declared per-person and gated. The guard ALLOWS a
# person-field aggregate on an AUTHORITY surface and forbids it everywhere
# else, and an authority surface is DERIVED, never listed: served by the
# governance router (the APIRouter the app exposes on `app.state`), gated
# with the token dependency, and carrying the per-person declaration. No
# route path appears in this rule, and the module's own source is checked
# for the two live paths (test_guard_source_names_no_governance_path). The
# old two-name "pre-existing" aggregation exemption is gone.
#
# Pre-existing per-person read surfaces without the three declarations;
# each is pinned by test_per_person_surfaces_declare's stale-exemption check.
# B-40 declared the two governance reads and removed them from here.
EXEMPT_DECLARATION: dict[str, str] = {
    "/lineage/{lineage_id}": "pre-existing, recorded for the register: the record carries accountable_identity and boundary_asserted_by; gated",
    "/lineage/recent": "pre-existing, recorded for the register: records carry accountable_identity; gated",
    "/belief/{belief_id}/provenance": "pre-existing, recorded for the register: steps carry the actor fields; gated",
    "/governance/refusals": "pre-existing, recorded for the register: rows carry the actor fields; gated",
}


def _gated(route) -> bool:
    """Gated with the token dependency, by introspection of the route's dependant."""
    from backend.server import require_token
    return any(getattr(d, "call", None) is require_token
               for d in getattr(getattr(route, "dependant", None), "dependencies", []) or [])


def _declares_per_person(route) -> bool:
    try:
        node = _fn_ast(route.endpoint)
    except (OSError, TypeError):
        return False
    return any(isinstance(n, ast.Constant) and n.value == "per_person" for n in ast.walk(node))


def authority_surfaces(app, ratchet: dict | None = None) -> set[str]:
    """DERIVED: the paths served by the app's governance router (the object on
    `app.state.governance_router`, never a prefix string) that are gated and
    carry the per-person declaration in their payload and in the ratchet
    (`PER_PERSON_ROWS`, or the dict a companion passes). Empty when the app
    exposes no governance router."""
    router = getattr(app.state, "governance_router", None)
    if router is None:
        return set()
    ratchet = PER_PERSON_ROWS if ratchet is None else ratchet
    endpoints = {r.endpoint for r in router.routes}
    out = set()
    for route in app.routes:
        if getattr(route, "endpoint", None) not in endpoints:
            continue
        if _gated(route) and route.path in ratchet and _declares_per_person(route):
            out.add(route.path)
    return out


# ---------------------------------------------------------------------------
# the population, derived
# ---------------------------------------------------------------------------

def _live_schema_columns() -> list[tuple[str, str]]:
    """(table, column) over every table the application's DDL creates, by
    executing the real constructors into a scratch directory."""
    from backend.server import create_services
    from tests.conftest import OfflineTestProvider
    os.environ.setdefault("NEXUS_API_TOKEN", TOKEN)
    d = Path(tempfile.mkdtemp())
    svc = create_services(kb_db_path=d / "kb.db", chroma_dir=d / "chroma", eval_log_path=d / "m.jsonl",
                          archive_db_path=d / "a.db", snapshots_dir=d / "snap", provider=OfflineTestProvider())
    out = []
    for conn in (svc.store.conn, svc.archive_chain.conn):          # the two stores, on either backend
        for t in conn.tables():
            out += [(t, col.name) for col in conn.columns(t)]
    del svc
    return out


def _request_model_fields() -> list[str]:
    import backend.server as srv
    out = []
    for _name, obj in inspect.getmembers(srv):
        if inspect.isclass(obj) and issubclass(obj, BaseModel) and obj is not BaseModel:
            out += list(obj.model_fields)
    return out


def person_field_population(schema_columns=None, request_fields=None) -> set[str]:
    """The person fields, derived from three sources (A-1). `schema_columns`
    and `request_fields` exist so a companion can feed a planted schema."""
    from backend.kb.recalibration import Actor
    cols = schema_columns if schema_columns is not None else _live_schema_columns()
    fields = request_fields if request_fields is not None else _request_model_fields()
    pop = {c for _t, c in cols if c.endswith("_by")}
    pop |= {f"actor_{f.name}" for f in dataclasses.fields(Actor)}
    pop |= {c for _t, c in cols if c.startswith("accountable")}
    pop |= {f for f in fields if f.startswith("accountable")}
    return pop


# ---------------------------------------------------------------------------
# T9's static population — the whole backend, read (UF-1)
# ---------------------------------------------------------------------------

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
COMPREHENSION = (ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp)


@functools.lru_cache(maxsize=1)
def _backend() -> dict[str, ast.Module]:
    parts = {f: f.relative_to(ROOT).with_suffix("").parts for f in map(Path, tracked_backend())}
    return {".".join(name[:-1] if name[-1] == "__init__" else name): ast.parse(f.read_text(encoding="utf-8")) for f, name in parts.items()}


def backend_files() -> dict[str, ast.Module]:
    """{dotted name: its parsed source} over the tracked backend: a new dict each time, and the same trees."""
    return dict(_backend())


def _fn_ast(fn) -> ast.AST:
    return ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]


def _name(node: ast.AST) -> "str | None":
    """`x` of `x` and of `a.b.x`: what is asked for, whatever it is asked of."""
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None


class Names:
    """What a name can stand for where it is used: what its own function gives it anywhere, or one around that, a
    parameter's own value among it; and by the name alone, so it does not matter how it came there, what any module gives
    it outside a function, or to an attribute of that name; for a function, what it gives back. A thing has the names that
    imports give it too."""

    def __init__(self, files: "dict[str, ast.Module]"):
        self.around: dict[int, tuple] = {}                       # a node: the functions it stands in
        self.within: dict[tuple, list] = {}                      # (a function, a name): what it gives it
        self.outside: dict[str, list] = {}
        self.returns: dict[str, list] = {}
        self.imported: dict[str, set] = {}                       # another name: the thing's own, wherever it is given
        for tree in files.values():
            todo = [(tree, ())]
            while todo:
                n, around = todo.pop()
                self.around[id(n)] = around
                here = (*around, id(n)) if isinstance(n, FUNCTION) else around
                todo += [(child, here) for child in ast.iter_child_nodes(n)]
                if isinstance(n, FUNCTION):
                    shared = {name for x in ast.walk(n) if isinstance(x, ast.Global) for name in x.names}
                    self.within.update({(id(n), name): self.outside.setdefault(name, []) for name in shared})
                    self.returns.setdefault(n.name, []).extend(r.value for r in ast.walk(n) if isinstance(r, ast.Return) and r.value is not None)
                    placed, a = [*n.args.posonlyargs, *n.args.args], n.args
                    for arg, value in [*zip(placed[len(placed) - len(a.defaults):], a.defaults), *zip(a.kwonlyargs, a.kw_defaults)]:
                        if value is not None:
                            self.within.setdefault((id(n), arg.arg), []).append(value)
                for a in n.names if isinstance(n, (ast.Import, ast.ImportFrom)) else ():
                    if a.asname not in (None, a.name):
                        self.imported.setdefault(a.asname, set()).add(a.name.split(".")[-1])
                for name, value, attribute in self._given(n):
                    to = self.outside.setdefault(name, []) if attribute or not around else self.within.setdefault((around[-1], name), [])
                    to.append(value)

    @staticmethod
    def _given(n: ast.AST) -> list:
        """[(a name, what this statement gives it, whether it is an attribute's)]; a loop gives its names what it goes
        over, and `x += y` gives `x + y`."""
        pairs = []
        if isinstance(n, ast.Assign):
            pairs = [(to, n.value) for to in n.targets]
        elif isinstance(n, (ast.AnnAssign, ast.NamedExpr)) and n.value is not None:
            pairs = [(n.target, n.value)]
        elif isinstance(n, ast.AugAssign) and isinstance(n.op, ast.Add):
            pairs = [(n.target, ast.BinOp(left=n.target, op=ast.Add(), right=n.value))]
        elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)):
            pairs = [(n.target, n.iter)]
        out = []
        for to, value in pairs:
            each = isinstance(to, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)) and len(to.elts) == len(value.elts)
            for t, v in zip(to.elts, value.elts) if each else [(to, value)]:
                out += [(_name(x), v, isinstance(x, ast.Attribute)) for x in (t.elts if isinstance(t, (ast.Tuple, ast.List)) else [t]) if _name(x)]
        return out

    def of(self, node: ast.AST, around: tuple, functions: bool = True) -> list:
        out = []
        for name in {_name(node), *self.imported.get(_name(node), ())}:
            for function in around if isinstance(node, ast.Name) else ():
                out += self.within.get((function, name), [])
            out += [*self.outside.get(name, []), *(self.returns.get(name, []) if functions else [])]
        return list({id(x): x for x in out}.values())


# ---------------------------------------------------------------------------
# the detector — SQL form and Python form
# ---------------------------------------------------------------------------

READS_BY_NAME = ("get", "getattr", "itemgetter", "attrgetter", "pop")
KEYED = ("sorted", "sort", "max", "min", "groupby", "nlargest", "nsmallest")
GATHERS = ("Counter", "groupby", "defaultdict")
ONE_OF_EACH = ("set", "frozenset", "dict", "fromkeys", "update")
_CLAUSES = ("GROUP BY", "ORDER BY", "PARTITION BY")
_ADDS_UP = re.compile(r"\b(?:COUNT|SUM|TOTAL|AVG|MIN|MAX|GROUP_CONCAT|STRING_AGG|ARRAY_AGG)\s*\(|\bDISTINCT\b", re.I)
DEEP = 3                                                         # names a text is put together through


def _parts(text: str) -> list[str]:
    """`text` cut at its commas, but not at those inside brackets; it ends where a bracket it did not open closes."""
    depth, out = 0, [""]
    for char in text:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if depth < 0:
            break
        if char == "," and not depth:
            out.append("")
        else:
            out[-1] += char
    return out


def _sql_hits(text: str, population: set[str]) -> list[tuple[str, str]]:
    """A member grouped, ordered or partitioned by: by its own name, or by the place or the other name that a select list
    of the statement gives it (`GROUP BY 1`, `SELECT … AS who … GROUP BY who`). And a statement that adds rows up, or
    takes them once each, and names a member anywhere: in its list, its WHERE, its ON or its FILTER."""
    within = lambda part: [m for m in population if re.search(rf"\b{re.escape(m)}\b", part)]      # noqa: E731
    clauses = [(clause.lower().replace(" ", "_"), m.group(1)) for clause in _CLAUSES
               for m in re.finditer(clause + r"\s+(.*?)(?=\b(?:GROUP|ORDER|PARTITION) BY\b|\bLIMIT\b|\bHAVING\b|;|$)", text, re.I | re.S)]
    hits = [(form, member) for form, by in clauses for member in within(by)]
    if re.search(r"\bSELECT\b", text, re.I) and _ADDS_UP.search(text):
        hits += [("adds_up", member) for member in within(text)]
    for m in re.finditer(r"\bSELECT\b(.*?)\bFROM\b", text, re.I | re.S):
        for place, item in enumerate(_parts(m.group(1)), 1):
            other = re.search(r"(?:\s|\))(?:AS\s+)?[\"`\[]?(\w+)[\"`\]]?\s*$", item, re.I)
            hits += [(form, member) for member in within(item) for form, by in clauses
                     if other and re.search(rf"\b{re.escape(other.group(1))}\b", by) or any((part.split() or [""])[0].rstrip(")") == str(place) for part in _parts(by))]
    return hits


def detect_person_aggregation(tree: ast.AST, population: set[str], names: "Names | None" = None) -> list[dict]:
    """The groupings, counts and orders over a population member in this code that it knows. WHAT IT NAMES IS WHAT THE
    PLANTS BELOW HOLD (`_IN_PYTHON`, and the two tests of statements), and nothing is claimed of a way to write one that
    no plant has: this reads forms, and proves nothing.

    A member is read by its name in a subscript, an attribute or a call that takes it by name, and through one name that
    stands for that (`Names`). It is counted or ordered by in a statement, as the key of a sort or a grouping, in what a
    collection is made of, as what picks a place in a table, or in the test that picks one person's rows."""
    names = names or Names({"": tree})
    around: tuple = ()                                           # the functions what is being read stands in

    def called(node: ast.AST) -> "str | None":
        """The member that `node` is the name of: its text, or a constant's that stands for it."""
        given = [node, *names.of(node, around, functions=False)] if _name(node) else [node]
        return next((x.value for x in given if isinstance(x, ast.Constant) and isinstance(x.value, str) and x.value in population), None)

    def reads(node: ast.AST, functions: bool = False, through: int = 1) -> "str | None":
        for n in ast.walk(node):
            asked = n.args if isinstance(n, ast.Call) and _name(n.func) in READS_BY_NAME else [n.slice] if isinstance(n, ast.Subscript) else []
            member = next(filter(None, map(called, asked)), None)
            if member:
                return member
            if isinstance(n, ast.Attribute) and n.attr in population:
                return n.attr
            for given in names.of(n, around, functions) if through and _name(n) else ():
                member = reads(given, through=0)
                if member:
                    return member
        return None

    def text_of(node: ast.AST, deep: int = DEEP) -> str:
        """The text a string expression makes, as far as it can be read: its parts, and what the names in it stand for."""
        if isinstance(node, ast.Constant):
            return node.value if isinstance(node.value, str) else " ? "
        if isinstance(node, ast.JoinedStr):
            return "".join(text_of(v.value if isinstance(v, ast.FormattedValue) else v, deep) for v in node.values)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return text_of(node.left, deep) + text_of(node.right, deep)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            text, right = text_of(node.left, deep), node.right
            parts = right.elts if isinstance(right, ast.Tuple) else right.values if isinstance(right, ast.Dict) else [right]
        elif isinstance(node, ast.Call) and _name(node.func) == "format" and isinstance(node.func, ast.Attribute):
            text, parts = text_of(node.func.value, deep), [*node.args, *(k.value for k in node.keywords)]
        elif isinstance(node, ast.Call) and _name(node.func) == "join" and node.args:
            return text_of(node.args[0], deep)
        elif isinstance(node, (ast.List, ast.Tuple)):
            return " ".join(text_of(x, deep) for x in node.elts)
        elif isinstance(node, (ast.ListComp, ast.GeneratorExp)):
            return text_of(node.elt, deep)
        else:
            asked = node.func if isinstance(node, ast.Call) else node
            return " ".join(text_of(given, deep - 1) for given in names.of(asked, around, isinstance(node, ast.Call))) or " ? " if deep and _name(asked) else " ? "
        given = [text_of(part, deep) for part in parts]
        places = re.compile(r"%\(\w+\)s|%s|\{[^{}]*\}")
        if len(places.findall(text)) == len(given) and not re.search(r"%\(|\{\w", text):
            return places.sub(lambda _m, left=iter(given): next(left), text)
        return places.sub(lambda _m: " , ".join(given), text)                      # a place with a name is any of them

    hits: dict = {}

    def hit(form: str, member: "str | None", node: ast.AST) -> None:
        if member:
            hits.setdefault((form, member, node.lineno), {"form": form, "member": member, "line": node.lineno})
    inside = {id(x) for n in ast.walk(tree) if isinstance(n, (ast.JoinedStr, ast.BinOp)) for x in ast.walk(n) if x is not n}
    for n in ast.walk(tree):
        around = names.around.get(id(n), ())
        if id(n) not in inside and (isinstance(n, (ast.JoinedStr, ast.BinOp)) or isinstance(n, ast.Constant) and isinstance(n.value, str)
                                    or isinstance(n, ast.Call) and _name(n.func) in ("format", "join")):
            for form, member in _sql_hits(text_of(n), population):
                hit(f"sql:{form}", member, n)
        if isinstance(n, ast.AugAssign) and isinstance(n.op, ast.Add) and _name(n.target):
            for form, member in _sql_hits(text_of(n.target), population):
                hit(f"sql:{form}", member, n)
        if isinstance(n, ast.Call):
            name, given = _name(n.func), [*n.args, *(k.value for k in n.keywords if k.arg != "key")]
            keys = [*(k.value for k in n.keywords if k.arg == "key"), *(a for a in n.args if isinstance(a, ast.Lambda)), *(n.args[2:] if name in ("nlargest", "nsmallest") else ())]
            for part in keys if name in KEYED else ():
                hit(f"py:{name}(key=)", reads(part, functions=True), n)
            for arg in given if name in GATHERS else ():
                hit(f"py:{name}", reads(arg, functions=True), n)
            given += [n.func.value] if name == "sort" and isinstance(n.func, ast.Attribute) else []
            for arg in given if name in ONE_OF_EACH or name in KEYED and not keys else ():          # with a key, it is by that
                for made, through in [(arg, 1), *((x, 0) for x in (names.of(arg, around) if _name(arg) else ()))]:
                    for each in ([made.key] if isinstance(made, ast.DictComp) else [made.elt] if isinstance(made, COMPREHENSION) else
                                 made.args[:1] if isinstance(made, ast.Call) and _name(made.func) == "map" else
                                 [key for key in made.keys if key is not None] if isinstance(made, ast.Dict) else ()):
                        hit(f"py:{name}", reads(each, functions=True, through=through), n)
            for test in (x for x in ast.walk(n.args[0]) if isinstance(x, ast.Compare)) if name == "filter" and n.args else ():
                hit("py:picked for one", reads(test), test)
            if name == "setdefault" and n.args:
                hit("py:dict.setdefault", reads(n.args[0]), n)
        elif isinstance(n, ast.Subscript) and not isinstance(n.slice, ast.Constant):
            hit("py:dict[member]", reads(n.slice), n)
        elif isinstance(n, (ast.DictComp, ast.SetComp)):
            hit("py:comprehension-key", reads(n.key if isinstance(n, ast.DictComp) else n.elt, functions=True), n)
        by_hand = isinstance(n, ast.If) and any(
            isinstance(x, ast.AugAssign) or isinstance(x, ast.Call) and _name(x.func) in ("append", "add", "extend", "insert")
            or isinstance(x, ast.Assign) and isinstance(x.value, ast.BinOp) and {_name(y) for y in ast.walk(x.value)} & {_name(to) for to in x.targets} - {None}
            for x in ast.walk(n))
        for part in [n.test] if by_hand else getattr(n, "ifs", []):
            hit("py:picked for one", reads(part, through=0), part)
            for test in (x for x in ast.walk(part) if isinstance(x, ast.Compare)) if not by_hand else ():
                hit("py:picked for one", reads(test), test)
    return list(hits.values())


# ---------------------------------------------------------------------------
# who names a function: the one thing an authority surface's aggregate is allowed by
# ---------------------------------------------------------------------------

class Mentions:
    """Who names a function, by the name alone and whatever it stands for there, so rather too many than too few: every
    function whose own code holds the name, as a name, an attribute, an import or a text of that name; and for code
    outside a function, the module. A name that two functions have says nothing of which one is meant."""

    def __init__(self, files: "dict[str, ast.Module]"):
        self.by: dict[str, set] = {}
        self.at: dict[str, list] = {}
        self.defined: Counter = Counter()
        for module, tree in files.items():
            spans = [(n.lineno, n.end_lineno, n.name) for n in ast.walk(tree) if isinstance(n, FUNCTION)]
            self.at[module] = sorted(spans, key=lambda s: s[1] - s[0])
            self.defined.update(name for _first, _last, name in spans)
            for n in ast.walk(tree):
                said = [_name(n)] if _name(n) else [a.name for a in n.names] if isinstance(n, (ast.Import, ast.ImportFrom)) else \
                    [n.value] if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.isidentifier() else []
                for name in said:
                    self.by.setdefault(name, set()).add((module, self.function(module, n.lineno)))

    def function(self, module: str, line: int) -> str:
        """The innermost function a line stands in, or "" outside any."""
        return next((name for first, last, name in self.at[module] if first <= line <= last), "")

    def ends(self, module: str, function: str, endpoints: "set[tuple[str, str]]") -> "set[tuple[str, str]]":
        """Everything that names it, and that names what names it, to the end: every route's endpoint on the way, itself
        among them; those that nothing names in their turn; and every name on the way that is not one function's."""
        seen, todo, ends = {function}, [function], {(module, function)} & endpoints
        while todo:
            for module, by in self.by.get(todo.pop(), set()):
                if (module, by) in endpoints:
                    ends.add((module, by))
                if not by or not self.by.get(by, set()) - {(module, by)}:
                    ends.add((module, by))
                elif by not in seen:
                    seen.add(by)
                    todo.append(by)
        return ends | {("", f"{name}, which is not one function") for name in seen if self.defined[name] != 1} or {("", function)}


def person_aggregation_hits(app, population=None, files=None, only: "str | None" = None) -> list[dict]:
    """Every hit in the whole backend (or in one module of it), whether or not a route reaches it: with the function it
    stands in, the surfaces it ends in, and `allowed` where every one of them is an authority surface."""
    population = population if population is not None else person_field_population()
    files = backend_files() if files is None else files
    names, mentions, out = Names(files), Mentions(files), []
    paths, authority = {}, authority_surfaces(app)
    for r in app.routes:
        if getattr(r, "endpoint", None) and getattr(r, "path", None):
            paths.setdefault((r.endpoint.__module__, getattr(r.endpoint, "__name__", "")), set()).add(r.path)
    for module in files if only is None else [only]:
        for h in detect_person_aggregation(files[module], population, names):
            function = mentions.function(module, h["line"])
            ends = mentions.ends(module, function, set(paths)) if function else {(module, "")}
            surfaces = sorted(path for at, by in ends for path in paths.get((at, by), {f"{at}: {by or 'its own code'}"}))
            out.append({"module": module, "function": function, "surfaces": surfaces, "allowed": set(surfaces) <= authority, **h})
    return out


def planted_hits(app, module: str, *edits: "tuple[str, str]", end: str = "") -> list[str]:
    """The forms named in `module`, read as it would be after these edits, that are not allowed; none is there now."""
    path = ROOT.joinpath(*module.split("."))
    source = (path / "__init__.py" if path.is_dir() else path.with_suffix(".py")).read_text(encoding="utf-8")
    assert [h for h in person_aggregation_hits(app, only=module) if not h["allowed"]] == [], module
    for old, new in edits:
        assert source.count(old) == 1, ("the plant has one place", old)
        source = source.replace(old, new)
    files = {**backend_files(), module: ast.parse(source + end)}
    return sorted({h["form"] for h in person_aggregation_hits(app, files=files, only=module) if not h["allowed"]})


# ---------------------------------------------------------------------------
# T10's population — the responses, walked
# ---------------------------------------------------------------------------

def _actor_field_names() -> set[str]:
    from backend.kb.recalibration import Actor
    return {f.name for f in dataclasses.fields(Actor)}


def _keys_in(obj, population: set[str], found: set[str]) -> None:
    """A population member as a key anywhere in the document; and the actor
    vocabulary's nested form — `"actor": {"id", "role", "source"}` — read as
    the `actor_<field>` members it serialises (derived from the dataclass,
    so a fourth actor field is covered without an edit here)."""
    if isinstance(obj, dict):
        actor_fields = _actor_field_names()
        for k, v in obj.items():
            if k in population:
                found.add(k)
            if k == "actor" and isinstance(v, dict) and actor_fields <= set(v):
                found |= {f"actor_{f}" for f in actor_fields if f"actor_{f}" in population}
            _keys_in(v, population, found)
    elif isinstance(obj, list):
        for v in obj:
            _keys_in(v, population, found)


def per_person_surfaces(client, population, substitutions: dict[str, str],
                        headers: dict | None = None) -> dict[str, set[str]]:
    """Every GET route whose JSON response carries a population member as a
    key, anywhere in the document. Called on the app's own router, with path
    parameters substituted from the fixture."""
    found: dict[str, set[str]] = {}
    for route in client.app.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None) or set()
        if not path or "GET" not in methods or path.startswith(("/docs", "/redoc", "/openapi")):
            continue
        url = path
        for k, v in substitutions.items():
            url = url.replace(k, v)
        r = client.get(url, headers=headers or {})
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("application/json"):
            continue
        members: set[str] = set()
        _keys_in(r.json(), population, members)
        if members:
            found[path] = members
    return found


def declarations_for(app, path: str) -> dict[str, bool]:
    """The three declarations a per-person surface must carry."""
    payload = False
    for route in app.routes:
        if getattr(route, "path", None) == path:
            node = _fn_ast(route.endpoint)
            payload = any(isinstance(n, ast.Constant) and n.value == "per_person" for n in ast.walk(node))
    claude = (ROOT / "docs" / "CONTRACTS.md").read_text(encoding="utf-8")
    return {"payload": payload,
            "contracts_md": path in claude and "per-person" in claude,
            "ratchet": path in PER_PERSON_ROWS}


# ---------------------------------------------------------------------------
# the app under test — the recall fixture, with a supersede on record
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    from backend.server import create_app, create_services
    tmp = tmp_path_factory.mktemp("just_culture")
    # W1 — set for this module and restored after it. Assigned directly, they
    # outlived the module: every later module ran with this token and wrote
    # its calibration rows here (conftest's per-module redirect check).
    env = pytest.MonkeyPatch()
    env.setenv("NEXUS_API_TOKEN", TOKEN)
    env.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    fx = build(tmp)
    svc = create_services(kb_db_path=fx.kb_path, chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                          archive_db_path=fx.archive_path, snapshots_dir=tmp / "snap")
    client = TestClient(create_app(svc))
    # One governance row of each kind, so every governance read has a person field to show.
    client.post("/governance/envelope/confirm", json={"version": "v1", "max_delta": 0.1,
                "movable_classes": ["asserted"], "reason": "fixture", "confirmed": True,
                "actor_id": "board"}, headers=H)
    client.post("/outcome/confirm", json={"event_type": "review", "decision": "ok", "direction": "neutral",
                "references": {"belief_ids": [fx.rev3]}, "confirmed": True, "actor_id": "alice"}, headers=H)
    client.post("/kb/index/confirm", json={"confirmed": False}, headers=H)     # a recorded refusal
    # W6 — a unit's close, so the boundary ledger's read has a row to show, with its actor and its accountable
    # identity (the verifier's finding: with no act in the fixture the guard never saw that read). Made through
    # the store's one call for an act off a turn: this fixture's services have no model to answer a turn.
    svc.work_units.resolve_for_turn(session_id="jc", requested_id="jc-unit", accountable="alice",
                                    actor={"id": "alice"}, boundary="close")
    yield fx, svc, client
    env.undo()


# ---------------------------------------------------------------------------
# T9 — no person aggregation on exposed surfaces
# ---------------------------------------------------------------------------

def test_no_person_aggregation_on_exposed_surfaces(rig):
    """Nothing in the backend groups, counts, ranks or orders by a person field, but what authority
    surfaces alone lead to; the fields and the files are derived, so a new one is covered without an
    edit here."""
    _fx, _svc, client = rig
    population = person_field_population()
    print(f"\nT9 population ({len(population)}): {sorted(population)}")
    assert len(population) >= 5 and "accountable_identity" in population
    files = backend_files()
    functions = sum(isinstance(n, FUNCTION) for tree in files.values() for n in ast.walk(tree))
    print(f"T9 read: {len(files)} modules, whole, {functions} functions among them")
    assert len(files) == len({*tracked_backend()}) > 100 and functions > 1500, "every tracked file of the backend, by its own name"
    hits = person_aggregation_hits(client.app, population)
    unexempt = [h for h in hits if not h["allowed"]]
    print(f"T9 hits: {len(hits)}, only authority surfaces lead to them: {len(hits) - len(unexempt)}: "
          f"{[(h['module'], h['function'], h['form'], h['member'], h['surfaces']) for h in hits]}")
    assert not unexempt, f"person aggregation that more than an authority surface leads to: {unexempt}"
    # The allowed direction: grouping by work unit passes.
    unit_route = ast.parse(textwrap.dedent("""
        async def by_unit(rows):
            from collections import Counter
            return Counter(r["work_unit_id"] for r in rows)
    """)).body[0]
    assert detect_person_aggregation(unit_route, population) == []


def test_authority_surfaces_are_derived(rig):
    """B-40, non-vacuity: the authority-surface set derived today is exactly two routes, both
    under the governance router's prefix (read from the router object), printed — and the live
    per-actor aggregation the budget report performs falls on one of them, so the rule is
    exercised rather than vacuous. No path is listed here."""
    _fx, _svc, client = rig
    router = client.app.state.governance_router
    authority = authority_surfaces(client.app)
    on_router = {x.endpoint for x in router.routes}
    print(f"\nB-40 authority surfaces (derived): {sorted(authority)}; router prefix {router.prefix!r}; "
          f"routes on the router: {sorted(r.path for r in client.app.routes if getattr(r, 'endpoint', None) in on_router)}")
    assert len(authority) == 3 and all(p.startswith(router.prefix + "/") for p in authority)   # CL-3: the third
    assert authority <= set(PER_PERSON_ROWS)
    on_authority = [h for h in person_aggregation_hits(client.app) if h["allowed"] and set(h["surfaces"]) <= authority]
    assert on_authority, "the budget report no longer aggregates per actor — the rule has nothing to allow"
    assert {h["member"] for h in on_authority} & {"actor_id", "actor_role", "actor_source"}


def test_governance_reads_gated_same_body(rig):
    """Both governance reads return 401 without a token, and with one the same body as before
    B-40 apart from the declaration block."""
    _fx, _svc, client = rig
    client.headers.pop("Authorization", None)
    for path in sorted(authority_surfaces(client.app)):
        assert client.get(path).status_code == 401, path
        body = client.get(path, headers=H).json()
        assert body["per_person"]["declared"] is True and body["per_person"]["label"] == "asserted"
        rest = {k: v for k, v in body.items() if k != "per_person"}
        assert rest and "per_person" not in rest
        assert "Aggregates of cognition" in body["per_person"]["note"]


# ---------------------------------------------------------------------------
# B-40 companions — the authority rule, planted from every side
# ---------------------------------------------------------------------------

def _fixture_governance_app(*, on_router: bool, gated: bool, declared: bool, aggregate: str):
    """A fixture app with its own governance APIRouter on app.state, and one route placed as
    the arguments say, whose body performs `aggregate` (a SQL string over a person field)."""
    from fastapi import APIRouter, Depends
    from backend.server import require_token
    app = FastAPI()
    router = APIRouter(prefix="/governance")
    app.state.governance_router = router
    deps = [Depends(require_token)] if gated else []
    target = router if on_router else app
    src = ("async def planted(conn):\n"
           f"    rows = conn.execute({aggregate!r}).fetchall()\n"
           + ("    return {'rows': rows, 'per_person': {'declared': True}}\n" if declared
              else "    return {'rows': rows}\n"))
    ns: dict = {}
    exec(src, ns)                                    # the route's source is inspectable
    import linecache
    linecache.cache["<planted>"] = (len(src), None, src.splitlines(True), "<planted>")
    ns["planted"].__code__ = ns["planted"].__code__.replace(co_filename="<planted>")
    target.get("/planted", dependencies=deps)(ns["planted"])
    for r in router.routes:                          # mounted flat, as the app does (B-40)
        app.router.routes.append(r)
    path = "/governance/planted" if on_router else "/planted"
    ratchet = {path: "planted"} if declared else {}
    return app, path, ratchet


def _planted_hits(app, path):
    route = next(r for r in app.routes if getattr(r, "path", None) == path)
    return detect_person_aggregation(_fn_ast(route.endpoint), person_field_population())


def test_companion_1_work_aggregate_outside_the_router_is_named():
    """Companion 1: a route OUTSIDE the governance router that groups by `actor_id` is named,
    even though it is gated and declared."""
    app, path, ratchet = _fixture_governance_app(
        on_router=False, gated=True, declared=True,
        aggregate="SELECT actor_id, COUNT(*) FROM outcome_events GROUP BY actor_id")
    hits = _planted_hits(app, path)
    assert hits and {h["member"] for h in hits} == {"actor_id"}
    assert path not in authority_surfaces(app, ratchet), "a route off the router is not an authority surface"


def test_companion_2_undeclared_route_on_the_router_is_named():
    """Companion 2: a route ON the governance router that returns actor fields WITHOUT the
    declaration is named — by the authority rule (not an authority surface) and by the
    declaration guard."""
    app, path, ratchet = _fixture_governance_app(
        on_router=True, gated=True, declared=False,
        aggregate="SELECT actor_id, COUNT(*) FROM outcome_events GROUP BY actor_id")
    assert _planted_hits(app, path)
    assert path not in authority_surfaces(app, ratchet)
    assert not any(declarations_for(app, path).values())


def test_companion_3_declared_but_open_route_on_the_router_is_named():
    """Companion 3: a route on the governance router, declared but OPEN, is named."""
    app, path, ratchet = _fixture_governance_app(
        on_router=True, gated=False, declared=True,
        aggregate="SELECT actor_id, COUNT(*) FROM outcome_events GROUP BY actor_id")
    assert _planted_hits(app, path)
    assert path not in authority_surfaces(app, ratchet), "an open route is not an authority surface"
    # The mirror, non-vacuity: the same route gated IS an authority surface.
    app2, path2, ratchet2 = _fixture_governance_app(
        on_router=True, gated=True, declared=True,
        aggregate="SELECT actor_id, COUNT(*) FROM outcome_events GROUP BY actor_id")
    assert authority_surfaces(app2, ratchet2) == {path2}


@pytest.mark.xfail(strict=True, reason=(
    "authority is derived from router membership; a work aggregate on the governance router "
    "passes; deriving authority from the tables a route reads (governance tables, FZ-2's "
    "confirmed-act set, versus lineage, triples and work units) is the structural fix, on its "
    "own line."))
def test_companion_4_work_aggregate_dressed_as_authority_is_named():
    """Companion 4 (Fable): the edge of the guard. A route ON the governance router, gated and
    declared, that aggregates `lineage_records` by `accountable` — a WORK aggregate dressed as an
    authority surface. The router-based rule cannot name it: it is an authority surface by
    construction and the aggregate is allowed. Pinned as xfail with the reason."""
    app, path, ratchet = _fixture_governance_app(
        on_router=True, gated=True, declared=True,
        aggregate="SELECT accountable_identity, COUNT(*) FROM lineage_records GROUP BY accountable_identity")
    hits = _planted_hits(app, path)
    assert hits and {h["member"] for h in hits} == {"accountable_identity"}
    assert path not in authority_surfaces(app, ratchet), "a work aggregate must not pass as authority"


def test_guard_source_names_no_governance_path(rig):
    """The guard's source contains neither live governance read path, by AST: the authority rule
    keys on the router object, and the paths it allows today are derived, not written here."""
    _fx, _svc, client = rig
    live = authority_surfaces(client.app)
    assert len(live) == 3                       # B-40's two and CL-3's learned components
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    # A whole path, not a prefix: the fixture that installs an envelope posts to the write
    # route one segment further on, and that is not a read surface.
    named = [(n.lineno, n.value) for n in ast.walk(tree)
             if isinstance(n, ast.Constant) and isinstance(n.value, str)
             and any(re.search(rf"(?<![\w/]){re.escape(p)}(?![\w/])", n.value) for p in live)]
    assert not named, f"the guard names an authority path: {named}"


# ---------------------------------------------------------------------------
# T9c / T9d / T9e — the companions plant a field the guard never names
# ---------------------------------------------------------------------------

def _planted_population() -> tuple[set[str], str]:
    planted_column = "reviewed_by"
    planted_schema = _live_schema_columns() + [("reviews", planted_column)]
    pop = person_field_population(planted_schema, _request_model_fields())
    assert planted_column in pop and planted_column not in person_field_population()
    return pop, planted_column


def test_planted_person_field_sql_is_named():
    """A person field the guard's source never mentions is caught through the derivation."""
    pop, col = _planted_population()
    route = ast.parse(textwrap.dedent("""
        async def reviews_by_reviewer(conn):
            rows = conn.execute("SELECT reviewed_by, COUNT(*) FROM reviews GROUP BY reviewed_by").fetchall()
            return {"rows": rows}
    """)).body[0]
    hits = detect_person_aggregation(route, pop)
    assert hits and all(h["member"] == col for h in hits), hits
    assert {h["form"] for h in hits} == {"sql:group_by", "sql:adds_up"}


def test_planted_person_field_python_is_named():
    """The same field in the Python form is caught too, because a guard over one syntactic
    form is B-35's defect."""
    pop, col = _planted_population()
    route = ast.parse(textwrap.dedent("""
        async def reviews_by_reviewer(rows):
            from collections import Counter
            counts = Counter(r["reviewed_by"] for r in rows)
            key = (r["reviewed_by"], r["scope"])
            per = {}
            per.setdefault(key, 0)
            ranked = sorted(rows, key=lambda r: r["reviewed_by"])
            return counts, per, ranked
    """)).body[0]
    hits = detect_person_aggregation(route, pop)
    forms = {h["form"] for h in hits}
    assert {"py:Counter", "py:dict.setdefault", "py:sorted(key=)"} <= forms, forms
    assert all(h["member"] == col for h in hits)


COMPANIONS = {"test_planted_person_field_sql_is_named", "test_planted_person_field_python_is_named",
              "test_undeclared_per_person_route_is_named", "_planted_population",
              "_fixture_governance_app", "test_companion_1_work_aggregate_outside_the_router_is_named",
              "test_companion_2_undeclared_route_on_the_router_is_named",
              "test_companion_3_declared_but_open_route_on_the_router_is_named",
              "test_companion_4_work_aggregate_dressed_as_authority_is_named"}


def test_guard_source_names_no_planted_field():
    """The companions prove derivation only if the guard never names what they plant."""
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    # The planted names are DERIVED from the companions: every `_by` string
    # constant they carry that the live population does not.
    live = person_field_population()
    planted: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in COMPANIONS:
            for n in ast.walk(node):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    planted |= {w for w in re.findall(r"[a-z_]+_by\b", n.value) if w not in live}
    assert planted, "the companions plant nothing"
    outside = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in COMPANIONS:
            continue
        for n in ast.walk(node):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and any(p in n.value for p in planted):
                outside.append(n.lineno)
    assert not outside, f"the guard names a planted field {sorted(planted)} at lines {outside}"


# ---------------------------------------------------------------------------
# T10 / T10c — per-person surfaces declare
# ---------------------------------------------------------------------------

def test_per_person_surfaces_declare(rig):
    """A surface that returns per-person rows says so in its payload note, docs/CONTRACTS.md and its
    ratchet classification."""
    fx, _svc, client = rig
    population = person_field_population()
    found = per_person_surfaces(client, population, {
        "{belief_id}": str(fx.rev3), "{lineage_id}": fx.lineage_ids[0]}, headers=H)
    print(f"\nT10 GET surfaces whose response carries a person field: {len(found)}")
    for path, members in sorted(found.items()):
        print(f"   {path}: {sorted(members)}  {'(exempt, pre-existing)' if path in EXEMPT_DECLARATION else ''}")
    to_declare = {p: m for p, m in found.items() if p not in EXEMPT_DECLARATION}
    assert to_declare, "non-vacuity: at least one surface (the recall route) must need the declaration"
    assert "/belief/{belief_id}/recall" in to_declare
    for path in to_declare:
        decl = declarations_for(client.app, path)
        assert all(decl.values()), f"{path} returns per-person rows and lacks a declaration: {decl}"
    stale = sorted(set(EXEMPT_DECLARATION) - set(found))
    assert not stale, f"exemptions for surfaces that no longer carry a person field: {stale}"


def test_undeclared_per_person_route_is_named():
    """A new per-person surface without the declaration fails."""
    pop, col = _planted_population()
    planted = FastAPI()

    @planted.get("/reviews")
    async def reviews():
        return {"rows": [{"reviewed_by": "carol", "n": 1}]}

    with TestClient(planted) as c:
        found = per_person_surfaces(c, pop, {})
    assert found == {"/reviews": {col}}
    decl = declarations_for(planted, "/reviews")
    assert not any(decl.values()), decl


# ---------------------------------------------------------------------------
# T9's forms and its limits, planted (UF-1): most of them went unnamed when two of this run's verifiers planted them
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("statement, forms", [
    ("SELECT r.accountable_identity, r.ts FROM lineage_records r GROUP BY 1", ["GROUP BY"]),
    ("SELECT r.ts, r.accountable_identity AS who FROM lineage_records r GROUP BY who ORDER BY ts", ["GROUP BY"]),
    ("SELECT ts, accountable_identity AS who FROM lineage_records ORDER BY ts, who LIMIT 5", ["ORDER BY"]),
    ("SELECT ROW_NUMBER() OVER (PARTITION BY r.accountable_identity) AS n FROM lineage_records r", ["PARTITION BY"]),
    ("SELECT who FROM (SELECT accountable_identity AS who FROM lineage_records) AS w GROUP BY who", ["GROUP BY"]),
    ("SELECT accountable_identity who FROM lineage_records GROUP BY who", ["GROUP BY"]),
    ("SELECT CAST(SUM(CASE WHEN COALESCE(r.accountable_identity, '') = ? THEN 1 ELSE 0 END) AS INTEGER) FROM lineage_records r", ["ADDS UP"]),
    ("SELECT COUNT(*) FROM lineage_records WHERE accountable_identity = ?", ["ADDS UP"]),
    ("SELECT COUNT(*) FROM lineage_records WHERE lower(accountable_identity) = ?", ["ADDS UP"]),
    ("SELECT COUNT(*) FROM lineage_records WHERE ? = accountable_identity", ["ADDS UP"]),
    ("SELECT COUNT(*) FROM lineage_records r JOIN work_unit w ON w.closed_by = ?", ["ADDS UP"]),
    ("SELECT COUNT(*) FILTER (WHERE accountable_identity = ?) FROM lineage_records", ["ADDS UP"]),
    ("SELECT DISTINCT accountable_identity FROM lineage_records", ["ADDS UP"]),
    ("SELECT ts, accountable_identity AS who FROM lineage_records ORDER BY lower(who)", ["ORDER BY"]),
    ("SELECT accountable_identity AS \"who\", ts FROM lineage_records GROUP BY \"who\"", ["GROUP BY"]),
    ("SELECT r.work_unit_id, r.accountable_identity FROM lineage_records r WHERE r.accountable_identity = ? ORDER BY 1", []),
    ("SELECT r.work_unit_id AS unit, COUNT(*) FROM lineage_records r GROUP BY unit", []),
], ids=["by its place", "by its other name", "ordered by its other name", "a window", "named inside another list", "its other name without AS",
        "added up inside another call", "one person's rows", "their name in small letters", "the value first", "in a join", "in a filter",
        "each person once", "its other name inside a call", "its other name in quotes", "a row that names one", "by unit"])
def test_t9_a_statement_that_groups_orders_or_adds_up_by_a_person_is_named(statement, forms):
    found = detect_person_aggregation(ast.parse(repr(statement)), person_field_population())
    assert sorted({h["form"] for h in found}) == [f"sql:{form.lower().replace(' ', '_')}" for form in forms]


_WHO = "row['accountable_identity']"
_IN_PYTHON = {
    "counted": (f"Counter({_WHO} for row in rows)", "Counter"),
    "counted by its name in quotes": ("Counter(map(itemgetter('accountable_identity'), rows))", "Counter"),
    "a list for each": (f"for row in rows:\n    who, at = {_WHO}, row['ts']\n    by[who].append(at)", "dict[member]"),
    "a place made for each": ("by.setdefault(row.accountable_identity, []).append(row)", "dict.setdefault"),
    "grouped": (f"for k, v in groupby(rows, key=lambda row: {_WHO}):\n    told(v)", "groupby(key=)"),
    "a dict of them": (f"{{{_WHO}: row for row in rows}}", "comprehension-key"),
    "each once, in a set": (f"len(set({_WHO} for row in rows))", "set"),
    "each once, as keys": (f"dict.fromkeys({_WHO} for row in rows)", "fromkeys"),
    "a count that is added to": (f"by.update({_WHO} for row in rows)", "update"),
    "a key that reads it by name": ("rows.sort(key=lambda row: row.get('accountable_identity') or '')", "sort(key=)"),
    "a key that is a function's name": (f"def whose(row):\n    return {_WHO}\nrows.sort(key=whose)", "sort(key=)"),
    "a key that asks a helper": (f"def whose(row):\n    return {_WHO}\nrows.sort(key=lambda row: whose(row))", "sort(key=)"),
    "a key that is a constant": ("WHOSE = itemgetter('accountable_identity')\ndef page(rows):\n    return sorted(rows, key=WHOSE)", "sorted(key=)"),
    "a key that is a constant's lambda": (f"WHOSE = lambda row: {_WHO}\ndef page(rows):\n    return max(rows, key=WHOSE)", "max(key=)"),
    "a key kept on a class": ("class Ways:\n    whose = itemgetter('accountable_identity')\nrows.sort(key=Ways.whose)", "sort(key=)"),
    "a key kept on an object": ("def keep(self):\n    self.whose = itemgetter('accountable_identity')\ndef page(self, rows):\n    rows.sort(key=self.whose)", "sort(key=)"),
    "one person's rows, counted": (f"n = sum(1 for row in rows if {_WHO} == who)", "picked for one"),
    "one person's rows, listed and counted later": (f"mine = [row for row in rows if {_WHO} == who]\nn = len(mine)", "picked for one"),
    "a count kept by hand": (f"for row in rows:\n    if {_WHO} == who:\n        n += 1", "picked for one"),
    "each once, out of a list with a name": (f"def page(rows):\n    whose = [{_WHO} for row in rows]\n    return len(set(whose))", "set"),
    "ordered, out of a list with a name": (f"def page(rows):\n    whose = [{_WHO} for row in rows]\n    return sorted(whose)", "sorted"),
    "a dict made of pairs": (f"dict(({_WHO}, row) for row in rows)", "dict"),
    "a key given by its place": (f"nlargest(5, rows, lambda row: {_WHO})", "nlargest(key=)"),
    "a key a parameter has when none is given": ("def page(rows, by=itemgetter('accountable_identity')):\n    rows.sort(key=by)", "sort(key=)"),
    "a key an import gives another name": ("from elsewhere import WHOSE as by\nWHOSE = itemgetter('accountable_identity')\nrows.sort(key=by)", "sort(key=)"),
    "ordered, by a map": ("sorted(map(itemgetter('accountable_identity'), rows))", "sorted"),
    "each once, by a map": ("set(map(itemgetter('accountable_identity'), rows))", "set"),
    "a list with a name, put in order": (f"def page(rows):\n    whose = [{_WHO} for row in rows]\n    whose.sort()", "sort"),
    "a count that a pair is added to": (f"for row in rows:\n    by.update({{{_WHO}: 1}})", "update"),
    "a key that is a function's name, given by its place": (f"def whose(row):\n    return {_WHO}\nnlargest(5, rows, whose)", "nlargest(key=)"),
    "a field whose name is a constant": ("WHO = 'accountable_identity'\ndef page(rows):\n    return Counter(row[WHO] for row in rows)", "Counter"),
    "rows that name anybody, counted": (f"n = sum(1 for row in rows if {_WHO})", "picked for one"),
    "a list kept by hand": (f"for row in rows:\n    if {_WHO} == who:\n        mine.append(row)", "picked for one"),
    "a sum written out": (f"for row in rows:\n    if {_WHO} == who:\n        n = n + 1", "picked for one"),
    "one person's rows, by a filter": (f"n = len(list(filter(lambda row: {_WHO} == who, rows)))", "picked for one"),
    "a tuple a loop takes apart": (f"for who, at in (({_WHO}, row['ts']) for row in rows):\n    by[who] += 1", "dict[member]"),
}


@pytest.mark.parametrize("name", list(_IN_PYTHON))
def test_t9_a_count_or_an_order_by_a_person_in_python_is_named(name):
    code, form = _IN_PYTHON[name]
    assert {h["form"] for h in detect_person_aggregation(ast.parse(code), person_field_population())} == {f"py:{form}"}
    by_unit = code.replace("accountable_identity", "work_unit_id")
    assert detect_person_aggregation(ast.parse(by_unit), person_field_population()) == [], "and the same by unit is not"


@pytest.mark.parametrize("code, form", [
    ("def page(conn):\n    sql = 'SELECT accountable_identity AS who, ts FROM lineage_records'\n    sql += ' GROUP BY who'\n    return conn.execute(sql)", "GROUP BY"),
    ("def page(conn):\n    return conn.execute(f'SELECT 1 FROM lineage_records ORDER BY {WHOSE}')", "ORDER BY"),
    ("def page(conn):\n    return conn.execute('SELECT 1 FROM lineage_records ORDER BY %s' % elsewhere.WHOSE)", "ORDER BY"),
    ("def page(conn):\n    return conn.execute('SELECT 1 FROM lineage_records ORDER BY {}'.format(it))", "ORDER BY"),
    ("def page(conn):\n    return conn.execute('SELECT 1 FROM lineage_records ORDER BY ' + Ways.order)", "ORDER BY"),
    ("def page(conn):\n    return conn.execute('SELECT 1 FROM lineage_records ORDER BY ' + order_of(1))", "ORDER BY"),
    ("def page(conn):\n    return conn.execute('SELECT 1 FROM lineage_records ORDER BY %(by)s' % {'by': WHOSE})", "ORDER BY"),
    ("def page(conn):\n    return conn.execute('SELECT 1 FROM lineage_records ORDER BY {by}'.format(by=WHOSE))", "ORDER BY"),
    ("def page(conn):\n    return conn.execute('SELECT 1 FROM lineage_records ORDER BY {0}, ts'.format(WHOSE))", "ORDER BY"),
    ("def page(conn):\n    return conn.execute(' '.join(['SELECT 1 FROM lineage_records', 'ORDER BY', WHOSE]))", "ORDER BY"),
    ("def page(self):\n    self.sql = 'SELECT 1 FROM lineage_records'\n    self.sql += ' ORDER BY ' + WHOSE", "ORDER BY"),
], ids=["added to", "a constant of another module", "through that module's name", "an import's other name", "a class's member", "a function's text",
        "in a named place", "in a named place of format", "in a numbered one", "joined", "added to an attribute"])
def test_t9_a_statement_put_together_from_names_is_read(code, form):
    """The names are another module's, and nothing here says which: what a name stands for is found by the name alone."""
    other = "WHOSE = 'accountable_identity'\n\n\nclass Ways:\n    order = 'accountable_identity'\n\n\ndef order_of(n):\n    return 'accountable_identity'\n"
    here = ast.parse("from elsewhere import WHOSE as it\n" + code)
    names = Names({"here": here, "elsewhere": ast.parse(other)})
    assert {h["form"] for h in detect_person_aggregation(here, person_field_population(), names)} == {f"sql:{form.lower().replace(' ', '_')}"}


_COUNTS = "Counter(row['accountable_identity'] for row in rows)"


@pytest.mark.parametrize("module, edits, end", [
    ("backend.learn.questions", [("sorted(self._offers, key=lambda o: o[0])", f"sorted(self._offers, key=lambda o: {_COUNTS})")], ""),
    ("backend.memory.lineage", [("    def recall_index_coverage(self) -> dict:\n", f"    def recall_index_coverage(self) -> dict:\n        {_COUNTS}\n")], ""),
    ("backend.one_level", [("def settle(services, entry: dict) -> dict:\n", f"def settle(services, entry: dict) -> dict:\n    {_COUNTS}\n")], ""),
    ("backend.providers.factory", [("def default_provider() -> LLMProvider:\n", f"def default_provider() -> LLMProvider:\n    {_COUNTS}\n")], ""),
    ("backend.providers", [], f"\n\ndef _whose(rows):\n    return {_COUNTS}\n"),
    ("backend.mcp.mcp_server", [], f"\n\ndef whose(rows):\n    return {_COUNTS}\n"),
    ("backend.traces", [], f"\n\nclass Held:\n    if READ_MAX:\n        def of_whom(self, rows):\n            return {_COUNTS}\n"),
    ("backend.traces", [], f"\n\nWAYS = {{'whose': lambda rows: {_COUNTS}}}\n"),
    ("backend.traces", [], f"\n\nclass Held:\n    whose, other = (lambda rows: {_COUNTS}), None\n"),
], ids=["a service's method", "a store's method", "what records each frame", "what a package gives on", "a package's own file", "a tool's module",
        "a method under an if", "a table of a module", "a class's member"])
def test_t9_it_is_named_wherever_in_the_backend_it_stands(rig, module, edits, end):
    """No route need reach it, and nothing here follows a call."""
    assert "py:Counter" in planted_hits(rig[2].app, module, *edits, end=end)


@pytest.mark.parametrize("module, end, allowed", [
    ("backend.traces", "\n\ndef of_whom(recal):\n    return recal.budget_report()\n", False),
    ("backend.traces", "\n\ndef governance_budget(recal):\n    return recal.budget_report()\n", False),
    ("backend.mcp.mcp_server", "\n\ndef told(recal):\n    return getattr(recal, 'budget_report')()\n", False),
    ("backend.traces", "\n\nWAYS = {'whose': RecalibrationStore.budget_report}\n", False),
    ("backend.traces", "\n\nfrom backend.kb.recalibration import budget_report as told\n", False),
    ("backend.traces", f"\n\ndef budget_report(rows):\n    return {_COUNTS}\n", False),
    ("backend.traces", "\n\ndef of_units(recal):\n    return recal.adjustments()\n", True),
], ids=["another function", "one with the endpoint's own name", "a tool, by its name in quotes", "a table", "an import under another name",
        "a second function of its name", "one that names it not"])
def test_t9_an_authority_surfaces_aggregate_that_anything_else_names_is_not_allowed(rig, module, end, allowed):
    app = rig[2].app
    (now,) = person_aggregation_hits(app, only="backend.kb.recalibration")
    assert now["allowed"] and now["function"] == "budget_report" and len(now["surfaces"]) == 1, now
    source = ROOT.joinpath(*module.split(".")).with_suffix(".py").read_text(encoding="utf-8")
    files = {**backend_files(), module: ast.parse(source + end)}
    (then,) = person_aggregation_hits(app, files=files, only="backend.kb.recalibration")
    assert then["allowed"] is allowed, then
    assert not any(h["allowed"] for h in person_aggregation_hits(app, files=files, only=module)), "and nothing planted beside it is"


@pytest.mark.parametrize("route, allowed", [
    ('    @app.get("/kb/stats-of-people")\n    async def kb_stats_of_people():\n        return services.recalibration.budget_report()\n\n', False),
    ("", True),
], ids=["an open route that the authority surface asks in its turn", "the authority surface's own endpoint"])
def test_t9_every_route_that_leads_to_an_aggregate_must_be_an_authority_surface(rig, route, allowed):
    """One that another names is a route all the same; and an aggregate may stand in an authority surface's own endpoint."""
    app = rig[2].app
    source = (ROOT / "backend" / "server.py").read_text(encoding="utf-8")
    line = "        report = services.recalibration.budget_report()\n"
    at = source.index(line)
    source = source[:at] + ("        await kb_stats_of_people()\n" if route else f"        by = {_COUNTS}\n") + source[at:]
    start = source.rindex("\n    @", 0, at) + 1
    source = source[:start] + route + source[start:]
    if route:
        async def kb_stats_of_people():
            return None
        kb_stats_of_people.__module__ = "backend.server"
        beside = SimpleNamespace(path="/kb/stats-of-people", endpoint=kb_stats_of_people)
        app = SimpleNamespace(routes=[*app.routes, beside], state=app.state)
    hits = person_aggregation_hits(app, files={**backend_files(), "backend.server": ast.parse(source)}, only="backend.kb.recalibration" if route else "backend.server")
    assert hits and [h["allowed"] for h in hits] == [allowed] * len(hits), hits


@pytest.mark.parametrize("code", [
    f"for row in rows:\n    who = {_WHO}\n    same = who\n    by[same] += 1",
    "Counter(row['accountable' + '_identity'] for row in rows)",
    "def tally(rows, field):\n    return Counter(row[field] for row in rows)\ntally(rows, 'accountable_identity')",
    f"def page(rows, by):\n    rows.sort(key=by)\npage(rows, lambda row: {_WHO})",
    f"class Row(dict):\n    def __lt__(row, other):\n        return {_WHO} < other['accountable_identity']\nsorted(map(Row, rows))",
    f"statistics.multimode({_WHO} for row in rows)",
    f"def whose(row):\n    return {_WHO}\nfor row in rows:\n    by[whose(row)] += 1",
    f"def whose(row):\n    return {_WHO}\nn = sum(1 for row in rows if whose(row) == who)",
    f"for row in rows:\n    if {_WHO} != who:\n        continue\n    n += 1",
    "where = ['ts > ?']\nwhere.append('accountable_identity = ?')\nconn.execute('SELECT COUNT(*) FROM lineage_records WHERE ' + ' AND '.join(where))",
], ids=["through two names", "a name put together at run time", "a field handed to a function", "a key handed to one", "a class's own order",
        "a call that is no form", "a helper that picks a place", "a helper in a test", "rows passed over by hand", "a statement's list added to"])
def test_t9_what_the_guard_says_it_does_not_see_is_so(code):
    """The limits that this file's head and docs/CONTRACTS.md state. One that is closed fails here, so that both are put
    right with it."""
    assert detect_person_aggregation(ast.parse(code), person_field_population()) == []
