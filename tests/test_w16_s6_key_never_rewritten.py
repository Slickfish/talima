"""W16 sentinel S6 (Amendment 12): the instance key is never rewritten.

WHAT IS HELD
    S6   A key file, made once by the identity module itself (`backend/memory/instance_key.py`) beside a store, passes
         through every path that reads it: the console's startup (its lifespan), every route of `app.routes` called
         once with the legacy bearer on the advice-recall fixture (S4's calls; `/` and `/memory` answer its client,
         which is beyond loopback, the token's form since W16-B31, and read no key either way), every MCP tool the
         server lists (each
         given arguments here; a tool with none fails), and the identity module's own loaders and signers. After them
         the file's sha256, its key_id, its modification time and its file number (inode) are each unchanged, and no
         other file under the data root holds the key's seed. W16's ACL step is passed through wherever it runs on
         those paths (startup, a loader), and has something to do there: each fixture key is widened once made (mode
         0644 on POSIX; on Windows it has its folder's list, as made) and the module's kept copy dropped, so the
         passes read it as a new process reads a key that exists. The population of passes is printed; zero fails.
    S6b  After the passes each key is its owner's alone: on POSIX by its mode, and everywhere by the identity
         module's own word (`access_state`). It was marked `xfail(strict=True, raises=AssertionError)` on the base,
         where nothing restricted a key that existed (run/specs/W16.md E20); part 5a built the step and removed
         the mark.
    The guard (AST): no tracked Python file outside `tests/` but the identity module opens the key file for writing:
         `open` or `Path.open` with a mode that writes, `os.open` with a flag that writes, `write_text`,
         `write_bytes`, `touch`, `unlink`, `rename`, `replace`, `os.remove`, `os.unlink`, `os.replace`,
         `os.rename`, `os.link`, `shutil.copy*` and `shutil.move` into it, when the target names the key (a name or
         attribute of `key_path`, `key_file` or `instance_key`, or a string holding `instance_key`) or a name assigned
         from one (one level of aliasing, in its scope). The identity module is exempt; the population is printed
         and zero fails.
    Witnesses: four planted writes at run time (other bytes; the same bytes written again in place; the same bytes
         put in its place, its time kept; the seed copied beside it), and eleven planted sources, each a write the
         guard's source does not spell, with five it must pass (four reads, and a local `key_path` bound to another
         file). A route that refuses the bearer fails the run (a refused route never reached the key), and so does
         an MCP tool given no arguments here; each has its witness.
WHAT IS NOT HELD
    A write through a name that does not say it is the key (the identity module's own writes name it `path`, so
    the reading sees none there), through a path built in another function and returned, or through more than one
    alias: the run's half holds those on every path it reaches. A path the
    routes, the tools and startup never reach (`start.py`'s launch, a script run by hand: the guard reads them). On
    Windows, what the access list is: S6b takes the module's word there, and `tests/test_w16_key_access.py` reads
    the list back from the file at the operator's gate.
"""
from __future__ import annotations

import ast
import asyncio
import hashlib
import json
import os
import re
import stat
import sys

import pytest

from tests._tracked import REPO, tracked

IDENTITY_MODULE = "backend/memory/instance_key.py"
KEY_NAMES = re.compile(r"key_?path|key_?file|instance_?key", re.I)
WRITE_MODE = re.compile(r"[wax+]")
WRITE_FLAGS = {"O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND"}
WRITE_METHODS = {"write_text", "write_bytes", "touch", "unlink", "rename", "replace"}
DESTINATION_CALLS = {("os", "replace"), ("os", "rename"), ("os", "link"), ("os", "symlink"), ("shutil", "copy"),
                     ("shutil", "copy2"), ("shutil", "copyfile"), ("shutil", "move")}
REMOVE_CALLS = {("os", "remove"), ("os", "unlink")}


# --- the guard ----------------------------------------------------------------------------------------------------

def _names_in(node) -> set:
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
    return out


def _names_the_key(node, bound: dict) -> bool:
    """Whether an expression names the key file: an attribute or a string that says so, or a name that does. A name
    bound in its scope is judged by what it was bound to (`bound`: name -> whether any binding named the key), so a
    local `key_path` that is some other file is not the key; a name with no binding there (a parameter, a global) is
    judged by its spelling."""
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            if n.id in bound:
                if bound[n.id]:
                    return True
            elif KEY_NAMES.search(n.id):
                return True
        elif isinstance(n, ast.Attribute) and KEY_NAMES.search(n.attr):
            return True
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and "instance_key" in n.value.lower():
            return True
    return False


