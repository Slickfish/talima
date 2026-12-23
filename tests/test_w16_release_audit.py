"""W16 part 6c (run/specs/W16.md E28, E29; W16's row Patch applications): the release's audit and its SBOM.

`requirements.txt` floats but for four pins, so an image is whatever resolved on the day it was built. A release
therefore audits and lists the image it built: `pip freeze --all` from inside it is the list, `pip-audit` reads
that list against the advisory database (no resolution: the versions are the image's), and the CycloneDX SBOM is
written from the same list. `scripts/release_audit.py` decides what the audit's report means for the release.

WHAT IS HELD
    A1  The decision. A release is accepted when every distribution of the list was audited (same names, same
        versions, none skipped) and every advisory reported is answered for in `deploy/advisories_answered.json`
        and has no fixed version published. It is refused, by name, for: an advisory with no answer; an answered
        advisory once a fixed version is published (the answer was "we cannot upgrade", and now we can); a
        distribution the audit skipped, did not list, or listed at another version; a distribution it lists that
        the image does not ship; a line of the list that is not `name==version`; an empty list or an empty report;
        an SBOM that is not CycloneDX or does not list exactly the image's distributions. Exit 0 accepted, 1
        refused, 2 when the audit could not be made or read: never 0. An answer nothing reported any more is
        said, and refuses nothing.
    A2  The answers (`deploy/advisories_answered.json`). Each names its package, the advisory's ids (a CVE, a
        GHSA or a PYSEC id), why NEXUS is not exposed, the test that holds that reason, and the day it was
        answered; the test it names exists. The audit of 4 December (of the image built after part 6b's
        upgrade), kept as pip-audit wrote it for chromadb and for pip, is accepted with these answers and
        refused without any one of them.
    A3  The reason the four advisories of chromadb are answered with: no Chroma server runs, and nothing a
        request sends reaches a collection's configuration. Over the tracked backend, scripts and start.py: the
        package is imported as `import chromadb` alone; the only thing taken from it is `PersistentClient`; a
        collection is made with a name and a literal metadata and nothing else; no string is the server's command.
        Over the compose files: every service's image is one of those answered for here.
    A4  The release's own tools (`deploy/release-tools.txt`): every line an exact pin with at least one sha256
        hash, the two tools of `deploy/release-tools.in` among them at the versions it names.
    A5  The reason Pillow's one advisory is answered with (Ruling 23): the flaw is in its `ImageMath`, and nothing
        but Pillow names that module or its extension. Read over every Python file and compiled file of every
        distribution `requirements.txt` brings here, by each one's own metadata, extras followed; and NEXUS's own
        code does not name Pillow. The audit that reported it is accepted with the answer and refused without it.
    Witnesses plant what each rule's source does not name; each asserts the refusal, or the guard's own failure.
WHAT IS NOT HELD
    That the advisory database is complete or right. That pip-audit, run by the release, is the version locked
    (the lock is what `--require-hashes` installs; the workflow is held by tests/test_w3_ci.py and
    tests/test_public_names.py). The image's operating-system packages, which the SBOM does not list. The bundles'
    own resolutions on their runners. For A5, a name put together while a program runs.
"""
from __future__ import annotations

import ast
import copy
import datetime
import functools
import importlib.machinery
import importlib.metadata
import json
import os
import re
import stat
import sys
from pathlib import Path

import pytest
import yaml

from tests import _proc
from tests._tracked import REPO, tracked, tracked_backend, tracked_scripts

SCRIPT = REPO / "scripts" / "release_audit.py"
ANSWERS = REPO / "deploy" / "advisories_answered.json"
LOCK, LOCK_IN = REPO / "deploy" / "release-tools.txt", REPO / "deploy" / "release-tools.in"
FIXTURE = REPO / "tests" / "fixtures" / "w16" / "pip_audit_2026-12-04.json"
ADVISORY_ID = re.compile(r"CVE-\d{4}-\d{4,}|GHSA(?:-[23456789cfghjmpqrvwx]{4}){3}|PYSEC-\d{4}-\d+")


