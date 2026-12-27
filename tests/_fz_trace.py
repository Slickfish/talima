"""FZ-2 — the write trace and the derived drivers (a tracked helper).

THE GUARD READS THE DATABASE, NOT A LIST OF PATHS. `WriteTrace` listens on
the store interface's trace hook (`backend.store`, W3b: every statement any
`Database` runs, on any backend; before W3b, SQLite's `set_trace_callback`
on every connection the application opened) and records each
INSERT/UPDATE/DELETE with the chain of backend frames that issued it. `pairs()` normalises every write to (table, host, method):

    host    boot | turn | cycle | route:<endpoint> | script:<module>
    method  the innermost backend frame that issued the SQL (module.function)

Intermediate helpers are dropped, so a helper rename changes nothing while
a new host or a new method is a new pair. A table-level view exists only so
T1c can show why it is not enough: `triples` must stay writable for the
claim path under frozen, so a sixth writer to `triples` passes a table
check and fails the pair check.

A FRAME IS NAMED BY ITS MODULE, NEVER BY ITS FILE PATH. The first cut
recognised a backend frame by the substring `/backend/` in the filename
`traceback.extract_stack()` rendered, and on the operating instance
(Windows) every filename carries backslashes, so no frame matched, every
chain was empty, every write read `("<table>", "other:?", "?")`, and the
seven chain-dependent tests failed while the seven that read no chain
passed. The trace never saw the defect because a sandbox is not the
operator's machine. `frame_tag` now reads `frame.f_globals["__name__"]` —
`backend.kb.tiered_store` is the same string on every platform — and the
one place a path is still consulted (a script run as `__main__`, which has
no dotted name) goes through pathlib in the flavour the string was written
in. `tests/test_fz_freeze.py` T11 feeds `chain_of` a synthetic frame whose
filename is a Windows path and reads the pair back.

THE DRIVERS ARE DERIVED, NOT LISTED: boot (the app is created inside the
trace), turns and forced cycles, every non-GET route from the app's own
route table, and every tracked script that imports a store module (found by
AST) run in its dry mode where one exists. Routes and scripts that cannot
be driven are named exemptions with a reason, printed. The residual is a
writer driven by none of those five, and that sentence is on the register.
"""
from __future__ import annotations

import ast
import collections
import contextlib
import io
import json
import os
import re
import runpy
import sys
import tempfile
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

from tests._tracked import REPO, tracked

_WRITE = re.compile(
    r"^\s*(INSERT(?:\s+OR\s+\w+)?\s+INTO|UPDATE|DELETE\s+FROM|REPLACE\s+INTO)\s+([`\"]?)(\w+)", re.I)
_SET_COLS = re.compile(r"\bSET\s+(.*?)\s+WHERE\b", re.I | re.S)

# The five learning methods as the pairs they produce. The neocortex
# promotion entry produces its writes through `add()` under the cycle host,
# which is how it differs from extraction's `add()` under the turn host.
LEARNING_PAIRS: dict[tuple[str, str, str], str] = {
    ("hebbian_edges", "turn", "graph_store.save"):     "HebbianGraphStore.save — the post-turn persist",
    ("hebbian_edges", "cycle", "graph_store.save"):    "HebbianGraphStore.save — the cycle's persist",
    ("triples", "turn", "tiered_store.fire"):          "TripleStore.fire — reinforcement by citation",
    ("triples", "cycle", "tiered_store.rebalance"):    "TripleStore.rebalance — tier moves",
    ("triples", "cycle", "tiered_store.add"):          "Neocortex promotion entry — consolidation and procedural promotion",
    ("relation_trails", "cycle", "trails._lay_range"): "TrailStore.scan_new — trail rows (deferred under frozen)",
    ("trail_cursor", "cycle", "trails.scan_new"):      "TrailStore.scan_new — the cursor advance (deferred under frozen)",
}

# CL-4 — outcome-steered association, off by default: its three learning pairs. The global drivers run it off and
# never reach them; tests/test_cl4_freeze.py drives them with the switch on, live and frozen.
CL4_LEARNING_PAIRS: dict[tuple[str, str, str], str] = {
    ("association_traces", "turn", "association.lay_traces"):
        "AssociationStore.lay_traces — a turn's eligibility traces",
    ("association_events", "route:outcome_confirm", "association.move"):
        "AssociationStore.move — an outcome's moves on traced edges, applied or refused",
    ("hebbian_edges", "route:outcome_confirm", "graph_store.save_edges"):
        "HebbianGraphStore.save_edges — the edges an outcome moved",
}

