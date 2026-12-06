"""W16 part 4d: the Host rule's edges (the operator's ruling of 28 November). S10 holds the attack; this holds the rule.

WHAT IS HELD
    A1  NEXUS_ALLOWED_HOSTS as read: entries normalised (lower case, spaces and tabs around them trimmed, a bracketed
        IPv6 address, a port); unset or blank declares none; every refused form is refused with the setting's name: an
        empty entry, a wildcard (a star anywhere, a leading dot), a scheme, a path, a user, a port of 0 or 65536, a
        port in digits that are not ASCII, a space inside, an IPv6 address without brackets, a name of non-ASCII
        letters.
    A2  At startup, having opened nothing: the console's factory exits 2 naming the setting (with stores it was
        handed, it raises `BadAllowedHosts`); start.py's check names it; the interceptor's configuration is refused
        `bad_allowed_hosts:`.
    A3  What names the instance: localhost, 127.0.0.1 and [::1] in any case on the port the request arrived at, a
        Host with no port being port 80, and nothing when the request has no server address; a name declared without
        a port on any port and with none; name:port that port alone; exactly one Host (none, an empty one and two are
        refused); every Origin naming the same (`null`, another scheme, a path, a user are refused).
    A4  Where it stands: the console's refusal is 403 {"refused": "host_not_allowed", "detail": ...}, carrying the
        security headers; a websocket it refuses is closed, 1008; /health and /healthz are no exception in either
        mode; in proxy mode it comes before the identity gate (a foreign Host with the owner's login is the Host
        rule's refusal, a declared one with it is served); the interceptor applies it in proxy mode too.
    A5  The shipped profiles: every NEXUS server in every tracked compose file sets NEXUS_ALLOWED_HOSTS; in token mode
        it resolves to the name Caddy serves (deploy/Caddyfile's site address, its variable set and unset); in proxy
        mode to its own per-tester variable, empty when unset. The deploy smoke's hosted job declares, for every port
        of the identity stand-in (deploy/Caddyfile.identity-sim), `127.0.0.1:<port>` on the tester that route
        reaches.
    Witnesses: a server with no setting, a token-mode default that is not Caddy's name, two testers sharing one
        variable, and a stand-in port the smoke does not declare are each named; a gate placed inside the identity
        gate is named by A4's order.
WHAT IS NOT HELD
    The deploy smoke itself, which runs the profiles (CI's deploy-smoke, and the run's own on this machine).
"""
from __future__ import annotations

import re
import sys

import pytest

from tests import _proc
from tests._tracked import REPO, tracked

SETTING = "NEXUS_ALLOWED_HOSTS"


# --- A1 the setting ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("raw, read", [
    (None, ()), ("", ()), ("  \t ", ()),
    ("Nexus.Example.Test", ("nexus.example.test",)),
    (" nexus.example.test ,\t203.0.113.7:8443 ", ("nexus.example.test", "203.0.113.7:8443")),
    ("[::1]:9,[2001:DB8::1]", ("[::1]:9", "[2001:db8::1]")),
    ("a-b.c1.test:65535,x.test:1", ("a-b.c1.test:65535", "x.test:1")),
])
def test_a1_the_setting_as_read(raw, read):
    from backend import identity
    environ = {} if raw is None else {SETTING: raw}
    assert identity.allowed_hosts(environ) == read
    assert identity.allowed_hosts_reason(environ) is None


REFUSED = {"an empty entry": "a.test,,b.test", "a trailing comma": "a.test,", "a leading comma": ",a.test",
           "a star name": "*.a.test", "a bare star": "*", "a star inside": "a*.test", "a leading dot": ".a.test",
           "a scheme": "https://a.test", "a path": "a.test/console", "a user": "me@a.test", "port 0": "a.test:0",
           "port 65536": "a.test:65536", "full-width digits": "a.test:８０", "a space inside": "a test",
           "IPv6 without brackets": "::1", "an unclosed bracket": "[::1", "non-ASCII letters": "néxus.test",
           "an empty port": "a.test:", "two ports": "a.test:1:2"}


