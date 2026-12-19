"""The CL gate (19 December): the store's driver path, as every test found it.

The operator's Windows gate on 0e20e81 failed 39 tests that pass alone (tests/test_w3b_secrets.py U6 to U8c,
tests/test_w3b_store_interface.py I-a). Each imports the store inside its body and asks it to reach psycopg, and
the 39 are exactly the tests that fail when the store's driver flag reads off: measured on Linux, the flag forced
off fails these 39 and no other test of the sixteen files that reach the Postgres path, and an unimportable driver
module fails a fortieth (B2), which passed there. Run alone they passed, so the process they ran in held something
an earlier step had left, or decided something at its start that it would not decide again. conftest now holds
that path (`DRIVER_PATH_MODULES`): around every test, around every module, between modules, at the session's end,
and once at the start, where the driver's first import is decided for the whole session.

G   A change a test, a fixture wider than one test, collection, or a session fixture leaves on the path is put
    back and named, and a later test that reaches the driver still reaches it. Planted in a child session, each by
    a form conftest's check does not spell out: the URL check rebound at collection, the store's connect rebound by
    plain assignment, a module fixture turning the flag off and rebinding the target's URL check (named as itself,
    never as a failed first import), a submodule replaced in sys.modules, a session fixture turning the flag off
    (the operator's state). The consequence: U6's shape, after each, passes.
G2  A change made at collection in a module whose tests never run (its fixture skips them) is still named, by the
    next test that runs; G3, by the session's end when no test runs after it.
H   A driver whose first import fails and whose second succeeds stops the session by name before any test runs.
H2  One that fails twice and imports only later is named at the end of the first test that sees it.
H3  A `psycopg` that imports but has no `psycopg.errors` (a stray directory) is no driver, and stops nothing.
H4  Nor does one that never loads, though each failed import leaves `psycopg.errors` behind. H, H2 and H4 fail
    psycopg's own import where a held or missing libpq does, at its libpq wrapper, after `psycopg.errors` loaded.
N   Not a change: a module imported for the first time, and a monkeypatch undone, pass clean.
"""
from __future__ import annotations

import os
import sys
import textwrap
from pathlib import Path

import pytest

from tests import _proc

ROOT = Path(__file__).resolve().parent.parent
pytest.importorskip("psycopg", reason="the driver path exists only where psycopg is installed")

# The operator's U6 shape, the consequence: an option libpq refuses at connect, never a parse error NEXUS catches.
URL = "postgresql://u@127.0.0.1:1/db?sslmode=ZQv9&connect_timeout=3"


def reaches_the_driver(name: str, also: str = "") -> str:
    return textwrap.dedent(f"""\
        def {name}():
            import psycopg
            import pytest
            from backend.store import BackendUnavailable, StoreTarget, connect, url_unreadable_reason
            url = {URL!r}
            assert url_unreadable_reason(url) is None
            with pytest.raises(Exception) as raised:
                connect(StoreTarget.postgres(url))
            assert isinstance(raised.value, psycopg.Error) and not isinstance(raised.value, BackendUnavailable), \\
                f"the store did not reach the driver: {{type(raised.value).__name__}}: {{raised.value}}"
        """) + textwrap.indent(textwrap.dedent(also), "    ")


REACHES_THE_DRIVER = reaches_the_driver("test_z_a_postgres_target_still_reaches_the_driver")
COLLECTION_PLANT = textwrap.dedent("""\
    import backend.store as store

    store.url_unreadable_reason = lambda url: "planted at collection"
    """)