_RECORD_TABLES = {"lineage_records", "lineage_injections", "scope_meta", "work_unit",
                  "triple_work_unit", "archive_blocks",
                  # W6 — the boundary ledger: a close or a reopen is the record's
                  # attribution layer, made after the turn's record.
                  "work_unit_events",
                  # W8 — a record's salted commitments, in its transaction.
                  "record_salts", "record_commitments",
                  # W0b — the replay capture's companions, written by
                  # `record_turn` in the record's own transaction.
                  "request_bodies", "inference_configs", "environments",
                  # UF-1 — the answer's words, by the same writer, while its setting is on.
                  "answer_bodies"}


class WriteTrace:
    """A context manager: every connection opened inside it is traced."""

    def __init__(self, extra_modules: tuple = ()) -> None:
        """`extra_modules`: dotted module-name prefixes whose frames count as
        backend frames — the companions plant fixture writers under
        `tests.fixtures.` and need the trace to see them as writers."""
        self.writes: collections.Counter = collections.Counter()   # (table, chain) -> n
        self.set_columns: dict[str, set[str]] = collections.defaultdict(set)   # per (table, method): SET columns
        self.extra_modules = tuple(extra_modules)

    def __enter__(self) -> "WriteTrace":
        # W3b — the trace rides the store interface's hook (`backend.store`):
        # every statement any `Database` runs is reported with its text, once
        # per parameter set of an executemany, on every backend. Before W3b
        # this monkeypatched `sqlite3.connect` and attached SQLite's
        # `set_trace_callback`, which no other backend has (agent B's G-8).
        from backend.store import add_trace
        add_trace(self._cb)
        return self

    def __exit__(self, *exc) -> None:
        from backend.store import remove_trace
        remove_trace(self._cb)

    def _stack(self) -> list:
        """The live frames that issued the statement, outermost first — real
        frame objects, so each carries its module's `__name__`."""
        frames = []
        f = sys._getframe(1)
        while f is not None:
            frames.append(f)
            f = f.f_back
        frames.reverse()
        return frames

    def _cb(self, sql: str) -> None:
        m = _WRITE.match(sql)
        if not m:
            return
        table = m.group(3)
        chain = chain_of(self._stack(), self.extra_modules)
        self.writes[(table, chain)] += 1
        if sql.lstrip().upper().startswith("UPDATE"):
            cols = _SET_COLS.search(sql)
            if cols:
                names = {c.split("=")[0].strip() for c in cols.group(1).split(",")}
                self.set_columns[(table, method_of(chain))] |= names

    def clear(self) -> None:
        self.writes.clear()
        self.set_columns.clear()

    def pairs(self) -> collections.Counter:
        out: collections.Counter = collections.Counter()
        for (table, chain), n in self.writes.items():
            out[(table, host_of(chain), method_of(chain))] += n
        return out

    def tables(self) -> collections.Counter:
        out: collections.Counter = collections.Counter()
        for (table, _chain), n in self.writes.items():
            out[table] += n
        return out


def _pure(filename: str) -> PurePath:
    """A path string parsed in the flavour it was written in, not the
    host's: `PurePath` on Linux does not split a backslash, which is the
    class of defect this module exists because of."""
    if "\\" in filename or re.match(r"^[A-Za-z]:", filename):
        return PureWindowsPath(filename)
    return PurePosixPath(filename)


def frame_tag(frame, extra_modules: tuple = ()) -> tuple | None:
    """("backend" | "scripts", module stem, function) for one frame, from
    the module's `__name__`; None for a frame that is neither. Accepts any
    object with `f_globals` and `f_code.co_name` — a live frame or a
    synthetic one."""
    g = frame.f_globals
    name = g.get("__name__") or ""
    func = frame.f_code.co_name
    if name == "backend.store" or name.startswith("backend.store."):
        # W3b — the store interface is the driver's seat: a frame inside it
        # reports the statement, it never issues one on its own account, so
        # it is no more a writer than the sqlite3 frames the pre-W3b trace
        # callback fired from. Without this the innermost backend frame of
        # every write would read `base._notify`.
        return None
    if name == "backend" or name.startswith("backend.") or any(name.startswith(m) for m in extra_modules):
        return ("backend", name.rsplit(".", 1)[-1], func)
    if name.startswith("scripts."):
        return ("scripts", name.rsplit(".", 1)[-1], func)
    if name == "__main__":
        # A script run as a program (`python scripts/x.py`, or runpy in
        # `drive_scripts`) has no dotted name; its own directory names it.
        # The one remaining path read, and it goes through pathlib.
        file = _pure(g.get("__file__") or "")
        if file.parent.name == "scripts":
            return ("scripts", file.stem, func)
    return None


