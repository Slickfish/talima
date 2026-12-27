"""CL-0: the guards that hold the learning track to its rules (run/specs/CL-0.md, S4; run/specs/CL.md, rules 1, 7, 9).

WHAT IS HELD
    G1  (rule 1: labels are confirmed acts only) The learning code reads the store through the ledger, or by a
        read a table answers for. Every module of `backend/learn` and every CL script (`scripts/cl_*.py`) is
        held to three tables, each entry answered for with a reason: the functions that make a store call
        (`.execute`, `.executemany`, `.executescript`); the calls of a store object's own method (the receiver
        is named like a store, or the method is a public method of one of the store classes, read from their
        sources); and the project modules each file imports. A call or an import the tables do not hold fails
        until it is answered.
    G2  (the held-out set) Every function in the tracked backend and scripts that calls one of the ledger's
        unfiltered reads (`labels`, `held_out_labels`, `confirmed_claims`), or calls a function of its own module
        that does, is answered for. No fit is among them: a fit reads `training_labels`.
    G3  (the harness grades, it does not share) `scripts/cl_evaluate.py` imports the store, the ledger and the
        claim store's own functions, and nothing else of the project; and it names no module to load in its own
        source (a scorer comes from the command line).
    G4  (rule 7: no aggregate by person) No string in the ledger or a CL script names a person field: the
        population the just-culture guard derives (every `_by` column, every actor field, every `accountable`).
    G5  (the name) No public page says continuous learning of NEXUS: the phrase, in any of its forms, stands
        nowhere in the public tree but in docs/CONTRACTS.md's "Not built yet" section.
    Witnesses (rule 9): each guard is run on a planted member of what it forbids that its tables and its source
    do not name, and names it: a fit that reads `triples` by `source = 'extraction'`; a fit handed a store
    object that reads the model's own claims through the store's methods, with no `.execute` and no import, and
    the same reads made inside lambdas; a fit that reaches the
    unfiltered ledger through a helper; a harness that imports a component, the retriever and an embedder, and
    one that loads a component by a name written in its source; a count of labels by actor; the phrase in a
    public page, in two forms.
WHAT IS NOT HELD
    A store object that is neither named like one nor read by a method of the listed store classes (a method
    whose name a plain container also has, `get` or `count`, on a receiver with another name); an attribute
    read without a call (`store.conn` handed on to the ledger, which is how the ledger is given its store). A
    call resolved more than one level away, or through a name bound at run time. Whether a reason in a table is
    a good one: a person reads it.
"""
from __future__ import annotations

import ast
import importlib.util
import re

from tests._tracked import REPO, tracked, tracked_backend

LEDGER = "backend/learn/labels.py"
HARNESS = "scripts/cl_evaluate.py"
STORE_CALLS = ("execute", "executemany", "executescript")
UNFILTERED = ("labels", "held_out_labels", "confirmed_claims")
PROJECT = ("backend", "scripts", "tests")

