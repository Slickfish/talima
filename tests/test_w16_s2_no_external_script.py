"""W16 sentinel S2 (Amendment 12): no external script.

WHAT IS HELD
    S2   Every page of `tracked_frontends()` is parsed, and every script and stylesheet it loads is one the instance
         serves: a `<script src>`, a `<link>` of a stylesheet or a script (`preload`, `modulepreload`), an import
         map's entries, the static and dynamic imports of the page's own scripts (a bare name through the page's
         import map), an inline `<style>`'s `@import` and `url()`, and, followed through every file the instance
         serves for them, a script's imports and a stylesheet's `@import` and `url()`. A reference with a scheme or
         a host of its own (`https:`, `//`, `data:`), a bare import the import map does not name, or a path the
         instance does not answer 200 for, fails. Every tracked file under `frontend/vendor/` is pinned by the
         sha256 of its committed bytes (git's index, so a checkout's line endings do not move it): an unpinned
         file, a pin with no file and a changed byte each fail. It prints its populations; a population of zero
         fails.
    Witnesses: the operator's planted cdnjs script tag, and every other way in the check reads, each planted in a
         copy of the console (fifteen; none names a host the check's source names), a planted server's stylesheet
         that loads a font from elsewhere, and the pins' three faults.
WHAT IS NOT HELD
    A script made at run time from a string (`eval`, `new Function`, a `<script>` element given a computed `src`):
    the page is parsed here, not run (S1 runs it). A reference that is not a script or a stylesheet, or reached
    from one (an `<img>`, a `fetch`). The served bytes on a checkout that rewrote line endings: the pin is of the
    committed bytes, which is what ships.
"""
from __future__ import annotations

import hashlib
import html.parser
import json
import re
from urllib.parse import urljoin, urlsplit

import pytest

from tests import _proc
from tests._tracked import REPO, tracked, tracked_frontends

TOKEN = "w16-s2-token"
ORIGIN = "http://instance.invalid/"          # the pages' own origin; a reference that leaves it is external
# The committed bytes of every vendored file, by sha256 (git cat-file blob :<path>), recorded on W16's base.
VENDOR_SHA256 = {
    "frontend/vendor/d3.v7.min.js":
        "d6b03aefc9f6c44c7bc78713679c78c295028fa914319119e5cc4b4954855b1c",
    "frontend/vendor/fonts/SpaceMono-400-italic.woff2":
        "a5fb49042e7305918585561ab5fbd587d708ce74b0f54b56751e2b1151922d19",
    "frontend/vendor/fonts/SpaceMono-400.woff2":
        "fb4a81a2d0a893e5c38c394a7e716a1cef0b24610a0af49c96f6d529bd66bf2b",
    "frontend/vendor/fonts/SpaceMono-700.woff2":
        "2d46bd159b53f55c41167a4f1540a074649464194fd1e416f5b4694a6c0f282c",
    "frontend/vendor/fonts/Syne-400.woff2":
        "68b623f0e45b905041b2edb9b2e4f563a505f13db1cd06b5f1946eb2e1f47048",
    "frontend/vendor/fonts/Syne-600.woff2":
        "68b623f0e45b905041b2edb9b2e4f563a505f13db1cd06b5f1946eb2e1f47048",
    "frontend/vendor/fonts/Syne-800.woff2":
        "68b623f0e45b905041b2edb9b2e4f563a505f13db1cd06b5f1946eb2e1f47048",
    "frontend/vendor/fonts/fonts.css":
        "cda0a6f491afeab563953d599b475748a4a6d3651b9327d18321f21f9b7e97ac",
    "frontend/vendor/gsap.min.js":
        "28033e449a31ebcc396e5be8b13b63152bf03094288fb5867034321927bce087",
    "frontend/vendor/three/addons/postprocessing/EffectComposer.js":
        "d234e578618fa816955ebdc059c049c577e203e650e33cf22bde3f232c29e669",
    "frontend/vendor/three/addons/postprocessing/MaskPass.js":
        "328cf7db0da5d9be83ffe39d54b01d5ac1fddf108cc98182ddbb056f5c8b537f",
    "frontend/vendor/three/addons/postprocessing/OutputPass.js":
        "deb77aa9f28cfaa8c9f4d029edc04675ef33897bb9ba15fbc1465e06bba71a55",
    "frontend/vendor/three/addons/postprocessing/Pass.js":
        "b3c6128340eaa37e40a6a2f1b738e894c855239417d50959759b34a2b5e89f92",
    "frontend/vendor/three/addons/postprocessing/RenderPass.js":
        "1c90c085312871c4bcdccfcf519499c6276dd503363fcf7cb7f703add45cf4a2",
    "frontend/vendor/three/addons/postprocessing/ShaderPass.js":
        "3b28a1ee27e0eb96c0eab137a1f442ccf127a926904eced2d51e125ec44af781",
    "frontend/vendor/three/addons/postprocessing/UnrealBloomPass.js":
        "8f09315c0cec117a0ca2494d3e3586035b3c4323d6dcb037537cc51b04c3cdba",
    "frontend/vendor/three/addons/shaders/CopyShader.js":
        "4e3346db194db56a596cd074e9bdb39fb5eb52040c333e0d29dc4eb1324d3b1d",
    "frontend/vendor/three/addons/shaders/LuminosityHighPassShader.js":
        "3d841cc594a0c1767d1b0185720b32761a0133c5f1b70b56658e28f2fb9b7900",
    "frontend/vendor/three/addons/shaders/OutputShader.js":
        "c943c8fb3f6f1c3d22b475a237bc64b19160244ff3a3f617729a99dd7106202c",
    "frontend/vendor/three/three.module.js":
        "313203957197800a1dfa954cfde84103be12bcd8e33aeee07be04216002b2e6d",
}
IMPORTS = [re.compile(p) for p in (
    r"""\bimport\s+(?:[\w$*{}\s,]+?\s+from\s+)?['"]([^'"]+)['"]""",
    r"""\bexport\s+(?:\*(?:\s+as\s+[\w$]+)?|\{[^}]*\})\s+from\s+['"]([^'"]+)['"]""",
    r"""\bimport\(\s*['"]([^'"]+)['"]\s*\)""")]
