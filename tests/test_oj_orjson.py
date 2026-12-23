"""Ruling 17 (20 December, accepted by the operator that day): orjson is imported where NEXUS runs, and never called.

The v1.2.0 dry run's audit refused four advisories in orjson 3.13.0, none fixed: two in `dumps` (a list's strings
overrunning the space kept for its numbers; nested arrays' closing brackets written past the buffer) and two in
`loads` (a released memoryview read; a key whose hash collides assigned to the wrong field). Measured on the built
image: chromadb requires orjson unconditionally and imports it whenever chromadb is imported (with orjson
uninstalled, `import chromadb` fails and `start.py --check` exits 4), so it is removed only by removing chromadb, or
by an unreviewed import shim, neither taken for v1.2.0; FastAPI imports it when it is installed; rdflib's
requirement is an extra nothing requests, and rdflib is never imported. The console and the MCP server import orjson
at start; the interceptor with injection off never does; and in none of them, nor in any test of the suite (traced),
is `loads` or `dumps` called, the guard's own check that it is on included (`orjson_live`, profiled). chromadb calls it
in its server, which NEXUS never starts, and in its HTTP client, which NEXUS never configures. The four are answered
on that (deploy/advisories_answered.json). conftest holds it for every test (`orjson_problems`), and these hold the
rest.

OJ1  The paths untrusted input enters, driven in one process: a console turn over HTTP, the MCP server's retrieve and
     record, and the interceptor with injection on, each given strings in nested arrays: orjson is called by none and
     bound only in its two importers, and the guard is on before and after (`orjson_live`). The test the four
     answers name. Companion: OJ1 in a child session with the guard off, its functions put back or replaced by a
     stand-in that records nothing, fails; a profiler on orjson's shipped functions counts no call in OJ1, its check
     that the guard is on included, and counts the one call a planted test makes, which the guard fails.
OJ2  No tracked NEXUS module imports orjson, in any spelling; chromadb's requirement on it is unconditional, which is
     why it stays. Witness: seven planted spellings, each named, four of which the rule's source never spells.
OJ3  The interceptor with injection off, the recorder the released binary is, never imports orjson: a fresh process,
     one exchange. Witness: the same process with chromadb imported first is named.
OJ4  The dry run's four, as PyPI records them, are accepted with their answers, and refused without any one of them
     or once a fixed version is published.
OJ5  conftest's guard, in a child session: a call through chromadb's error path, through FastAPI's ORJSONResponse,
     through the extension module, from a fixture wider than one test, and after the last test each fails, named
     with its caller; a module binding orjson three ways is named three times; a session that imports both importers
     and calls nothing passes. A module of any other distribution that binds orjson is named, whatever its metadata
     requires (the operator's ruling; langsmith up to 0.16.10 and langgraph-sdk up to 0.4.15 do, so a venv holding
     either fails until both are upgraded, to 0.16.11 and 0.4.16 or later). An xfail mark, strict or not, passing or
     not, added at run time or on the last test, makes none of the guard's failures an expected one.
OJ6  The parts of chromadb that import orjson, derived from its own record by OJ2's rule, are its server and its HTTP
     client, and each of the four answers says chromadb's server is never started and chromadb's HTTP client never
     configured. Witness: an importer in neither part, or beside chromadb, and an answer that leaves a part unsaid,
     each named.
OJ7  The answers, conftest's guard and this docstring say orjson is removed only by removing chromadb, or by an
     unreviewed import shim, neither taken for v1.2.0; no file the repository tracks says it cannot be, its two
     append-only records apart. Witness: four denials in other words, each named; the true sentence is none.
OJ8  v1.2.0's notes and the CHANGELOG's 1.2.0 say what the operator ruled, word for word as pinned here: orjson
     3.13.0 ships because chromadb requires it, imported and never called; the four answered, not fixed; the test
     that holds it; how it could be removed; the same for v1.1.0, with the one difference its requirers made; no
     separate advisory. Each answer's test and one of its ids are in the pin, and orjson is said nowhere else but the
     section the release writes. Witness: each of four negations, a stray mention three places, and an answer the
     pin does not name, fails the check. A tree that keeps no notes (the public snapshot) skips their half by name,
     as G5 does, and holds the CHANGELOG's.
"""
from __future__ import annotations

import ast
import asyncio
import importlib.metadata
import json
import os
import re
import sys
import textwrap
from pathlib import Path

import pytest

from tests import _proc
from tests._oj_exchange import NESTED, interceptor_exchange
from tests._tracked import tracked, tracked_backend, tracked_scripts

ROOT = Path(__file__).resolve().parent.parent
pytest.importorskip("orjson", reason="the guard holds orjson where it is installed")

TOKEN = "oj-token-not-a-secret"
LEARNING_KEYS = ("NEXUS_LEARNING", "NEXUS_LEARNING_FROZEN_SINCE", "NEXUS_MCP_OWNER",
                 "NEXUS_MCP_DATA_ROOT", "NEXUS_MCP_HANDLE_TIMEOUT")


class _Provider:
    """The answer, then an empty extraction."""

    def __init__(self):
        self.calls = 0

    async def stream_chat(self, model, messages, num_ctx=8192):
        self.calls += 1
        if self.calls % 2 == 1:
            for tok in "The QTc change at 600mg was 11.4ms.".split(" "):
                yield tok + " "
        else:
            yield "[]"

    async def get_embedding(self, text): return [0.0] * 768
    async def list_models(self): return []
    async def health(self): return True


def _console_turn(root: Path) -> int:
    from fastapi.testclient import TestClient
    from backend.server import create_app, create_services
    root.mkdir(parents=True, exist_ok=True)
    svc = create_services(kb_db_path=root / "kb.db", chroma_dir=root / "chroma", eval_log_path=root / "m.jsonl",
                          archive_db_path=root / "archive.db", snapshots_dir=root / "snap", provider=_Provider())
    client = TestClient(create_app(svc))
    asked = client.post("/chat", json={"message": f"what was the QTc change? {json.dumps(NESTED)}"})
    assert asked.status_code == 200 and "event: done" in asked.text, asked.text[-400:]
    for path in ("/health", "/cortex/stats", "/kb/stats", "/lineage/recent"):
        client.get(path)
    return asked.status_code