# ---- G1: who makes a store call, and why ---------------------------------------------------------------------
ANSWERED_STORE_CALLS = {
    (LEDGER, "labels"): "the ledger itself: the accepted outcomes with their claim rows, the human assertions, "
                        "the archival events",
    (LEDGER, "verify_labels"): "the ledger's verifier: the same rows, read to compare them with one another",
    (LEDGER, "fan_out"): "how many claims an outcome labelled: its claim rows, counted (CL-1's weight)",
    (LEDGER, "confirmed_answers"): "which claims an outcome ever labelled, to ask `confirmed_claims` of them: the ids alone, for a "
                                   "display (CM-1); no label leaves it",
    (LEDGER, "asked_since"): "which claims a person named in an accepted outcome lately: the acts' own references, "
                             "so that an answered question is not put again (CL-2); no label and no actor is read",
    ("scripts/cl_label_count.py", "events"): "outcome events counted by direction and acceptance, so that an "
                                             "outcome that labels nothing is visible beside the ones that do",
    (HARNESS, "prominence"): "the null: the held-out claims' own rows and their recorded adjustments, by id",
    ("backend/learn/components.py", "rows_of"): "CL-3: a claim's own row, by id: its stored weight and the instant "
                                                "it was admitted, the two features a scorer reads beside the "
                                                "vector; no label, and nothing the ranker's own output feeds (no "
                                                "fire count, no count of the records that rest on it)",
    ("backend/learn/components.py", "vectors_of"): "CL-3: a claim's vector, by id, from the semantic index's "
                                                   "table: what the projection is over; no label",
    ("backend/learn/components.py", "names_of"): "CL-5: a claim's three names, by id: the population's, and the "
                                                 "references an artefact holds, resolved to their text when it is "
                                                 "read; no label",
    ("scripts/cl_association_rig.py", "rows"): "CL-4: the rig reads its own temporary store's traces and moves to "
                                               "print its figures; no label is read",
    ("backend/learn/components.py", "live_claims"): "CL-5: the live claims a report scores, substrate rows aside; "
                                                    "fitted on by nothing (rule 1), and their source is read to be "
                                                    "shown, never to choose a population",
}
ANSWERED_IMPORTS = {
    LEDGER: {"backend.kb.assertion": "the one source value an assertion writes",
             "backend.store.Database": "the store's connection type",
             "backend.store.is_row": "how a row of either backend is read"},
    "backend/learn/__init__.py": {},
    "backend/learn/evidence.py": {"backend.learn.labels": "the ledger: every count is read from it",
                                  "backend.store.Database": "the store's connection type"},
    "backend/learn/questions.py": {"backend.learn.evidence": "the interval whose width is the uncertainty asked about",
                                   "backend.learn.labels": "what a person answered lately: the acts' references",
                                   "backend.kb.schema": "the substrate relations: an association is not asked about"},
    "backend/learn/fit.py": {},
    "backend/learn/plausibility.py": {"backend.learn.fit": "CL-5: the label set and the artefact's text rule, "
                                                           "shared with CL-3's kinds"},
    "backend/learn/components.py": {
        "backend.kb.learned_order": "the switch's name and state, for what /cortex/stats declares",
        "backend.kb.recalibration": "the refusal a component act raises, by name",
        "backend.learn.fit": "the two fits and an artefact's bytes",
        "backend.learn.labels": "the ledger: the training labels, the split, the verifier",
        "backend.store.Database": "the store's connection type",
        "backend.store.is_row": "how a row of either backend is read",
        "scripts.cl_evaluate": "the evaluation harness, loaded when an install is measured: the promotion rule is "
                               "the harness's own function, and the held-out labels are read there, not here",
        "backend.kb.deduplicator": "CL-5: the review candidate a plausibility offer is, for the Law 3 route",
        "backend.kb.schema": "CL-5: the substrate relations a report leaves out",
        "backend.learn.plausibility": "CL-5: the plausibility model's fit, score and artefact"},
    "scripts/cl_fit.py": {"scripts._console": "utf-8 output", "scripts._env": "the .env every script loads",
                          "scripts._readonly": "the read-only open",
                          "backend.kb.recalibration": "the refusal a fit raises, by name",
                          "backend.learn.components": "the fit over a store: the two artefacts",
                          "backend.learn.fit": "an artefact's hash, printed for the install",
                          "backend.store.as_database": "the connection type, over the read-only open"},
    "scripts/cl_rank_rig.py": {"scripts._console": "utf-8 output", "scripts._env": "the .env every script loads",
                               "scripts.cl_evaluate": "the harness: every scorer is graded by its own function",
                               "backend.learn.components": "the fit under measurement, and its scorer over a store",
                               "backend.learn.evidence": "CL-1's counts over the training labels, graded beside it",
                               "backend.learn.fit": "the scorer with no projection, fitted beside it",
                               "tests.fixtures.cl_rank_worlds": "the worlds the measurement runs on"},
    "scripts/cl_plausibility_rig.py": {"scripts._console": "utf-8 output", "scripts._env": "the .env every script loads",
                                       "scripts.cl_evaluate": "the harness: every scorer is graded by its own function",
                                       "backend.learn.components": "the plausibility fit under measurement, its scorer "
                                                                   "over a store and its two reports",
                                       "backend.learn.evidence": "CL-1's counts over the training labels, graded beside it",
                                       "backend.learn.plausibility": "the model resolved to names, for the two recalls",
                                       "tests.fixtures.cl_plaus_worlds": "the worlds the measurement runs on"},
    "scripts/cl_association_rig.py": {"scripts._console": "utf-8 output", "scripts._env": "the .env every script loads",
                                      "tests.fixtures.cl_worlds": "the app a world serves (app_world), never backend.server (H.2)",
                                      "tests.fixtures.ce_rig": "the rigs' clock, so that no figure depends on how fast the host is",
                                      "backend.kb.granularity": "the granularity of the three claims a world asserts",
                                      "backend.cortex.edges": "an untraced edge, planted beside the traced ones",
                                      "backend.learning": "the freeze's count of the writes it refused, read for (e)",
                                      "backend.memory.association": "the recorded run, compared with this one",
                                      "tests.fixtures.cl_worlds": "a world's stores, closed when it ends"},
    "scripts/cl_question_rig.py": {"scripts._console": "utf-8 output", "scripts._env": "the .env every script loads",
                                   "scripts.cl_evaluate": "the harness: the exam is graded by its own function",
                                   "backend.learn.evidence": "the component graded: the counts over training labels",
                                   "backend.learn.labels": "the starting store's digest, over the labels a fit reads",
                                   "backend.learn.questions": "the pass under measurement, in both orders",
                                   "tests.fixtures.cl_worlds": "the worlds the measurement runs on"},
    "scripts/cl_label_count.py": {"scripts._console": "utf-8 output", "scripts._env": "the .env every script loads",
                                  "scripts._readonly": "the read-only open",
                                  "backend.learn.labels": "the ledger",
                                  "backend.store.as_database": "the connection type, over the read-only open"},
    HARNESS: {"scripts._console": "utf-8 output", "scripts._env": "the .env every script loads",
              "scripts._readonly": "the read-only open",
              "backend.learn.labels": "the held-out labels and the counts",
              "backend.store.as_database": "the connection type, over the read-only open",
              "backend.kb.tiered_store": "the null: a claim's effective prominence, by the store's own function",
              "backend.kb.recalibration": "the null: whether recorded adjustments are in force (the kill switch)"},
    "scripts/cl_loop_measure.py": {"backend.kb.injection": "the names of the settings it runs the turns under, and no store",
                                   "backend.kb.source_policy": "the name of the gateway's setting, for the runs as of 1.4.0, and no store",
                                   "tests.fixtures.cm_rig": "the crowded rig: a fixture, made in a temporary folder",
                                   "scripts._console": "utf-8 output", "scripts._env": "the .env every script loads",
                                   "tests.fixtures.cl_rig": "the rig the establish is measured on"},
}
# ---- G1, the accessor form: who calls a store object's own method, and why ------------------------------------
# A store call is not only `.execute`: a function handed a store object reads it through the object's methods
# (`store.all()`, `lineage.get(...)`). The classes below are the stores; their public methods are read from their
# sources, so a method added to one is seen here without an edit.
STORE_CLASSES = (("backend/kb/tiered_store.py", "TripleStore"), ("backend/memory/lineage.py", "LineageStore"),
                 ("backend/kb/recalibration.py", "RecalibrationStore"),
                 ("backend/kb/semantic_index.py", "SemanticIndex"), ("backend/kb/trails.py", "TrailStore"),
                 ("backend/memory/graph_store.py", "HebbianGraphStore"))
