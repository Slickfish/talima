"""W16 sentinel S5 (Amendment 12): containers still bind.

WHAT IS HELD
    S5   Every server the tracked compose files ship (a service that runs the NEXUS image's own command: its image is
         the NEXUS image or it builds `deploy/Dockerfile`, and it overrides neither `command` nor `entrypoint`) has its
         resolved environment fed through the bind check, `start.resolve_bind` (the one place the bind is decided),
         with the image's `--port`: the image's ENV (`deploy/Dockerfile`) under the service's `environment`, compose's
         `${NAME:-default}` read as its default and `${NAME}` as unset. Each must start, at the host its profile names:
         compose's `0.0.0.0` in token mode inside the container among them. This part passes on the base, unmarked
         (the operator's ruling of 27 November): it is what keeps the refusal from breaking Docker users. On a host, a
         loopback bind starts in token mode (`127.0.0.1`, `::1`, `localhost`) and any bind starts in proxy mode. The
         population is printed; zero fails.
    The refusal, W16's bind rule ("No TLS of its own": NEXUS refuses a non-loopback bind unless proxy mode is on):
         on a host, in token mode, a non-loopback bind (`0.0.0.0`, `::`, a LAN address) is refused by `BindError`,
         its message stating the rule; and the operator's witness, a planted profile the bind check refuses (a
         shipped token-mode server's compose environment without the image's, so a host process given what compose
         gives it). Marked `xfail(strict=True, raises=AssertionError)` on the base by the operator's ruling of 27
         November, until the rule (W16 part 3b), whose commit removed the marks.
    Witnesses, unmarked: a planted bind check that refuses every non-loopback bind is named on each shipped profile
         that binds `0.0.0.0`, and on none of the others (the first part catches a refusal that breaks Docker users);
         a check that rebinds `0.0.0.0` to loopback is named (a container it leaves unreachable); a service that
         overrides the command is no server; a population of zero.
    The marks' guard (the ruling's condition, over every tracked `tests/test_w16_s*.py`): every xfail mark is
         `strict=True` and `raises=AssertionError` and its reason names the commit that removes it, a reason named by
         a constant being read in the file that holds it and only when that file binds the name once; a mark not
         called (bare, or handed to `pytest.param`) and an imperative `xfail()` are named too. Planted marks of each
         kind are named, and pytest itself, run on planted tests under the ruling's mark, fails an import error and a
         missing fixture and counts only the failed assertion as expected.
WHAT IS NOT HELD
    That docker compose starts the service, or that a container's port is published only where the operator means
    it (the deploy smoke's, and the operator's). A bind decided anywhere but `start.resolve_bind`: W16's rule goes
    there, and a rule written elsewhere is not seen here. A reason changed at run time by means the source does not
    show (`exec`, `setattr` on the module); a skip mark (S7's `sqlite_only` is one, declared there).
"""
from __future__ import annotations

import ast
import os
import re
import shlex
import sys
from contextlib import contextmanager

import pytest

from tests._tracked import REPO, tracked

DOCKERFILE = REPO / "deploy" / "Dockerfile"
NEXUS_IMAGE = "ghcr.io/slickfish/talima"


def image_env() -> dict:
    """The image's ENV, from `deploy/Dockerfile` (continuations joined; `KEY=VALUE` pairs, or the old `KEY VALUE`)."""
    text = re.sub(r"\\\r?\n", " ", DOCKERFILE.read_text(encoding="utf-8"))
    env = {}
    for line in text.splitlines():
        if not line.strip().upper().startswith("ENV "):
            continue
        words = shlex.split(line.strip()[4:])
        if words and "=" not in words[0]:
            env[words[0]] = " ".join(words[1:])
            continue
        env.update(w.split("=", 1) for w in words if "=" in w)
    return env


def image_port() -> int:
    """The port the image's own command passes (`--port`)."""
    cmd = re.search(r"^CMD\s+(\[.*\])", DOCKERFILE.read_text(encoding="utf-8"), re.M)
    words = __import__("json").loads(cmd.group(1))
    return int(words[words.index("--port") + 1])


def resolved(value) -> "str | None":
    """A compose value: `${NAME:-default}` and `${NAME-default}` as their default, `${NAME}` and `$NAME` as unset."""
    if value is None:
        return None
    text = str(value).replace("$$", "\0")
    text = re.sub(r"\$\{[A-Za-z_][A-Za-z0-9_]*:?-([^}]*)\}", lambda m: m.group(1), text)
    text = re.sub(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}|\$[A-Za-z_][A-Za-z0-9_]*", "", text)
    return text.replace("\0", "$")


