"""UI-0 — the enterprise console's skeleton, served by the instance (Amendment 14; run/specs/UI-0.md, E2, B2, B5).

WHAT IS HELD
    A1  `/`, `/trace` and `/recalls` serve the built page, `frontend/app/index.html`, through the console's page path,
        as this machine's own client is given it: 200, HTML, the page's title, this response's nonce on every script
        and style element and in the policy, the session cookie, no token in the page. A client beyond loopback that
        holds no session is given the token's form instead, on each of them.
    A2  `/legacy` serves the old console (its bytes are U2's, tests/test_ui_base_pins.py); `/memory` stays.
    A3  Each built asset at `/app/assets/<name>`, with its type from the server's own map whatever the platform's
        `mimetypes` table says (on Windows it is read from the registry, and every response says `nosniff`); a name
        the build did not write, or one that leaves the folder, is 404.
    A4  The lockfile: `package.json` names exact versions; every package is an exact version fetched over https from
        the npm registry, with an sha512 integrity; nothing is a link.
    A5  What is served names no other host: every absolute URL in the built files is a DOM namespace's name (the page's
        own references are W16 S2's, which reads this page among `tracked_frontends()`).
    A6  The build is reproducible: where Node and `console/node_modules` are present (`npm ci` in `console/`), a build
        into a temporary folder equals `frontend/app/`, file for file and byte for byte, and the type check passes.
        Skipped with its reason where either is absent: the run's evidence runs it.
    A7  `frontend/app/sbom.cdx.json` holds the lockfile's packages, re-derived here without the build's code: name,
        version, purl, sha512, scope (`required`, or `excluded` for a build tool) and licence; no timestamp.
    A8  The release audits the console beside the image: the audit job runs `npm audit` over `console/` without the
        build tools, its result and the SBOM uploaded with the image's audit, so they are attested and published.
    A9  The app's source reaches no HTML sink: no word in `console/src` carrying `HTML` (`innerHTML`,
        `dangerouslySetInnerHTML` and the rest), read whole, comments and strings included.
    A10 The three pages render in a real browser with every request off the instance refused, and none was made.
    A11 Every name the style uses (`var(--name)`) is one it defines: a browser drops a rule without one, in silence.
    A12 The console names the verifier by one name (UF-0; UI-B80), its public one, read from the first word of
        `scripts/talima_verify.py`'s own page: every word in `console/src` and in the built files that ends in `verify` after a hyphen or an underscore
        is that name.
    Witnesses (each plants what its rule's source does not name, and asserts the rule fails): a platform table that
        types `.js` as text; a range in `package.json`; a package with no integrity; a package fetched from a git
        host; a built file that loads from a CDN; a lockfile with one package more than the SBOM; an audit step with
        the build tools in it; a source that writes `setHTMLUnsafe`, and one that builds a sink's name from two
        strings beside an apostrophe in JSX text; a rule with a name nobody defined; a verifier under a name of its own.
WHAT IS NOT HELD
    What the pages show, which is tests/test_ui1_screens.py's. A string compiled as code (`eval`): the page policy
    holds no `'unsafe-eval'`, and S1 fails a page on any policy violation. A sink whose name carries no `HTML`
    (`document.write`, `srcdoc`): the app's source is read at review. A build on another platform: the
    operator's gate rebuilds where Node is installed, and skips with the reason where it is not.
"""
from __future__ import annotations

import ast
import base64
import copy
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml
from fastapi.testclient import TestClient

from tests import _proc
from tests._tracked import REPO, tracked

APP = REPO / "frontend" / "app"
CONSOLE = REPO / "console"
APP_PATHS = ("/", "/trace", "/recalls")
TITLE = "<title>NEXUS console</title>"
TOKEN = "ui0-app-token"
LOCAL = ("127.0.0.1", 50000)
BEYOND = ("203.0.113.7", 51234)
EXACT = re.compile(r"\d+\.\d+\.\d+")
NAMESPACES = {"http://www.w3.org/2000/svg", "http://www.w3.org/1999/xhtml", "http://www.w3.org/1998/Math/MathML",
              "http://www.w3.org/1999/xlink", "http://www.w3.org/XML/1998/namespace", "http://www.w3.org/2000/xmlns/"}
ABSOLUTE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s\"'`<>()\\]*")
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
SERIAL = re.compile(r"urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")