STORE_HANDLES = frozenset({"store", "lineage", "recalibration", "recal", "services", "svc", "semantic", "trails",
                           "graph_store", "neocortex", "hippocampus"})
NOT_A_READ = frozenset({"close", "commit"})
ANSWERED_STORE_READS = {
    # CL-4 — the association rig's world: the claims it asserts into its own temporary store before any turn.
    ("scripts/cl_association_rig.py", "world", "svc.store.add"):
        "the three claims a world asserts, written into its own temporary store before any turn; no label",
    ("scripts/cl_association_rig.py", "weights", "svc.hippocampus.edges"):
        "the world's own graph, read to print each edge's weight before and after an outcome; no label",
    ("scripts/cl_association_rig.py", "figure_c", "svc.hippocampus.add_edge"):
        "an untraced edge planted in the world's own graph, to show an outcome leaves it alone; no label",
    ("scripts/cl_association_rig.py", "figure_c", "svc.recalibration.verify_governance_records"):
        "the world's own governance rows recomputed, to print that each move's row is intact; no label",
    # CL-3 — the component acts, read and (once) written through the governance store's own methods. None is a
    # fit's: a fit reads the ledger and a claim's row and vector, and writes nothing.
    ("backend/learn/components.py", "_projection_for", "recal.component"):
        "the installed projection a scorer names: one component act's row, by its version; no label",
    ("backend/learn/components.py", "in_force_artefacts", "recal.scorer_in_force"):
        "the scorer the latest act put in force: what a candidate must exceed at its install; no label",
    ("backend/learn/components.py", "install_steps", "recal.component"):
        "an earlier act by its version: what a restore puts back and the projection it names (both rows must "
        "still recompute), and whether a version is already used",
    ("backend/learn/components.py", "install_steps", "recal.verify_governance_records"):
        "the governance verifier's word on every act's row, so that labels whose act was rewritten refuse the "
        "install",
    ("backend/learn/components.py", "install_steps", "recal.record_component"):
        "THE WRITE, and the only one the learning code makes: one component act, called by the confirm route "
        "alone; a confirmed act, permitted under the freeze, and no fit's",
    ("backend/learn/components.py", "_load", "self.recal.scorer_in_force"):
        "the scorer in force, read by the retriever's reader once a retrieval, behind NEXUS_LEARNED_RANKING",
    ("backend/learn/components.py", "_load", "self.recal.kind_in_force"):
        "CL-5: the plausibility model in force, read by the report's reader behind NEXUS_PLAUSIBILITY_REPORT",
    ("backend/learn/components.py", "_install_plausibility", "recal.kind_in_force"):
        "CL-5: the plausibility model in force: what a candidate must exceed at its install; no label",
    ("backend/learn/components.py", "_install_plausibility", "recal.record_component"):
        "CL-5: the plausibility kind's act, written by the same confirmed route through install_steps; no fit's",
    ("backend/learn/components.py", "plausibility_declaration", "recal.kind_in_force"):
        "CL-5: what is in force and its population's size, for /cortex/stats; no label and no actor",
    ("backend/learn/components.py", "declaration", "recal.component_history"):
        "the component acts counted and named for /cortex/stats; no label and no actor",
    ("backend/learn/questions.py", "eligible", "lineage.injection_counts"):
        "how many records rest on each claim: what a question's value is weighed by; no label, no training data",
    ("backend/learn/questions.py", "eligible", "store.all"):
        "the claims that may be asked about: live rows that are no substrate row; shown to a person, fitted on by "
        "nothing",
    # UF-1 — the questions put and not answered, given to a person again.
    ("backend/learn/questions.py", "still_open", "store.get_by_id"):
        "the row of a claim this process has asked about, so that the question can be shown again; no label",
    ("backend/learn/questions.py", "still_open", "lineage.injection_counts"):
        "how many records rest on each claim, as `eligible` tells it beside a question; no label, no training data",
    ("backend/learn/questions.py", "leave_out_settled", "store.get_by_id"):
        "whether the claim a waiting card asks about still stands, so that the card is put or not; no label",
    ("scripts/cl_loop_measure.py", "measure", "live.services.lineage.get"):
        "the establish's own reading: each rig turn's record, to count what was injected and cited; a measurement "
        "printed for a person, fitted on by nothing",
}
# ---- G2: who reads the ledger unfiltered, and why -------------------------------------------------------------
ANSWERED_READERS = {
    (LEDGER, "training_labels"): "the filter itself: every label less the held-out acts",
    (LEDGER, "held_out_labels"): "the filter itself: the held-out acts alone",
    (LEDGER, "confirmed_claims"): "a display's read: which claims a person confirmed last",
    (LEDGER, "counts"): "the ledger counted, for a surface; no label leaves it",
    (LEDGER, "verify_labels"): "the verifier: every label's claim must be a row of the store",
    (LEDGER, "confirmed_answers"): "the same display's read, of every claim an outcome ever labelled (CM-1)",
    ("backend/kb/injection.py", "rule"): "an extraction claim a person confirmed is not left out by `omit`, and has a turn at the places",
    ("backend/kb/injection.py", "shown_apart"): "the render `association`: one a person confirmed is shown as a claim",
    ("backend/learn/evidence.py", "evidence_for"): "the counts shown to a person: every label of the claims asked",
    ("scripts/store_hygiene_report.py", "report"): "UF-4: how many claims read out of answers no confirmed act stands "
                                                   "behind, counted for a person; no label leaves it",
    ("scripts/store_hygiene_report.py", "_told"): "UF-4: it prints what report() counts",
    (HARNESS, "evaluate"): "the harness: the one reader of the held-out set",
    (HARNESS, "main"): "the harness's entry: it calls evaluate",
}
# ---- G3: what the harness may import of the project -----------------------------------------------------------
HARNESS_MAY_IMPORT = frozenset(ANSWERED_IMPORTS[HARNESS])
# ---- G5: the name ---------------------------------------------------------------------------------------------
THE_NAME = re.compile(r"continu(?:ous|al)(?:ly)?[\s-]+learn\w*|learn\w*\s+continu(?:ous|al)ly|lifelong[\s-]+learn\w*",
                      re.I)