def load_script():
    import importlib.util
    assert SCRIPT.is_file(), f"{SCRIPT} is missing"
    spec = importlib.util.spec_from_file_location("release_audit", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def answers() -> list:
    return json.loads(ANSWERS.read_text(encoding="utf-8"))["answers"]


def dep(name: str, version: str, *vulns) -> dict:
    return {"name": name, "version": version, "vulns": list(vulns)}


def vuln(identifier: str, *aliases, fix=()) -> dict:
    return {"id": identifier, "aliases": list(aliases), "fix_versions": list(fix), "description": "planted"}


FROZEN = "alpha==1.0\nBeta_Pkg==2.5\ngamma==0.3.1\n"
CLEAN = {"dependencies": [dep("alpha", "1.0"), dep("beta-pkg", "2.5"), dep("gamma", "0.3.1")], "fixes": []}
ANSWER = {"package": "gamma", "ids": ["CVE-2026-11111", "GHSA-2222-3333-4444"], "why": "planted: the code is not run",
          "held_by": "tests/test_w16_release_audit.py::test_a3_no_chroma_server_runs", "answered": "2026-12-04"}


def decide(script, audit, frozen=FROZEN, answered=(), sbom=None):
    decision = script.decide(script.frozen(frozen), audit, list(answered), sbom)
    return decision.code, "\n".join(decision.lines)


# ---------------------------------------------------------------- A1: the decision

def test_a1_a_clean_audit_of_everything_the_image_ships_is_accepted():
    script = load_script()
    code, said = decide(script, CLEAN)
    assert code == 0 and "accepted" in said.splitlines()[-1] and "3 distribution" in said, said


def _with(audit: dict, name: str, *vulns) -> dict:
    planted = copy.deepcopy(audit)
    next(d for d in planted["dependencies"] if d["name"] == name)["vulns"] = list(vulns)
    return planted


def test_a1_witness_an_advisory_nothing_answers_for_refuses_the_release():
    script = load_script()
    audit = _with(CLEAN, "gamma", vuln("PYSEC-2026-77", "CVE-2026-11111", fix=["0.3.2"]))
    code, said = decide(script, audit)
    assert code == 1 and "refused" in said.splitlines()[-1], said
    assert "gamma 0.3.1" in said and "CVE-2026-11111" in said and "0.3.2" in said, said
    code, said = decide(script, _with(CLEAN, "gamma", vuln("PYSEC-2026-77", "CVE-2026-11111")), answered=[
        {**ANSWER, "package": "alpha"}])
    assert code == 1 and "no answer" in said, "an answer for another package answers nothing here"
    code, said = decide(script, _with(CLEAN, "gamma", vuln("GHSA-9999-8888-7777")), answered=[ANSWER])
    assert code == 1 and "GHSA-9999-8888-7777" in said, "an answer for another advisory answers nothing here"


def test_a1_an_answered_advisory_with_no_fix_published_is_accepted_and_said():
    script = load_script()
    audit = _with(CLEAN, "gamma", vuln("PYSEC-2026-77", "CVE-2026-11111"), vuln("GHSA-2222-3333-4444"))
    code, said = decide(script, audit, answered=[ANSWER])
    assert code == 0 and "accepted" in said.splitlines()[-1], said
    assert "answered" in said and "planted: the code is not run" in said and "gamma 0.3.1" in said, said
    assert said.count("planted: the code is not run") == 2, "each advisory is said with its answer"


def test_a1_witness_an_answer_stops_counting_once_a_fixed_version_is_published():
    script = load_script()
    audit = _with(CLEAN, "gamma", vuln("PYSEC-2026-77", "CVE-2026-11111", fix=["0.4.0"]))
    code, said = decide(script, audit, answered=[ANSWER])
    assert code == 1 and "refused" in said.splitlines()[-1], said
    assert "0.4.0" in said and "upgrade" in said and "gamma 0.3.1" in said, said


def test_a1_the_same_advisory_reported_twice_is_one_and_a_stale_answer_refuses_nothing():
    script = load_script()
    twice = _with(CLEAN, "gamma", vuln("PYSEC-2026-77", "CVE-2026-11111"), vuln("PYSEC-2026-77", "CVE-2026-11111"))
    code, said = decide(script, twice, answered=[ANSWER])
    assert code == 0 and said.count("planted: the code is not run") == 1, said
    code, said = decide(script, CLEAN, answered=[ANSWER])
    assert code == 0 and "no longer reported" in said and "gamma" in said, said


COVERAGE = [
    ("a distribution the audit skipped",
     lambda a: a["dependencies"].__setitem__(1, {"name": "beta-pkg", "skip_reason": "not on PyPI"}), "beta-pkg"),
    ("a distribution the audit does not list", lambda a: a["dependencies"].pop(0), "alpha"),
    ("a distribution audited at another version", lambda a: a["dependencies"][2].update(version="0.3.0"), "gamma"),
    ("a distribution the image does not ship", lambda a: a["dependencies"].append(dep("delta", "9")), "delta"),
    ("a report of nothing", lambda a: a.update(dependencies=[]), "nothing"),
    ("a report with no list at all", lambda a: a.pop("dependencies"), "nothing"),
    ("a dependency that is not an object", lambda a: a["dependencies"].append("epsilon==1"), "not"),
]


@pytest.mark.parametrize("what, plant, named", COVERAGE, ids=[c[0] for c in COVERAGE])
def test_a1_witness_an_audit_that_is_not_of_the_whole_image_refuses_the_release(what, plant, named):
    script = load_script()
    audit = copy.deepcopy(CLEAN)
    plant(audit)
    code, said = decide(script, audit)
    assert code == 1 and "refused" in said.splitlines()[-1] and named in said, (what, said)


@pytest.mark.parametrize("what, text", [
    ("a direct reference", "alpha==1.0\nbeta-pkg @ https://example.org/beta-2.5.tar.gz\ngamma==0.3.1\n"),
    ("an editable install", "alpha==1.0\n-e git+https://example.org/beta.git#egg=beta-pkg\ngamma==0.3.1\n"),
    ("a floating line", "alpha==1.0\nbeta-pkg>=2.5\ngamma==0.3.1\n"),
    ("the same name twice", "alpha==1.0\nalpha==1.1\nbeta-pkg==2.5\ngamma==0.3.1\n"),
    ("nothing", "\n# nothing\n"),
], ids=["a direct reference", "an editable install", "a floating line", "the same name twice", "nothing"])
def test_a1_witness_a_list_that_is_not_pinned_distributions_refuses_the_release(what, text):
    script = load_script()
    shipped = script.frozen(text)
    # An audit of exactly what was read from the list, so that nothing but the list itself can refuse.
    audit = {"dependencies": [dep(name, version) for name, version in shipped.distributions.items()], "fixes": []}
    decision = script.decide(shipped, audit, [], None)
    assert decision.code == 1 and "refused" in decision.lines[-1], (what, decision.lines)
    assert shipped.problems or not shipped.distributions, "the list itself is what is refused"


def _sbom(*components) -> dict:
    return {"bomFormat": "CycloneDX", "specVersion": "1.6",
            "components": [{"type": "library", "name": n, "version": v, "purl": f"pkg:pypi/{n}@{v}"}
                           for n, v in components]}


def test_a1_an_sbom_that_lists_exactly_what_ships_is_accepted_and_any_other_is_refused():
    script = load_script()
    good = _sbom(("alpha", "1.0"), ("beta-pkg", "2.5"), ("gamma", "0.3.1"))
    code, said = decide(script, CLEAN, sbom=good)
    assert code == 0 and "SBOM" in said, said
    plants = [
        ("one component missing", _sbom(("alpha", "1.0"), ("gamma", "0.3.1")), "beta-pkg"),
        ("one too many", _sbom(("alpha", "1.0"), ("beta-pkg", "2.5"), ("gamma", "0.3.1"), ("delta", "9")), "delta"),
        ("another version", _sbom(("alpha", "1.0"), ("beta-pkg", "2.6"), ("gamma", "0.3.1")), "beta-pkg"),
        ("another format", {**good, "bomFormat": "SPDX"}, "CycloneDX"),
        ("no components", {**good, "components": []}, "SBOM"),
        ("not an object", ["alpha"], "SBOM"),
    ]
    for what, planted, named in plants:
        code, said = decide(script, CLEAN, sbom=planted)
        assert code == 1 and "refused" in said.splitlines()[-1] and named in said, (what, said)


POSIX_ONLY = pytest.mark.skipif(os.name != "posix", reason="the stand-in for pip-audit is a script with a shebang; "
                                "the decision is held on every system by the tests above")
STAND_IN = """\
#!{python}
import json, sys
words = sys.argv[1:]
open({log!r}, "a", encoding="utf-8").write(json.dumps(words) + "\\n")
out = words[words.index("--output") + 1]
mode = {mode!r}
if mode == "crash":
    sys.stderr.write("ConnectionError: pypi.org did not answer\\n")
    sys.exit(2)
if mode == "silent":
    sys.exit(1)
report = {report}
open(out, "w", encoding="utf-8").write(json.dumps(report) if mode != "garbage" else "not json")
if mode == "report-then-crash":
    sys.exit(70)
sys.exit(1 if any(d.get("vulns") for d in report["dependencies"]) else 0)
"""


def _run_script(tmp_path, mode: str, report: dict, *extra) -> tuple:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "pip-audit.log"
    tool = bin_dir / "pip-audit"
    tool.write_text(STAND_IN.format(python=sys.executable, log=str(log), mode=mode, report=repr(report)),
                    encoding="utf-8")
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    frozen = tmp_path / "image-freeze.txt"
    frozen.write_text(FROZEN, encoding="utf-8")
    answered = tmp_path / "answers.json"
    answered.write_text(json.dumps({"answers": [ANSWER]}), encoding="utf-8")
    # A report left where this one is to be written, clean and complete: an audit that writes nothing must not
    # be read as this one.
    (tmp_path / "audit.json").write_text(json.dumps(CLEAN), encoding="utf-8")
    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
    done = _proc.run([sys.executable, str(SCRIPT), "--frozen", str(frozen), "--audit-out", str(tmp_path / "audit.json"),
                      "--answers", str(answered), *extra],
                     capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=tmp_path,
                     timeout=120)
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    return done.returncode, done.stdout + done.stderr, calls


@POSIX_ONLY
def test_a1_the_script_runs_pip_audit_on_the_list_alone_and_decides_on_its_report(tmp_path):
    code, said, calls = _run_script(tmp_path, "report", CLEAN)
    assert code == 0 and "accepted" in said, said
    (call,) = calls
    assert call[:2] == ["-r", str(tmp_path / "image-freeze.txt")], call
    assert {"--no-deps", "--disable-pip", "--strict"} <= set(call), "no resolution: the versions are the image's"
    assert call[call.index("--format") + 1] == "json" and "--ignore-vuln" not in call and "--fix" not in call, call
    answered = _with(CLEAN, "gamma", vuln("PYSEC-2026-77", "CVE-2026-11111"))
    code, said, _ = _run_script(tmp_path, "report", answered)
    assert code == 0 and "answered" in said, "pip-audit's own exit of 1 is not the decision"
    code, said, _ = _run_script(tmp_path, "report", _with(CLEAN, "alpha", vuln("PYSEC-2026-1", "CVE-2026-22222")))
    assert code == 1 and "alpha 1.0" in said and "refused" in said, said


@POSIX_ONLY
@pytest.mark.parametrize("mode", ["crash", "silent", "garbage", "report-then-crash"])
def test_a1_witness_an_audit_that_could_not_be_made_or_read_is_never_accepted(tmp_path, mode):
    code, said, calls = _run_script(tmp_path, mode, CLEAN)
    assert code == 2 and "accepted" not in said and len(calls) == 1, (mode, code, said)


@POSIX_ONLY
def test_a1_witness_answers_that_cannot_be_read_and_a_list_that_is_missing_are_never_accepted(tmp_path):
    code, said, _ = _run_script(tmp_path, "report", CLEAN, "--answers", str(tmp_path / "no-such-answers.json"))
    assert code == 2 and "accepted" not in said, said
    (tmp_path / "bad.json").write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")
    code, said, _ = _run_script(tmp_path, "report", CLEAN, "--answers", str(tmp_path / "bad.json"))
    assert code == 2 and "accepted" not in said, said
    code, said, _ = _run_script(tmp_path, "report", CLEAN, "--frozen", str(tmp_path / "no-such-list.txt"))
    assert code == 2 and "accepted" not in said, said


# ---------------------------------------------------------------- A2: the answers

@functools.lru_cache(maxsize=1)
def named_tests() -> frozenset:
    """`path::function` for every test function the tracked tests define."""
    found = set()
    for path in tracked("tests/test_*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                found.add(f"{path.relative_to(REPO).as_posix()}::{node.name}")
    return frozenset(found)


def answer_problems(entries: list, known_tests: set) -> list:
    problems = []
    for n, entry in enumerate(entries):
        where = f"answer {n} ({entry.get('package')!r})"
        if not isinstance(entry.get("package"), str) or not entry.get("package"):
            problems.append(f"{where}: names no package")
        ids = entry.get("ids")
        if not isinstance(ids, list) or not ids:
            problems.append(f"{where}: names no advisory")
        else:
            problems += [f"{where}: {i!r} is no CVE, GHSA or PYSEC id" for i in ids if not ADVISORY_ID.fullmatch(str(i))]
        if len(str(entry.get("why") or "")) < 40:
            problems.append(f"{where}: does not say why NEXUS is not exposed")
        if entry.get("held_by") not in known_tests:
            problems.append(f"{where}: the test it names, {entry.get('held_by')!r}, does not exist")
        try:
            datetime.date.fromisoformat(str(entry.get("answered")))
        except ValueError:
            problems.append(f"{where}: {entry.get('answered')!r} is no date")
        extra = sorted(set(entry) - {"package", "ids", "why", "held_by", "answered"})
        if extra:
            problems.append(f"{where}: carries {extra}")
    seen = [(e.get("package"), i) for e in entries for i in (e.get("ids") or [])]
    problems += [f"{p}: {i} is answered twice" for p, i in sorted({s for s in seen if seen.count(s) > 1})]
    return problems


def test_a2_every_answer_names_its_advisory_its_reason_and_the_test_that_holds_it():
    entries = answers()
    print(f"\nA2 population: {len(entries)} answer(s): {[(e['package'], e['ids'][0]) for e in entries]}")
    assert answer_problems(entries, named_tests()) == []


@pytest.mark.parametrize("what, change, named", [
    ("no reason", {"why": "not affected"}, "does not say why"),
    ("a test that does not exist", {"held_by": "tests/test_w16_release_audit.py::test_planted_nowhere"}, "does not exist"),
    ("a reason in place of an id", {"ids": ["the server is not run"]}, "no CVE, GHSA or PYSEC id"),
    ("no advisory", {"ids": []}, "names no advisory"),
    ("no date", {"answered": "today"}, "no date"),
    ("an expiry nobody reads", {"until": "2099-01-01"}, "carries"),
], ids=["no reason", "a test that does not exist", "a reason in place of an id", "no advisory", "no date",
        "an expiry nobody reads"])
def test_a2_witness_an_answer_that_does_not_answer_is_named(what, change, named):
    problems = answer_problems([{**ANSWER, **change}], named_tests())
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert named in str(refused.value), (what, problems)


def test_a2_the_audit_of_4_december_is_accepted_with_the_answers_and_refused_without_them():
    script = load_script()
    recorded = json.loads(FIXTURE.read_text(encoding="utf-8"))
    frozen = "".join(f"{d['name']}=={d['version']}\n" for d in recorded["dependencies"])
    reported = {(d["name"], v["id"]) for d in recorded["dependencies"] for v in d.get("vulns") or []}
    print(f"\nA2 the recorded audit: {len(recorded['dependencies'])} distributions, advisories {sorted(reported)}")
    assert {name for name, _ in reported} == {"chromadb"} and len(reported) == 4, "the audit after part 6b's upgrade"
    held = [a for a in answers() if a["package"] == "chromadb"]     # that audit's; orjson's came later (Ruling 17)
    code, said = decide(script, recorded, frozen=frozen, answered=held)
    assert code == 0 and said.count("answered") >= 4 and "no longer reported" not in said, said
    code, said = decide(script, recorded, frozen=frozen, answered=[])
    assert code == 1 and "chromadb 1.5.9" in said, said
    for entry in held:
        code, said = decide(script, recorded, frozen=frozen, answered=[a for a in held if a["ids"] != entry["ids"]])
        assert code == 1, f"without the answer for {entry['ids'][0]} the release is refused"


# ---------------------------------------------------------------- A3: no Chroma server

TAKEN_FROM_CHROMADB = {"PersistentClient"}
MAKES_A_COLLECTION = {"create_collection", "get_or_create_collection"}
COMPOSE_FILES = ["docker-compose.yml", "deploy/compose.identity-sim.yml"]
COMPOSE_IMAGES = {"${NEXUS_IMAGE:-ghcr.io/slickfish/talima}": "NEXUS itself", "caddy": "the TLS front and the relays",
                  "postgres": "the hosted profile's store", "ollama/ollama": "the model server",
                  "searxng/searxng": "the search profile's engine"}
SERVER_PROGRAM = re.compile(r"^(?:.*[\\/])?chroma(?:\.exe)?$")        # the first word of a command given as a list
SERVER_LINE = re.compile(r"\bchroma\s+run\b")                      # the command, written as one line for a shell


def shipped_python() -> list:
    return [*tracked_backend(), *tracked_scripts(), REPO / "start.py"]


def chroma_problems(name: str, source: str) -> tuple:
    """(problems, uses) for one module: every way it takes more from chromadb than the persistent client, makes a
    collection with more than a name and a literal metadata, or spells the server's command."""
    problems, uses = [], 0
    tree = ast.parse(source)
    bound = set()                                       # the names `chromadb` is bound to in this module
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "chromadb":
                    bound.add(alias.asname or "chromadb")
                    uses += 1
                elif alias.name.startswith("chromadb."):
                    problems.append(f"{name}:{node.lineno}: imports {alias.name}")
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "chromadb":
            problems.append(f"{name}:{node.lineno}: imports from {node.module}: "
                            f"{', '.join(a.name for a in node.names)}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in bound:
            uses += 1
            if node.attr not in TAKEN_FROM_CHROMADB:
                problems.append(f"{name}:{node.lineno}: takes chromadb.{node.attr}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in MAKES_A_COLLECTION:
            uses += 1
            keywords = {k.arg for k in node.keywords}
            if node.args or not keywords <= {"name", "metadata"}:
                problems.append(f"{name}:{node.lineno}: a collection made with "
                                f"{sorted(str(k) for k in keywords - {'name', 'metadata'}) or 'positional arguments'}")
            for k in node.keywords:
                if k.arg == "metadata" and not (isinstance(k.value, ast.Dict) and all(
                        isinstance(x, ast.Constant) for x in [*k.value.keys, *k.value.values])):
                    problems.append(f"{name}:{node.lineno}: a collection's metadata that is not a literal")
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and SERVER_LINE.search(node.value):
            problems.append(f"{name}:{node.lineno}: the string {node.value[:40]!r} is the server's command")
        if isinstance(node, (ast.List, ast.Tuple)) and node.elts and isinstance(node.elts[0], ast.Constant) \
                and isinstance(node.elts[0].value, str) and SERVER_PROGRAM.match(node.elts[0].value):
            problems.append(f"{name}:{node.lineno}: a command that begins {node.elts[0].value!r} is the server's command")
    bare = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in bound and isinstance(n.ctx, ast.Load)]
    attributed = [n.value for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                  and n.value.id in bound]
    problems += [f"{name}:{n.lineno}: the chromadb module handed on whole" for n in bare
                 if not any(n is a for a in attributed)]
    return problems, uses


def repository_of(image: str) -> str:
    """An image reference less its digest and its tag; a `${VAR:-default}` is one word, whatever it holds."""
    reference = image.split("@", 1)[0]
    masked = re.sub(r"\$\{[^}]*\}", lambda m: "\x00" * len(m.group(0)), reference)
    last = masked.rsplit("/", 1)[-1]
    return reference[:len(masked) - len(last) + last.rindex(":")] if ":" in last else reference


def compose_problems(name: str, text: str) -> tuple:
    problems, count = [], 0
    for service, spec in ((yaml.safe_load(text) or {}).get("services") or {}).items():
        image = str((spec or {}).get("image") or "")
        if not image:
            continue
        count += 1
        if repository_of(image) not in COMPOSE_IMAGES:
            problems.append(f"{name}: the service {service} runs {image}, which is not answered for here")
    return problems, count


def test_a3_no_chroma_server_runs():
    problems, uses, modules = [], 0, []
    for path in shipped_python():
        found, n = chroma_problems(path.relative_to(REPO).as_posix(), path.read_text(encoding="utf-8"))
        problems += found
        uses += n
        if n:
            modules.append(path.relative_to(REPO).as_posix())
    services = 0
    for name in COMPOSE_FILES:
        found, n = compose_problems(name, (REPO / name).read_text(encoding="utf-8"))
        problems += found
        services += n
    print(f"\nA3 population: {len(shipped_python())} shipped modules, {uses} uses of chromadb in {modules}; "
          f"{services} compose service(s) with an image")
    assert modules == ["backend/vector/chroma.py"] and uses >= 5, "non-vacuity: the one client, and its collections"
    assert services >= 5, "a population of zero fails"
    assert sorted(p.relative_to(REPO).as_posix() for p in tracked("docker-compose.yml", "deploy/compose*.yml")) \
        == sorted(COMPOSE_FILES), "every tracked compose file is read"
    assert problems == [], "\n".join(problems)


A3_PLANTS = [
    ("a client of a server", "import chromadb\nclient = chromadb.HttpClient(host='db', port=8000)\n", "HttpClient"),
    ("the server's settings", "import chromadb\ns = chromadb.Settings(chroma_server_host='0.0.0.0')\n", "Settings"),
    ("the server's own module", "import chromadb.server.fastapi\n", "chromadb.server"),
    ("its application, by a from-import", "from chromadb.app import app\n", "chromadb.app"),
    ("the client under another name", "import chromadb as db\nclient = db.AsyncHttpClient()\n", "AsyncHttpClient"),
    ("a model repository named by a request",
     "import chromadb\nc = chromadb.PersistentClient(path='x')\nc.get_or_create_collection(name='n', "
     "embedding_function=make(request.repository))\n", "embedding_function"),
    ("a configuration from a request",
     "import chromadb\nc = chromadb.PersistentClient(path='x')\nc.create_collection(name='n', configuration=body)\n",
     "configuration"),
    ("a metadata that is not a literal",
     "import chromadb\nc = chromadb.PersistentClient(path='x')\nc.create_collection(name='n', metadata=body)\n",
     "not a literal"),
    ("the server started as a child", "import subprocess\nsubprocess.Popen(['chroma', 'run', '--path', 'data'])\n",
     "server's command"),
    ("the server started through a shell", "import os\nos.system('chroma  run --host 0.0.0.0')\n", "server's command"),
    ("the module handed to something that could take anything from it",
     "import chromadb\nstart(chromadb)\n", "handed on whole"),
]


@pytest.mark.parametrize("what, source, named", A3_PLANTS, ids=[p[0] for p in A3_PLANTS])
def test_a3_witness_a_module_that_could_run_or_configure_a_server_is_named(what, source, named):
    problems, _uses = chroma_problems("planted.py", source)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], "\n".join(problems)
    assert named in str(refused.value), (what, problems)


def test_a3_witness_a_compose_service_that_is_not_answered_for_is_named_and_the_real_use_passes():
    for image in ("chromadb/chroma:1.5.9", "qdrant/qdrant:v1.15", "ghcr.io/chroma-core/chroma@sha256:" + "a" * 64):
        problems, _ = compose_problems("planted.yml", f"services:\n  vectors:\n    image: {image}\n")
        with pytest.raises(AssertionError):
            assert problems == [], problems
    good = ("services:\n  a:\n    image: caddy:2.11.9\n  b:\n    image: ${NEXUS_IMAGE:-ghcr.io/slickfish/talima}:"
            "${NEXUS_TAG:-latest}\n  c:\n    image: postgres:16.15@sha256:" + "b" * 64 + "\n  d:\n    build: .\n")
    assert compose_problems("planted.yml", good) == ([], 3)
    real = ("import chromadb\nclient = chromadb.PersistentClient(path=str(p))\n"
            "coarse = client.get_or_create_collection(name=COARSE, metadata={'hnsw:space': 'cosine'})\n")
    assert chroma_problems("planted.py", real) == ([], 3)


# ---------------------------------------------------------------- A4: the release's own tools

LOCK_LINE = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[A-Za-z0-9._,-]+\])?==(?P<version>[A-Za-z0-9][A-Za-z0-9.!+_-]*)$")


