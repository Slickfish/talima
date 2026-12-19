"""CL-5: the guards (run/specs/CL-5.md, Q8; run/specs/CL.md, rule 9). Each has a planted companion that plants a
member of what the guard forbids that its source does not name, and asserts the guard names it.

    P1  Off, nothing is reported: each method of the reader that reports (its report on a turn, its review
        offers, its reversed claims) asks `pl.enabled()` as its first statement and returns. The turn reaches the
        reader at its sites alone, an allowlist: its binding `_plaus_reader = getattr(retriever, "plausibility",
        None)`, `_plaus_reader is None` and `_plaus_reader.report(...)`, the string standing only as the frame
        item's key. Any other touch of the name, of an attribute `plausibility` or of the string is named: an alias,
        a for, with, walrus or tuple binding, getattr, a hand-off, another binding, the name rebound, the reader
        called or compared. And the turn calls no method of the reader's family but `report` (the defs, async defs
        and class-body names of the reader and of the classes related to it by inheritance in components.py;
        `x.m(...)` or `getattr(x, "m")(...)`), whatever the receiver. One problem per line.
    P2  The plausibility code writes nothing: no SQL write verb in a string, and no call of a method that writes
        a store, in `backend/learn/plausibility.py` or in the plausibility code of `components.py` (the functions
        and classes the derived set names). Its one write is the install route's, through CL-3's `install_steps`.
        Planted: an archive called on an offered pair; an UPDATE in a string; a store's `add`.
    P3  Rule 1, the population: `plausibility_population` reads the ledger through `training_labels` and nothing
        else of it, and every fit is handed only a population's claims. The fit is read through every name an
        import binds to it or to its module (`from backend.learn import plausibility as x`, `import
        backend.learn.plausibility as x`, `from backend.learn.plausibility import fit as y`, at the top or in a
        function), a dotted path ending `plausibility.fit`, and getattr's constant: a call is handed its first
        argument, a positional hand-off the next one, and any other reference nothing. A reference to the module
        that is not read for an attribute (bound to another name, handed on) is one the guard cannot follow, and
        is named.
WHAT IS NOT HELD
    A module, a method or a fit reached through a name computed at run time (importlib, `__import__`, globals(),
    getattr with a computed name). P1: a reader method handed on (not called) from a receiver that is not the
    reader by its name, as from a parameter, and a method reached through `__call__`; the family's calls through
    any receiver also name an innocent call of the same name. P3: a `.claims` that is not a population's. The
    behaviour itself: tests/test_cl5_report.py (off, the frame, the record and the review are the base's; nothing
    is archived unconfirmed) and tests/test_cl5_fit.py.
"""
from __future__ import annotations

import ast

from tests._tracked import REPO

COMPONENTS, PLAUS, LOOP = "backend/learn/components.py", "backend/learn/plausibility.py", "backend/loop/agentic_loop.py"
READER = "PlausibilityReader"
REPORTING = ("report", "near_duplicates", "reversed")
# Methods that write a store, by the names the store classes give them: derived where a class defines them.
WRITE_VERBS = ("INSERT", "UPDATE", "DELETE", "REPLACE")


def text(path: str) -> str:
    return (REPO / path).read_text(encoding="utf-8")


def _asks_the_switch(node) -> bool:
    return (isinstance(node, ast.If) and any(
        isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "enabled"
        and isinstance(n.func.value, ast.Name) and n.func.value.id == "pl" for n in ast.walk(node.test))
        and any(isinstance(n, ast.Return) for n in node.body))


# ---- P1 -------------------------------------------------------------------------------------------------------------
READER_NAME = "_plaus_reader"           # the name the turn binds the reader to
NOT_READS = {"report", "__init__", "_failed"}


def _parents(tree) -> dict:
    return {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _is_binding(node) -> bool:
    """The turn's binding: `_plaus_reader = getattr(retriever, "plausibility", None)` (bound twice, it is the same
    reader, still read through report())."""
    return (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == READER_NAME and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name) and node.value.func.id == "getattr" and not node.value.keywords
            and [ast.unparse(a) for a in node.value.args] == ["retriever", "'plausibility'", "None"])