def _mcp_turn(root: Path) -> str:
    from backend.kb.granularity import Granularity
    from backend.mcp.mcp_server import NexusRuntime, build_server
    before = {k: os.environ.get(k) for k in LEARNING_KEYS}
    try:
        rt = NexusRuntime.open(root=root, owner="alice")
        rt.services.store.add(subject="qtc change at 600mg", relation="was", object="11.4ms", weight=0.8, tier=1,
                              granularity=Granularity.TOPIC, source="human_assertion")
        server = build_server(rt, with_lifespan=False)

        def call(name, **args):
            return asyncio.run(server.call_tool(name, args)).model_dump()["structured_content"]
        got = call("nexus_retrieve", question=f"what was the QTc change? {json.dumps(NESTED)}")
        return call("nexus_record", retrieval_id=got["retrieval_id"],
                    answer=f"It was 11.4ms. {json.dumps(NESTED)}")["lineage_id"]
    finally:
        for k, v in before.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


GUARD_ON = ["orjson.dumps", "orjson.loads", "orjson.orjson.dumps", "orjson.orjson.loads"]


def test_oj1_orjson_is_never_called_where_untrusted_input_enters(tmp_path, monkeypatch):
    from tests.conftest import ORJSON_IMPORTERS, orjson_calls, orjson_holders, orjson_live
    assert orjson_live() == GUARD_ON, "the guard is off: a call to orjson is not recorded, so none could be named"
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    driven = {"console": _console_turn(tmp_path / "console"), "mcp": _mcp_turn(tmp_path / "mcp"),
              "interceptor, injection on": interceptor_exchange(tmp_path / "intercept", inject=True)}
    bound, calls, still_on = orjson_holders(exempt=()), orjson_calls(), orjson_live()
    print(f"\nOJ1 ({sys.platform}) driven {driven}; orjson imported: {'orjson' in sys.modules}; bound as {bound}; "
          f"calls {calls}; the guard on after: {still_on == GUARD_ON}")
    assert still_on == GUARD_ON, "the guard is off: it went off while the paths were driven"
    assert driven["interceptor, injection on"] == 200
    assert orjson_calls() == [], "orjson was called on a path untrusted input enters"
    assert orjson_holders() == [], f"orjson is bound outside its two importers ({', '.join(ORJSON_IMPORTERS)})"


# M2 (the verifier's, 20 December): OJ1 read an empty list of calls, and a guard switched off records none, so OJ1
# passed with it off. Two ways to switch it off, each a plugin in a child session that runs OJ1 alone: the shipped
# functions put back, and a stand-in that carries `__wrapped__` as the guard's own do but records nothing.
GUARD_OFF = {
    "put back": """\
        import sys

        def pytest_configure(config):
            for module in (sys.modules["orjson"], sys.modules["orjson.orjson"]):
                for name in ("loads", "dumps"):
                    setattr(module, name, getattr(module, name).__wrapped__)
        """,
    "a stand-in that records nothing": """\
        import functools, sys

        def pytest_configure(config):
            for module in (sys.modules["orjson"], sys.modules["orjson.orjson"]):
                for name in ("loads", "dumps"):
                    shipped = getattr(module, name).__wrapped__
                    setattr(module, name, functools.wraps(shipped)(lambda *a, _s=shipped, **k: _s(*a, **k)))
        """,
}
OJ1 = "tests/test_oj_orjson.py::test_oj1_orjson_is_never_called_where_untrusted_input_enters"


@pytest.mark.parametrize("off", sorted(GUARD_OFF))
def test_oj1_companion_fails_with_the_guard_off(tmp_path, off):
    (tmp_path / "guard_off.py").write_text(textwrap.dedent(GUARD_OFF[off]), encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(tmp_path), env.get("PYTHONPATH", "")) if p)
    proc = _proc.run([sys.executable, "-m", "pytest", OJ1, "-p", "guard_off", "-q", "-p", "no:cacheprovider",
                      "--basetemp", str(tmp_path / "bt"), "-rf"], cwd=ROOT, capture_output=True, text=True,
                     encoding="utf-8", errors="replace", timeout=600, env=env)
    out = proc.stdout + proc.stderr
    print(f"\nOJ1 ({sys.platform}) with the guard off ({off}): exit {proc.returncode}; {_summary(out)}")
    assert proc.returncode != 0 and "1 failed" in _summary(out) and "the guard is off" in out, out[-3000:]


# Must-fix 2 of the delta check (20 December): `orjson_live` called the shipped functions and took their records
# back, eight real calls in OJ1 that the guard then failed nothing for. Counted here by a profiler that does not use
# the guard's recorder: each C call of a function orjson shipped, in every thread, in a child session that runs OJ1.
PROFILER = """\
    import os, sys, threading

    SHIPPED, COUNT = set(), [0]

    def _profile(frame, event, arg):
        if event == "c_call" and id(arg) in SHIPPED:
            COUNT[0] += 1

    def pytest_configure(config):
        for module in (sys.modules["orjson"], sys.modules["orjson.orjson"]):
            for name in ("loads", "dumps"):
                fn = getattr(module, name)
                SHIPPED.add(id(getattr(fn, "__wrapped__", fn)))
        threading.setprofile(_profile)
        sys.setprofile(_profile)

    def pytest_unconfigure(config):
        sys.setprofile(None)
        with open(os.environ["OJ_SHIPPED_CALLS"], "w", encoding="utf-8") as out:
            out.write(str(COUNT[0]))
    """
CALLS_ONE = {"test_one_call.py": """\
    def test_one_call_through_the_extension():
        import orjson.orjson
        orjson.orjson.loads(b"0")
    """}


def shipped_calls(tmp_path: Path, target: str, *, planted: bool = False) -> "tuple[int, int, str]":
    """A child session of `target` under the profiler: its exit, the shipped functions' C calls, its output.

    A `planted` target lies outside tests/, where pytest finds no conftest, so the session names it."""
    (tmp_path / "count_shipped.py").write_text(textwrap.dedent(PROFILER), encoding="utf-8")
    env = dict(os.environ, OJ_SHIPPED_CALLS=str(tmp_path / "calls.txt"))
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(tmp_path), env.get("PYTHONPATH", "")) if p)
    outside = ["-p", "tests.conftest"] if planted else []
    proc = _proc.run([sys.executable, "-m", "pytest", target, "-p", "count_shipped", *outside, "-q",
                      "-p", "no:cacheprovider", "--basetemp", str(tmp_path / "bt"), "-rfE"], cwd=ROOT,
                     capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, env=env)
    return proc.returncode, int((tmp_path / "calls.txt").read_text(encoding="utf-8")), proc.stdout + proc.stderr