def lock_requirements(text: str) -> tuple:
    """({normalised name: (version, number of sha256 hashes)}, problems) for a hashed requirements file."""
    found, problems = {}, []
    logical = re.sub(r"\\\n", " ", text)
    for raw in logical.splitlines():
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        words = line.split()
        match = LOCK_LINE.match(words[0])
        if not match:
            problems.append(f"not an exact pin: {words[0]!r}")
            continue
        hashes = [w for w in words[1:] if re.fullmatch(r"--hash=sha256:[0-9a-f]{64}", w)]
        others = [w for w in words[1:] if w not in hashes]
        name = re.sub(r"[-_.]+", "-", match["name"]).lower()
        if not hashes:
            problems.append(f"{name}: no sha256 hash")
        if others:
            problems.append(f"{name}: carries {others}")
        if name in found:
            problems.append(f"{name}: pinned twice")
        found[name] = (match["version"], len(hashes))
    return found, problems


def lock_problems(lock_text: str, in_text: str) -> list:
    found, problems = lock_requirements(lock_text)
    wanted, in_problems = {}, []
    for raw in in_text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        match = LOCK_LINE.match(line)
        if not match:
            in_problems.append(f"the tools' own list: not an exact pin: {line!r}")
            continue
        wanted[re.sub(r"[-_.]+", "-", match["name"]).lower()] = match["version"]
    if not wanted:
        in_problems.append("the tools' own list names nothing")
    for name, version in wanted.items():
        if found.get(name, (None, 0))[0] != version:
            in_problems.append(f"{name}: the list says {version}, the lock {found.get(name, (None, 0))[0]}")
    return problems + in_problems