def _touches(node) -> bool:
    return ((isinstance(node, ast.Name) and node.id == READER_NAME)
            or (isinstance(node, ast.Attribute) and node.attr == "plausibility")
            or (isinstance(node, ast.Constant) and node.value == "plausibility"))


def _at_a_site(node, parent: dict) -> bool:
    """Whether a touch is one of the turn's sites: the binding (its name and its getattr's string),
    `_plaus_reader is None`, `_plaus_reader.report(...)`, and the string as the frame item's key."""
    up = parent.get(id(node))
    if isinstance(node, ast.Constant):
        return ((isinstance(up, ast.Call) and _is_binding(parent.get(id(up))))
                or (isinstance(up, ast.Dict) and any(key is node for key in up.keys)))
    if not isinstance(node, ast.Name):
        return False
    if isinstance(node.ctx, ast.Store):
        return _is_binding(up)
    if isinstance(up, ast.Compare):
        return (up.left is node and len(up.ops) == 1 and isinstance(up.ops[0], ast.Is)
                and isinstance(up.comparators[0], ast.Constant) and up.comparators[0].value is None)
    return (isinstance(node.ctx, ast.Load) and isinstance(up, ast.Attribute) and up.attr == "report"
            and isinstance(parent.get(id(up)), ast.Call) and parent[id(up)].func is up)