NOT_BUILT = ("docs/CONTRACTS.md", "Not built yet")
PAGE_SUFFIXES = (".md", ".html", ".txt", ".example")


def read(paths) -> dict:
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in paths}


def learning_sources() -> dict:
    return read([p for p in tracked("backend/learn") if p.suffix == ".py"] + tracked("scripts/cl_*.py"))


def functions(tree: ast.AST):
    """(name, node) for every function, a nested one under its own name; module-level code under `<module>`."""
    out = [("<module>", tree)]
    out += [(n.name, n) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    return out


def own_nodes(node: ast.AST):
    """The nodes of a function less those of the functions it defines (they answer for themselves). A lambda is
    not such a function: it has no name to answer under, so what it calls is its enclosing function's."""
    stack = list(ast.iter_child_nodes(node))
    while stack:
        n = stack.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stack.extend(ast.iter_child_nodes(n))


def is_module_file(name: str) -> bool:
    return REPO.joinpath(*name.split(".")).with_suffix(".py").is_file()


def project_imports(tree: ast.AST) -> set:
    """What a file imports of the project. `from a.b import c` is `a.b` where `a.b` is a module file (`c` is a
    name inside it), and `a.b.c` where `a.b` is a package: the name taken from a package is what is answered for."""
    found = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            found |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            found |= {n.module if is_module_file(n.module) else f"{n.module}.{a.name}" for a in n.names}
    return {m for m in found if m.split(".")[0] in PROJECT}


def store_call_problems(sources: dict, answered: dict) -> list:
    problems = []
    for name, text in sorted(sources.items()):
        for function, node in functions(ast.parse(text)):
            calls = [n for n in own_nodes(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                     and n.func.attr in STORE_CALLS]
            if calls and (name, function) not in answered:
                problems.append(f"G1: {name}: {function}() makes a store call ({calls[0].func.attr}, line "
                                f"{calls[0].lineno}) and is answered for nowhere: the learning code reads the "
                                f"store through the ledger")
    return problems


def store_methods() -> frozenset:
    """Every public method of the store classes, read from their sources; less the names a plain container has
    too (a `get` or a `count` on a dict or a list is no store read) and less what reads nothing."""
    names: set = set()
    for rel, cls in STORE_CLASSES:
        tree = ast.parse((REPO / rel).read_text(encoding="utf-8"))
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == cls)
        names |= {f.name for f in node.body
                  if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and not f.name.startswith("_")}
    plain = set(dir(dict)) | set(dir(list)) | set(dir(set)) | set(dir(str)) | set(dir(tuple))
    return frozenset(names - plain - NOT_A_READ - set(STORE_CALLS))


def receiver_of(node: ast.AST) -> list:
    """The names of a call's receiver as written, outermost first: `live.services.lineage` -> [live, services,
    lineage]."""
    names: list = []
    while isinstance(node, ast.Attribute):
        names.append(node.attr)
        node = node.value
    if isinstance(node, ast.Call):
        return receiver_of(node.func) + names[::-1]
    if isinstance(node, ast.Name):
        names.append(node.id)
    return names[::-1]


def store_reads(sources: dict, methods: "frozenset | None" = None) -> list:
    """(file, function, `receiver.method`, line) for every call of a store object's method: the receiver is named
    like a store, or the method is one of the stores' own."""
    methods = store_methods() if methods is None else methods
    found = []
    for name, text in sorted(sources.items()):
        for function, node in functions(ast.parse(text)):
            for call in own_nodes(node):
                if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)):
                    continue
                method, receiver = call.func.attr, receiver_of(call.func.value)
                if method in STORE_CALLS or method in NOT_A_READ:
                    continue
                if set(receiver) & STORE_HANDLES or method in methods:
                    found.append((name, function, ".".join(receiver + [method]), call.lineno))
    return sorted(found, key=lambda row: (row[0], row[3], row[2]))