def compose_env(service: dict) -> dict:
    env = service.get("environment") or {}
    if isinstance(env, list):
        env = dict(item.split("=", 1) if "=" in item else (item, None) for item in env)
    return {k: resolved(v) for k, v in env.items() if resolved(v) is not None}


def is_server(service: dict) -> bool:
    image = resolved(service.get("image")) or ""
    builds = "Dockerfile" in str((service.get("build") or {}).get("dockerfile", "")) if isinstance(
        service.get("build"), dict) else bool(service.get("build"))
    return (image.startswith(NEXUS_IMAGE) or builds) and "command" not in service and "entrypoint" not in service


def servers(files) -> list:
    """[(file, service, its resolved environment)] for every server the compose files ship."""
    import yaml
    found = []
    for path in files:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for name, service in (data.get("services") or {}).items():
            if isinstance(service, dict) and is_server(service):
                label = path.relative_to(REPO).as_posix() if path.is_relative_to(REPO) else path.name
                found.append((label, name, {**image_env(), **compose_env(service)}))
    return found


def compose_files() -> list:
    return tracked("*compose*.yml", "*compose*.yaml")


@contextmanager
def environment(env: dict):
    """The process's environment replaced by `env` alone, and put back whole after."""
    saved = dict(os.environ)
    os.environ.clear()
    os.environ.update(env)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def bind(env: dict, port: "int | None" = None):
    """(host, port) from the bind check under `env`, or the BindError it raised."""
    import start
    with environment(env):
        try:
            return start.resolve_bind(port)
        except start.BindError as e:
            return e


def profile_failures(found: list) -> list:
    print(f"\nS5 population: {len(found)} shipped server(s): {[f'{f}:{n}' for f, n, _e in found]}")
    if not found:
        return ["a population of zero fails"]
    failures = []
    for path, name, env in found:
        outcome = bind(env, image_port())
        want = (env.get("NEXUS_HOST") or "").strip() or "127.0.0.1"
        if not isinstance(outcome, tuple):
            failures.append(f"{path}:{name} does not start: {outcome}")
        elif outcome[0] != want:
            failures.append(f"{path}:{name} binds {outcome[0]}, not {want}")
        elif outcome[1] != image_port():
            failures.append(f"{path}:{name} binds port {outcome[1]}, not the image's {image_port()}")
    return failures


def test_s5_every_shipped_server_starts_through_the_bind_check():
    assert profile_failures(servers(compose_files())) == []


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_s5_on_a_host_a_loopback_bind_starts_in_token_mode(host):
    assert bind({"NEXUS_HOST": host, "NEXUS_AUTH_MODE": "token"}) == (host, 8000)


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.10"])
def test_s5_on_a_host_any_bind_starts_in_proxy_mode(host):
    assert bind({"NEXUS_HOST": host, "NEXUS_AUTH_MODE": "proxy"}) == (host, 8000)


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.10"])
def test_s5_on_a_host_a_non_loopback_bind_in_token_mode_is_refused_with_its_rule(host):
    outcome = bind({"NEXUS_HOST": host, "NEXUS_AUTH_MODE": "token"})
    said = str(outcome).lower()
    assert not isinstance(outcome, tuple) and "loopback" in said and "proxy" in said, outcome


def test_s5_witness_a_planted_profile_the_bind_check_refuses():
    """The operator's witness: a shipped token-mode server's compose environment without the image's, as a host
    process would be given it: the bind check refuses it, and the profile check names it."""
    import yaml
    data = yaml.safe_load((REPO / "docker-compose.yml").read_text(encoding="utf-8"))
    name, service = next((n, s) for n, s in data["services"].items() if isinstance(s, dict) and is_server(s)
                         and compose_env(s).get("NEXUS_HOST") == "0.0.0.0")
    failures = profile_failures([("planted", f"{name} on a host", compose_env(service))])
    assert len(failures) == 1 and "does not start" in failures[0], failures


# --- witnesses, unmarked ------------------------------------------------------------------------------------------

def test_s5_witness_a_refusing_bind_check_is_named_on_every_profile_binding_every_interface(monkeypatch):
    import start
    real = start.resolve_bind

    def refusing(port_arg=None):
        host, port = real(port_arg)
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise start.BindError(f"planted for S5: {host} is not a loopback address")
        return host, port
    monkeypatch.setattr(start, "resolve_bind", refusing)
    found = servers(compose_files())
    named = sorted(f.split(" does not start")[0] for f in profile_failures(found))
    every_interface = sorted(f"{p}:{n}" for p, n, env in found if env.get("NEXUS_HOST") == "0.0.0.0")
    assert every_interface and named == every_interface, (named, every_interface)
    assert len(found) > len(every_interface), "the loopback profiles are not named"