# The ruling names two refusals by what they are; each other form is refused as not host[:port].
SAID = {"an empty entry": "an empty entry", "a trailing comma": "an empty entry", "a leading comma": "an empty entry",
        "a star name": "is a wildcard", "a bare star": "is a wildcard", "a star inside": "is a wildcard",
        "a leading dot": "is a wildcard", "a scheme": "no scheme, path or user", "a path": "no scheme, path or user",
        "a user": "no scheme, path or user"}


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_a1_a_refused_form_is_refused_by_name(name):
    from backend import identity
    environ = {SETTING: REFUSED[name]}
    reason = identity.allowed_hosts_reason(environ)
    assert reason is not None and reason.startswith(f"{SETTING}=") and "host[:port]" in reason, reason
    assert SAID.get(name, "a name or an address, and a port from 1 to 65535") in reason, reason
    with pytest.raises(identity.BadAllowedHosts) as raised:
        identity.identity_config(environ)
    assert str(raised.value) == reason


# --- A2 refused at startup, having opened nothing -------------------------------------------------------------------

def test_a2_the_console_the_launcher_and_the_interceptor_refuse_it_by_name(tmp_path):
    import start
    from backend.intercept import config as iconfig
    from tests.test_w10c_interceptor import environ
    bad = {SETTING: "*.example.test"}
    problem, config = start.auth_check(bad)
    assert config is None and problem and SETTING in problem, problem
    try:
        iconfig.load(environ(tmp_path / "intercepted", **bad))
        refused = None
    except iconfig.ConfigRefused as e:
        refused = str(e)
    assert refused and refused.startswith("bad_allowed_hosts: ") and SETTING in refused, refused
    assert not (tmp_path / "intercepted").exists(), "the interceptor opened its folder"
    # The console's factory, as uvicorn calls it (no stores handed in): the reason on stderr, exit 2, nothing opened.
    code = ("import os, sys; sys.path.insert(0, os.getcwd()); os.environ['NEXUS_DATA_ROOT'] = sys.argv[1]; "
            "from backend.server import create_app; create_app()")
    done = _proc.run([sys.executable, "-c", code, str(tmp_path / "root")], cwd=REPO, capture_output=True,
                     text=True, encoding="utf-8", errors="replace", timeout=120,
                     env={**__import__("os").environ, **bad})
    print(f"\nA2 the factory: exit {done.returncode}; {done.stderr.strip()[-200:]}")
    assert done.returncode == 2 and SETTING in done.stderr and "Nothing was opened" in done.stderr, done.stderr
    assert not (tmp_path / "root").exists() or not any((tmp_path / "root").iterdir()), "the factory opened a store"


def test_a2_given_stores_the_factory_raises_instead(tmp_path, monkeypatch):
    from backend import identity
    from backend.server import create_app
    from tests.test_w16_s10_rebinding import _Stub
    from backend.server import create_services
    services = create_services(kb_db_path=tmp_path / "kb.db", chroma_dir=tmp_path / "chroma",
                               eval_log_path=tmp_path / "m.jsonl", archive_db_path=tmp_path / "a.db",
                               snapshots_dir=tmp_path / "snap", provider=_Stub())
    monkeypatch.setenv(SETTING, "a.test,")
    with pytest.raises(identity.BadAllowedHosts):
        create_app(services)


# --- A3 what names the instance -------------------------------------------------------------------------------------

def scope(host_values, *, server=("127.0.0.1", 8000), origins=()):
    headers = [(b"host", h.encode("latin-1")) for h in host_values] + \
              [(b"origin", o.encode("latin-1")) for o in origins]
    return {"type": "http", "method": "GET", "path": "/healthz", "headers": headers, "server": server}


def refused(host_values, declared="", **kw) -> bool:
    from backend import identity
    config = identity.identity_config({SETTING: declared} if declared else {})
    return identity.host_refused(config, scope(host_values, **kw))