def _dotted(func) -> "tuple | None":
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return func.value.id, func.attr
    return None


def _mode_writes(call, position: int) -> bool:
    mode = call.args[position] if len(call.args) > position else next(
        (k.value for k in call.keywords if k.arg == "mode"), None)
    return isinstance(mode, ast.Constant) and isinstance(mode.value, str) and bool(WRITE_MODE.search(mode.value))


def _write_targets(call) -> list:
    """The expressions a call writes, removes or replaces, if it is a call that does."""
    func = call.func
    dotted = _dotted(func)
    if isinstance(func, ast.Name) and func.id == "open" and call.args and _mode_writes(call, 1):
        return [call.args[0]]
    if dotted == ("os", "open") and len(call.args) >= 2 and _names_in(call.args[1]) & WRITE_FLAGS:
        return [call.args[0]]
    if dotted in DESTINATION_CALLS and len(call.args) >= 2:
        return [call.args[1]] + ([call.args[0]] if dotted in {("os", "replace"), ("os", "rename"), ("shutil", "move")}
                                 else [])
    if dotted in REMOVE_CALLS and call.args:
        return [call.args[0]]
    if isinstance(func, ast.Attribute) and func.attr in WRITE_METHODS:
        return [func.value]
    if isinstance(func, ast.Attribute) and func.attr == "open" and _mode_writes(call, 0):
        return [func.value]
    return []


def key_writes(source: str) -> list:
    """(line, the call as written) for every write to the key file in a Python source."""
    tree = ast.parse(source)
    found = []
    scopes = [tree] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for scope in scopes:
        bound: dict = {}
        statements = sorted((n for n in ast.walk(scope) if isinstance(n, (ast.Assign, ast.AnnAssign, ast.withitem))),
                            key=lambda n: (getattr(n, "lineno", 0) or getattr(n.context_expr, "lineno", 0)))
        for node in statements:
            if isinstance(node, ast.withitem):
                if isinstance(node.optional_vars, ast.Name):
                    name = node.optional_vars.id
                    bound[name] = bound.get(name, False) or _names_the_key(node.context_expr, bound)
            elif node.value is not None:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names_key = _names_the_key(node.value, bound)
                for t in targets:
                    if isinstance(t, ast.Name):
                        bound[t.id] = bound.get(t.id, False) or names_key
        for node in ast.walk(scope):
            if isinstance(node, ast.Call) and any(_names_the_key(t, bound) for t in _write_targets(node)):
                found.append((node.lineno, ast.unparse(node)[:120]))
    return sorted(set(found))


def product_sources() -> list:
    """Every tracked Python file but the tests'."""
    return [p for p in tracked("*.py") if not p.relative_to(REPO).as_posix().startswith("tests/")]


def guard_failures(sources: dict) -> list:
    """{path: source} -> every write to the key file outside the identity module."""
    print(f"\nS6 population: {len(sources)} tracked Python file(s) outside tests/")
    if not sources:
        return ["a population of zero fails"]
    return [f"{path}:{line}: {call}" for path, src in sorted(sources.items()) if path != IDENTITY_MODULE
            for line, call in key_writes(src)]


def test_s6_nothing_but_the_identity_module_writes_the_key():
    sources = {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in product_sources()}
    assert IDENTITY_MODULE in sources
    assert guard_failures(sources) == []


PLANTED_WRITES = [
    "from pathlib import Path\ndef f(services):\n    Path(services.instance_key_path).write_text('{}', encoding='utf-8')\n",
    "def f(svc):\n    kp = svc.instance_key_path\n    with open(kp, 'w', encoding='utf-8') as fh:\n        fh.write('x')\n",
    "import os\ndef f(root, _ik):\n    os.open(root / _ik.KEY_FILE, os.O_RDWR | os.O_TRUNC)\n",
    "import shutil\ndef f(backup, data):\n    shutil.copyfile(backup, data / 'instance_key.json')\n",
    "import os\ndef f(scratch, key_path):\n    os.replace(scratch, key_path)\n",
    "def f(key_file):\n    key_file.unlink()\n",
    "def f(DEFAULT_KEY_PATH):\n    open(DEFAULT_KEY_PATH, mode='a', encoding='utf-8')\n",
    "from pathlib import Path\ndef f(cfg, instance_key):\n    p = Path(cfg.root) / instance_key.KEY_FILE\n    p.open('wb')\n",
    "import shutil\ndef f(old_key_path, there):\n    shutil.move(old_key_path, there)\n",
    "import os\ndef f(services):\n    os.remove(services.instance_key_path)\n",
    "def f(svc):\n    key_path = svc.instance_key_path\n    key_path.write_text('x', encoding='utf-8')\n",
]
PLANTED_READS = [
    "def f(out):\n    key_path = out.with_suffix('.key.json')\n    key_path.write_text('an answer key, not ours', encoding='utf-8')\n",
    "def f(key_path):\n    return open(key_path, encoding='utf-8').read()\n",
    "def f(key_path):\n    return key_path.read_text(encoding='utf-8')\n",
    "import json\nfrom pathlib import Path\ndef f(p):\n    return json.loads(Path(p.instance_key_path).read_bytes())\n",
    "def f(log_path):\n    open(log_path, 'w', encoding='utf-8').write('a line')\n",
]