def chain_of(frames, extra_modules: tuple = ()) -> tuple:
    """The normalised chain for a stack given outermost first: every frame
    `frame_tag` names, in order. Pure — the trace feeds it live frames and
    T11 feeds it synthetic ones."""
    return tuple(t for t in (frame_tag(f, extra_modules) for f in frames) if t is not None)


# W16 part 3c — the security headers' middleware is outermost on every request, in both modes. It passes the
# request on and touches only the response's start message, so it hosts nothing: its two frames are skipped when the
# host is named, and a route's writes still read as the route's. Any other frame names the host as before.
# W16 part 4d — the Host rule's gate (backend/identity.py, HostGate) stands inside it on every request, in both
# modes, and decides and passes on, so it hosts nothing either. Its frame is (identity, __call__), the name proxy
# mode's identity gate shares, and that gate too decides and passes on.
PASS_THROUGH = frozenset({("security_headers", "__call__"), ("security_headers", "sending"), ("identity", "__call__")})


def host_of(chain: tuple) -> str:
    chain = tuple(t for t in chain if (t[1], t[2]) not in PASS_THROUGH)
    names = [name for _k, _stem, name in chain]
    if "_run_cycle_body" in names:
        return "cycle"
    if "run_turn" in names or any(stem == "server" and name == "gen" for _k, stem, name in chain):
        return "turn"
    if any(name in ("create_services", "create_app") for name in names):
        return "boot"
    if chain and chain[0][0] == "scripts":
        return f"script:{chain[0][1]}"
    if chain and chain[0][1] == "server":
        return f"route:{chain[0][2]}"
    if any(stem in ("lineage", "recalibration", "trails", "graph_store", "tiered_store", "work_units")
           and name == "__init__" for _k, stem, name in chain):
        return "boot"
    return f"other:{chain[0][1]}.{chain[0][2]}" if chain else "other:?"


def method_of(chain: tuple) -> str:
    backend = [(stem, name) for k, stem, name in chain if k == "backend"]
    if not backend:
        return "?"
    stem, name = backend[-1]
    return f"{stem}.{name}"


def classify(pair: tuple[str, str, str]) -> str | None:
    """record | claim path | confirmed act | learning | None (unanswered)."""
    table, host, method = pair
    if pair in LEARNING_PAIRS or pair in CL4_LEARNING_PAIRS:
        return "learning"
    if table in _RECORD_TABLES:
        return "record"
    if method.endswith(".mark_sealed") or (".mark_" in method and method.endswith("_sealed")):
        return "record"                      # the seal backfill on any governance table, and W9's held commitments
    if table == "trail_cursor" and method == "trails._ensure_cursor":
        return "record"                      # the cursor's one-time initialisation, bookkeeping
    if pair in (("triples", "turn", "tiered_store.add"),
                ("source_marks", "turn", "tiered_store.add")):      # UI-0 — the claim's marking, in its transaction
        return "claim path"
    if table in ("turn_levels", "records_raised"):       # UI-0 — what a view is bound by: the turns' and the records'
        return "record"
    if host.startswith("route:"):
        return "confirmed act"
    return None


# ---------------------------------------------------------------------------
# drivers, derived
# ---------------------------------------------------------------------------

FRAMEWORK_PATHS = {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}


def write_routes(app) -> list[tuple[str, str]]:
    """(method, path) for every non-GET route on the app's own router."""
    out = []
    for route in app.routes:
        for m in sorted(getattr(route, "methods", None) or ()):
            if m in ("GET", "HEAD", "OPTIONS") or route.path in FRAMEWORK_PATHS:
                continue
            out.append((m, route.path))
    return sorted(set(out))