@pytest.fixture
def instance(tmp_path, monkeypatch):
    from backend.server import create_app, create_services
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    services = create_services(kb_db_path=tmp_path / "kb.db", chroma_dir=tmp_path / "chroma",
                               eval_log_path=tmp_path / "turn_metrics.jsonl",
                               archive_db_path=tmp_path / "archive.db", snapshots_dir=tmp_path / "snapshots")
    return create_app(services)


def client_at(app, peer):
    client = TestClient(app, base_url="http://localhost", client=peer)
    client.headers.pop("Authorization", None)
    return client


def built() -> dict:
    """{path under frontend/app: committed bytes} for every tracked built file."""
    return {p.relative_to(APP).as_posix(): p.read_bytes() for p in tracked("frontend/app/**")}


# A1, A2 ---------------------------------------------------------------------------------------------------------

def test_a1_the_three_pages_are_the_built_page_through_the_consoles_page_path(instance):
    client = client_at(instance, LOCAL)
    for path in APP_PATHS:
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"].split(";")[0] == "text/html", (path, r.status_code)
        assert TITLE in r.text, (path, r.text[:200])
        nonce = re.search(r"'nonce-([^']+)'", r.headers["content-security-policy"]).group(1)
        opened = re.findall(r"<(script|style)\b[^>]*>", r.text)
        assert opened and all(f'nonce="{nonce}"' in tag for tag in re.findall(r"<(?:script|style)\b[^>]*>", r.text))
        assert "nexus_session=" in r.headers.get("set-cookie", ""), (path, r.headers.get("set-cookie"))
        assert TOKEN not in r.text, f"{path} carries the token"
    remote = client_at(instance, BEYOND)
    from tests.test_w16_session_cookie import FORM
    for path in APP_PATHS:
        r = remote.get(path)
        assert r.status_code == 200 and FORM in r.text and TITLE not in r.text, (path, r.text[:200])


def test_a2_the_old_console_is_at_legacy_and_its_memory_page_where_it_was(instance):
    client = client_at(instance, LOCAL)
    old = (REPO / "frontend" / "nexus_ui.html").read_text(encoding="utf-8")
    title = re.search(r"<title>[^<]*</title>", old).group(0)
    legacy = client.get("/legacy")
    assert legacy.status_code == 200 and title in legacy.text and TITLE not in legacy.text, legacy.text[:200]
    assert client.get("/memory").status_code == 200


# A3 -------------------------------------------------------------------------------------------------------------

def type_failures(client, files: dict) -> list:
    failures = []
    assets = sorted(name for name in files if Path(name).parent.name == "assets")
    for name in assets:
        r = client.get(f"/app/{name}")
        want = TYPES.get(Path(name).suffix)
        if r.status_code != 200 or r.content != files[name] or r.headers.get("content-type") != want:
            failures.append(f"/app/{name}: {r.status_code} {r.headers.get('content-type')}, want {want}")
    return failures if assets else ["no asset was built"]


def test_a3_each_asset_is_served_with_its_type_and_nothing_else_is(instance):
    client = client_at(instance, LOCAL)
    assert type_failures(client, built()) == []
    for name in ("assets/never-built.js", "assets/..%2F..%2Fnexus_ui.html", "assets/%2e%2e/index.html",
                 "index.html", "sbom.cdx.json"):
        assert client.get(f"/app/{name}").status_code == 404, name


def test_a3_witness_a_platform_table_that_types_js_as_text(instance, monkeypatch):
    import mimetypes
    monkeypatch.setattr(mimetypes, "guess_type", lambda *a, **k: ("text/plain", None))
    monkeypatch.setitem(mimetypes.types_map, ".js", "text/plain")
    client = client_at(instance, LOCAL)
    assert type_failures(client, built()) == []
    planted = {name: data for name, data in built().items()}
    planted["assets/never-built.js"] = b"x"
    with pytest.raises(AssertionError):
        assert type_failures(client, planted) == []


# A4 -------------------------------------------------------------------------------------------------------------