def _child(tmp_path: Path, files: dict, *, first: tuple = (), env: "dict | None" = None) -> "tuple[int, str, str]":
    """The child's exit, its output, and its summary line (the last line of stdout)."""
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    proc = _proc.run(
        [sys.executable, "-m", "pytest", *[str(tmp_path / name) for name in sorted(files)], *first,
         "-p", "tests.conftest", "-q", "-p", "no:cacheprovider", "--basetemp", str(tmp_path / "bt"), "-rE"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
        env=env)
    lines = proc.stdout.strip().splitlines()
    return proc.returncode, proc.stdout + proc.stderr, lines[-1] if lines else ""


def _plugin(tmp_path: Path, name: str, text: str) -> dict:
    """A plugin the child loads before conftest (so before the store's first import), and the env that finds it."""
    plugin = tmp_path / "plugins"
    plugin.mkdir(exist_ok=True)
    (plugin / f"{name}.py").write_text(textwrap.dedent(text), encoding="utf-8")
    return {**os.environ, "PYTHONPATH": os.pathsep.join([str(plugin), str(ROOT)])}


def test_g_a_leak_is_put_back_and_named_and_the_driver_is_still_reached(tmp_path):
    code, out, tail = _child(tmp_path, {
        "test_0_collection.py": COLLECTION_PLANT + "\n\ndef test_0_collected():\n    pass\n",
        "test_a_rebinds.py": textwrap.dedent("""\
            import backend.store as store

            def test_a_rebinds_the_stores_connect():
                def refusing(target, **kw):
                    raise store.BackendUnavailable("planted: no driver")
                store.connect = refusing
            """) + "\n\n" + reaches_the_driver("test_a2_the_next_test_still_reaches_the_driver"),
        "test_b_module_fixture.py": textwrap.dedent("""\
            import pytest
            import backend.store as store
            import backend.store.target as target

            @pytest.fixture(scope="module")
            def never_undone():
                store.POSTGRES_DRIVER_AVAILABLE = False
                target.url_unreadable_reason = lambda url: "planted"
                yield

            def test_b_uses_it(never_undone):
                pass
            """),
        "test_c_replaces.py": textwrap.dedent("""\
            import sys, types

            def test_c_replaces_the_base_module():
                sys.modules["backend.store.base"] = types.ModuleType("backend.store.base")
            """),
        "test_m_session.py": textwrap.dedent("""\
            import pytest
            import backend.store as store

            @pytest.fixture(scope="session")
            def the_flag_off_for_good():
                store.POSTGRES_DRIVER_AVAILABLE = False
                yield

            def test_m_uses_it(the_flag_off_for_good):
                pass
            """),
        "test_z_reaches.py": reaches_the_driver("test_z_a_postgres_target_still_reaches_the_driver", """\
            import backend.store.target as target
            from backend.store.base import POSTGRES_DRIVER_AVAILABLE
            assert target.url_unreadable_reason(url) is None and POSTGRES_DRIVER_AVAILABLE is True
            """),
    })
    print(f"G child session: {tail}")
    assert "7 passed, 5 errors" in tail, out[-6000:]
    for named in (
            "something between the session's start and test_0_collection (collection, or a fixture wider than a "
            "module) left the store's driver path changed: ['backend.store.url_unreadable_reason: ",
            "::test_a_rebinds_the_stores_connect left the store's driver path changed: ['backend.store.connect: ",
            "test_b_module_fixture (a fixture wider than one test) left the store's driver path changed: "
            "['backend.store.POSTGRES_DRIVER_AVAILABLE: True -> False', 'backend.store.target.url_unreadable_reason: ",
            "::test_c_replaces_the_base_module left the store's driver path changed: "
            "[\"sys.modules['backend.store.base'] replaced by another module object\"]",
            "something between the end of test_c_replaces and test_m_session (collection, or a fixture wider than a "
            "module) left the store's driver path changed: ['backend.store.POSTGRES_DRIVER_AVAILABLE: True -> False']"):
        assert named in out, f"not named: {named}\n{out[-6000:]}"
    assert "since the session started (its first import of psycopg failed)" not in out, \
        f"a fixture's flag was named as a failed first import:\n{out[-6000:]}"


SKIPPED_AFTER_COLLECTION = COLLECTION_PLANT + textwrap.dedent("""\
    import pytest

    @pytest.fixture(scope="module", autouse=True)
    def nothing_here_runs():
        pytest.skip("planted: every test of this module skips in a module fixture")

    def test_k_never_runs():
        pass
    """)


def test_g2_a_leak_before_a_module_whose_tests_never_run_is_named_by_the_next_test(tmp_path):
    code, out, tail = _child(tmp_path, {"test_k_skipped.py": SKIPPED_AFTER_COLLECTION,
                                        "test_z_reaches.py": REACHES_THE_DRIVER})
    print(f"G2 child session: {tail}")
    assert code != 0 and "1 passed, 1 skipped, 1 error" in tail, out[-4000:]
    assert "something between the session's start and test_k_skipped (collection, or a fixture wider than a " \
           "module) left the store's driver path changed: ['backend.store.url_unreadable_reason: " in out, out[-4000:]


def test_g3_and_by_the_sessions_end_when_no_test_runs_after_it(tmp_path):
    code, out, tail = _child(tmp_path, {"test_k_skipped.py": SKIPPED_AFTER_COLLECTION})
    print(f"G3 child session: {tail}")
    assert code != 0 and "1 skipped, 1 error" in tail, out[-4000:]
    assert "something between the session's start and test_k_skipped" in out \
        and "(Named at the session's end: no test ran after it.)" in out, out[-4000:]


# Where psycopg's own import fails on a machine like the operator's: at its libpq wrapper (every install; it fails
# before `psycopg.errors` loads), or at its compiled speedups (binary and c installs; `psycopg.errors` has loaded by
# then, and the failed import leaves it behind without the package).
STAGES = {"wrapper": ("psycopg_c.pq", "psycopg_binary.pq", "psycopg.pq.pq_ctypes"),
          "speedups": ("psycopg_c._psycopg", "psycopg_binary._psycopg")}


def _driver_fails(stage: str, times: "int | None") -> str:
    """psycopg's own import, failing at `stage` for its first `times` imports (None: every one)."""
    if stage == "speedups":
        import psycopg.pq
        if psycopg.pq.__impl__ == "python":
            pytest.skip("psycopg here has no compiled speedups, so a failure there has nowhere to happen")
    return f"""\
        import sys
        from importlib.machinery import PathFinder

        REFUSED = {STAGES[stage]!r}

        class _Plant:
            left, failing = {times!r}, False

            def find_spec(self, name, path=None, target=None):
                if name in REFUSED and _Plant.failing:
                    raise ImportError("planted: DLL load failed while importing " + name)
                if name != "psycopg":
                    return None
                spec, finder = PathFinder.find_spec(name, path), self
                real = spec.loader

                class _Counted:
                    def create_module(self, spec):
                        return real.create_module(spec)

                    def exec_module(self, module):
                        _Plant.failing = True
                        try:
                            real.exec_module(module)
                        finally:
                            _Plant.failing = False
                            if _Plant.left is not None:
                                _Plant.left -= 1
                                if _Plant.left == 0:
                                    sys.meta_path.remove(finder)

                spec.loader = _Counted()
                return spec

        sys.meta_path.insert(0, _Plant())
        """


@pytest.mark.parametrize("stage", sorted(STAGES))
def test_h_a_driver_whose_first_import_fails_stops_the_session_by_name(tmp_path, stage):
    env = _plugin(tmp_path, "first_driver_import_fails", _driver_fails(stage, 1))
    code, out, tail = _child(tmp_path, {"test_z_reaches.py": REACHES_THE_DRIVER},
                             first=("-p", "first_driver_import_fails"), env=env)
    print(f"H child session ({stage}): exit {code}; {tail}")
    assert code != 0 and "passed" not in out and "failed" not in out, out[-4000:]
    assert "psycopg is installed and imports now, but it did not import when backend.store.base was imported" in out \
        and "Nothing ran." in out, out[-4000:]


@pytest.mark.parametrize("stage", sorted(STAGES))
def test_h2_a_driver_that_fails_twice_and_imports_later_is_named_where_it_is_first_seen(tmp_path, stage):
    env = _plugin(tmp_path, "driver_import_fails_twice", _driver_fails(stage, 2))
    code, out, tail = _child(tmp_path, {"test_z_reaches.py": REACHES_THE_DRIVER},
                             first=("-p", "driver_import_fails_twice"), env=env)
    print(f"H2 child session ({stage}): exit {code}; {tail}")
    assert code != 0 and "1 failed, 1 error" in tail, out[-4000:]
    assert "The store has had no Postgres driver since the session started (its first import of psycopg failed), " \
           "and psycopg is imported in this process now" in out, out[-4000:]


@pytest.mark.parametrize("stage", sorted(STAGES))
def test_h4_a_driver_that_never_loads_stops_nothing_and_its_leftovers_are_not_a_driver(tmp_path, stage):
    env = _plugin(tmp_path, "driver_never_loads", _driver_fails(stage, None))
    code, out, tail = _child(tmp_path, {"test_runs.py": textwrap.dedent(f"""\
            import sys
            import pytest

            def test_the_session_runs_without_a_driver():
                import backend.store as store
                assert store.POSTGRES_DRIVER_AVAILABLE is False
                assert ("psycopg.errors" in sys.modules) is {stage == "speedups"!r}, "the leftover, as the stage leaves it"
                with pytest.raises(ImportError, match="planted: DLL load failed"):
                    import psycopg  # noqa: F401
            """)}, first=("-p", "driver_never_loads"), env=env)
    print(f"H4 child session ({stage}): exit {code}; {tail}")
    assert code == 0 and "1 passed" in tail and "error" not in tail, out[-4000:]


def test_h3_a_psycopg_without_its_errors_module_is_no_driver_and_stops_nothing(tmp_path):
    empty = tmp_path / "not_a_driver"
    empty.mkdir()
    env = _plugin(tmp_path, "stray_psycopg_directory", f"""\
        import sys
        from importlib.machinery import ModuleSpec

        class _Stray:
            def find_spec(self, name, path=None, target=None):
                if name != "psycopg":
                    return None
                spec = ModuleSpec("psycopg", None, is_package=True)
                spec.submodule_search_locations = [{str(empty)!r}]
                return spec

        sys.meta_path.insert(0, _Stray())
        """)
    code, out, tail = _child(tmp_path, {"test_runs.py": textwrap.dedent("""\
            def test_the_session_runs():
                import backend.store as store
                assert store.POSTGRES_DRIVER_AVAILABLE is False
            """)}, first=("-p", "stray_psycopg_directory"), env=env)
    print(f"H3 child session: exit {code}; {tail}")
    assert code == 0 and "1 passed" in tail and "error" not in tail, out[-4000:]


def test_n_a_first_import_and_an_undone_monkeypatch_are_not_changes(tmp_path):
    code, out, tail = _child(tmp_path, {
        "test_a_undone.py": textwrap.dedent("""\
            import sys
            import backend.store as store

            def test_a_flag_off_and_restored(monkeypatch):
                monkeypatch.setattr(store, "POSTGRES_DRIVER_AVAILABLE", False)
                monkeypatch.setitem(sys.modules, "psycopg", None)

            def test_b_a_first_import():
                assert "psycopg.crdb" not in sys.modules, "not a first import"
                import psycopg.crdb  # noqa: F401
            """),
        "test_z_reaches.py": REACHES_THE_DRIVER,
    })
    print(f"N child session: {tail}")
    assert code == 0 and "3 passed" in tail and "error" not in tail, out[-4000:]