def test_oj1_its_check_that_the_guard_is_on_calls_none_of_orjsons_functions(tmp_path):
    code, calls, out = shipped_calls(tmp_path, OJ1)
    print(f"\nOJ1 ({sys.platform}) under the profiler: exit {code}; {_summary(out)}; shipped functions called {calls}")
    assert code == 0 and calls == 0, out[-3000:]


def test_oj1_witness_the_profiler_counts_a_call_the_guard_fails(tmp_path):
    (tmp_path / "test_one_call.py").write_text(textwrap.dedent(CALLS_ONE["test_one_call.py"]), encoding="utf-8")
    code, calls, out = shipped_calls(tmp_path, str(tmp_path / "test_one_call.py"), planted=True)
    assert code != 0 and calls == 1 and "orjson.orjson.loads called from" in out, (code, calls, out[-3000:])


# ---------------------------------------------------------------- OJ2: no NEXUS module imports it; why it stays

def orjson_spellings(name: str, source: str) -> list:
    """Every place a module imports orjson: an import or from-import of it or a submodule, or any call given its name
    as an argument (importlib.import_module, __import__, an alias of either: anything)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [f"{name}:{node.lineno}: import {a.name}" for a in node.names if a.name.split(".")[0] == "orjson"]
        elif isinstance(node, ast.ImportFrom) and not node.level and (node.module or "").split(".")[0] == "orjson":
            found.append(f"{name}:{node.lineno}: from {node.module} import {', '.join(a.name for a in node.names)}")
        elif isinstance(node, ast.Call):
            given = [*node.args, *(k.value for k in node.keywords)]
            found += [f"{name}:{node.lineno}: a call given {a.value!r}" for a in given
                      if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.split(".")[0] == "orjson"]
    return found


def shipped_python() -> list:
    return [*tracked_backend(), *tracked_scripts(), ROOT / "start.py"]


def test_oj2_no_nexus_module_imports_orjson_and_chromadb_requires_it():
    from packaging.requirements import Requirement
    files = shipped_python()
    found = [s for p in files for s in orjson_spellings(p.relative_to(ROOT).as_posix(), p.read_text(encoding="utf-8"))]
    required = [Requirement(r) for r in importlib.metadata.requires("chromadb") or []]
    orjson_req = [r for r in required if r.name.lower() == "orjson"]
    named = [line for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
             if re.match(r"\s*orjson\b", line, re.I)]
    print(f"\nOJ2 ({sys.platform}) {len(files)} shipped modules, orjson imported in {found}; chromadb "
          f"{importlib.metadata.version('chromadb')} requires {[str(r) for r in orjson_req]}; requirements.txt "
          f"names it in {named}")
    assert len(files) > 100 and found == []
    assert orjson_req and all(r.marker is None for r in orjson_req), "chromadb's requirement is no longer mandatory"
    assert named == []


@pytest.mark.parametrize("source, spelled", [
    ("import orjson as fast\n", "import orjson"),
    ("from orjson import dumps as d\n", "from orjson import dumps"),
    ("import orjson.orjson\n", "import orjson.orjson"),
    ("import importlib\nimportlib.import_module('orjson')\n", "'orjson'"),
    ("from importlib import import_module as im\nnative = im('orjson.orjson')\n", "'orjson.orjson'"),
    ("import importlib\nm = importlib.import_module(name='orjson')\n", "'orjson'"),
    ("fast = __import__('orjson.orjson', fromlist=['loads'])\n", "'orjson.orjson'"),
])
def test_oj2_witness_each_spelling_of_an_import_is_named(source, spelled):
    found = orjson_spellings("planted.py", source)
    assert len(found) == 1 and spelled in found[0], found


# ---------------------------------------------------------------- OJ3: the interceptor never imports it

CHILD = textwrap.dedent("""\
    import json, sys
    from pathlib import Path
    {prelude}
    from tests._oj_exchange import interceptor_exchange
    status = interceptor_exchange(Path(sys.argv[1]), inject=False)
    print(json.dumps({{"status": status, "loaded": sorted(m for m in sys.modules if m.split(".")[0] == "orjson")}}))
    """)


def interceptor_loads(root: Path, prelude: str = "") -> dict:
    """One exchange through the interceptor, injection off, in a fresh process: its status and the orjson modules
    loaded. The process imports the interceptor and tests/_oj_exchange.py alone (no conftest, no test module)."""
    proc = _proc.run([sys.executable, "-c", CHILD.format(prelude=prelude), str(root)], cwd=ROOT,
                     capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_oj3_the_interceptor_with_injection_off_never_imports_orjson(tmp_path):
    seen = interceptor_loads(tmp_path / "off")
    print(f"\nOJ3 ({sys.platform}) {seen}")
    assert seen == {"status": 200, "loaded": []}


def test_oj3_witness_an_importer_loaded_first_is_named(tmp_path):
    seen = interceptor_loads(tmp_path / "planted", prelude="import chromadb")
    assert seen["status"] == 200 and "orjson" in seen["loaded"], seen


# ---------------------------------------------------------------- OJ4: the dry run's four, replayed

# PyPI's records for orjson 3.13.0, read 20 December: the id and its aliases; no fixed version for any.
DRY_RUN_FOUR = [("PYSEC-2026-4404", "CVE-2026-111186", "GHSA-gxwc-9pfr-x84p"),
                ("PYSEC-2026-4405", "CVE-2026-111189", "GHSA-xx49-6mph-j9xm"),
                ("PYSEC-2026-4403", "CVE-2026-111182", "GHSA-8w9h-qcf8-jg86"),
                ("PYSEC-2026-4406", "CVE-2026-120506", "GHSA-x24x-6cph-g679")]


def test_oj4_the_dry_runs_four_are_accepted_with_their_answers_and_refused_without():
    from tests.test_w16_release_audit import FIXTURE, answers, decide, dep, load_script, vuln
    script = load_script()
    recorded = json.loads(FIXTURE.read_text(encoding="utf-8"))
    audit = {"dependencies": [*recorded["dependencies"], dep("orjson", "3.13.0", *(vuln(*ids) for ids in DRY_RUN_FOUR))]}
    frozen = "".join(f"{d['name']}=={d['version']}\n" for d in audit["dependencies"])
    answered = [a for a in answers() if a["package"] in ("chromadb", "orjson")]       # that audit's; Pillow's came later
    code, said = decide(script, audit, frozen=frozen, answered=answered)
    print(f"\nOJ4 ({sys.platform}) with the answers: exit {code}; {said.splitlines()[-1]}")
    assert code == 0 and said.count("answered  orjson 3.13.0") == 4 and "no longer reported" not in said, said
    held = [a for a in answers() if a["package"] == "orjson"]
    assert len(held) == 4 and {a["held_by"] for a in held} == {
        "tests/test_oj_orjson.py::test_oj1_orjson_is_never_called_where_untrusted_input_enters"}
    for ids in DRY_RUN_FOUR:
        code, said = decide(script, audit, frozen=frozen, answered=[a for a in answers() if not set(ids) & set(a["ids"])])
        assert code == 1 and f"{ids[0]}" in said and "no answer" in said, said
    fixed = {"dependencies": [*recorded["dependencies"], dep("orjson", "3.13.0", vuln(*DRY_RUN_FOUR[0], fix=("3.13.1",)),
                                                            *(vuln(*ids) for ids in DRY_RUN_FOUR[1:]))]}
    code, said = decide(script, fixed, frozen=frozen, answered=answers())
    assert code == 1 and "3.13.1 is published now" in said, said


# ---------------------------------------------------------------- OJ5: conftest's guard, in a child session

PLANTED = {
    "test_a_chroma.py": """\
        import pytest

        def test_a_chromas_error_path():
            import httpx
            from chromadb.api.base_http_client import BaseHTTPClient
            resp = httpx.Response(404, text='{"error": "NotFoundError", "message": "planted"}',
                                  request=httpx.Request("GET", "http://127.0.0.1:9/api"))
            with pytest.raises(Exception):
                BaseHTTPClient._raise_chroma_error(resp)
        """,
    "test_b_fastapi.py": """\
        def test_b_an_orjson_response():
            from fastapi.responses import ORJSONResponse
            assert ORJSONResponse({"k": [[1, "x"], ["y"]]}).body == b'{"k":[[1,"x"],["y"]]}'
        """,
    "test_c_extension.py": """\
        def test_c_the_extension_module():
            import importlib
            assert importlib.import_module("orjson.orjson").loads(b"[[1]]") == [[1]]
        """,
    "test_d_wider.py": """\
        import pytest

        @pytest.fixture(scope="module")
        def wider():
            import importlib
            importlib.import_module("orjson").dumps({"a": [1]})
            yield

        def test_d_uses_the_wider_fixture(wider):
            pass

        def test_d2_after_it():
            pass
        """,
    "test_e_holder.py": """\
        def test_e_imports_a_module_that_binds_orjson():
            import planted_holder  # noqa: F401
        """,
    "planted_holder.py": """\
        import importlib
        from orjson import dumps as fast_dumps  # noqa: F401
        serializer = importlib.import_module("orjson")
        native = __import__("orjson.orjson", fromlist=["loads"])
        """,
    "test_z_last.py": """\
        import pytest

        @pytest.fixture(scope="module")
        def leaves_a_call():
            yield
            import orjson
            orjson.dumps([[["deep"]]])

        def test_z_the_last_test(leaves_a_call):
            pass
        """,
}
CLEAN = {"test_clean.py": """\
    def test_both_importers_imported_and_nothing_called():
        import chromadb, fastapi.responses, orjson  # noqa: F401
        from backend.server import create_app  # noqa: F401
    """}


# Three distributions for the child's path: one requires orjson in its metadata, with langsmith 0.16.10's marker (it
# and langgraph-sdk 0.4.14 did, where their next releases require meteorjson), one names it only under an extra, as
# rdflib does, and one does not name it. Each binds orjson at import.
DISTRIBUTIONS = {
    "requires_it": ('Requires-Dist: orjson>=3.9.14; platform_python_implementation != "PyPy"',
                    "from orjson import dumps, loads  # noqa: F401\nimport orjson as fast  # noqa: F401\n"),
    "extra_only": ('Requires-Dist: orjson; extra == "orjson"', "import orjson  # noqa: F401\n"),
    "names_none": ("Requires-Dist: httpx", "from orjson import loads as quick  # noqa: F401\n"),
}


def _site(tmp_path: Path) -> Path:
    site = tmp_path / "site"
    for name, (requires, source) in DISTRIBUTIONS.items():
        (site / name).mkdir(parents=True)
        (site / name / "__init__.py").write_text(source, encoding="utf-8")
        info = site / f"{name}-1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n{requires}\n",
                                       encoding="utf-8")
        (info / "top_level.txt").write_text(name + "\n", encoding="utf-8")
    return site


def _child(tmp_path: Path, files: dict, site: "Path | None" = None) -> "tuple[int, str]":
    for name, text in files.items():
        (tmp_path / name).write_text(textwrap.dedent(text), encoding="utf-8")
    tests = [str(tmp_path / n) for n in sorted(files) if n.startswith("test_")]
    env = dict(os.environ)
    if site is not None:
        env["PYTHONPATH"] = os.pathsep.join(p for p in (str(site), env.get("PYTHONPATH", "")) if p)
    proc = _proc.run([sys.executable, "-m", "pytest", *tests, "-p", "tests.conftest", "-q", "-p", "no:cacheprovider",
                      "--basetemp", str(tmp_path / "bt"), "-rE"], cwd=ROOT, capture_output=True, text=True,
                     encoding="utf-8", errors="replace", timeout=600, env=env)
    return proc.returncode, proc.stdout + proc.stderr


def _summary(out: str) -> str:
    return next((line for line in reversed(out.splitlines()) if re.search(r"\d+ (passed|failed|error)", line)), "")


def test_oj5_a_call_or_a_binding_fails_the_test_named_with_its_caller(tmp_path):
    code, out = _child(tmp_path, PLANTED)
    named = {
        "chromadb's error path": r"test_a_chromas_error_path: orjson was called.*\n.*made in it: orjson\.loads called "
                                 r"from api/base_http_client\.py:\d+ \(_raise_chroma_error\)",
        "FastAPI's ORJSONResponse": r"test_b_an_orjson_response: orjson was called.*\n.*made in it: orjson\.dumps "
                                    r"called from fastapi/responses\.py:\d+ \(render\)",
        "the extension module": r"test_c_the_extension_module: orjson was called.*\n.*made in it: orjson\.orjson\.loads",
        "a fixture wider than one test": r"test_d_uses_the_wider_fixture: orjson was called.*\n.*made before it began.*"
                                         r"orjson\.dumps called from \S*test_d_wider\.py:\d+ \(wider\)",
        "after the last test": r"the session's end: orjson was called.*\n.*made in it: orjson\.dumps called from "
                               r"\S*test_z_last\.py:\d+ \(leaves_a_call\)",
        **{f"a binding as {name}": rf"test_e_imports_a_module_that_binds_orjson: orjson was called(.*\n)+?.*bound as "
                                   rf"planted_holder\.{name}, in a module of neither" for name in
           ("fast_dumps", "serializer", "native")},
    }
    missing = [what for what, pattern in named.items() if not re.search(pattern, out)]
    print(f"\nOJ5 ({sys.platform}) planted: exit {code}; {_summary(out)}; not named: {missing}")
    assert code != 0 and missing == [], out[-6000:]
    assert "test_d2_after_it: orjson" not in out, "a call is named once, by the first test to end after it"


def test_oj5_a_session_that_imports_both_importers_and_calls_nothing_passes(tmp_path):
    code, out = _child(tmp_path, CLEAN)
    print(f"\nOJ5 ({sys.platform}) clean: exit {code}; {_summary(out)}")
    assert code == 0 and "orjson was called" not in out, out[-3000:]


DEPENDENCIES = {"test_f_dependencies.py": """\
    def test_f_three_dependencies():
        import requires_it, extra_only, names_none  # noqa: F401

    def test_f2_a_call_from_the_one_that_requires_it():
        import requires_it
        requires_it.dumps([[["x"]]])
    """}
REQUIRED_ONLY = {"test_g_required.py": """\
    def test_g_a_dependency_that_requires_orjson():
        import requires_it  # noqa: F401
    """}


def test_oj5_a_binding_in_any_other_distribution_is_named_whatever_its_metadata_requires(tmp_path):
    code, out = _child(tmp_path, DEPENDENCIES, site=_site(tmp_path))
    named = {
        **{f"a binding in {d} as {name}": rf"test_f_three_dependencies: orjson was called(.*\n)+?.*bound as {d}\.{name}, "
                                          rf"in a module of neither"
           for d, name in (("requires_it", "dumps"), ("requires_it", "loads"), ("requires_it", "fast"),
                           ("extra_only", "orjson"), ("names_none", "quick"))},
        "a call from the one that requires it": r"test_f2_a_call_from_the_one_that_requires_it: orjson was called.*\n"
                                                r".*made in it: orjson\.dumps called from \S*test_f_dependencies\.py",
    }
    missing = [what for what, pattern in named.items() if not re.search(pattern, out)]
    print(f"\nOJ5 ({sys.platform}) dependencies: exit {code}; {_summary(out)}; not named: {missing}")
    assert code != 0 and missing == [], out[-6000:]


def test_oj5_a_session_whose_dependency_requires_orjson_fails_by_its_binding(tmp_path):
    code, out = _child(tmp_path, REQUIRED_ONLY, site=_site(tmp_path))
    pattern = (r"test_g_a_dependency_that_requires_orjson: orjson was called(.*\n)+?.*bound as requires_it\.dumps, "
               r"in a module of neither")
    print(f"\nOJ5 ({sys.platform}) a dependency that requires it: exit {code}; {_summary(out)}")
    assert code != 0 and re.search(pattern, out), out[-3000:]


# M1 (the verifier's, 20 December): pytest's skipping plugin turns any exception raised in a phase of an xfail-marked
# test, a fixture's teardown included, into XFAIL, so a call in such a test, or after it when it is the last, passed.
XFAILED = {
    "test_h_marked.py": """\
        import pytest

        @pytest.mark.xfail(reason="planted: an expected failure")
        def test_h_an_xfail_that_calls_orjson():
            import orjson
            orjson.dumps(0)
            assert False

        @pytest.mark.xfail(strict=True, reason="planted: a strict expected failure")
        def test_h2_a_strict_xfail_that_calls_orjson():
            import orjson
            orjson.loads(b"0")
            assert False

        @pytest.mark.xfail(reason="planted: an expected failure that passes")
        def test_h3_an_xfail_that_passes_and_calls_orjson():
            import orjson
            orjson.dumps(1)

        @pytest.mark.xfail(raises=AssertionError, reason="planted: expected to raise the class the guard raises")
        def test_h4_an_xfail_of_the_guards_own_class_that_calls_orjson():
            import orjson
            orjson.dumps(2)
            assert False

        def test_h5_an_xfail_mark_added_while_it_runs(request):
            request.node.add_marker(pytest.mark.xfail(reason="planted: marked at run time"))
            import orjson
            orjson.loads(b"1")
            assert False
        """,
    "test_i_last.py": """\
        import pytest

        @pytest.fixture(scope="module")
        def leaves_a_call():
            yield
            import orjson
            orjson.dumps(3)

        @pytest.mark.xfail(reason="planted: the last test, expected to fail")
        def test_i_the_last_test_is_an_xfail(leaves_a_call):
            assert False
        """,
}


def test_oj5_an_xfail_mark_does_not_turn_the_guards_failure_into_xfail(tmp_path):
    code, out = _child(tmp_path, XFAILED)
    named = {
        **{name: rf"{name}: orjson was called.*\n.*made in it: orjson\.(dumps|loads) called from \S*test_h_marked\.py:\d+ "
                 rf"\({name}\)" for name in ("test_h_an_xfail_that_calls_orjson", "test_h2_a_strict_xfail_that_calls_orjson",
                                            "test_h3_an_xfail_that_passes_and_calls_orjson",
                                            "test_h4_an_xfail_of_the_guards_own_class_that_calls_orjson",
                                            "test_h5_an_xfail_mark_added_while_it_runs")},
        "after the last test, an xfail": r"the session's end: orjson was called.*\n.*made in it: orjson\.dumps called "
                                         r"from \S*test_i_last\.py:\d+ \(leaves_a_call\)",
    }
    missing = [what for what, pattern in named.items() if not re.search(pattern, out)]
    print(f"\nOJ5 ({sys.platform}) xfail-marked: exit {code}; {_summary(out)}; not named: {missing}")
    assert code != 0 and missing == [] and re.search(r"\b6 errors\b", _summary(out)), out[-6000:]


# ---------------------------------------------------------------- OJ6 (M3): each part of chromadb that calls it

# The parts of chromadb that import orjson, by module, and what keeps NEXUS off each: the four answers name both.
CHROMADB_PARTS = {
    "server": (("chromadb.server",), "never started"),
    "HTTP client": (("chromadb.api.fastapi", "chromadb.api.async_fastapi", "chromadb.api.base_http_client"),
                    "never configured"),
}


def chromadb_part(module: str) -> "str | None":
    return next((part for part, (prefixes, _said) in CHROMADB_PARTS.items()
                 if any(module == p or module.startswith(p + ".") for p in prefixes)), None)


def chromadb_orjson_importers() -> dict:
    """{module: spellings} for every module in chromadb's own record that imports orjson, by OJ2's rule."""
    found = {}
    for f in importlib.metadata.files("chromadb") or []:
        if f.suffix == ".py" and ".." not in f.parts:
            module = ".".join(f.with_suffix("").parts).removesuffix(".__init__")
            spelled = orjson_spellings(module, Path(f.locate()).read_text(encoding="utf-8"))
            if spelled:
                found[module] = spelled
    return found


def orjson_answers() -> list:
    answered = json.loads((ROOT / "deploy" / "advisories_answered.json").read_text(encoding="utf-8"))["answers"]
    return [a for a in answered if a["package"] == "orjson"]


def oj6_problems(importers: dict, answers: list) -> list:
    problems = [f"{m} imports orjson ({'; '.join(s)}), in neither chromadb's server nor its HTTP client"
                for m, s in sorted(importers.items()) if chromadb_part(m) is None]
    parts = sorted({chromadb_part(m) for m in importers} - {None})
    for a in answers:
        sentences = re.split(r"(?<=[.;])\s+", a["why"])
        problems += [f"{a['ids'][0]}: the answer does not say chromadb's {part} is {CHROMADB_PARTS[part][1]}"
                     for part in parts if not any(f"chromadb's {part}" in s and CHROMADB_PARTS[part][1] in s
                                                  for s in sentences)]
    return problems


def test_oj6_the_four_answers_name_each_part_of_chromadb_that_imports_orjson():
    importers, answers = chromadb_orjson_importers(), orjson_answers()
    problems = oj6_problems(importers, answers)
    print(f"\nOJ6 ({sys.platform}) chromadb {importlib.metadata.version('chromadb')} imports orjson in "
          f"{ {m: chromadb_part(m) for m in sorted(importers)} }; {len(answers)} answers")
    assert {chromadb_part(m) for m in importers} == set(CHROMADB_PARTS), "non-vacuity: both parts import it"
    assert len(answers) == 4 and problems == [], "\n".join(problems)


SAID = "chromadb's server is never started; chromadb's HTTP client is never configured."
OJ6_PLANTS = [
    ("an importer in neither part", {"chromadb.segment.impl.planted": ["x:1: import orjson"]}, SAID,
     "chromadb.segment.impl.planted imports orjson"),
    ("an importer in a package beside chromadb", {"chromadb_rust_bindings.planted": ["x:1: a call given 'orjson'"]},
     SAID, "chromadb_rust_bindings.planted imports orjson"),
    ("the answer as it was, the HTTP client alone", {"chromadb.server.fastapi": ["x"], "chromadb.api.fastapi": ["x"]},
     "chromadb calls it only in its HTTP client, which NEXUS's client uses only if the operator sets chromadb's own "
     "CHROMA_API_IMPL setting; chromadb's HTTP client is never configured.", "chromadb's server is never started"),
    ("another server never started", {"chromadb.server.fastapi": ["x"], "chromadb.api.fastapi": ["x"]},
     "The MCP server is never started by chromadb; chromadb's HTTP client is never configured.",
     "chromadb's server is never started"),
    ("the part named, apart from what keeps NEXUS off it", {"chromadb.server.fastapi": ["x"]},
     "chromadb's server parses request bodies with it. It is never started.", "chromadb's server is never started"),
]


@pytest.mark.parametrize("what, importers, why, named", OJ6_PLANTS, ids=[p[0] for p in OJ6_PLANTS])
def test_oj6_witness_each_unanswered_part_is_named(what, importers, why, named):
    problems = oj6_problems(importers, [{"ids": ["PLANTED-1"], "why": why}])
    with pytest.raises(AssertionError) as refused:
        assert problems == [], "\n".join(problems)
    assert named in str(refused.value), (what, problems)


# ---------------------------------------------------------------- OJ7 (M4): how orjson can be taken out

# "orjson cannot be taken out" was false. The current text that holds the answers says what is true, and nothing the
# repository tracks says otherwise, its two append-only records (the rulings and the run's log) apart.
REMOVABLE = "removed only by removing chromadb, or by an unreviewed import shim, neither taken for v1.2.0"
DENIALS = (
    re.compile(r"\b(?:cannot|can ?not|can't|could ?not|couldn't|never|impossible to|no way to)\b(?:\W+\w+){0,4}?\W+"
               r"(?:tak(?:e|en|ing)\b(?:\W+\w+){0,2}?\W+out|remov\w*|uninstall\w*|drop\w*)\b", re.I),
    re.compile(r"\b(?:tak(?:e|en|ing)\b(?:\W+\w+){0,2}?\W+out|remov\w*|uninstall\w*|drop\w*)\b(?:\W+\w+){0,4}?\W+"
               r"(?:impossible|not possible|cannot|can't)\b", re.I),
)
APPEND_ONLY = ("RULINGS_TAKEN_BY_THE_RUN.md", "RUN_LOG.md")


def prose(text: str) -> str:
    """A file's words: each line less its indent and comment marks, joined, whitespace collapsed."""
    return re.sub(r"\s+", " ", " ".join(line.strip().lstrip("#").strip() for line in text.splitlines()))