# Routes that need the network cannot be driven with a fixture; named, with
# the reason, pinned by the test that prints them.
ROUTE_EXEMPTIONS: dict[tuple[str, str], str] = {
    ("POST", "/kb/seed/conceptnet"): "needs the network (ConceptNet)",
    ("POST", "/kb/seed/wikidata"):   "needs the network (Wikidata SPARQL)",
    ("POST", "/search/execute"):     "needs the network (SearXNG)",
    ("POST", "/search/engine"):      "needs the network (SearXNG)",
    ("POST", "/kb/outside/find"):    "needs the network (Wikidata)",
    ("POST", "/kb/outside/statements"): "needs the network (Wikidata)",
}


def fixture_payloads(fx) -> dict[tuple[str, str], dict]:
    """A confirmed payload per write route, over the recall fixture (rev3,
    rev4 and a third claim; twelve sealed records). `query` carries query
    parameters; `json` the body."""
    return {
        ("POST", "/chat"):                       {"json": {"message": "what does the isolation step require?"}},
        ("POST", "/kairos/cycle"):               {"query": "force_snapshot=false"},
        # UI-0 — a marked statement, so the marks' one writer is driven on a route.
        # CM-6 — and from a page, so the one writer of where a claim came from is driven too.
        ("POST", "/kb/assert/confirm"):          {"json": {"sentence": "The dose was 600mg.", "confirmed": True,
                                                           "classification": "OFFICIAL", "reliability": "B2",
                                                           "page": {"address": "https://example.org/dose", "name": "The dose"}}},
        # CM-6 — as a table gives it, a look nobody holds: refused by name, nothing written. The freeze's own driver
        # puts one there first: PREPARED, below.
        ("POST", "/kb/outside/keep"):            {"json": {"look": "none", "keep": [0], "confirmed": True}},
        ("POST", "/kb/assert/shape"):            {"json": {"sentence": "The dose was 600mg."}},
        ("POST", "/commit"):                     {"json": {"content": "a note to hold", "confirmed": True}},
        ("POST", "/kb/index/confirm"):           {"json": {"confirmed": True, "limit": 5}},
        ("POST", "/kb/trails/backfill/confirm"): {"query": "confirmed=true"},
        ("POST", "/outcome/confirm"):            {"json": {"event_type": "review", "decision": "approved",
                                                           "direction": "confirming", "magnitude": 0.05,
                                                           "references": {"belief_ids": [fx.rev3]},
                                                           "confirmed": True}},
        ("POST", "/governance/envelope/confirm"): {"json": {"version": "fz-fixture", "max_delta": 0.1,
                                                            "movable_classes": ["asserted"],
                                                            "reason": "FZ-2 fixture", "confirmed": True}},
        # CL-3 — a component act that needs no fitted artefact: everything taken out of force. One row.
        ("POST", "/governance/components/confirm"): {"json": {"version": "fz-out", "uninstall": True,
                                                              "reason": "FZ-2 fixture", "confirmed": True}},
        ("POST", "/kb/dedup/confirm"):           {"json": {"subject_a": "sample isolation", "relation_a": "requires",
                                                           "object_a": "centrifuge at 3000g for 10 minutes",
                                                           "subject_b": "sample isolation", "relation_b": "requires",
                                                           "object_b": "centrifuge at 3000g for 12 minutes",
                                                           "keep": "a", "confirmed": True}},
        ("POST", "/kb/seed/offline"):            {"query": "confirmed=true"},
        ("POST", "/model/override"):             {"json": {"model": "code", "lock": False}},
        ("DELETE", "/model/override"):           {},
        ("POST", "/search/confirm"):             {"json": {"query": "q", "confirmed": True}},
        # W16-B31 — the token's exchange takes a form, not JSON, and the token in it (the rig's, read when the
        # table is made); every driver sends `data` as it sends `json`.
        ("POST", "/console/session"):            {"data": {"token": __import__("os").environ.get("NEXUS_API_TOKEN", ""),
                                                           "next": "/"}},
        # W16 part 5b — as a table gives it, a key no block announced: refused by name, nothing written (S4
        # and S6 call the route with this). The freeze's own driver makes the confirmed act: PREPARED, below.
        ("POST", "/governance/revocations/confirm"): {"json": {"key_id": "0" * 64, "from_block": 0,
                                                               "reason": "FZ-2 fixture", "confirmed": True}},
    }


def _a_fact_looked_up(client, fx, headers: dict) -> dict:
    """CM-6 — a kept fact needs statements this process was itself sent, which only the network gives: a look with one is
    put where the routes that ask the network leave theirs."""
    import time
    from backend.kb import outside
    item = outside.Match("Q1", "universe", "")
    client.app.state.services.looks.put(outside.Look("fz-look", time.time(), "universe", (item,), item,
                                                     (outside.Statement("instance of", "world"),), None))
    return {"json": {"look": "fz-look", "keep": [0], "confirmed": True}}