@pytest.mark.parametrize("source", PLANTED_WRITES, ids=[f"write-{i}" for i in range(len(PLANTED_WRITES))])
def test_s6_witness_a_planted_write_is_named(source):
    assert guard_failures({"backend/planted.py": source}), source


@pytest.mark.parametrize("source", PLANTED_READS, ids=[f"read-{i}" for i in range(len(PLANTED_READS))])
def test_s6_witness_a_read_is_not_a_write(source):
    assert guard_failures({"backend/planted.py": source}) == [], source


def test_s6_witness_the_identity_module_alone_is_exempt():
    source = PLANTED_WRITES[0]
    assert guard_failures({IDENTITY_MODULE: source}) == []
    assert guard_failures({"backend/memory/elsewhere.py": source}) != [], "the same write elsewhere is named"
    assert guard_failures({}) == ["a population of zero fails"]


# --- the run ------------------------------------------------------------------------------------------------------

class _Stub:
    async def stream_chat(self, model, messages, num_ctx=8192, **kw):
        yield "Sample isolation requires centrifuge at 3000g for 10 minutes."

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


def fingerprint(path) -> dict:
    from backend.memory import instance_key as ik
    data = path.read_bytes()
    st = path.stat()
    return {"sha256": hashlib.sha256(data).hexdigest(), "key_id": ik._read(path).key_id,
            "mtime_ns": st.st_mtime_ns, "file": st.st_ino}


def make_key(path):
    """A key file made by the identity module, as an instance makes its first one; its seed, for the leak check."""
    from backend.memory import instance_key as ik
    ik._cache.pop(str(path.resolve()), None)
    ik.load_or_create(path)
    return json.loads(path.read_text(encoding="utf-8"))["seed"]


def widen(path) -> None:
    """The key as a restore, or a folder shared with others, leaves one: readable by its group and by everyone
    (POSIX; on Windows a key made before part 5a has its folder's list already). Then the module's kept copy is
    dropped, so the next reader in this process reads the file, as a new process does."""
    from backend.memory import instance_key as ik
    if os.name == "posix":
        os.chmod(path, 0o644)
    ik._cache.pop(str(path.resolve()), None)


def owners_alone(path) -> list:
    """Why the key is not its owner's alone; [] when it is."""
    from backend.memory import instance_key as ik
    found = []
    if os.name == "posix" and stat.S_IMODE(path.stat().st_mode) & 0o077:
        found.append(f"its mode {stat.S_IMODE(path.stat().st_mode):o} leaves it to its group or to others")
    state = getattr(ik, "access_state", None)
    said = state(path).get("access") if state is not None else None
    if said not in ("owner_only", "restricted"):
        found.append(f"the identity module says {said!r} of its access")
    return found


def seed_copies(root, key, seed: str) -> list:
    """Files under `root`, the key aside, whose bytes hold the key's seed."""
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if p.is_file() and p != key and seed.encode("ascii") in p.read_bytes())


MCP_ORDER = ["nexus_status", "nexus_retrieve", "nexus_record", "nexus_record_action", "nexus_commit",
             "nexus_recall", "nexus_asof", "nexus_assert", "nexus_assert_confirm"]


def _mcp_args(name: str, done: dict) -> dict:
    return {
        "nexus_status": {},
        "nexus_retrieve": {"question": "what does sample isolation require?"},
        "nexus_record": {"retrieval_id": (done.get("nexus_retrieve") or {}).get("retrieval_id", ""),
                         "answer": "Sample isolation requires centrifuge at 3000g for 10 minutes.", "model": "s6"},
        "nexus_record_action": {"lineage_id": (done.get("nexus_record") or {}).get("lineage_id", ""),
                                "kind": "tool_call", "target": "s6", "request_hash": "0" * 64, "status": "ok"},
        "nexus_commit": {"content": "a note to hold", "confirmed": True},
        "nexus_recall": {"belief_id": 1},
        "nexus_asof": {"date": "2099-01-01T00:00:00+00:00"},
        "nexus_assert": {"sentence": "The dose was 600mg."},
        "nexus_assert_confirm": {"sentence": "The dose was 600mg.", "confirmed": True},
    }[name]