@pytest.mark.parametrize("hosts, declared, server, origins, want", [
    (["127.0.0.1:8000"], "", ("127.0.0.1", 8000), (), False),
    (["LOCALHOST:8000"], "", ("127.0.0.1", 8000), (), False),
    (["[::1]:8000"], "", ("::1", 8000), (), False),
    (["localhost:8001"], "", ("127.0.0.1", 8000), (), True),
    (["localhost"], "", ("127.0.0.1", 8000), (), True),
    (["localhost"], "", ("127.0.0.1", 80), (), False),
    (["127.0.0.1:8000"], "", None, (), True),
    (["127.0.0.1:8000"], "", "/tmp/nexus.sock", (), True),
    (["nexus.example.test"], "nexus.example.test", ("10.0.0.2", 8000), (), False),
    (["nexus.example.test:18443"], "nexus.example.test", ("10.0.0.2", 8000), (), False),
    (["nexus.example.test:18443"], "nexus.example.test:443", ("10.0.0.2", 8000), (), True),
    (["nexus.example.test:443"], "nexus.example.test:443", ("10.0.0.2", 8000), (), False),
    (["nexus.example.test"], "nexus.example.test:443", ("10.0.0.2", 8000), (), True),
    (["sub.nexus.example.test"], "nexus.example.test", ("10.0.0.2", 8000), (), True),
    ([], "", ("127.0.0.1", 8000), (), True),
    ([""], "", ("127.0.0.1", 8000), (), True),
    (["127.0.0.1:8000", "127.0.0.1:8000"], "", ("127.0.0.1", 8000), (), True),
    (["127.0.0.1:8000"], "", ("127.0.0.1", 8000), ("http://127.0.0.1:8000",), False),
    (["127.0.0.1:8000"], "", ("127.0.0.1", 8000), ("null",), True),
    (["127.0.0.1:8000"], "", ("127.0.0.1", 8000), ("ftp://127.0.0.1:8000",), True),
    (["127.0.0.1:8000"], "", ("127.0.0.1", 8000), ("http://127.0.0.1:8000/console",), True),
    (["127.0.0.1:8000"], "", ("127.0.0.1", 8000), ("http://me@127.0.0.1:8000",), True),
    (["127.0.0.1:8000"], "", ("127.0.0.1", 8000), ("http://127.0.0.1:8000", "http://other.test"), True),
    (["nexus.example.test"], "nexus.example.test", ("10.0.0.2", 8000), ("https://nexus.example.test",), False),
    (["nexus.example.test"], "nexus.example.test", ("10.0.0.2", 8000), ("https://other.example.test",), True),
], ids=lambda v: repr(v)[:40])
def test_a3_what_names_the_instance(hosts, declared, server, origins, want):
    assert refused(hosts, declared, server=server, origins=origins) is want


# --- A4 where it stands ---------------------------------------------------------------------------------------------

def _app(tmp_path, monkeypatch, *, mode=None, owner=None, declared="testserver"):
    from backend.server import create_app, create_services
    from tests.test_w16_s10_rebinding import _Stub
    for key, value in (("NEXUS_AUTH_MODE", mode), ("NEXUS_OWNER_IDENTITY", owner), (SETTING, declared)):
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    return create_app(create_services(kb_db_path=tmp_path / "kb.db", chroma_dir=tmp_path / "chroma",
                                      eval_log_path=tmp_path / "m.jsonl", archive_db_path=tmp_path / "a.db",
                                      snapshots_dir=tmp_path / "snap", provider=_Stub()))