def _a_confirmed_revocation(client, fx, headers: dict) -> dict:
    """W16 part 5b — a confirmed revocation needs a key the instance no longer signs with, which no fixture
    holds: the key the cycles' seals announced is taken away, as an operator replaces one, so the next use makes
    another, and the first is revoked from the end of its period (which withdraws no signature). Made when the
    route is driven, after the turns and the cycles."""
    from backend.memory import instance_key as ik
    first = client.get("/identity").json()["key_id"]
    path = client.app.state.services.instance_key_path      # the app's own: every rig that drives the routes has one
    path.unlink()
    ik._cache.pop(str(path.resolve()), None)
    until = next(k["until_block"] for k in client.get("/identity").json()["keys"] if k["key_id"] == first)
    return {"json": {"key_id": first, "from_block": until, "reason": "FZ-2 fixture", "confirmed": True}}


# A payload only the rig's state at that moment can give, made by the driver as it reaches the route.
PREPARED = {("POST", "/governance/revocations/confirm"): _a_confirmed_revocation,
            ("POST", "/kb/outside/keep"): _a_fact_looked_up}


def drive_routes(client, fx, headers: dict) -> dict:
    """Drive every derived write route once. Returns what was driven, what
    was exempt, and what had no fixture (an undriven route is a finding)."""
    payloads = fixture_payloads(fx)
    driven, exempt, undriven = [], [], []
    for method, path in write_routes(client.app):
        key = (method, path)
        if key in ROUTE_EXEMPTIONS:
            exempt.append((key, ROUTE_EXEMPTIONS[key]))
            continue
        spec = payloads.get(key)
        if spec is None:
            undriven.append(key)
            continue
        if key in PREPARED:
            spec = PREPARED[key](client, fx, headers)
        url = path + (("?" + spec["query"]) if spec.get("query") else "")
        r = client.request(method, url, json=spec.get("json"), data=spec.get("data"), headers=headers)
        driven.append((key, r.status_code))
    return {"driven": driven, "exempt": exempt, "undriven": undriven}


_STORE_MODULES = ("backend.kb.tiered_store", "backend.memory.lineage", "backend.kb.recalibration",
                  "backend.memory.graph_store", "backend.kb.trails", "backend.memory.chain",
                  "backend.memory.neocortex", "backend.kb.semantic_index", "backend.kb.work_units",
                  "backend.server", "backend.store")                      # W3b: the interface package


def _imports(tree: ast.Module) -> set[str]:
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    return mods


def _options(tree: ast.Module) -> set[str]:
    return {a.value for n in ast.walk(tree) if isinstance(n, ast.Call)
            and getattr(n.func, "attr", "") == "add_argument"
            for a in n.args if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.startswith("--")}


def store_scripts() -> list[dict]:
    """Every tracked script that imports a store module, by AST, with its
    dry mode (an opt-in `--confirm`/`--write` whose absence is dry) and its
    store-path option, when it has them."""
    out = []
    for p in tracked("scripts/*.py"):
        p = Path(p)
        if p.suffix != ".py":
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        if not any(m in _STORE_MODULES for m in _imports(tree)):
            continue
        opts = _options(tree)
        dry = sorted(o for o in opts if o in ("--confirm", "--write") or "dry" in o)
        path_opt = next((o for o in ("--kb", "--db", "--store") if o in opts), None)
        out.append({"name": p.stem, "path": p, "dry_mode": dry, "path_option": path_opt,
                    "options": sorted(opts)})
    return out