def store_read_problems(sources: dict, answered: dict, methods: "frozenset | None" = None) -> list:
    return [f"G1: {name}: {function}() reads a store by {how} (line {line}) and is answered for nowhere: the "
            f"learning code reads the store through the ledger, or by a method a table answers for"
            for name, function, how, line in store_reads(sources, methods) if (name, function, how) not in answered]


def import_problems(sources: dict, answered: dict) -> list:
    problems = []
    for name, text in sorted(sources.items()):
        allowed = set(answered.get(name, {}))
        for module in sorted(project_imports(ast.parse(text)) - allowed):
            problems.append(f"G1: {name} imports {module}, which its table does not answer for")
    return problems


def ledger_aliases(tree: ast.AST) -> tuple:
    """(names bound to the ledger module, the unfiltered reads imported by their own names) in one file."""
    modules, bare = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module == "backend.learn":
            modules |= {a.asname or a.name for a in n.names if a.name == "labels"}
        elif isinstance(n, ast.ImportFrom) and n.module == "backend.learn.labels":
            bare |= {a.asname or a.name for a in n.names if a.name in UNFILTERED}
        elif isinstance(n, ast.Import):
            modules |= {a.asname or a.name for a in n.names if a.name == "backend.learn.labels"}
    return modules, bare


def reader_problems(sources: dict, answered: dict) -> list:
    problems = []
    for name, text in sorted(sources.items()):
        tree = ast.parse(text)
        modules, bare = ledger_aliases(tree)
        if name == LEDGER:
            bare = set(UNFILTERED)
        if not modules and not bare:
            continue
        direct, called = {}, {}
        for function, node in functions(tree):
            for n in own_nodes(node):
                if not isinstance(n, ast.Call):
                    continue
                f = n.func
                if isinstance(f, ast.Name):
                    called.setdefault(function, set()).add(f.id)
                    if f.id in bare and f.id != function:
                        direct.setdefault(function, f.id)
                elif (isinstance(f, ast.Attribute) and f.attr in UNFILTERED
                      and ast.unparse(f.value) in modules | {"backend.learn.labels"}):
                    direct.setdefault(function, f.attr)
        for function, read_ in sorted(direct.items()):
            if (name, function) not in answered:
                problems.append(f"G2: {name}: {function}() reads the ledger unfiltered ({read_}) and is answered "
                                f"for nowhere: a fit reads training_labels")
        for function, names in sorted(called.items()):
            through = sorted(n for n in names if n in direct and n != function)
            if through and function not in direct and (name, function) not in answered:
                problems.append(f"G2: {name}: {function}() reaches the unfiltered ledger through {through[0]}() "
                                f"and is answered for nowhere")
    return problems