def test_a4_the_refusal_is_named_carries_the_headers_and_spares_no_path(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import identity
    app = _app(tmp_path, monkeypatch)
    client = TestClient(app, client=("127.0.0.1", 50000))
    for path in ("/", "/health", "/healthz", "/openapi.json", "/vendor/fonts/fonts.css"):
        r = client.get(path, headers={"host": "other.example.test"})
        assert r.status_code == 403 and r.json() == {"refused": identity.HOST_REFUSAL,
                                                     "detail": identity.HOST_REFUSED}, (path, r.text[:120])
        assert r.headers.get("content-security-policy") and r.headers.get("x-content-type-options") == "nosniff", path
    assert "other.example.test" not in identity.HOST_REFUSED


def test_a4_a_websocket_it_refuses_is_closed_before_it_is_accepted():
    import asyncio
    from backend import identity
    sent, reached = [], []

    async def inner(scope, receive, send):
        reached.append(scope["type"])

    async def send(message):
        sent.append(message)

    gate = identity.HostGate(inner, identity.identity_config({}))
    socket = {"type": "websocket", "path": "/ws", "headers": [(b"host", b"other.example.test")],
              "server": ("127.0.0.1", 8000)}
    asyncio.run(gate(socket, None, send))
    assert sent == [{"type": "websocket.close", "code": identity.WEBSOCKET_REFUSED}] and reached == []
    asyncio.run(gate({**socket, "headers": [(b"host", b"127.0.0.1:8000")]}, None, send))
    assert reached == ["websocket"]


def test_a4_in_proxy_mode_the_rule_comes_before_the_identity_gate(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import identity
    owner = "w16-a4-owner"
    app = _app(tmp_path, monkeypatch, mode="proxy", owner=owner, declared="testserver,proxy.example.test")
    names = [m.cls.__name__ for m in app.user_middleware]
    assert names.index("HostGate") < names.index("IdentityGate"), names          # outermost first
    client = TestClient(app, client=("127.0.0.1", 50000))
    login = {identity.DEFAULT_HEADER: owner}
    foreign = client.get("/whoami", headers={**login, "host": "other.example.test"})
    declared = client.get("/whoami", headers={**login, "host": "proxy.example.test"})
    health = client.get("/healthz", headers={"host": "other.example.test"})
    print(f"\nA4 proxy mode: foreign {foreign.status_code}, declared {declared.status_code}, health {health.status_code}")
    assert foreign.status_code == 403 and foreign.json().get("refused") == identity.HOST_REFUSAL, foreign.text
    assert declared.status_code == 200 and declared.json().get("login") == owner, declared.text
    assert health.status_code == 403, health.text


def test_a4_the_interceptor_applies_it_behind_the_identity_proxy(tmp_path):
    import asyncio
    from backend import identity
    from tests.test_w10c_interceptor import ANTHROPIC, Rig, ask
    owner = "w16-a4-owner"

    async def one(host):
        async with Rig(tmp_path / host.replace(":", "_"), NEXUS_AUTH_MODE="proxy", NEXUS_OWNER_IDENTITY=owner,
                       **{SETTING: "proxy.example.test"}) as rig:
            before = len(rig.actions())
            status, _h, _raw, _req = await rig.post(ANTHROPIC, ask(ANTHROPIC, stream=False),
                                                    headers={"host": host, identity.DEFAULT_HEADER: owner})
            return status, len(rig.actions()) - before

    seen = {host: asyncio.run(one(host)) for host in ("proxy.example.test", "other.example.test")}
    print(f"\nA4 the interceptor, proxy mode: {seen}")
    assert seen == {"proxy.example.test": (200, 1), "other.example.test": (403, 0)}, seen


# --- A5 the shipped profiles ----------------------------------------------------------------------------------------

_DEFAULTED = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(:?-)([^${}]*)\}")
_PLAIN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def interpolated(value, env: dict) -> str:
    """A compose value as compose resolves it under `env`: the innermost `${NAME:-default}` first, again and again,
    so a default that is itself a variable resolves (compose v5.6.1 does, measured: run/specs/W16.md E19)."""
    text = str(value)
    while True:
        new = _DEFAULTED.sub(lambda m: env[m.group(1)] if env.get(m.group(1)) or (
            m.group(2) == "-" and m.group(1) in env) else m.group(3), text)
        new = _PLAIN.sub(lambda m: env.get(m.group(1), ""), new)
        if new == text:
            return text
        text = new


def nexus_servers(files: dict) -> list:
    """[(file, service, raw environment)] for every NEXUS server, read as S5 reads them, from {path: yaml text}."""
    import yaml
    from tests.test_w16_s5_containers_still_bind import is_server
    found = []
    for path, text in sorted(files.items()):
        for name, service in ((yaml.safe_load(text) or {}).get("services") or {}).items():
            if isinstance(service, dict) and is_server(service):
                env = service.get("environment") or {}
                if isinstance(env, list):
                    env = dict(item.split("=", 1) if "=" in item else (item, None) for item in env)
                found.append((path, name, env))
    return found


def caddy_site(text: str) -> "tuple[str, str]":
    """deploy/Caddyfile's site address `{$NAME:default}`: (NAME, default)."""
    m = re.search(r"^\{\$([A-Za-z_][A-Za-z0-9_]*):([^}\s]+)\}\s*\{", text, re.M)
    assert m, "the Caddyfile's site address is not {$NAME:default}"
    return m.group(1), m.group(2)


def profile_problems(files: dict, caddyfile: str) -> list:
    servers = nexus_servers(files)
    print(f"\nA5 population: {len(servers)} NEXUS server(s): {[f'{p}:{n}' for p, n, _e in servers]}")
    if not servers:
        return ["a population of zero fails"]
    site_var, site_default = caddy_site(caddyfile)
    problems, variables = [], {}
    for path, name, env in servers:
        if SETTING not in env:
            problems.append(f"{path}:{name} does not set {SETTING}")
            continue
        raw = env[SETTING]
        proxy = str(interpolated(env.get("NEXUS_AUTH_MODE", ""), {})).strip().lower() == "proxy"
        if not proxy:
            for given, want in (({}, site_default), ({site_var: "nexus.example.test"}, "nexus.example.test")):
                got = interpolated(raw, given)
                if got != want:
                    problems.append(f"{path}:{name} declares {got!r} with {given or 'nothing'} set, not Caddy's "
                                    f"{want!r}")
            continue
        own = sorted(set(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)", str(raw))))
        if len(own) != 1 or interpolated(raw, {}) != "" or interpolated(raw, {own[0]: "t.test"}) != "t.test":
            problems.append(f"{path}:{name} declares {raw!r}: not one tester variable, empty when unset")
            continue
        if own[0] in variables:
            problems.append(f"{path}:{name} shares {own[0]} with {variables[own[0]]}")
        variables[own[0]] = name
    return problems


def compose_texts() -> dict:
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8")
            for p in tracked("*compose*.yml", "*compose*.yaml")}


def test_a5_every_shipped_server_declares_the_names_it_is_addressed_by():
    caddy = (REPO / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    assert profile_problems(compose_texts(), caddy) == []


def sim_routes(text: str) -> dict:
    """deploy/Caddyfile.identity-sim: {port: the tester service its route reaches}."""
    routes = {}
    for port, body in re.findall(r"^:(\d+)\s*\{(.*?)^\}", text, re.M | re.S):
        target = re.search(r"reverse_proxy\s+hosted-(t\d+):", body)
        assert target, f"the stand-in's :{port} reaches no tester"
        routes[int(port)] = target.group(1)
    return routes


def smoke_problems(workflow: str, sim: str) -> list:
    import yaml
    routes = sim_routes(sim)
    jobs = (yaml.safe_load(workflow) or {}).get("jobs") or {}
    env = next((job.get("env") or {} for job in jobs.values() if "NEXUS_T1_OWNER" in (job.get("env") or {})), {})
    print(f"\nA5 the stand-in's routes: {routes}; the smoke declares "
          f"{ {k: v for k, v in env.items() if k.endswith('_HOSTS')} }")
    if not routes:
        return ["a population of zero fails"]
    problems = []
    for port, tester in sorted(routes.items()):
        declared = [e.strip() for e in str(env.get(f"NEXUS_{tester.upper()}_HOSTS", "")).split(",") if e.strip()]
        if f"127.0.0.1:{port}" not in declared:
            problems.append(f"the stand-in's :{port} reaches {tester}, whose NEXUS_{tester.upper()}_HOSTS does not "
                            f"declare 127.0.0.1:{port}")
    return problems


def test_a5_the_deploy_smoke_declares_every_name_the_stand_in_addresses_a_tester_by():
    workflow = (REPO / ".github" / "workflows" / "deploy-smoke.yml").read_text(encoding="utf-8")
    sim = (REPO / "deploy" / "Caddyfile.identity-sim").read_text(encoding="utf-8")
    assert smoke_problems(workflow, sim) == []


# --- witnesses ------------------------------------------------------------------------------------------------------

def test_a5_witness_each_way_a_profile_can_fall_short_is_named():
    texts = compose_texts()
    caddy = (REPO / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    main = texts["docker-compose.yml"]
    dropped = re.sub(r"\n    NEXUS_ALLOWED_HOSTS: \$\{NEXUS_ALLOWED_HOSTS[^\n]*", "", main, count=1)
    fixed = main.replace("${NEXUS_ALLOWED_HOSTS:-${NEXUS_DOMAIN:-localhost}}", "${NEXUS_ALLOWED_HOSTS:-localhost}")
    shared = main.replace("${NEXUS_T2_HOSTS:-}", "${NEXUS_T1_HOSTS:-}")
    for planted, said in ((dropped, "does not set NEXUS_ALLOWED_HOSTS"), (fixed, "not Caddy's 'nexus.example.test'"),
                          (shared, "shares NEXUS_T1_HOSTS")):
        assert planted != main, said
        found = profile_problems({**texts, "docker-compose.yml": planted}, caddy)
        assert any(said in f for f in found), (said, found)
    other_site = caddy.replace("{$NEXUS_DOMAIN:localhost}", "{$NEXUS_SITE:localhost}")
    assert any("not Caddy's" in f for f in profile_problems(texts, other_site))
    assert profile_problems({}, caddy) == ["a population of zero fails"]


def test_a5_witness_a_stand_in_port_the_smoke_does_not_declare_is_named():
    workflow = (REPO / ".github" / "workflows" / "deploy-smoke.yml").read_text(encoding="utf-8")
    sim = (REPO / "deploy" / "Caddyfile.identity-sim").read_text(encoding="utf-8")
    planted = sim + "\n:18113 {\n\treverse_proxy hosted-t2:8100 {\n\t\tflush_interval -1\n\t}\n}\n"
    assert smoke_problems(workflow, planted) == [
        "the stand-in's :18113 reaches t2, whose NEXUS_T2_HOSTS does not declare 127.0.0.1:18113"]
    assert smoke_problems(workflow, "") == ["a population of zero fails"]


def test_a4_witness_a_rule_placed_inside_the_identity_gate_is_named(tmp_path, monkeypatch):
    """The order A4 reads, planted the wrong way round: the identity gate's refusal (401, no identity) answers a
    foreign Host first, so the order assertion and the Host rule's refusal both name it."""
    from fastapi.testclient import TestClient
    from backend import identity
    app = _app(tmp_path, monkeypatch, mode="proxy", owner="w16-a4-owner")
    app.user_middleware.reverse()                 # outermost last: the Host rule now stands inside the gate
    names = [m.cls.__name__ for m in app.user_middleware]
    assert names.index("HostGate") > names.index("IdentityGate"), names
    r = TestClient(app, client=("127.0.0.1", 50000)).get("/whoami", headers={"host": "other.example.test"})
    assert r.status_code == 401 and r.json().get("refused") != identity.HOST_REFUSAL, r.text


# ---------------------------------------------------------------- a sentence the rule made stale (W16's verifier, M4)

# The header by its name, `Host`, or in lower case with the word header (W16's second delta check: "does not read the
# host header" passed): the host of a machine is another thing.
READS_NO_HOST = re.compile(r"\b(?i:reads\s+no|does\s+not\s+read|doesn't\s+read|never\s+reads|cannot\s+read|ignores)\s+"
                           r"(?:(?i:the)\s+)?(?:`?Host`?\b|(?i:host\s+header))")


def no_host_problems(texts: dict) -> list:
    return [f"{rel} says NEXUS reads no Host" for rel, text in sorted(texts.items()) if READS_NO_HOST.search(text)]


def test_h9_no_page_or_docstring_says_nexus_reads_no_host():
    """The run's records and the changelog are dated entries, true of their day, and are not read (W11's rule)."""
    from tests.test_w11_documents import RECORDS
    texts = {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8")
             for p in tracked("*.md", "docs/*.md", "backend/*.py", "backend/**/*.py")}
    texts = {rel: text for rel, text in texts.items() if not RECORDS.match(rel) and not rel.startswith("run/")}
    assert len(texts) >= 100, "non-vacuity"
    assert no_host_problems(texts) == []


def test_h9_witness_the_old_sentence_is_named():
    found = no_host_problems({"THREAT_MODEL.md": "NEXUS cannot compare `Origin` with its own origin, because it reads "
                                                 "no `Host` and a proxy may rewrite it."})
    assert found == ["THREAT_MODEL.md says NEXUS reads no Host"], found


def test_h9_witness_the_sentence_in_other_words_is_named():
    found = no_host_problems({"docs/ARCHITECTURE.md": "The console never reads the Host header, so a proxy may rewrite it."})
    assert found == ["docs/ARCHITECTURE.md says NEXUS reads no Host"], found


def test_h9_witness_the_second_checks_sentence_is_named():
    found = no_host_problems({"docs/ARCHITECTURE.md": "NEXUS does not read the host header."})
    assert found == ["docs/ARCHITECTURE.md says NEXUS reads no Host"], found