def drive_scripts(kb_path: Path, extra_env: dict | None = None) -> dict:
    """Run every store-importing script that HAS a dry mode and a store-path
    option, in that mode, against `kb_path`, in this process (so the trace
    sees it). The rest are named exemptions with the reason."""
    driven, exempt = [], []
    for s in store_scripts():
        if not s["dry_mode"]:
            exempt.append((s["name"], "no dry mode (a probe or harness: reads, or writes only its own scratch store)"))
            continue
        if not s["path_option"]:
            exempt.append((s["name"], "dry mode but no store-path option to point at the rig"))
            continue
        argv = [str(s["path"]), s["path_option"], str(kb_path)]
        # A dry run must not leave a file in the repository: the scripts
        # write their reports relative to the working directory (and to
        # `--report` where they take one), so both point at a scratch dir.
        scratch = Path(tempfile.mkdtemp(prefix="fz_script_"))
        if "--report" in s["options"]:
            argv += ["--report", str(scratch / f"{s['name']}.json")]
        old_argv, old_env, old_cwd = sys.argv, dict(os.environ), os.getcwd()
        try:
            sys.argv = argv
            os.environ.update(extra_env or {})
            os.chdir(scratch)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                try:
                    runpy.run_path(str(s["path"]), run_name="__main__")
                    rc = 0
                except SystemExit as e:
                    rc = int(e.code or 0) if isinstance(e.code, int) or e.code is None else 1
            driven.append((s["name"], rc))
        except Exception as e:                     # a script that cannot run here is declared, not hidden
            driven.append((s["name"], f"error:{type(e).__name__}"))
        finally:
            sys.argv = old_argv
            os.chdir(old_cwd)
            os.environ.clear(); os.environ.update(old_env)
    return {"driven": driven, "exempt": exempt}


def plant_counters(svc, pairs=None) -> int:
    """Edges used nine times over four episodes, which the gate admits (UF-3;
    crossings, planted in the operator's store's shape, until then)."""
    pairs = pairs or [("interval training", "vo2 max"), ("interval training", "resting heart rate"),
                      ("caffeine", "endurance"), ("sleep", "recovery"), ("creatine", "strength")]
    for s, o in pairs:
        svc.hippocampus.ingest_triple(s, "co_activated", o, weight=0.6)
        e = svc.hippocampus.get_edge(s, o)
        e.uses, e.episodes = 9, 4
    return len(pairs)


def drive_turns_and_cycles(client, headers: dict, *, turns: int = 60, every: int = 10,
                           questions=None) -> list:
    questions = questions or ["what does interval training improve?", "and what does it reduce?",
                              "so is it good for recovery?", "does caffeine improve endurance?"]
    promoted = []
    for t in range(turns):
        r = client.post("/chat", json={"message": questions[t % len(questions)]}, headers=headers)
        assert r.status_code == 200, r.text
        if every and (t + 1) % every == 0:
            res = client.post("/kairos/cycle?force_snapshot=false", headers=headers).json()
            promoted.append(res.get("edges_promoted"))
    return promoted


def drive_boundary_turns(client, headers: dict) -> list[dict]:
    """W6 — a unit named, closed and reopened on turns: the boundary act and
    its ledger row are written on a turn, after its record, and the guards
    that read the database see them only if a turn makes them."""
    out = []
    for boundary in (None, "close", "reopen"):
        body = {"message": "what does interval training improve?", "work_unit": "fz-unit",
                "accountable": "fz-tester", "actor_id": "fz-tester"}
        if boundary:
            body["decision_boundary"] = boundary
        r = client.post("/chat", json=body, headers=headers)
        assert r.status_code == 200, r.text
        out.append(done_frames(r.text)[-1])
    return out


def drive_marked_turn(client, headers: dict, about: str) -> dict:
    """UI-0 — a turn that declares its marking: the claims read out of its answer take it, and the guards that read
    the database see that write only if a turn makes it. The records that were shown such a claim are raised with it. One
    was, by a turn of 1.4.0's that asked `about` it: as it ships a turn is shown none that nobody confirmed (CM-2)."""
    from tests import _as_of
    with _as_of.held("1.4.0"):
        assert client.post("/chat", json={"message": about}, headers=headers).status_code == 200
    r = client.post("/chat", json={"message": "what does interval training improve?", "classification": "OFFICIAL"},
                    headers=headers)
    assert r.status_code == 200, r.text
    return done_frames(r.text)[-1]


def done_frames(resp_text: str) -> list[dict]:
    return [json.loads(f.split("data: ", 1)[1]) for f in resp_text.split("\n\n") if f.startswith("event: done")]


__all__ = ["WriteTrace", "LEARNING_PAIRS", "ROUTE_EXEMPTIONS", "classify", "host_of", "method_of",
           "frame_tag", "chain_of",
           "write_routes", "fixture_payloads", "drive_routes", "store_scripts", "drive_scripts",
           "plant_counters", "drive_turns_and_cycles", "drive_boundary_turns", "drive_marked_turn", "done_frames",
           "REPO"]