def through_mcp(root) -> list:
    """Every tool the MCP server lists, called once in MCP_ORDER; returns the tools called. A listed tool with no
    place in the order is a failure the caller names."""
    from backend.mcp.mcp_server import NexusRuntime, build_server
    rt = NexusRuntime.open(root=root)
    server = build_server(rt, with_lifespan=False)
    listed = [t.name for t in asyncio.run(server.list_tools())]
    unanswered = sorted(set(listed) - set(MCP_ORDER))
    done = {}
    for name in [n for n in MCP_ORDER if n in listed]:
        result = asyncio.run(server.call_tool(name, _mcp_args(name, done))).model_dump()
        done[name] = result.get("structured_content") or {}
    return [f"an MCP tool with no arguments here: {t}" for t in unanswered] + [f"mcp {n}" for n in done]


def through_the_module(path, chain) -> list:
    from backend.memory import instance_key as ik
    ik._cache.pop(str(path.resolve()), None)
    key = ik.load_or_create(path, chain=chain)
    ik.identity_document(key, chain)
    ik.signer_for(path, chain)(1, "0" * 64)
    ik.identity_source_for(path, chain)()
    return ["module load_or_create", "module identity_document", "module signer_for", "module identity_source_for"]


def s6_run(tmp, plant=None, access=None) -> "tuple[list, list]":
    """(failures, the passes made) for a key made in `tmp`'s store, through startup, every route, every MCP tool and
    the module; `plant(app, key)` may add a route that misbehaves. `access`, a list, is given why each key is not
    its owner's alone after the passes (S6b)."""
    from fastapi.testclient import TestClient
    from backend.server import create_app, create_services
    from tests.fixtures.advice_recall_fixture import build
    from tests.test_w16_s4_no_right_lost import calls_of, rights_of      # S4's calls, with S4's legacy bearer
    from backend.memory import instance_key as ik
    fx = build(tmp)
    key = fx.kb_path.parent / ik.KEY_FILE
    seed = make_key(key)
    widen(key)
    before = fingerprint(key)
    svc = create_services(kb_db_path=fx.kb_path, chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                          archive_db_path=fx.archive_path, snapshots_dir=tmp / "snap", provider=_Stub())
    assert svc.instance_key_path == key, (svc.instance_key_path, key)
    app = create_app(svc)
    if plant is not None:
        plant(app, key)
    passes = []
    with TestClient(app) as client:                      # the lifespan: the console's startup and shutdown
        client.headers.pop("Authorization", None)
        passes.append("startup")
        calls, _unvalued = calls_of(app, fx)
        rights = rights_of(client, calls)
        passes += [f"route {k}" for k in rights]
    refused = sorted(k for k, (r, _s) in rights.items() if r == "refused")
    passes += through_the_module(key, svc.archive_chain if hasattr(svc, "archive_chain") else None)
    mcp_root = tmp / "mcp"
    mcp_root.mkdir()
    mcp_key = mcp_root / ik.KEY_FILE
    mcp_seed = make_key(mcp_key)
    widen(mcp_key)
    mcp_before = fingerprint(mcp_key)
    mcp = through_mcp(mcp_root)
    failures = [f"route {k} refused the bearer: the key was not passed through it" for k in refused]
    failures += [m for m in mcp if not m.startswith("mcp ")]
    passes += [m for m in mcp if m.startswith("mcp ")]
    print(f"\nS6 population: {len(passes)} pass(es) through the key: startup, "
          f"{sum(p.startswith('route ') for p in passes)} route(s), {sum(p.startswith('mcp ') for p in passes)} MCP "
          f"tool(s), {sum(p.startswith('module ') for p in passes)} of the module's own")
    if not passes:
        failures.append("a population of zero fails")
    for label, path, was, root, its_seed in (("the console's", key, before, fx.kb_path.parent, seed),
                                             ("the MCP server's", mcp_key, mcp_before, mcp_root, mcp_seed)):
        now = fingerprint(path)
        failures += [f"{label} key: its {field} changed" for field in before if now[field] != was[field]]
        failures += [f"{label} seed is also in {c}" for c in seed_copies(root, path, its_seed)]
        if access is not None:
            access += [f"{label} key: {why}" for why in owners_alone(path)]
    return failures, passes