def harness_problems(text: str, may_import: frozenset) -> list:
    tree = ast.parse(text)
    problems = [f"G3: the harness imports {m}: it grades components and shares no code with one"
                for m in sorted(project_imports(tree) - may_import)]
    for n in ast.walk(tree):
        if (isinstance(n, ast.Call) and ast.unparse(n.func).split(".")[-1] in ("import_module", "__import__")
                and n.args and isinstance(n.args[0], ast.Constant)):
            problems.append(f"G3: the harness loads {n.args[0].value!r} by a name written in its source "
                            f"(line {n.lineno}): a component is named on the command line")
    return problems


def person_fields() -> set:
    spec = importlib.util.spec_from_file_location("just_culture_for_cl0", REPO / "tests" / "test_just_culture_guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.person_field_population()


def person_field_problems(sources: dict, fields: set) -> list:
    problems = []
    for name, text in sorted(sources.items()):
        for n in ast.walk(ast.parse(text)):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                for field in sorted(fields):
                    if re.search(rf"(?<![A-Za-z0-9_]){re.escape(field)}(?![A-Za-z0-9_])", n.value):
                        problems.append(f"G4: {name}: a string names the person field {field} (line {n.lineno}): "
                                        f"labels are not read, grouped or ordered by who gave them")
    return problems


BUILDER = REPO / "run" / "public" / "build_public.py"


def public_pages(builder_path=BUILDER) -> dict:
    """The pages of the public tree. Here, by the builder's own lists, CHANGELOG.md down to the builder's mark.
    In a tree the builder made, which does not hold the builder: every tracked page, for that tree IS the public
    one and its changelog is already cut."""
    mark = None
    if builder_path.is_file():
        spec = importlib.util.spec_from_file_location("build_public_for_cl0", builder_path)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        names = set(builder.ROOT_FILES) | set(builder.DOCS)
        for path in tracked(*[folder.rstrip("/") for folder in builder.FOLDERS]):
            names.add(path.relative_to(REPO).as_posix())
        names -= set(builder.PRIVATE_INSIDE)
        mark = builder.CHANGELOG_MARK
    else:
        names = {path.relative_to(REPO).as_posix() for path in tracked()}
    pages = {}
    for name in sorted(names):
        path = REPO / name
        if path.is_file() and (path.suffix in PAGE_SUFFIXES or name == ".env.example"):
            pages[name] = path.read_text(encoding="utf-8", errors="replace")
    if mark is not None:
        pages["CHANGELOG.md"] = (REPO / "CHANGELOG.md").read_text(encoding="utf-8").split(mark)[0]
    return pages


def not_built_span(text: str, heading: str) -> tuple:
    """(start, end) of the body of the section whose heading holds `heading`, down to the next heading of its
    level or a higher one; (0, 0) where the page has no such section."""
    match = re.search(rf"^(#+)[^\n]*{re.escape(heading)}[^\n]*\n", text, re.M)
    if not match:
        return 0, 0
    end = re.search(rf"^#{{1,{len(match.group(1))}}} ", text[match.end():], re.M)
    return match.end(), (match.end() + end.start()) if end else len(text)


def not_built_section(text: str, heading: str) -> str:
    start, end = not_built_span(text, heading)
    return text[start:end]


def name_problems(pages: dict) -> list:
    problems = []
    for name, text in sorted(pages.items()):
        start, end = not_built_span(text, NOT_BUILT[1]) if name == NOT_BUILT[0] else (0, 0)
        outside = text[:start] + text[end:]
        for match in THE_NAME.finditer(outside):
            line = outside.count("\n", 0, match.start()) + 1
            problems.append(f"G5: {name}: {match.group(0)!r} (line {line} of the page less its not-built section): "
                            f"no public sentence says it of NEXUS before CL-4 is live and measured")
    return problems


# ----------------------------------------------------------------------------------------------------- the tree

def test_g1_the_learning_code_reads_the_store_through_the_ledger():
    sources = learning_sources()
    assert LEDGER in sources and HARNESS in sources and len(sources) >= 5, sorted(sources)
    assert store_call_problems(sources, ANSWERED_STORE_CALLS) == []
    assert import_problems(sources, ANSWERED_IMPORTS) == []
    made = {(name, function) for name, text in sources.items() for function, node in functions(ast.parse(text))
            if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in STORE_CALLS
                   for n in own_nodes(node))}
    assert made == set(ANSWERED_STORE_CALLS), f"a table entry no code answers to: {set(ANSWERED_STORE_CALLS) - made}"