def test_a4_every_tool_the_release_installs_is_pinned_and_hashed():
    lock, source = LOCK.read_text(encoding="utf-8"), LOCK_IN.read_text(encoding="utf-8")
    found, _ = lock_requirements(lock)
    print(f"\nA4 population: {len(found)} pinned distribution(s), {sum(n for _v, n in found.values())} hashes")
    assert len(found) >= 2 and {"pip-audit", "cyclonedx-bom"} <= set(found), "a population of zero fails"
    assert lock_problems(lock, source) == []


@pytest.mark.parametrize("what, lock, source, named", [
    ("a line with no hash", "a==1 --hash=sha256:" + "a" * 64 + "\nb==2\n", "a==1\n", "b: no sha256 hash"),
    ("a floating line", "a==1 --hash=sha256:" + "a" * 64 + "\nb>=2 --hash=sha256:" + "b" * 64 + "\n", "a==1\n",
     "not an exact pin"),
    ("a hash of another kind", "a==1 --hash=md5:" + "a" * 32 + "\n", "a==1\n", "no sha256 hash"),
    ("a tool at another version than its list", "a==1 \\\n    --hash=sha256:" + "a" * 64 + "\n", "a==2\n", "the list says 2"),
    ("a tool the lock does not hold", "a==1 --hash=sha256:" + "a" * 64 + "\n", "a==1\nb==3\n", "b: the list says 3"),
    ("an index of another's choosing", "--index-url https://example.org/simple\na==1 --hash=sha256:" + "a" * 64 + "\n",
     "a==1\n", "not an exact pin"),
    ("an empty list", "a==1 --hash=sha256:" + "a" * 64 + "\n", "\n", "names nothing"),
], ids=["a line with no hash", "a floating line", "a hash of another kind", "another version than its list",
        "a tool the lock does not hold", "an index of another's choosing", "an empty list"])