def denials(name: str, text: str) -> list:
    sentences = re.split(r"(?<=[.;:!?])\s+", prose(text))
    return [f"{name}: {s[:160]}" for s in sentences if "orjson" in s.lower() and any(d.search(s) for d in DENIALS)]


def test_oj7_orjson_is_said_to_be_removable_as_it_is_and_never_said_not_to_be():
    holders = {**{f"{a['ids'][0]}'s answer": a["why"] for a in orjson_answers()},
               "conftest's guard": (ROOT / "tests" / "conftest.py").read_text(encoding="utf-8"), "this module": __doc__}
    files = [p for p in tracked("*.md", "*.py", "*.json", "*.yml", "*.yaml", "*.txt", "*.ps1", "*.sh", "*.html")
             if p.relative_to(ROOT).as_posix() not in APPEND_ONLY and p != Path(__file__).resolve()]
    denied = denials("this module's docstring", __doc__) + [
        d for p in files for d in denials(p.relative_to(ROOT).as_posix(), p.read_text(encoding="utf-8", errors="replace"))]
    unsaid = [who for who, text in holders.items() if REMOVABLE not in prose(text)]
    print(f"\nOJ7 ({sys.platform}) {len(files)} tracked files read; denials {denied}; not said in {unsaid}")
    assert len(files) > 500 and unsaid == [] and denied == [], (unsaid, denied)