def test_s5_witness_a_bind_check_that_rebinds_every_interface_to_loopback_is_named(monkeypatch):
    """A rule that quietly binds 127.0.0.1 instead of refusing would leave a container unreachable: named, as a
    profile that does not bind what it says."""
    import start
    real = start.resolve_bind

    def rebinding(port_arg=None):
        host, port = real(port_arg)
        return ("127.0.0.1" if host == "0.0.0.0" else host), port
    monkeypatch.setattr(start, "resolve_bind", rebinding)
    failures = profile_failures(servers(compose_files()))
    assert failures and all(f.endswith("binds 127.0.0.1, not 0.0.0.0") for f in failures), failures


def test_s5_witness_the_image_port_is_the_one_bound(tmp_path):
    """The image runs `start.py --port 8000`, and the command line wins over NEXUS_PORT: a profile setting another
    NEXUS_PORT still binds the image's port, as the container does."""
    planted = tmp_path / "planted-compose.yml"
    planted.write_text("services:\n  server:\n    build: {context: ., dockerfile: deploy/Dockerfile}\n"
                       "    environment:\n      NEXUS_HOST: 0.0.0.0\n      NEXUS_PORT: \"9000\"\n", encoding="utf-8")
    assert profile_failures(servers([planted])) == []


def test_s5_witness_a_population_of_zero_and_a_command_that_is_not_the_server(tmp_path):
    assert profile_failures([]) == ["a population of zero fails"]
    planted = tmp_path / "planted-compose.yml"
    planted.write_text("services:\n  one-off:\n    image: ghcr.io/slickfish/talima:latest\n    command: [\"true\"]\n"
                       "  server:\n    build: {context: ., dockerfile: deploy/Dockerfile}\n", encoding="utf-8")
    assert [(f, n) for f, n, _e in servers([planted])] == [("planted-compose.yml", "server")]


# --- the marks' guard: the operator's condition on every W16 sentinel's xfail ---------------------------------------

def _bindings(tree) -> dict:
    """{name: how many times the file binds it, in any scope and any form the source shows}."""
    count = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names = [node.id]
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.asname or a.name.split(".")[0] for a in node.names]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names = [node.name]
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names = [node.name]
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            names = list(node.names)
        else:
            continue
        for name in names:
            count[name] = count.get(name, 0) + 1
    return count


def _module_strings(tree) -> dict:
    """The file's own module-level string constants, by name: a reason named in a file is read in that file, never in
    this one's globals, and only when the file binds the name once, so a literal rebound later reads as no reason."""
    bound, value = _bindings(tree), {}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                if isinstance(target, ast.Name):
                    try:
                        value[target.id] = ast.literal_eval(node.value)
                    except (ValueError, TypeError):
                        value[target.id] = None
    return {name: text for name, text in value.items() if bound.get(name) == 1 and isinstance(text, str)}


def _is_mark(node) -> bool:
    """`<...>.xfail`, read as a mark: `pytest.xfail("...")` called so is named for its missing keywords, and given
    them it raises TypeError when it runs, so a test holding it fails and is not expected to."""
    return isinstance(node, ast.Attribute) and node.attr == "xfail"


def mark_failures(sources: dict) -> list:
    """{path: source} -> every xfail that is not the ruling's: a mark called without strict=True, raises=AssertionError
    and a reason naming the commit that removes it; a mark not called at all (bare, or handed to `pytest.param`);
    and any imperative `xfail()` call, an expected failure with no assertion behind it."""
    failures = []
    for path, source in sorted(sources.items()):
        tree = ast.parse(source)
        strings = _module_strings(tree)
        called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _is_mark(node.func):
                kw = {k.arg: k.value for k in node.keywords}
                strict = isinstance(kw.get("strict"), ast.Constant) and kw["strict"].value is True
                raises = isinstance(kw.get("raises"), ast.Name) and kw["raises"].id == "AssertionError"
                reason = kw.get("reason")
                text = reason.value if isinstance(reason, ast.Constant) else (
                    strings.get(reason.id) if isinstance(reason, ast.Name) else None)
                held = strict and raises and isinstance(text, str) and "commit removes this mark" in text
            elif _is_mark(node):
                held = id(node) in called             # a mark not called is bare: no strict, no raises, no reason
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "xfail":
                held = False                          # imperative: not a mark, so no strict and no raises
            else:
                continue
            if not held:
                failures.append(f"{path}:{node.lineno}: {ast.unparse(node)[:100]}")
    return failures