def test_a4_witness_a_tool_that_is_not_pinned_and_hashed_is_named(what, lock, source, named):
    problems = lock_problems(lock, source)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert named in str(refused.value), (what, problems)


# ---------------------------------------------------------------- A5: Pillow's ImageMath

IMAGEMATH = re.compile(rb"ImageMath|_imagingmath")                    # the module, and the extension it is made of
PILLOW = re.compile(rb"\bPIL\b|\bpillow\b", re.I)
COMPILED = tuple({*importlib.machinery.EXTENSION_SUFFIXES, ".so", ".pyd", ".dll", ".dylib"})


def brought_in(requirements: str) -> dict:
    """{name: distribution} of what these requirements bring to this environment, each one's own followed, with the
    extras asked for. One that is another platform's is not installed, and holds nothing here."""
    from packaging.requirements import Requirement
    normalised = load_script().normalised
    todo = [(Requirement(line), "") for line in (raw.split("#", 1)[0].strip() for raw in requirements.splitlines()) if line]
    found, seen = {}, set()
    while todo:
        asked, extra = todo.pop()
        if asked.marker is not None and not asked.marker.evaluate({"extra": extra}):
            continue
        name = normalised(asked.name)
        for extra in {"", *asked.extras} - {e for n, e in seen if n == name}:
            seen.add((name, extra))
            try:
                found[name] = importlib.metadata.distribution(name)
            except importlib.metadata.PackageNotFoundError:
                break
            todo += [(Requirement(line), extra) for line in found[name].requires or []]
    return found