@pytest.mark.parametrize("planted", [
    "orjson can never really be uninstalled.",
    "There is no way to take orjson out of the image.",
    "Taking orjson out is impossible while chromadb stays.",
    "# The image's orjson\n# couldn't be dropped: chromadb needs it.",
])
def test_oj7_witness_a_denial_in_other_words_is_named(planted):
    assert denials("planted.md", planted), planted


def test_oj7_witness_the_true_sentence_is_no_denial():
    assert denials("planted.md", f"orjson is {REMOVABLE}. chromadb never calls orjson's dumps.") == []


# ---------------------------------------------------------------- OJ8: the release notes say it plainly

NOTES = ROOT / "run" / "releases" / "v1.2.0.md"
CHANGELOG = ROOT / "CHANGELOG.md"
# The one line of v1.2.0's generated section that says orjson, as that release wrote it from docs/SECURITY_MAPPING.md.
# The page has moved on since (Ruling 23), and the notes of a release that is out have not.
GENERATED_PINNED = (
    "- **Patch applications: Eight advisories ship answered, not fixed** (declared). Eight advisories ship answered and "
    "not fixed, because no fixed version exists: four in chromadb, all in Chroma's HTTP server, which NEXUS never "
    "starts, and four in orjson, all in its `loads` and `dumps`, which chromadb and FastAPI import and nothing NEXUS "
    "runs calls."
)