def test_g1_every_read_of_a_store_through_its_own_method_is_answered_for():
    """A function handed a store object reads it without one `.execute`: by the object's methods. Each such call
    in the learning code is answered for by name, and none of them is a fit's."""
    sources, methods = learning_sources(), store_methods()
    assert {"all", "injection_counts", "search_terms", "get_by_id", "records_resting_on"} <= methods, sorted(methods)
    assert not methods & {"get", "count", "keys", "close", "execute"}, "a plain container's names are no store read"
    assert store_read_problems(sources, ANSWERED_STORE_READS) == []
    made = {(name, function, how) for name, function, how, _line in store_reads(sources, methods)}
    assert made == set(ANSWERED_STORE_READS), f"a table entry no code answers to: {set(ANSWERED_STORE_READS) - made}"
    assert not [key for key in ANSWERED_STORE_READS if "fit" in key[1].lower()], "no fit reads a store this way"


def test_g2_every_reader_of_the_unfiltered_ledger_is_answered_for():
    sources = read(tracked_backend() + tracked("scripts/*.py"))
    assert reader_problems(sources, ANSWERED_READERS) == []
    found = {(name, function) for name, function in ANSWERED_READERS
             if name in sources and function in {f for f, _n in functions(ast.parse(sources[name]))}}
    assert found == set(ANSWERED_READERS), f"a table entry no code answers to: {set(ANSWERED_READERS) - found}"
    assert not [key for key in ANSWERED_READERS if key[1].startswith("fit")], "no fit reads the ledger unfiltered"


def test_g3_the_harness_imports_no_component():
    assert harness_problems((REPO / HARNESS).read_text(encoding="utf-8"), HARNESS_MAY_IMPORT) == []
    assert not [m for m in HARNESS_MAY_IMPORT if m.startswith("backend.learn.") and m != "backend.learn.labels"]


def test_g4_no_string_in_the_ledger_or_a_script_names_a_person_field():
    fields = person_fields()
    assert {"actor_id", "actor_role", "actor_source"} <= fields and len(fields) >= 6, fields
    assert person_field_problems(learning_sources(), fields) == []


def test_g5_no_public_page_says_continuous_learning_of_nexus():
    pages = public_pages()
    assert {"README.md", "docs/CONTRACTS.md", "CHANGELOG.md"} <= set(pages) and len(pages) >= 20, len(pages)
    assert not [name for name in pages if name.split("/")[0] in ("run", "CLAUDE.md")], "a page of the record"
    assert name_problems(pages) == []
    section = not_built_section(pages[NOT_BUILT[0]], NOT_BUILT[1])
    assert THE_NAME.search(section), "non-vacuity: the not-built section names what is not built"


# ------------------------------------------------------------------------------------------------- the witnesses

PLANTED_FIT = '''
from backend.kb.tiered_store import TripleStore
from backend.learn import labels as ledger


def examples(conn):
    return conn.execute("SELECT id, subject, object FROM triples WHERE source = 'extraction'").fetchall()


def every(conn):
    return ledger.labels(conn)


def fit(conn):
    rows = [label for label in every(conn)]
    return rows, examples(conn)


def fit_from_the_held_out(conn):
    return ledger.held_out_labels(conn)
'''
PLANTED_HARNESS = '''
import importlib
from backend.learn import ranker
from backend.learn.labels import held_out_labels
from backend.kb.retriever import TripleRetriever
from backend.providers.base import embed_via_provider


def load():
    return importlib.import_module("backend.learn.ranker")
'''
PLANTED_COUNT = '''
def by_who(conn):
    return conn.execute("SELECT {first}, COUNT(*) FROM outcome_events GROUP BY {first}").fetchall()


def in_order(conn):
    return conn.execute("SELECT belief_id FROM recalibration_events ORDER BY {second}")
'''


def test_g1_witness_a_fit_that_reads_extracted_claims_is_named_by_its_call_and_by_its_import():
    planted = {**learning_sources(), "backend/learn/planted_fit.py": PLANTED_FIT}
    calls = store_call_problems(planted, ANSWERED_STORE_CALLS)
    assert len(calls) == 1 and "planted_fit.py: examples()" in calls[0], calls
    imports = import_problems(planted, ANSWERED_IMPORTS)
    assert sorted(i.split(" imports ")[1].split(",")[0] for i in imports) == [
        "backend.kb.tiered_store", "backend.learn.labels"], imports


PLANTED_ACCESSOR_FIT = '''
def fit(store, lineage):
    said = [row for row in store.all() if row.source == "extraction"]
    cited = [lineage.get(key) for key in ("a", "b")]
    return said, cited


def fit_by_another_name(s, kept):
    rows = s.search_terms(["nexus"], limit=50)
    seen = {}.get("k"), [1, 2].count(1), kept.keys()
    return rows, seen


def fit_inside_lambdas(store, lineage, ids):
    said = (lambda: store.all())()
    return said, list(map(lambda key: lineage.get(key), ids))
'''