def names_imagemath(distribution) -> list:
    """The distribution's own files, Python and compiled, that name it; a distribution that lists none is an error."""
    files = list(distribution.files or [])
    assert files, f"{distribution.metadata['Name']} lists no file, so nothing of it was read"
    return [str(f) for f in files if str(f).endswith((".py", *COMPILED)) and Path(distribution.locate_file(f)).is_file()
            and IMAGEMATH.search(Path(distribution.locate_file(f)).read_bytes())]


def a5_assert(distributions: dict, own: list) -> dict:
    """Nothing but Pillow names its ImageMath, and no module of `own` names Pillow. What names it, by distribution."""
    named = {name: names_imagemath(held) for name, held in sorted(distributions.items())}
    problems = [f"{name}: {f} names Pillow's ImageMath" for name, files in named.items() if name != "pillow" for f in files]
    problems += [f"{path.name}: NEXUS's own code names Pillow" for path in own if PILLOW.search(path.read_bytes())]
    assert problems == [], "\n".join(problems)
    return named


def test_a5_nothing_but_pillow_names_imagemath():
    from packaging.requirements import Requirement
    distributions = brought_in((REPO / "requirements.txt").read_text(encoding="utf-8"))
    named = a5_assert(distributions, shipped_python())
    assert "pillow" in {Requirement(r).name.lower() for r in distributions["llama-index-core"].requires}, "why it is there"
    print(f"\nA5 population: {len(distributions)} distributions the requirements bring, {len(shipped_python())} shipped "
          f"modules; Pillow {distributions['pillow'].version} names it in {named['pillow']}")
    assert len(distributions) > 100 and {"llama-index-core", "chromadb", "langgraph"} <= set(distributions)
    assert any(name.endswith("ImageMath.py") for name in named["pillow"]) and any(
        name.endswith(COMPILED) for name in named["pillow"]), "non-vacuity: Pillow's own two are seen"