# Word for word, as the operator ruled it and as v1.1.0 was (the delta check's must-fix 1): a substring check passed
# each fact negated (must-fix 3), so the text is pinned whole. Wrapping is free; every word and mark is not.
NOTES_PINNED = (
    "**orjson 3.13.0, imported and never called.** The image and the desktop bundles carry orjson 3.13.0 because "
    "chromadb requires it. It is imported where NEXUS runs (chromadb and FastAPI import it at the console's and the "
    "MCP server's start) and never called: no path NEXUS runs calls its `loads` or `dumps`, and chromadb calls them "
    "only in its server, which NEXUS never starts, and in its HTTP client, which NEXUS never configures. Its four "
    "advisories (CVE-2026-111186, CVE-2026-111189, CVE-2026-111182 and CVE-2026-120506) have no fixed release and are "
    "answered, not fixed (`deploy/advisories_answered.json`). The test that holds the answer is "
    "`tests/test_oj_orjson.py::test_oj1_orjson_is_never_called_where_untrusted_input_enters`, beside a guard that "
    "fails any test in which orjson's `loads` or `dumps` is called, and the first test to end after a module other "
    "than chromadb's or FastAPI's binds orjson or either function to a name. orjson is removed only by removing "
    "chromadb, or by an unreviewed import shim, neither taken for v1.2.0.",
    "The same applies to v1.1.0, which carries the same orjson 3.13.0, imported and never called, with one "
    "difference: when v1.1.0 was built, on 6 December, langsmith and langgraph-sdk required orjson too, so removing "
    "chromadb would not have removed it. langsmith calls it only when it traces, which NEXUS neither turns on nor "
    "documents, and langgraph-sdk only in its client for a LangGraph server, which NEXUS never makes; v1.1.0's code, "
    "driven with releases of both that require orjson over the console, the MCP server and the interceptor, called it "
    "nowhere. No separate advisory is published.",
)
CHANGELOG_PINNED = (
    "- **orjson's four advisories are answered, not fixed.** The image and the desktop bundles carry orjson 3.13.0 "
    "because chromadb requires it; it has four advisories and no fixed release, all in its `loads` and `dumps`. "
    "chromadb and FastAPI import it where NEXUS runs, and nothing NEXUS runs calls either function: chromadb calls them "
    "only in its server, which NEXUS never starts, and in its HTTP client, which NEXUS never configures. Measured on "
    "the built image over the console, the MCP server and the interceptor, and held by `tests/test_oj_orjson.py` and a "
    "guard that fails any test in which orjson's `loads` or `dumps` is called. The release's audit accepts the four "
    "with these answers (`deploy/advisories_answered.json`), and refuses them again if a fixed release is published. "
    "orjson is removed only by removing chromadb, or by an unreviewed import shim, neither taken for v1.2.0. The same "
    "applies to v1.1.0, with one difference: when v1.1.0 was built, langsmith and langgraph-sdk required orjson too, so "
    "removing chromadb would not have removed orjson from it; langsmith calls orjson only when it traces, and "
    "langgraph-sdk only in its client for a LangGraph server, neither of which NEXUS uses, and v1.1.0 driven over the "
    "same three paths called it nowhere. No separate advisory is published."
)