@pytest.fixture
def isolated(tmp_path):
    """A temporary root, S4's legacy bearer, and the process's environment put back whole afterwards: the MCP
    runtime's open sets MCP mode's learning default and its log paths in `os.environ`."""
    from tests.test_w16_s4_no_right_lost import TOKEN as S4_TOKEN
    saved = dict(os.environ)
    os.environ["NEXUS_API_TOKEN"] = S4_TOKEN
    os.environ["NEXUS_CALIBRATION_LOG"] = str(tmp_path / "cal.jsonl")
    try:
        yield tmp_path
    finally:
        os.environ.clear()
        os.environ.update(saved)


def test_s6_the_key_passes_through_every_path_unchanged(isolated):
    failures, passes = s6_run(isolated)
    assert passes and failures == [], failures


def test_s6b_each_key_is_its_owners_alone_after_the_passes(isolated):
    access = []
    failures, passes = s6_run(isolated, access=access)
    assert passes and failures == [], failures
    assert access == [], access


def test_s6b_witness_a_key_left_wide_and_a_module_that_says_nothing(tmp_path, monkeypatch):
    """`owners_alone` on a key no step has restricted names each thing it reads, so a pass of S6b is the step's."""
    from backend.memory import instance_key as ik
    key = tmp_path / ik.KEY_FILE
    make_key(key)
    widen(key)
    monkeypatch.setattr(ik, "access_state", lambda path: {"access": "failed"}, raising=False)
    found = owners_alone(key)
    assert "the identity module says 'failed' of its access" in found, found
    if os.name == "posix":
        assert "its mode 644 leaves it to its group or to others" in found, found
    monkeypatch.setattr(ik, "access_state", lambda path: {"access": "restricted"}, raising=False)
    assert owners_alone(key) == (["its mode 644 leaves it to its group or to others"] if os.name == "posix" else [])


def _planting(write):
    def plant(app, key):
        @app.post("/planted/rewrite")
        async def planted():
            write(key)
            return {}
        original = app.router.routes.pop()               # first, so the routes' pass meets it before the rest
        app.router.routes.insert(0, original)
    return plant


def test_s6_witness_other_bytes_written(isolated):
    failures, _ = s6_run(isolated, _planting(lambda key: key.write_text(key.read_text(encoding="utf-8") + " ",
                                                                        encoding="utf-8")))
    assert "the console's key: its sha256 changed" in failures, failures


def test_s6_witness_the_same_bytes_written_again_in_place(isolated):
    def rewrite(key):
        data = key.read_bytes()
        later = key.stat().st_mtime_ns + 10**9
        key.write_bytes(data)
        os.utime(key, ns=(later, later))                 # a write the clock may not see is moved past it, on purpose
    failures, _ = s6_run(isolated, _planting(rewrite))
    assert failures == ["the console's key: its mtime_ns changed"], failures


def test_s6_witness_the_same_bytes_put_in_its_place(isolated):
    def replace(key):
        st = key.stat()
        fresh = key.with_name("planted-key-copy")
        fresh.write_bytes(key.read_bytes())
        os.utime(fresh, ns=(st.st_atime_ns, st.st_mtime_ns))     # its time kept: only its file number tells
        os.replace(fresh, key)
    failures, _ = s6_run(isolated, _planting(replace))
    assert failures == ["the console's key: its file changed"], failures


def test_s6_witness_the_seed_copied_beside_the_key(isolated):
    failures, _ = s6_run(isolated, _planting(lambda key: (key.parent / "backup-of-the-key.txt").write_bytes(
        key.read_bytes())))
    assert any(f.startswith("the console's seed is also in backup-of-the-key.txt") for f in failures), failures


def test_s6_witness_a_route_that_refuses_the_bearer(isolated):
    """A route refused at the token never reached the key: the run names it rather than counting it as a pass."""
    def plant(app, key):
        @app.middleware("http")
        async def refuse(request, call_next):
            if request.url.path == "/identity":
                from fastapi.responses import JSONResponse
                return JSONResponse({"detail": "refused: planted for S6"}, status_code=401)
            return await call_next(request)
    failures, _ = s6_run(isolated, plant)
    assert failures == ["route GET /identity refused the bearer: the key was not passed through it"], failures


def test_s6_witness_an_mcp_tool_with_no_arguments_here(isolated, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "MCP_ORDER", MCP_ORDER[1:])
    failures, _ = s6_run(isolated)
    assert failures == ["an MCP tool with no arguments here: nexus_status"], failures