def planted(folder: Path, name: str, held: dict, listed: bool = True):
    """A distribution as pip leaves one: its files, its metadata and, when `listed`, the record of them."""
    info = folder / f"{name}-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n", encoding="utf-8")
    for path, data in held.items():
        (folder / path).write_bytes(data)
    if listed:
        (info / "RECORD").write_text("".join(f"{path},,\n" for path in held), encoding="utf-8")
    return importlib.metadata.Distribution.at(info)


@pytest.mark.parametrize("what, path, data, listed, said", [
    ("under another name", "sums.py", b"from PIL import ImageMath as arithmetic\n", True, "other: sums.py names"),
    ("by a string", "late.py", b"import importlib\nm = importlib.import_module('PIL.ImageMath')\n", True, "other: late.py names"),
    ("by its extension alone", "direct.py", b"import PIL._imagingmath as quick\n", True, "other: direct.py names"),
    ("from compiled code", "fast" + importlib.machinery.EXTENSION_SUFFIXES[0], b"\x7fELF\x00PIL.ImageMath\x00", True,
     "other: fast"),
    ("in a distribution that keeps no list of its files", "sums.py", b"from PIL import ImageMath\n", False, "lists no file"),
], ids=["under another name", "by a string", "by its extension alone", "from compiled code", "no list of its files"])
def test_a5_witness_a_distribution_that_could_call_it_is_named(tmp_path, what, path, data, listed, said):
    with pytest.raises(AssertionError) as refused:
        a5_assert({"other": planted(tmp_path, "other", {path: data}, listed)}, [])
    assert said in str(refused.value), (what, str(refused.value))