CSS_REFS = [re.compile(p, re.I) for p in (r"""@import\s+(?:url\()?\s*['"]?([^'")\s;]+)""",
                                           r"""url\(\s*['"]?([^'")]+?)['"]?\s*\)""")]


def imports_in(js: str) -> list:
    return [m.group(1) for rx in IMPORTS for m in rx.finditer(js)]


def css_refs_in(css: str) -> list:
    return [m.group(1) for rx in CSS_REFS for m in rx.finditer(css)]


class _Page(html.parser.HTMLParser):
    """What a page loads, read from its markup: (kind, reference) pairs, and the import map it declares."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs, self.importmap, self._script, self._style, self._text = [], {}, None, False, []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "script":
            if a.get("src"):
                self.refs.append(("script", a["src"]))
            self._script, self._text = a.get("type", "").lower(), []
        elif tag == "link":
            rel = set(a.get("rel", "").lower().split())
            if rel & {"stylesheet", "modulepreload"} or ("preload" in rel and a.get("as") in ("script", "style")):
                self.refs.append(("link " + " ".join(sorted(rel)), a.get("href", "")))
        elif tag == "style":
            self._style, self._text = True, []

    def handle_data(self, data):
        if self._script is not None or self._style:
            self._text.append(data)

    def handle_endtag(self, tag):
        text = "".join(self._text)
        if tag == "script" and self._script is not None:
            if self._script == "importmap":
                self.importmap = json.loads(text or "{}")
                for key, value in (self.importmap.get("imports") or {}).items():
                    # a prefix entry names a folder: it is held to the instance's origin, and each import through
                    # it is fetched where it is made
                    self.refs.append(("import map prefix" if key.endswith("/") else "import map", value))
            elif text.strip():
                self.refs += [("inline import", ref) for ref in imports_in(text)]
            self._script = None
        elif tag == "style" and self._style:
            self.refs += [("inline style", ref) for ref in css_refs_in(text)]
            self._style = False


def resolve_bare(name: str, importmap: dict) -> "str | None":
    """A bare import through the page's import map (an exact entry, else the longest entry that is a prefix and ends
    in a slash); None when the map does not name it."""
    imports = importmap.get("imports") or {}
    if name in imports:
        return imports[name]
    prefixes = sorted((k for k in imports if k.endswith("/") and name.startswith(k)), key=len, reverse=True)
    return imports[prefixes[0]] + name[len(prefixes[0]):] if prefixes else None


def is_bare(ref: str) -> bool:
    return not ref.startswith(("/", "./", "../")) and ":" not in ref.split("/")[0]


def check_pages(pages: dict, get) -> "tuple[list, int]":
    """(findings, references read) for {name: markup}, with `get(path) -> (status, text)` asking the instance."""
    findings, seen, queue = [], set(), []
    for name, markup in pages.items():
        page = _Page()
        page.feed(markup)
        for kind, ref in page.refs:
            target = ref
            if kind in ("inline import",) and is_bare(ref):
                target = resolve_bare(ref, page.importmap)
                if target is None:
                    findings.append(f"{name}: a bare import its import map does not name: {ref}")
                    continue
            queue.append((name, kind, ref, urljoin(ORIGIN, target), page.importmap))
    count = 0
    while queue:
        where, kind, ref, url, importmap = queue.pop(0)
        count += 1
        parts = urlsplit(url)
        if f"{parts.scheme}://{parts.netloc}/" != ORIGIN:
            findings.append(f"{where}: {kind} {ref} is not served by the instance")
            continue
        if kind == "import map prefix":
            continue
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        if path in seen:
            continue
        seen.add(path)
        status, text = get(path)
        if status != 200:
            findings.append(f"{where}: {kind} {ref}: the instance answers {status} for {path}")
            continue
        if parts.path.endswith((".js", ".mjs")):
            for inner in imports_in(text):
                target = resolve_bare(inner, importmap) if is_bare(inner) else inner
                if target is None:
                    findings.append(f"{path}: a bare import the import map does not name: {inner}")
                    continue
                queue.append((path, "import", inner, urljoin(url, target), importmap))
        elif parts.path.endswith(".css"):
            queue += [(path, "stylesheet reference", inner, urljoin(url, inner), importmap)
                      for inner in css_refs_in(text)]
    return findings, count


def committed(path: str) -> bytes:
    done = _proc.run(["git", "cat-file", "blob", f":{path}"], cwd=REPO, capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


def check_pins(files: dict, pins: dict) -> list:
    """{path: committed bytes} against {path: sha256}: every file pinned, every pin a file, every hash its own."""
    findings = [f"unpinned: {p}" for p in sorted(set(files) - set(pins))]
    findings += [f"a pin with no file: {p}" for p in sorted(set(pins) - set(files))]
    findings += [f"changed: {p}" for p in sorted(set(files) & set(pins))
                 if hashlib.sha256(files[p]).hexdigest() != pins[p]]
    return findings


@pytest.fixture(scope="module")
def instance(tmp_path_factory):
    from fastapi.testclient import TestClient
    from backend.server import create_app, create_services
    env = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("w16_s2")
    env.setenv("NEXUS_API_TOKEN", TOKEN)
    env.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    client = TestClient(create_app(create_services(
        kb_db_path=tmp / "kb.db", chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
        archive_db_path=tmp / "a.db", snapshots_dir=tmp / "snap")))

    def get(path):
        r = client.get(path, headers={"Authorization": f"Bearer {TOKEN}"})
        return r.status_code, r.text
    yield get
    env.undo()


def tracked_pages() -> dict:
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked_frontends()}


def reference_failures(pages: dict, get) -> list:
    findings, count = check_pages(pages, get)
    print(f"\nS2 population: {len(pages)} page(s), {count} reference(s) followed")
    return (["a population of zero fails"] if not pages or not count else []) + findings


def pin_failures(files: dict, pins: dict) -> list:
    print(f"\nS2 population: {len(files)} vendored file(s), {len(pins)} pin(s)")
    return (["a population of zero fails"] if not files else []) + check_pins(files, pins)


def vendored() -> dict:
    return {p.relative_to(REPO).as_posix(): committed(p.relative_to(REPO).as_posix()) for p in tracked("frontend/vendor")}


def test_s2_every_script_and_stylesheet_is_the_instances(instance):
    assert reference_failures(tracked_pages(), instance) == []


def test_s2_every_vendored_file_is_pinned():
    assert pin_failures(vendored(), VENDOR_SHA256) == []


# --- witnesses ----------------------------------------------------------------------------------------------------

CONSOLE = "frontend/nexus_ui.html"
PLANTS = [
    ("the operator's cdnjs script tag",
     '<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.8.5/d3.min.js"></script>', "is not served"),
    ("a script with no scheme of its own", '<script src="//unpkg.com/planted@1/planted.js"></script>', "is not served"),
    ("a scheme in capitals", '<script src="HTTPS://cdn.example.net/planted.js"></script>', "is not served"),
    ("a script in a data URI", '<script src="data:text/javascript,void 0"></script>', "is not served"),
    ("a stylesheet from elsewhere",
     '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Syne">', "is not served"),
    ("a module preloaded from elsewhere",
     '<link rel="modulepreload" href="https://cdn.jsdelivr.net/npm/planted/+esm">', "is not served"),
    ("a script preloaded from elsewhere",
     '<link rel="preload" as="script" href="https://static.planted.test/a.js">', "is not served"),
    ("an import map entry from elsewhere",
     '<script type="importmap">{"imports": {"planted": "https://esm.sh/planted"}}</script>', "is not served"),
    ("an import map prefix from elsewhere",
     '<script type="importmap">{"imports": {"planted/": "https://cdn.planted.test/x/"}}</script>', "is not served"),
    ("a module's import from elsewhere",
     '<script type="module">import planted from "https://cdn.skypack.dev/planted";</script>', "is not served"),
    ("a dynamic import from elsewhere", '<script>import("https://ga.jspm.io/npm:planted.js");</script>',
     "is not served"),
    ("an inline style's import from elsewhere",
     '<style>@import url("https://fonts.googleapis.com/css2?family=Space+Mono");</style>', "is not served"),
    ("an inline style's import as a bare string", '<style>@import "https://planted-styles.test/a.css";</style>',
     "is not served"),
    ("a path the instance does not serve", '<script src="/vendor/planted-missing.js"></script>', "answers 404"),
    ("a bare import no import map names", '<script type="module">import x from "planted-bare";</script>',
     "a bare import its import map does not name"),
]


@pytest.mark.parametrize("what, plant, said", PLANTS, ids=[p[0].replace(" ", "-") for p in PLANTS])
def test_s2_witness_a_planted_reference_is_named(instance, what, plant, said):
    pages = tracked_pages()
    pages[CONSOLE] = pages[CONSOLE].replace("</head>", plant + "\n</head>", 1)
    findings, _count = check_pages(pages, instance)
    assert any(said in f for f in findings), (what, findings)


def test_s2_witness_a_served_stylesheet_that_loads_from_elsewhere():
    served = {"/": "", "/vendor/planted.css": "@font-face { src: url(https://fonts.gstatic.com/s/planted.woff2); }"}
    findings, _count = check_pages({"planted.html": '<link rel="stylesheet" href="/vendor/planted.css">'},
                                   lambda path: (200, served[path]) if path in served else (404, ""))
    assert findings == ["/vendor/planted.css: stylesheet reference https://fonts.gstatic.com/s/planted.woff2 is not "
                        "served by the instance"], findings


def test_s2_witness_a_served_script_that_imports_from_elsewhere():
    served = {"/vendor/a.js": "import { x } from './b.js';", "/vendor/b.js": "export * from 'https://esm.run/planted';"}
    findings, count = check_pages({"planted.html": '<script type="module" src="/vendor/a.js"></script>'},
                                  lambda path: (200, served[path]) if path in served else (404, ""))
    assert findings == ["/vendor/b.js: import https://esm.run/planted is not served by the instance"], findings
    assert count == 3


def test_s2_witness_the_pins_three_faults():
    files = {"frontend/vendor/a.js": b"a", "frontend/vendor/b.js": b"b"}
    pins = {"frontend/vendor/a.js": hashlib.sha256(b"a!").hexdigest(), "frontend/vendor/gone.js": "0" * 64}
    assert check_pins(files, pins) == ["unpinned: frontend/vendor/b.js", "a pin with no file: frontend/vendor/gone.js",
                                       "changed: frontend/vendor/a.js"]


def test_s2_witness_a_population_of_zero(instance):
    assert reference_failures({}, instance) == ["a population of zero fails"]
    assert reference_failures({"planted.html": "<p>nothing loaded</p>"}, instance) == ["a population of zero fails"]
    assert pin_failures({}, VENDOR_SHA256)[0] == "a population of zero fails"