def family_methods(components_text: str) -> set:
    """The names a reader answers to: the defs, async defs and class-body names of the reader and of every class
    related to it by inheritance in components.py (subclasses and the bases defined there), to a fixed point."""
    classes = {n.name: n for n in ast.parse(components_text).body if isinstance(n, ast.ClassDef)}
    if READER not in classes:
        return set()

    def bases(cls) -> set:
        return {b.id if isinstance(b, ast.Name) else b.attr for b in cls.bases
                if isinstance(b, (ast.Name, ast.Attribute))}
    family = {READER}
    while True:
        more = {name for name, cls in classes.items() if name not in family and bases(cls) & family}
        more |= {b for name in family for b in bases(classes[name]) if b in classes and b not in family}
        if not more:
            break
        family |= more
    names = set()
    for name in family:
        for node in classes[name].body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.add(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names |= {t.id for t in targets if isinstance(t, ast.Name)}
    return names


def _called_method(call, methods: set):
    """The family method a call reaches by name: `x.m(...)` or `getattr(x, "m")(...)`."""
    f = call.func
    if isinstance(f, ast.Attribute) and f.attr in methods:
        return f.attr
    if (isinstance(f, ast.Call) and isinstance(f.func, ast.Name) and f.func.id == "getattr" and len(f.args) >= 2
            and isinstance(f.args[1], ast.Constant) and f.args[1].value in methods):
        return f.args[1].value
    return None


def switch_problems(components_text: str, loop_text: str) -> list:
    problems = []
    tree = ast.parse(components_text)
    reader = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == READER), None)
    if reader is None:
        return [f"P1: no class {READER}"]
    methods = {n.name: n for n in reader.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for name in REPORTING:
        method = methods.get(name)
        body = [] if method is None else [s for s in method.body
                                          if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
        if not body or not _asks_the_switch(body[0]):
            problems.append(f"P1: {READER}.{name} does not ask pl.enabled() first and return: off, it must "
                            f"report nothing")
    reads = family_methods(components_text) - NOT_READS
    tree = ast.parse(loop_text)
    parent = _parents(tree)
    named: dict = {}
    for node in ast.walk(tree):
        method = _called_method(node, reads) if isinstance(node, ast.Call) else None
        if method:
            named.setdefault(node.lineno, f"P1: {LOOP}: line {node.lineno} calls the reader's `{method}`: the turn "
                                          f"reaches the model through report() alone")
    for node in ast.walk(tree):
        if _touches(node) and not _at_a_site(node, parent):
            up = parent.get(id(node))
            reach = f", reaching `{up.attr}`" if isinstance(up, ast.Attribute) and up.value is node else ""
            named.setdefault(node.lineno, f"P1: {LOOP}: line {node.lineno} touches the reader (`{ast.unparse(node)}`"
                                          f"{reach}) outside the turn's sites: the turn reaches the model through "
                                          f"report() alone")
    return problems + [named[line] for line in sorted(named)]


def test_p1_off_the_reader_reports_nothing_and_the_turn_scores_only_through_it():
    assert switch_problems(text(COMPONENTS), text(LOOP)) == []
    assert "_plaus_reader.report(extracted)" in text(LOOP), "non-vacuity: the turn asks the reader"


def test_p1_witness_a_report_that_loads_first_another_switch_and_a_direct_score_are_named():
    source, loop = text(COMPONENTS), text(LOOP)
    early = source.replace("        if not pl.enabled() or not extracted:\n            return None, None\n",
                           "        loaded = self._load()\n        if not pl.enabled() or not extracted:\n"
                           "            return None, None\n", 1)
    assert early != source
    found = switch_problems(early, loop)
    assert len(found) == 1 and f"{READER}.report" in found[0], found
    other = source.replace("        if not pl.enabled():\n            return []\n",
                           "        if not learned_order.enabled():\n            return []\n", 1)
    assert other != source
    found = switch_problems(other, loop)
    assert len(found) == 1 and f"{READER}.near_duplicates" in found[0], found
    direct = loop + "\n\ndef planted(_plaus_reader, e):\n    return _plaus_reader.score(e.subject, e.relation, e.object)\n"
    found = switch_problems(source, direct)
    assert len(found) == 1 and "`score`" in found[0], found


def test_p1_witness_a_reader_method_handed_on_or_a_private_one_is_named_and_an_innocent_attribute_is_not():
    """CL-5's delta check 1: a method handed on to a thread, a partial, a keyword or a name, and the private _load
    (which returns the model without asking the switch), all passed P1. Handed on, a method is named when its
    receiver is the reader; `round(rt.score, 3)` has the same shape and is no reader's."""
    source, loop = text(COMPONENTS), text(LOOP)
    for planted, method in (("await asyncio.to_thread(_plaus_reader.score, s, r, o)", "score"),
                            ("functools.partial(retriever.plausibility.score, s)", "score"),
                            ("threading.Thread(target=services.plausibility.near_duplicates)", "near_duplicates"),
                            ("f = _plaus_reader.model", "model"),
                            ("_plaus_reader._load()", "_load")):
        body = planted if planted.startswith("f =") else f"return {planted}"
        found = switch_problems(source, loop + f"\n\nasync def planted(retriever, services, s, r, o):\n    {body}\n")
        assert len(found) == 1 and f"`{method}`" in found[0], (planted, found)
    assert switch_problems(source, loop + "\n\ndef innocent(rt):\n    return round(rt.score, 3)\n") == []


LOOP_PLANTS = (   # (what the turn does, its source): each touches the reader outside the turn's three sites
    ("an alias handed on", "rd = _plaus_reader\n    return await asyncio.to_thread(rd.score, s, r, o)"),
    ("a for target", "for rd in (retriever.plausibility,):\n        return functools.partial(rd.score, s)"),
    ("a with target", "with retriever.plausibility as rd:\n        return rd.model"),
    ("a walrus", "if (rd := _plaus_reader) is not None:\n        return functools.partial(rd.score, s)"),
    ("a tuple target", "rd, other = _plaus_reader, None\n    return functools.partial(rd.score, s)"),
    ("getattr", "return getattr(_plaus_reader, 'score')(s, r, o)"),
    ("a method the class does not define", "return _plaus_reader.peek()"),
    ("services' reader", "rd = services.plausibility\n    return functools.partial(rd.score, s)"),
    ("another binding", "rd = getattr(retriever, 'plausibility', None)\n    return rd"),
    ("the reader called", "return _plaus_reader(s)"),
    ("a comparison other than `is None`", "return _plaus_reader == s"),
    ("report handed on", "return functools.partial(_plaus_reader.report, s)"),
    ("the string as a dict value", "return getattr(retriever, {'k': 'plausibility'}['k'])"),
    ("the name rebound to another object", "_plaus_reader = services.scorer\n    return _plaus_reader.report(s)"),
)


def test_p1_witness_every_binding_getattr_and_hand_off_of_the_reader_is_named_once():
    """CL-5's delta check 2: an alias, a for/with/walrus/tuple binding, getattr and a subclass's method all passed
    P1. The turn touches the reader at three sites; any other touch is named, once."""
    source, loop = text(COMPONENTS), text(LOOP)
    for what, body in LOOP_PLANTS:
        found = switch_problems(source, loop + f"\n\nasync def planted(retriever, services, s, r, o):\n    {body}\n")
        assert len(found) == 1, (what, found)
    assert switch_problems(source, loop + "\n\ndef innocent(rt):\n    return round(rt.score, 3)\n") == []


def test_p1_witness_the_binding_renamed_or_read_from_another_receiver_is_named():
    """R3's mutants: the binding is the turn's one, by its name and its getattr's arguments; renamed, or read from
    another receiver, it is no site."""
    source, loop = text(COMPONENTS), text(LOOP)
    binding = '_plaus_reader = getattr(retriever, "plausibility", None)'
    assert loop.count(binding) == 1
    for planted in ('reader = getattr(retriever, "plausibility", None)',
                    '_plaus_reader = getattr(services, "plausibility", None)'):
        found = switch_problems(source, loop.replace(binding, planted, 1))
        assert len(found) == 1 and "touches the reader" in found[0], (planted, found)


def test_p1_witness_a_method_of_a_subclass_a_class_body_alias_or_an_async_method_is_named_through_any_receiver():
    """CL-5's delta check 2: the methods are the family's, read from defs, async defs and class-body assignments of
    the reader and the classes it is related to in components.py; reached through a parameter, each is named."""
    source, loop = text(COMPONENTS), text(LOOP)
    anchor = "    def model(self) -> \"dict | None\":\n        loaded = self._load()\n"
    assert source.count(anchor) == 1
    for what, planted, call in (
            ("a subclass's method", source + "\n\nclass Peeking(PlausibilityReader):\n    def peek(self):\n"
                                             "        return self._load()\n", "reader.peek()"),
            ("a class-body alias", source.replace(anchor, "    peek = _load\n\n" + anchor, 1), "reader.peek()"),
            ("a base class's method", source.replace(
                "class PlausibilityReader:\n", "class Peeker:\n    def peek(self):\n        return self._load()\n\n\n"
                                               "class PlausibilityReader(Peeker):\n", 1), "reader.peek()"),
            ("getattr's name", source.replace(anchor, "    peek = _load\n\n" + anchor, 1),
             "getattr(reader, 'peek')()"),
            ("an async method", source.replace(anchor, "    async def score_later(self, s, r, o):\n"
                                                       "        return self.score(s, r, o)\n\n" + anchor, 1),
             "await reader.score_later(s, r, o)")):
        found = switch_problems(planted, loop + f"\n\nasync def planted(reader, s, r, o):\n    return {call}\n")
        assert len(found) == 1 and ("`peek`" in found[0] or "`score_later`" in found[0]), (what, found)


def test_p1_witness_any_other_reader_method_from_the_turn_is_named_whatever_its_receiver():
    """Checkpoint 2's verifier: the witness above planted the one receiver the first guard named, and the reader's
    `score` and `model` ask no switch. A call of any reader method but report(), through any receiver, is the turn
    reading the model without the switch."""
    source, loop = text(COMPONENTS), text(LOOP)
    for planted, method in (("retriever.plausibility.score(e.subject, e.relation, e.object)", "score"),
                            ("reader.model()", "model"), ("services.plausibility.reversed()", "reversed")):
        found = switch_problems(source, loop + f"\n\ndef planted(retriever, reader, services, e):\n    return {planted}\n")
        assert len(found) == 1 and f"`{method}`" in found[0], (planted, found)


# ---- P2 -------------------------------------------------------------------------------------------------------------
def _writes(node) -> bool:
    """A string (an f-string's literal pieces joined) that opens with an SQL write verb."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        said = node.value
    elif isinstance(node, ast.JoinedStr):
        said = "".join(v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str))
    else:
        return False
    return any(said.lstrip().upper().startswith(v) for v in WRITE_VERBS)


def store_writers() -> set:
    """The method names that write a store, derived from the store classes (TripleStore, RecalibrationStore,
    LineageStore and their files' other classes): a method whose body holds an SQL write, and a method that calls
    such a method on `self`, to a fixed point (`archive` writes through `archive_ids`)."""
    names = set()
    for path in ("backend/kb/tiered_store.py", "backend/kb/recalibration.py", "backend/memory/lineage.py"):
        for node in ast.walk(ast.parse(text(path))):
            if not isinstance(node, ast.ClassDef):
                continue
            methods = {f.name: f for f in node.body if isinstance(f, ast.FunctionDef)}
            writers = {name for name, f in methods.items() if any(_writes(c) for c in ast.walk(f))}
            while True:
                more = {name for name, f in methods.items() if name not in writers and any(
                    isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr in writers
                    and isinstance(c.func.value, ast.Name) and c.func.value.id == "self" for c in ast.walk(f))}
                if not more:
                    break
                writers |= more
            names |= writers
    return names - {"__init__"}


def plausibility_nodes(components_text: str, plaus_text: str) -> list:
    """(file, node) of the plausibility code: every top-level function and class of plausibility.py, and those of
    components.py that are defined after its plausibility import (the module's plausibility section)."""
    out = [(PLAUS, n) for n in ast.parse(plaus_text).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
    body = ast.parse(components_text).body
    start = next(i for i, n in enumerate(body) if isinstance(n, ast.ImportFrom) and n.module == "backend.learn"
                 and any(a.name == "plausibility" for a in n.names))
    out += [(COMPONENTS, n) for n in body[start:] if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
    return out


CONTAINERS = ("set", "list", "dict", "tuple", "frozenset")


def _containers(top) -> set:
    """The names a function binds to a container it made (a literal, a comprehension, or set() and its kin): a
    call on one is the container's method, not a store's (`seen.add` is not `store.add`)."""
    made = set()
    for node in ast.walk(top):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and (
                isinstance(node.value, (ast.Set, ast.List, ast.Dict, ast.Tuple, ast.SetComp, ast.ListComp,
                                        ast.DictComp))
                or (isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
                    and node.value.func.id in CONTAINERS)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for name in ast.walk(target):
                    if isinstance(name, ast.Name):
                        made.add(name.id)
    return made


def write_problems(components_text: str, plaus_text: str) -> list:
    writers = store_writers()
    problems = []
    for path, top in plausibility_nodes(components_text, plaus_text):
        containers = _containers(top)
        for node in ast.walk(top):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and isinstance(node.func.value, ast.Name) and node.func.value.id in containers:
                continue
            if _writes(node):
                verb = next(v for v in WRITE_VERBS if ast.unparse(node).lstrip("f'\" ").upper().startswith(v))
                problems.append(f"P2: {path}: {top.name} holds a write ({verb}, line {node.lineno})")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in writers:
                problems.append(f"P2: {path}: {top.name} calls {node.func.attr} (line {node.lineno}), which writes "
                                f"a store: the plausibility code writes nothing")
    return problems


def test_p2_the_plausibility_code_writes_nothing():
    assert write_problems(text(COMPONENTS), text(PLAUS)) == []
    writers = store_writers()
    assert {"add", "archive", "fire", "record_component", "record_turn"} <= writers, sorted(writers)
    names = {node.name for _path, node in plausibility_nodes(text(COMPONENTS), text(PLAUS))}
    assert {"PlausibilityReader", "near_duplicate_pairs", "plausibility_population", "fit"} <= names
    seen = next(node for path, node in plausibility_nodes(text(COMPONENTS), text(PLAUS))
                if node.name == "near_duplicate_pairs")
    assert "seen" in _containers(seen), "a set's own add is no store's write"


def test_p2_witness_an_archive_an_update_and_an_add_are_named():
    source, plaus = text(COMPONENTS), text(PLAUS)
    archive = source + "\n\ndef planted_tidy(store, pair):\n    store.archive(pair.triple_b['id'])\n"
    found = write_problems(archive, plaus)
    assert len(found) == 1 and "planted_tidy calls archive" in found[0], found
    update = plaus + "\n\ndef planted_mark(db, claim):\n    db.execute('UPDATE triples SET weight = 0 WHERE id = ?', (claim,))\n"
    found = write_problems(source, update)
    assert len(found) == 1 and "planted_mark holds a write (UPDATE" in found[0], found
    add = source + "\n\ndef planted_store(store, c):\n    return store.add(subject=c['subject'], relation='r', object='o')\n"
    found = write_problems(add, plaus)
    assert len(found) == 1 and "planted_store calls add" in found[0], found


# ---- P3 -------------------------------------------------------------------------------------------------------------
LEDGER_READERS = ("labels", "held_out_labels", "training_labels", "confirmed_claims")
HERE = "backend.learn"                  # components.py's package: a relative import of level 1 resolves to it


def plausibility_names(tree) -> tuple:
    """(the names an import binds to backend.learn.plausibility, the names an import binds to its fit), from every
    import in the module, at the top or inside a function."""
    modules, fits = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 1:
                module = HERE + (f".{module}" if module else "")
            if module == HERE:
                modules |= {a.asname or a.name for a in node.names if a.name == "plausibility"}
            if module == f"{HERE}.plausibility":
                fits |= {"fit" if a.name == "*" else (a.asname or a.name) for a in node.names if a.name in ("fit", "*")}
        elif isinstance(node, ast.Import):
            modules |= {a.asname for a in node.names if a.name == f"{HERE}.plausibility" and a.asname}
    return modules, fits


def _module_ref(node, modules: set) -> bool:
    """A reference to the plausibility module: a name an import bound to it, or a dotted path ending in it."""
    return ((isinstance(node, ast.Name) and node.id in modules)
            or (isinstance(node, ast.Attribute) and node.attr == "plausibility"))


def _getattr_of(node, modules: set):
    """getattr's constant when `node` is `getattr(<the module>, "<constant>")`, else None."""
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr"
            and len(node.args) >= 2 and _module_ref(node.args[0], modules) and isinstance(node.args[1], ast.Constant)):
        return node.args[1].value
    return None


def fit_sites(tree) -> list:
    """(line, what the fit is handed) for every reference to the fit: a call is handed its first argument; a
    positional hand-off (`asyncio.to_thread(pl.fit, x)`, the idle fit's form) the next one; any other reference (a
    keyword value, a name bound to it) nothing the guard can read, so that it fails closed."""
    modules, fits = plausibility_names(tree)
    parent = _parents(tree)

    def is_fit(node) -> bool:
        return ((isinstance(node, ast.Attribute) and node.attr == "fit" and _module_ref(node.value, modules))
                or (isinstance(node, ast.Name) and node.id in fits)
                or _getattr_of(node, modules) == "fit")
    sites = []
    for node in ast.walk(tree):
        if not is_fit(node):
            continue
        up = parent.get(id(node))
        if isinstance(up, ast.Call) and up.func is node:
            handed = up.args[0] if up.args else None
        elif isinstance(up, ast.Call) and any(a is node for a in up.args):
            n = next(i for i, a in enumerate(up.args) if a is node)
            handed = up.args[n + 1] if n + 1 < len(up.args) else None
        else:
            handed = None
        sites.append((node.lineno, handed))
    return sites


def unfollowed_modules(tree) -> list:
    """(line, the reference) for every reference to the plausibility module not read for an attribute: bound to
    another name or handed on, it is one the guard cannot follow to a fit."""
    modules, _fits = plausibility_names(tree)
    parent = _parents(tree)
    out = []
    for node in ast.walk(tree):
        if not _module_ref(node, modules):
            continue
        up = parent.get(id(node))
        if (isinstance(up, ast.Attribute) and up.value is node) or (
                _getattr_of(up, modules) is not None and up.args[0] is node):
            continue
        out.append((node.lineno, ast.unparse(up if isinstance(up, ast.Assign) else node)))
    return out


def population_problems(components_text: str) -> list:
    tree = ast.parse(components_text)
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    problems = []
    population = functions.get("plausibility_population")
    read = sorted({n.func.attr for n in ast.walk(population) if isinstance(n, ast.Call)
                   and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                   and n.func.value.id == "ledger" and n.func.attr in LEDGER_READERS}) if population else []
    if read != ["training_labels"]:
        problems.append(f"P3: plausibility_population reads the ledger by {read}, not by training_labels alone")
    for line, handed in fit_sites(tree):
        if not (isinstance(handed, ast.Attribute) and handed.attr == "claims"):
            problems.append(f"P3: line {line}: the fit is handed {ast.unparse(handed) if handed else 'nothing'}, "
                            f"not a population's claims")
    for line, what in unfollowed_modules(tree):
        problems.append(f"P3: line {line}: the plausibility module is bound or handed on (`{what}`): the guard "
                        f"cannot follow it to a fit")
    return problems


def test_p3_the_population_is_read_from_the_training_labels_and_the_fit_from_a_population():
    assert population_problems(text(COMPONENTS)) == []
    fits = [n for n in ast.walk(ast.parse(text(COMPONENTS))) if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute) and n.func.attr == "fit" and isinstance(n.func.value, ast.Name)
            and n.func.value.id == "pl"]
    assert len(fits) >= 2, "non-vacuity: the candidate's fit and the re-fit at install"
    assert len(fit_sites(ast.parse(text(COMPONENTS)))) == 3, "the candidate's, the re-fit's and the idle fit's"


def test_p3_witness_a_fit_handed_by_keyword_or_by_another_name_fails_closed():
    """CL-5's delta check 1: `Thread(target=pl.fit, args=...)` and `fitter = pl.fit` passed P3. A reference to the
    fit that is neither a call nor a positional hand-off is a site handed nothing the guard can read."""
    source = text(COMPONENTS)
    for plant in ("\n\ndef planted(db):\n    return threading.Thread(target=pl.fit, args=(live_claims(db),))\n",
                  "\n\ndef planted(db):\n    fitter = pl.fit\n    return fitter(live_claims(db))\n",
                  "\n\ndef planted(db):\n    return _pl.fit(live_claims(db))\n"):
        found = population_problems(source + plant)
        assert len(found) == 1, (plant, found)


def test_p3_witness_a_fit_imported_by_name_a_module_alias_a_dotted_path_getattr_or_a_bound_module_is_named():
    """CL-5's delta check 2: each of these passed P3 while handed the live claims. The fit is read through every
    name an import binds to it or to its module, a dotted path, getattr's constant; a module bound to another
    name is a reference the guard cannot follow, and fails closed."""
    source = text(COMPONENTS)
    for plant in ("\n\nfrom backend.learn.plausibility import fit as plausibility_fit\n\n\n"
                  "def planted(db):\n    return plausibility_fit(live_claims(db))\n",
                  "\n\ndef planted(db):\n    from backend.learn.plausibility import fit as plausibility_fit\n"
                  "    return plausibility_fit(live_claims(db))\n",
                  "\n\nimport backend.learn.plausibility as bp\n\n\ndef planted(db):\n"
                  "    return bp.fit(live_claims(db))\n",
                  "\n\nimport backend.learn.plausibility\n\n\ndef planted(db):\n"
                  "    return backend.learn.plausibility.fit(live_claims(db))\n",
                  "\n\ndef planted(db):\n    return getattr(pl, 'fit')(live_claims(db))\n",
                  "\n\ndef planted(db):\n    m = pl\n    return m.fit(live_claims(db))\n",
                  "\n\nfrom .plausibility import fit as pf\n\n\ndef planted(db):\n    return pf(live_claims(db))\n",
                  "\n\nfrom . import plausibility as rp\n\n\ndef planted(db):\n    return rp.fit(live_claims(db))\n",
                  "\n\ndef planted(db):\n    return helper(pl, live_claims(db))\n"):
        found = population_problems(source + plant)
        assert len(found) == 1, (plant, found)


def test_p3_a_fit_through_getattr_handed_a_populations_claims_passes():
    """R3's mutants: getattr(pl, "fit") is the fit, and the module inside it is read for an attribute, not handed on:
    handed a population's claims, it passes."""
    source = text(COMPONENTS)
    assert population_problems(source + "\n\ndef planted(found):\n    return getattr(pl, 'fit')(found.claims)\n") == []


def test_p3_witness_a_star_import_reads_the_name_fit_as_the_fit():
    """R3's mutants: `from backend.learn.plausibility import *` binds `fit`; every name `fit` is then read as the fit
    (CL-3's module of that name too: the guard fails closed)."""
    planted = (text(COMPONENTS) + "\n\nfrom backend.learn.plausibility import *\n\n\ndef planted(db):\n"
                                  "    return fit(live_claims(db))\n")
    line = len(planted.splitlines())
    found = population_problems(planted)
    assert f"P3: line {line}: the fit is handed live_claims(db), not a population's claims" in found, found


def test_p3_witness_a_fit_handed_on_to_a_thread_is_read_as_a_fit():
    """Checkpoint 2's verifier: the idle fit hands `pl.fit` to a thread, and the guard read only direct calls."""
    source = text(COMPONENTS)
    live = source.replace("            model = await asyncio.to_thread(pl.fit, found.claims, should_stop=should_stop)\n",
                          "            model = await asyncio.to_thread(pl.fit, [pl.Claim(c['id'], c['subject'], "
                          "c['relation'], c['object'], 1.0, 0.0) for c in live_claims(db)], should_stop=should_stop)\n", 1)
    assert live != source
    found = population_problems(live)
    assert len(found) == 1 and "the fit is handed [pl.Claim(" in found[0], found


def test_p3_witness_the_unfiltered_ledger_and_a_fit_on_the_live_claims_are_named():
    source = text(COMPONENTS)
    unfiltered = source.replace("    training = ledger.training_labels(db)\n    if acts is not None:\n        named = set(acts)\n"
                                "        training = [l for l in training if l.act_id in named]\n    spread = ledger.fan_out(db, {l.act_id for l in training if l.via == ledger.BY_RECORD})\n    weight: dict = {}\n    for l in training:\n        share = 1.0 / max(1, spread.get(l.act_id, 1)) if l.via == ledger.BY_RECORD else 1.0\n        weight.setdefault(l.claim_id, [0.0, 0.0])[0 if l.label == ledger.CONFIRMED else 1] += share\n    names = names_of(db, weight)",
                                "    training = [l for l in ledger.labels(db) if l.label in ledger.ABOUT_THE_CLAIM]\n    if acts is not None:\n        named = set(acts)\n"
                                "        training = [l for l in training if l.act_id in named]\n    spread = ledger.fan_out(db, {l.act_id for l in training if l.via == ledger.BY_RECORD})\n    weight: dict = {}\n    for l in training:\n        share = 1.0 / max(1, spread.get(l.act_id, 1)) if l.via == ledger.BY_RECORD else 1.0\n        weight.setdefault(l.claim_id, [0.0, 0.0])[0 if l.label == ledger.CONFIRMED else 1] += share\n    names = names_of(db, weight)", 1)
    assert unfiltered != source
    found = population_problems(unfiltered)
    assert len(found) == 1 and "['labels']" in found[0], found
    live = source + ("\n\ndef planted_fit(db):\n    claims = [pl.Claim(c['id'], c['subject'], c['relation'], c['object'], 1.0, 0.0)"
                     " for c in live_claims(db)]\n    return pl.fit(claims)\n")
    found = population_problems(live)
    assert len(found) == 1 and "handed claims" in found[0], found