def lock_failures(package: dict, lock: dict) -> list:
    failures = []
    for field in ("dependencies", "devDependencies"):
        for name, spec in package.get(field, {}).items():
            if not EXACT.fullmatch(spec):
                failures.append(f"package.json {field} {name}: {spec!r} is not an exact version")
    if lock.get("lockfileVersion") != 3:
        failures.append(f"lockfileVersion {lock.get('lockfileVersion')!r}")
    packages = lock.get("packages", {})
    root = packages.get("", {})
    for field in ("dependencies", "devDependencies"):
        if root.get(field, {}) != package.get(field, {}):
            failures.append(f"the lockfile's root {field} are not package.json's")
    for key, entry in sorted(packages.items()):
        if not key:
            continue
        where = urlsplit(entry.get("resolved", ""))
        if entry.get("link") or not EXACT.fullmatch(entry.get("version", "")):
            failures.append(f"{key}: not an exact version from the registry")
        if (where.scheme, where.netloc) != ("https", "registry.npmjs.org"):
            failures.append(f"{key}: fetched from {entry.get('resolved')!r}")
        if not entry.get("integrity", "").startswith("sha512-"):
            failures.append(f"{key}: no sha512 integrity")
    return failures if len(packages) > 1 else ["the lockfile holds no package"]


def manifests() -> tuple:
    return (json.loads((CONSOLE / "package.json").read_text(encoding="utf-8")),
            json.loads((CONSOLE / "package-lock.json").read_text(encoding="utf-8")))


def test_a4_every_package_is_exact_and_integrity_pinned():
    package, lock = manifests()
    print(f"\nA4 population: {len(lock['packages']) - 1} packages in the lockfile")
    assert lock_failures(package, lock) == []


@pytest.mark.parametrize("plant", ["range", "no integrity", "git host"])
def test_a4_witness_a_loose_or_unpinned_package(plant):
    package, lock = copy.deepcopy(manifests())
    name = sorted(package["dependencies"])[0]
    entry = lock["packages"][f"node_modules/{name}"]
    if plant == "range":
        package["dependencies"][name] = "^" + package["dependencies"][name]
        lock["packages"][""]["dependencies"][name] = package["dependencies"][name]
    elif plant == "no integrity":
        entry.pop("integrity")
    else:
        entry["resolved"] = "git+ssh://git@github.com/someone/fork.git#0123456789abcdef"
    with pytest.raises(AssertionError):
        assert lock_failures(package, lock) == []


# A5 -------------------------------------------------------------------------------------------------------------

def host_failures(files: dict) -> list:
    found = sorted({(name, url) for name, data in files.items() if Path(name).suffix in (".html", ".js", ".css")
                    for url in ABSOLUTE.findall(data.decode("utf-8")) if url not in NAMESPACES})
    return [f"{name}: {url}" for name, url in found]


def test_a5_nothing_served_names_another_host():
    files = built()
    assert any(name.endswith(".js") for name in files), "non-vacuity: a script was built"
    assert host_failures(files) == []


def test_a5_witness_a_built_file_that_loads_from_a_cdn():
    files = built()
    name = sorted(n for n in files if n.endswith(".js"))[0]
    files[name] += b'\nimport("https://cdn.jsdelivr.net/npm/left-pad@1.3.0/index.js");\n'
    with pytest.raises(AssertionError):
        assert host_failures(files) == []


# A6 -------------------------------------------------------------------------------------------------------------

def node_or_reason() -> "str | None":
    if shutil.which("node") is None:
        return "no Node on this machine: the build's reproduction is the run's evidence and the gate's where installed"
    if not (CONSOLE / "node_modules").is_dir():
        return "console/node_modules is absent: run `npm ci` in console/ to reproduce the build"
    return None