@pytest.mark.parametrize("source", ["from PIL import Image\n", "import PIL.Image as im\n", "NEEDS = ['pillow>=13']\n",
                                    "opener = __import__('PIL')\n"])
def test_a5_witness_a_module_of_nexus_that_names_pillow_is_named(tmp_path, source):
    (tmp_path / "opens_pictures.py").write_text(source, encoding="utf-8")
    with pytest.raises(AssertionError, match="opens_pictures.py: NEXUS's own code names Pillow"):
        a5_assert({}, [tmp_path / "opens_pictures.py"])


def test_a5_witness_the_use_of_pillows_other_parts_is_not_a_problem(tmp_path):
    other = planted(tmp_path, "other", {"shows.py": b"from PIL import Image\nImage.new('I', (1, 1))\n", "notes.txt": b"ImageMath"})
    assert a5_assert({"other": other}, []) == {"other": []}


def test_a5_the_audit_of_22_december_is_accepted_with_pillows_answer_and_refused_without_it():
    script, frozen = load_script(), "pillow==13.0.0\n"
    ids = ["CVE-2026-137940", "GHSA-rr9w-vmjp-9cg9"]
    reported = lambda *fix: {"dependencies": [dep("pillow", "13.0.0", vuln(*ids, fix=fix))]}
    held = [a for a in answers() if a["package"] == "pillow"]
    assert [(a["ids"], a["held_by"]) for a in held] == [
        (ids, "tests/test_w16_release_audit.py::test_a5_nothing_but_pillow_names_imagemath")]
    code, said = decide(script, reported(), frozen=frozen, answered=held)
    assert code == 0 and "answered  pillow 13.0.0" in said and "no longer reported" not in said, said
    code, said = decide(script, reported(), frozen=frozen, answered=[a for a in answers() if a["package"] != "pillow"])
    assert code == 1 and "no fixed version is published" in said, said
    code, said = decide(script, reported("13.0.1"), frozen=frozen, answered=held)
    assert code == 1 and "13.0.1 is published now" in said, said