def under(heading: str, held: list) -> list:
    """The blocks after `heading`, up to the next heading of its level or above."""
    at = held.index(heading)
    level = heading.split(" ")[0]
    end = next((i for i in range(at + 1, len(held)) if held[i].startswith("#")
                and len(held[i].split(" ")[0]) <= len(level)), len(held))
    return held[at + 1:end]


NO_NOTES = "this tree keeps no release notes (the public snapshot): the release workflow writes them (G5)"


def held_notes() -> "str | None":
    """v1.2.0's notes, or None where the tree keeps none: the public snapshot has no `run/`, and its CHANGELOG
    carries the paragraph (found when public/v7 was first built: OJ8 raised FileNotFoundError there)."""
    return NOTES.read_text(encoding="utf-8") if tracked("run/releases/v1.2.0.md") else None


def oj8_assert(notes: "str | None", changelog: str, answers: list) -> None:
    """v1.2.0's notes (None: a tree that keeps none) and the CHANGELOG's 1.2.0 hold the pinned text once each, and say
    orjson nowhere else but the one line of the section that release wrote from docs/SECURITY_MAPPING.md, pinned too;
    each answer's test and one of its ids are pinned."""
    held, logged = ([] if notes is None else blocks(notes)), under("## 1.2.0", blocks(changelog))
    problems = [f"the notes hold {held.count(p)} of the pinned paragraph {p[:60]!r}" for p in NOTES_PINNED
                if notes is not None and held.count(p) != 1]
    problems += [f"the CHANGELOG's 1.2.0 holds {logged.count(CHANGELOG_PINNED)} of the pinned bullet"] * (
        logged.count(CHANGELOG_PINNED) != 1)
    problems += [f"the notes say orjson outside the pin and the generated section: {b[:100]!r}" for b in held
                 if "orjson" in b.lower() and b not in (*NOTES_PINNED, GENERATED_PINNED)]
    problems += [f"the CHANGELOG's 1.2.0 says orjson outside the pinned bullet: {b[:100]!r}" for b in logged
                 if "orjson" in b.lower() and b != CHANGELOG_PINNED]
    problems += [f"the pin names {a['ids'][0]} by none of its ids" for a in answers
                 if not any(i in NOTES_PINNED[0] for i in a["ids"])]
    problems += [f"the pin does not name {a['ids'][0]}'s test, {a['held_by']}" for a in answers
                 if a["held_by"] not in NOTES_PINNED[0]]
    assert len(answers) == 4 and problems == [], "\n".join(problems) or f"{len(answers)} answers"