def test_g1_witness_a_fit_handed_a_store_object_is_named_by_each_method_it_calls():
    """The form the first witness did not plant: no `.execute`, no import of the project. A fit that takes the
    store as an argument and reads the model's own claims and the records' flags through the store's methods."""
    planted = {"backend/learn/planted_fit.py": PLANTED_ACCESSOR_FIT}
    assert store_call_problems(planted, ANSWERED_STORE_CALLS) == [], "the `.execute` table alone sees nothing"
    assert import_problems({**learning_sources(), **planted}, {**ANSWERED_IMPORTS, "backend/learn/planted_fit.py": {}}) == []
    problems = store_read_problems(planted, ANSWERED_STORE_READS)
    assert [p.split(" reads a store by ")[1].split(" (line")[0] for p in problems] == [
        "store.all", "lineage.get", "s.search_terms", "store.all", "lineage.get"], problems
    assert [p for p in problems if "fit_inside_lambdas()" in p][0].count("store.all") == 1, \
        "a call inside a lambda is its enclosing function's: a lambda answers for nothing by itself"
    in_lambdas = {"backend/learn/planted_fit.py": "def fit(conn):\n    return (lambda: conn.execute('SELECT 1'))()\n"}
    assert len(store_call_problems(in_lambdas, ANSWERED_STORE_CALLS)) == 1, "the `.execute` table reads lambdas too"
    assert all("planted_fit.py" in p for p in problems)
    with __import__("pytest").raises(AssertionError):
        assert store_read_problems({**learning_sources(), **planted}, ANSWERED_STORE_READS) == []


def test_g2_witness_a_fit_that_reaches_the_ledger_through_a_helper_is_named():
    problems = reader_problems({"backend/learn/planted_fit.py": PLANTED_FIT}, ANSWERED_READERS)
    named = sorted(p.split("planted_fit.py: ")[1].split("()")[0] for p in problems)
    assert named == ["every", "fit", "fit_from_the_held_out"], problems
    assert [p for p in problems if "fit() reaches the unfiltered ledger through every()" in p], problems


def test_g3_witness_a_harness_that_imports_or_names_a_component_is_named():
    problems = harness_problems(PLANTED_HARNESS, HARNESS_MAY_IMPORT)
    imported = sorted(p.split("imports ")[1].split(":")[0] for p in problems if "imports " in p)
    assert imported == ["backend.kb.retriever", "backend.learn.ranker", "backend.providers.base"], problems
    assert [p for p in problems if "by a name written in its source" in p and "backend.learn.ranker" in p]


def test_g4_witness_a_count_of_labels_by_actor_is_named():
    fields = person_fields()
    first, second = sorted(fields)[0], sorted(fields)[-1]          # taken from the population, named nowhere here
    planted = PLANTED_COUNT.format(first=first, second=second)
    problems = person_field_problems({"scripts/cl_planted.py": planted}, fields)
    assert len(problems) == 2 and sorted(p.split("person field ")[1].split(" ")[0] for p in problems) == sorted(
        [first, second]), problems
    assert person_field_problems({"p.py": 'x = "the factor_identity and reactor_ids columns"'}, fields) == []


def test_g5_in_a_tree_without_the_builder_every_tracked_page_is_read(tmp_path):
    """The public tree does not hold the builder: the guard must read that tree, not fail to open a file of this
    one (it did: both G5 tests raised FileNotFoundError in a built snapshot). There, every tracked page is public."""
    whole = public_pages(tmp_path / "no_builder_here.py")
    listed = public_pages()
    assert {"README.md", "docs/CONTRACTS.md", "CHANGELOG.md"} <= set(whole) and set(listed) <= set(whole)
    assert len(whole) >= len(listed) and not name_problems({name: whole[name] for name in listed if name != "CHANGELOG.md"})
    tracked_pages = [p for p in tracked() if p.suffix in PAGE_SUFFIXES or p.name == ".env.example"]
    assert len(whole) == len(tracked_pages), "every tracked page, and nothing else"


def test_g5_witness_the_name_in_a_public_page_is_named_and_the_not_built_section_is_not():
    pages = public_pages()
    readme = pages["README.md"]
    for form in ("Talima is a continuous-learning system.", "NEXUS learns continuously from every outcome.",
                 "Continual learning, built in."):
        problems = name_problems({**pages, "README.md": readme + "\n" + form + "\n"})
        assert len(problems) == 1 and "README.md" in problems[0], (form, problems)
    contracts = ("# Contracts\n\n## Built\n\nText.\n\n## Not built yet\n\nContinuous learning is not built.\n\n"
                 "## After\n\nMore.\n")
    assert name_problems({"docs/CONTRACTS.md": contracts}) == []
    moved = contracts.replace("## Built\n\nText.", "## Built\n\nContinuous learning is not built.")
    assert len(name_problems({"docs/CONTRACTS.md": moved})) == 1
    assert len(name_problems({"docs/DEPLOY.md": contracts})) == 1, "another page's section of that name is no excuse"