def test_a6_a_build_into_a_new_folder_is_the_committed_build(tmp_path):
    reason = node_or_reason()
    if reason:
        pytest.skip(reason)
    out = tmp_path / "app"
    done = _proc.run(["node", "build.mjs", str(out)], cwd=CONSOLE, capture_output=True, text=True,
                     encoding="utf-8", errors="replace", timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    rebuilt = {p.relative_to(out).as_posix(): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}
    committed = built()
    print(f"\nA6 {len(rebuilt)} files rebuilt, {len(committed)} committed")
    assert sorted(rebuilt) == sorted(committed)
    assert [n for n in rebuilt if rebuilt[n] != committed[n]] == []
    check = _proc.run(["node", str(CONSOLE / "node_modules" / "typescript" / "bin" / "tsc"), "--noEmit", "-p",
                       "tsconfig.json"], cwd=CONSOLE, capture_output=True, text=True, encoding="utf-8",
                      errors="replace", timeout=300)
    assert check.returncode == 0, check.stdout[-2000:]


# A7 -------------------------------------------------------------------------------------------------------------

def purl(name: str, version: str) -> str:
    return f"pkg:npm/{name.replace('@', '%40', 1) if name[:1] == '@' else name}@{version}"


def derived_components(lock: dict) -> list:
    out = []
    for key, entry in lock["packages"].items():
        if not key:
            continue
        name = key.rsplit("node_modules/", 1)[-1]
        digest = base64.b64decode(entry["integrity"].split("-", 1)[1]).hex()
        licence = entry.get("license")
        out.append({"name": name, "version": entry["version"], "purl": purl(name, entry["version"]),
                    "scope": "excluded" if entry.get("dev") else "required",
                    "hashes": [{"alg": "SHA-512", "content": digest}],
                    "licenses": [{"license": {"id": licence}}] if licence else []})
    return sorted(out, key=lambda c: c["purl"])


def sbom_failures(sbom: dict, lock: dict, package: dict) -> list:
    failures = []
    if (sbom.get("bomFormat"), sbom.get("specVersion")) != ("CycloneDX", "1.6"):
        failures.append("not CycloneDX 1.6")
    if not SERIAL.fullmatch(str(sbom.get("serialNumber"))):
        failures.append(f"serialNumber {sbom.get('serialNumber')!r} is not an RFC 4122 UUID (CycloneDX's pattern)")
    if "timestamp" in sbom.get("metadata", {}):
        failures.append("a timestamp: the SBOM would differ build to build")
    if sbom.get("metadata", {}).get("component", {}).get("name") != package["name"]:
        failures.append("the SBOM's component is not the console")
    fields = ("name", "version", "purl", "scope", "hashes", "licenses")
    held = sorted(({f: c.get(f) for f in fields} for c in sbom.get("components", [])), key=lambda c: c["purl"])
    if held != derived_components(lock):
        failures.append("the components are not the lockfile's")
    return failures


def test_a7_the_sbom_is_the_lockfiles_packages():
    package, lock = manifests()
    sbom = json.loads(built()["sbom.cdx.json"])
    required = [c["name"] for c in derived_components(lock) if c["scope"] == "required"]
    print(f"\nA7 {len(sbom.get('components', []))} components; shipped: {required}")
    assert required, "non-vacuity: the console ships a package"
    assert sbom_failures(sbom, lock, package) == []


def test_a7_witness_a_lockfile_with_one_package_more():
    package, lock = manifests()
    sbom = json.loads(built()["sbom.cdx.json"])
    lock = copy.deepcopy(lock)
    lock["packages"]["node_modules/left-pad"] = {
        "version": "1.3.0", "license": "WTFPL", "resolved": "https://registry.npmjs.org/left-pad/-/left-pad-1.3.0.tgz",
        "integrity": "sha512-" + base64.b64encode(b"\0" * 64).decode()}
    with pytest.raises(AssertionError):
        assert sbom_failures(sbom, lock, package) == []


# A8 -------------------------------------------------------------------------------------------------------------

def release() -> dict:
    return yaml.safe_load((REPO / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))


def audit_failures(workflow: dict) -> list:
    steps = workflow["jobs"]["audit"]["steps"]
    audits = [s for s in steps if "npm audit" in s.get("run", "")]
    failures = []
    if len(audits) != 1:
        return [f"{len(audits)} npm audit steps in the audit job"]
    step = audits[0]
    if step.get("working-directory") != "console":
        failures.append(f"the npm audit runs in {step.get('working-directory')!r}, not console")
    words = step["run"].split()
    if "--omit=dev" not in words or "--package-lock-only" not in words:
        failures.append("the npm audit does not read the lockfile's shipped packages alone")
    if step.get("continue-on-error") or "||" in step["run"]:
        failures.append("the npm audit may fail and the job go on")
    uploaded = [s for s in steps if str(s.get("uses", "")).split("@")[0] == "actions/upload-artifact"]
    paths = " ".join(str(s.get("with", {}).get("path", "")) for s in uploaded)
    for name in ("console.cdx.json", "console.npm-audit.json"):
        if name not in paths:
            failures.append(f"{name} is not uploaded with the image's audit")
    return failures


def test_a8_the_release_audits_the_consoles_shipped_packages():
    assert audit_failures(release()) == []


def test_a8_witness_an_audit_with_the_build_tools_in_it():
    workflow = release()
    step = next(s for s in workflow["jobs"]["audit"]["steps"] if "npm audit" in s.get("run", ""))
    step["run"] = step["run"].replace("--omit=dev", "--include=dev")
    with pytest.raises(AssertionError):
        assert audit_failures(workflow) == []


# A9 -------------------------------------------------------------------------------------------------------------

WORD = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")


def sink_failures(sources: dict) -> list:
    """Every word carrying `HTML`, read over the whole source: comments and strings included, since a scanner that
    skipped them could be misled (an apostrophe in JSX text opens no string) into skipping a sink."""
    return sorted({f"{name}: {word}" for name, text in sources.items() for word in WORD.findall(text)
                   if "HTML" in word})


def app_sources() -> dict:
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked("console/src/**")}