def test_oj8_the_notes_and_the_changelog_say_what_the_operator_ruled_word_for_word():
    notes = held_notes()
    if notes is None:
        pytest.skip(NO_NOTES)
    oj8_assert(notes, CHANGELOG.read_text(encoding="utf-8"), orjson_answers())
    print(f"\nOJ8 ({sys.platform}) {len(NOTES_PINNED)} paragraphs of the notes and the CHANGELOG's bullet held word for "
          f"word; orjson said nowhere else but the generated section")


def test_oj8_the_changelog_says_it_word_for_word_in_every_tree():
    oj8_assert(None, CHANGELOG.read_text(encoding="utf-8"), orjson_answers())


@pytest.mark.parametrize("field, planted", [("held_by", "tests/test_oj_orjson.py::test_oj9_another_test"),
                                            ("ids", ["CVE-2026-000001"])])
def test_oj8_witness_an_answer_the_pin_does_not_name_fails_the_check(field, planted):
    answers = orjson_answers()
    answers[2] = {**answers[2], field: planted}
    with pytest.raises(AssertionError):
        oj8_assert(held_notes(), CHANGELOG.read_text(encoding="utf-8"), answers)


def blocks(text: str) -> list:
    """A Markdown file's blocks, each with its whitespace collapsed: a heading is one line, a list item runs from its
    `- ` to the next item, heading or blank line, and any other paragraph ends at a blank line."""
    out, now = [], []
    for line in text.splitlines():
        if not line.strip() or line.startswith(("- ", "#")):
            out += [" ".join(now)] if now else []
            now = []
            if line.startswith("#"):
                out.append(line.strip())
                continue
        now += [line.strip()] if line.strip() else []
    return [re.sub(r"\s+", " ", b) for b in out + ([" ".join(now)] if now else [])]


def reflowed(text: str, true: str, planted: str) -> str:
    """`text` as its blocks, with the one occurrence of `true` replaced by `planted`."""
    flat = "\n\n".join(blocks(text))
    assert flat.count(true) == 1, (true, flat.count(true))
    return flat.replace(true, planted)


# The delta check's four negations, each of which the substring check passed, and the same in the CHANGELOG.
NEGATED = [
    ("notes", "The same applies to v1.1.0, which carries the same orjson",
     "The same does not apply to v1.1.0, which carries a different orjson"),
    ("notes", "because chromadb requires it", "not because chromadb requires it"),
    ("notes", "separate advisory is published.", "separate advisory is published yet; one follows."),
    ("notes", "imported and never called.", "imported and not never called: the console calls it."),
    ("changelog", "The same applies to v1.1.0", "The same does not apply to v1.1.0"),
]
# orjson said somewhere the pin does not reach: before the generated section, inside it, and in the CHANGELOG's 1.2.0.
STRAYS = [
    ("notes", "**Security hardening.**", "orjson is called by the console's turn when a message carries JSON.\n\n"
                                         "**Security hardening.**"),
    ("notes", "- **Patch applications: The SBOM's reach**", "- **Patch applications: orjson is called** (declared). "
                                                          "The console calls orjson's loads on every turn.\n"
                                                          "- **Patch applications: The SBOM's reach**"),
    ("changelog", "- **A version's second dry run.**", "- orjson is called by the console's turn.\n"
                                                      "- **A version's second dry run.**"),
]


@pytest.mark.parametrize("where, true, planted", NEGATED + STRAYS)
def test_oj8_witness_a_fact_negated_or_orjson_said_elsewhere_fails_the_check(where, true, planted):
    texts = {"notes": held_notes(), "changelog": CHANGELOG.read_text(encoding="utf-8")}
    if texts[where] is None:
        pytest.skip(NO_NOTES)
    texts[where] = reflowed(texts[where], true, planted)
    with pytest.raises(AssertionError):
        oj8_assert(texts["notes"], texts["changelog"], orjson_answers())