def test_s5_every_w16_sentinel_mark_is_strict_and_raises_only_assertion_error():
    files = tracked("tests/test_w16_s*.py")
    print(f"\nS5 population: {len(files)} W16 sentinel file(s) read for their marks")
    assert files
    assert mark_failures({p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in files}) == []


def test_s5_witness_a_mark_that_is_not_the_rulings_is_named():
    planted = {
        "a.py": "import pytest\n@pytest.mark.xfail(strict=True, reason='x; its commit removes this mark')\ndef t(): pass\n",
        "b.py": "import pytest\n@pytest.mark.xfail(raises=AssertionError, reason='its commit removes this mark')\ndef t(): pass\n",
        "c.py": "import pytest\n@pytest.mark.xfail(strict=True, raises=Exception, reason='its commit removes this mark')\n"
                "def t(): pass\n",
        "d.py": "import pytest\n@pytest.mark.xfail(strict=True, raises=AssertionError, reason='not yet')\ndef t(): pass\n",
        "e.py": "import pytest\n@pytest.mark.xfail(strict=True, raises=AssertionError, reason='its commit removes this mark')\n"
                "def t(): pass\n",
    }
    assert [f.split(":")[0] for f in mark_failures(planted)] == ["a.py", "b.py", "c.py", "d.py"]


def test_s5_witness_a_reason_is_read_in_its_own_file_and_every_form_of_xfail_is_read():
    """A reason named by a constant is read in the file that holds it, never in this file's globals: f.py's
    `BIND_RULE` (S5's own name for its marks' reason until W16 part 3b) is f.py's, and g.py's `PLANTED_RULE` holds
    the phrase. A name bound twice in any form (j.py's loop,
    l.py's import) is no reason; a bare mark, one given to `pytest.param` and an imperative `xfail()` in either
    spelling (i.py's `pytest.xfail`, n.py's imported name) set neither strict nor raises."""
    MARK = "@pytest.mark.xfail(strict=True, raises=AssertionError, reason=PLANTED_RULE)\ndef t(): pass\n"
    planted = {
        "f.py": "import pytest\nBIND_RULE = 'not yet'\n"
                "@pytest.mark.xfail(strict=True, raises=AssertionError, reason=BIND_RULE)\ndef t(): pass\n",
        "g.py": "import pytest\nPLANTED_RULE = ('a planted change builds this; '\n"
                "                'its commit removes this mark')\n" + MARK,
        "h.py": "import pytest\n@pytest.mark.xfail\ndef t(): assert False\n",
        "i.py": "import pytest\ndef t():\n    pytest.xfail('its commit removes this mark')\n",
        "j.py": "import pytest\nPLANTED_RULE = 'its commit removes this mark'\n"
                "for PLANTED_RULE in ['not yet']:\n    pass\n" + MARK,
        "k.py": "import pytest\n"
                "@pytest.mark.parametrize('x', [pytest.param(1, marks=pytest.mark.xfail)])\ndef t(x): pass\n",
        "l.py": "import pytest\nPLANTED_RULE = 'its commit removes this mark'\n"
                "from planted_reasons import PLANTED_RULE\n" + MARK,
        "n.py": "from pytest import xfail\ndef t():\n    xfail('its commit removes this mark')\n",
    }
    assert [f.split(":")[0] for f in mark_failures(planted)] == ["f.py", "h.py", "i.py", "j.py", "k.py", "l.py",
                                                                "n.py"]


def test_s5_witness_pytest_fails_a_crash_under_the_rulings_mark(tmp_path):
    """Under `xfail(strict=True, raises=AssertionError)` only the failed assertion is expected: pytest fails an import
    error and a missing fixture, which is what the ruling's condition asks of every W16 mark."""
    from tests import _proc
    (tmp_path / "test_planted.py").write_text(
        "import pytest\n"
        "MARK = pytest.mark.xfail(strict=True, raises=AssertionError, reason='its commit removes this mark')\n"
        "@MARK\ndef test_import_error():\n    import planted_module_that_is_not_there\n"
        "@MARK\ndef test_missing_fixture(planted_fixture_that_is_not_there):\n    assert False\n"
        "@MARK\ndef test_the_assertion():\n    assert 1 == 2\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTEST_ADDOPTS",)}
    done = _proc.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rA", str(tmp_path / "test_planted.py")],
                     cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                     timeout=300)
    outcome = {line.split(" ")[1].split("::")[-1]: line.split(" ")[0] for line in done.stdout.splitlines()
               if line.startswith(("FAILED", "ERROR", "XFAIL", "PASSED", "XPASS"))}
    assert outcome == {"test_import_error": "FAILED", "test_missing_fixture": "ERROR",
                       "test_the_assertion": "XFAIL"}, done.stdout[-2000:]