def test_a9_the_apps_source_reaches_no_html_sink():
    sources = app_sources()
    assert sources, "non-vacuity: the app has source"
    assert sink_failures(sources) == []


@pytest.mark.parametrize("plant", ["\ndocument.body.setHTMLUnsafe(String(window.name));\n",
                                   "\nconst note = <p>Don't</p>; el[\"outer\" + \"HTML\"] = note;\n"],
                         ids=["a sink the rule does not name", "a sink's name split beside an apostrophe in JSX"])
def test_a9_witness_a_sink_the_rule_does_not_name(plant):
    sources = app_sources()
    name = sorted(sources)[0]
    with pytest.raises(AssertionError):
        assert sink_failures({**sources, name: sources[name] + plant}) == []


# A10 ------------------------------------------------------------------------------------------------------------

READY = "document.documentElement.dataset.ready === 'yes' && document.querySelector('nav[aria-label=Main]') !== null"


def test_a10_the_pages_render_with_every_request_off_the_instance_refused(tmp_path, monkeypatch):
    sync_api = pytest.importorskip("playwright.sync_api", reason="no Playwright: S1 is the gate's browser check")
    from tests.test_w16_s1_console_renders import Served, _services, wait_ready
    from backend.server import create_app
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    server = Served(create_app(_services(tmp_path)))
    refused, errors, rendered = [], [], []
    try:
        with sync_api.sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context()
            origin = urlsplit(server.url)

            def route(r):
                where = urlsplit(r.request.url)
                if (where.scheme, where.netloc) == (origin.scheme, origin.netloc):
                    return r.continue_()
                refused.append(r.request.url)
                return r.abort()
            context.route("**/*", route)
            page = context.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            for path in APP_PATHS:
                page.goto(server.url + path, wait_until="load")
                if wait_ready(page, READY) and page.locator("main h1").count() == 1:
                    rendered.append(path)
            browser.close()
    finally:
        server.stop()
    print(f"\nA10 rendered {rendered}; refused {refused}; errors {errors}")
    assert rendered == list(APP_PATHS) and refused == [] and errors == []


# A11 ------------------------------------------------------------------------------------------------------------

def undefined_names(sources: dict) -> list:
    """The names a style uses and none defines: a browser drops the rule that has one, and says nothing."""
    css = "\n".join(text for name, text in sources.items() if name.endswith(".css"))
    return sorted(set(re.findall(r"var\((--[\w-]+)", css)) - set(re.findall(r"(--[\w-]+)\s*:", css)))


def test_a11_every_name_the_style_uses_is_one_it_defines():
    assert undefined_names(app_sources()) == []


def test_a11_witness_a_rule_with_a_name_nobody_defined():
    assert undefined_names({**app_sources(), "planted.css": ".x { color: var(--nowhere, red); }"}) == ["--nowhere"]


# A12 ------------------------------------------------------------------------------------------------------------

def public_name() -> str:
    """The name the public verifier gives itself: the first word of its own page."""
    page = ast.get_docstring(ast.parse((REPO / "scripts" / "talima_verify.py").read_text(encoding="utf-8")))
    name = page.split()[0]
    assert re.fullmatch(r"[a-z]+-verify", name), page[:60]
    return name


def verifiers_named(sources: dict) -> list:
    """(the file, the name) of each word that names a verifier."""
    return sorted({(name, found) for name, text in sources.items() for found in re.findall(r"\b\w+[-_]verify(?:\.py)?\b", text, re.I)})


def test_a12_the_console_names_the_verifier_by_its_public_name_alone():
    sources = app_sources() | {name: data.decode("utf-8") for name, data in built().items() if name.endswith((".js", ".html"))}
    named = verifiers_named(sources)
    assert {found for _name, found in named} == {public_name()}, named
    assert len({name for name, _found in named}) >= 2, "non-vacuity: the source and the page it is built into both name it"


def test_a12_witness_a_page_that_names_it_as_nobody_else_does():
    planted = {**app_sources(), "planted.tsx": "<code>hobbern_verify.py</code>"}
    assert ("planted.tsx", "hobbern_verify.py") in verifiers_named(planted)
    assert {found for _name, found in verifiers_named(planted)} != {public_name()}
