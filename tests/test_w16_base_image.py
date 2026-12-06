"""W16 part 6a (run/specs/W16.md E27; W16's row Patch operating systems): the image's base is named by its digest
and watched.

`python:3.11-slim` is a tag: whoever publishes under it decides what the next build of NEXUS runs on, and no build
says which base it took. Pinned by digest, the base is one image until a commit changes it; and then nothing tells
the maintainer that the tag has moved on, which is how a pinned base goes unpatched. So the pin comes with its
watch: a script that asks the registry what the tag is now.

WHAT IS HELD
    B1  Every tracked Dockerfile (git's population: a file named `Dockerfile`, or whose name begins or ends with
        it) names each image it builds on by tag AND digest (`name:tag@sha256:<64 hex>`): every `FROM`, and every
        `--from=` of a COPY and `from=` of a RUN mount, that is not a stage of its own file or `scratch`. The tag
        stays because it is what the watch asks the registry about. A name put together from a build argument is
        not read as pinned. The population is printed; zero fails.
    B2  `scripts/check_base_image.py` reads the same pins by its own reading (the two are compared here, on the
        tracked files and on planted ones), asks a resolver what each tag is now, and says `current`, `behind` or
        `unreadable` for each, with a last line that says whether the base is current. Exit 0 when every pin is
        current; 1 when one is behind (both digests named, and the file and lines to change); 2 when the registry
        could not be read and none is known to be behind; 3 when there is nothing to check. `--report-only` says
        the same and exits 0 unless there was nothing to check: the release says what its base was and is not
        stopped by it. The resolver is docker's own (`docker buildx imagetools inspect <name:tag> --format
        '{{json .Manifest}}'`), run here against a stand-in on PATH (POSIX).
    B3  `base-image.yml` runs the script and nothing that could publish: one job, by hand, bounded.
    Witnesses. B1: a tag alone (the base's own state before this part); a digest with no tag; a short digest; a
        platform flag before the name; an image COPY takes a file from; a RUN mount's; a build argument; and three
        that must pass (a stage of the file, by name and by number, and `scratch`). B2: a registry that gives
        another digest, one that fails, one that answers something that is no digest, one that hangs; each must
        end as its own word and its own exit code, and none as `current`. B1 also plants an image under the
        name its own stage takes (`FROM node AS node`), which a reading that knew a stage too early passed.
WHAT IS NOT HELD
    That the pinned digest is the tag's today: the suite asks no registry (the run's evidence does, and
    `base-image.yml` on a runner). That a registry tells the truth about a tag. Compose's other images (caddy,
    postgres, ollama, searxng), which are pinned by version tag and not by digest. The base's own contents.
"""
from __future__ import annotations

import json
import os
import re
import stat
import sys
import textwrap

import pytest
import yaml

from tests import _proc
from tests._tracked import REPO, tracked

SCRIPT = REPO / "scripts" / "check_base_image.py"
WORKFLOW = REPO / ".github" / "workflows" / "base-image.yml"
DOCKERFILE_NAME = re.compile(r"^(?:.+[.\-_])?dockerfile(?:[.\-_].+)?$", re.IGNORECASE)
PINNED = re.compile(r"^(?P<name>[^@\s]+?):(?P<tag>[A-Za-z0-9_][A-Za-z0-9_.\-]{0,127})@sha256:(?P<digest>[0-9a-f]{64})$")
DIGEST_A, DIGEST_B = "sha256:" + "a" * 64, "sha256:" + "b" * 64


def dockerfiles() -> list:
    return [p for p in tracked() if DOCKERFILE_NAME.match(p.name)]


def instructions(text: str) -> list:
    """A Dockerfile's instructions as (first line number, keyword, the rest), continued lines joined and comment
    lines dropped, as the builder reads them. The escape character is the backslash unless a first-line directive
    names another."""
    escape = "\\"
    directive = re.match(r"^#\s*escape\s*=\s*(\S)\s*$", (text.splitlines() or [""])[0], re.IGNORECASE)
    if directive:
        escape = directive.group(1)
    out, pending, start = [], "", 0
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not pending:
            start = number
        if line.endswith(escape):
            pending += line[:-1] + " "
            continue
        pending += line
        keyword, _, rest = pending.partition(" ")
        out.append((start, keyword.upper(), rest.strip()))
        pending = ""
    if pending:
        keyword, _, rest = pending.partition(" ")
        out.append((start, keyword.upper(), rest.strip()))
    return out


def taken_images(text: str) -> list:
    """(line, what took it, the image named) for every image the file builds on that is not a stage of its own
    file or `scratch`: each FROM's first operand, each `--from=` of a COPY or ADD, each `from=` of a RUN mount."""
    out, stages, count = [], set(), 0
    for line, keyword, rest in instructions(text):
        words = rest.split()
        taken = []
        if keyword == "FROM":
            operands = [w for w in words if not w.startswith("--")]
            taken.append(("FROM", operands[0] if operands else ""))
        elif keyword in ("COPY", "ADD"):
            taken += [(f"{keyword} --from", w.split("=", 1)[1]) for w in words if w.lower().startswith("--from=")]
        elif keyword == "RUN":
            for word in words:
                if word.lower().startswith("--mount="):
                    for part in word.split("=", 1)[1].split(","):
                        key, _, value = part.partition("=")
                        if key.lower() == "from":
                            taken.append(("RUN --mount from", value))
        for how, image in taken:
            image = image.strip("\"'")
            if image.lower() != "scratch" and image.lower() not in stages:
                out.append((line, how, image))
        if keyword == "FROM":                                # a stage is named once its own FROM has been read
            operands = [w for w in words if not w.startswith("--")]
            if len(operands) >= 3 and operands[1].upper() == "AS":
                stages.add(operands[2].lower())
            stages.add(str(count))
            count += 1
    return out


def base_problems(name: str, text: str) -> list:
    """Every image the file builds on that is not named by tag and digest; [] when each is."""
    problems = []
    for line, how, image in taken_images(text):
        if not image:
            problems.append(f"{name}:{line}: a FROM that names nothing")
        elif "$" in image:
            problems.append(f"{name}:{line}: {how} {image}: put together from a build argument, so no digest "
                            "is read")
        elif not PINNED.match(image):
            problems.append(f"{name}:{line}: {how} {image} is not named by tag and digest "
                            "(name:tag@sha256:<64 hex>)")
    return problems


def guard_pins(text: str) -> set:
    """The (name, tag, digest) of every image the guard reads as pinned: what the script must watch."""
    found = set()
    for _line, _how, image in taken_images(text):
        match = PINNED.match(image)
        if match:
            found.add((match["name"], match["tag"], "sha256:" + match["digest"]))
    return found


def load_script():
    import importlib.util
    assert SCRIPT.is_file(), f"{SCRIPT} is missing"
    spec = importlib.util.spec_from_file_location("check_base_image", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module                 # a dataclass looks its own module up by name as it is made
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- B1: every base named by tag and digest

def test_b1_every_tracked_dockerfile_names_its_bases_by_tag_and_digest():
    files = dockerfiles()
    print(f"\nB1 population: {len(files)} tracked Dockerfile(s): {[p.relative_to(REPO).as_posix() for p in files]}")
    assert files, "a population of zero fails"
    problems, bases = [], 0
    for path in files:
        text = path.read_text(encoding="utf-8")
        bases += len(guard_pins(text))
        problems += base_problems(path.relative_to(REPO).as_posix(), text)
    print(f"B1 pinned bases: {bases}")
    assert problems == [], "\n".join(problems)
    assert bases >= 1, "no Dockerfile names a base: a population of zero fails"


PLANTS = [
    ("a tag alone, the base's own state before this part", "FROM python:3.11-slim AS build\n", "python:3.11-slim"),
    ("no tag at all", "FROM debian\n", "debian"),
    ("a digest with no tag, which the watch could not ask about", f"FROM python@{DIGEST_A}\n", "python@"),
    ("a short digest", "FROM python:3.11-slim@sha256:7032841967d0\n", "7032841967d0"),
    ("a digest of another algorithm", "FROM python:3.11-slim@sha512:" + "c" * 128 + "\n", "sha512"),
    ("a platform flag before the name", "FROM --platform=linux/amd64 alpine:3.22 AS tools\n", "alpine:3.22"),
    ("lower case, continued over two lines", "from \\\n  node:24-slim as web\n", "node:24-slim"),
    ("an image a COPY takes a file from",
     f"FROM python:3.11-slim@{DIGEST_A}\nCOPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv\n",
     "ghcr.io/astral-sh/uv:latest"),
    ("an image a RUN mounts",
     f"FROM python:3.11-slim@{DIGEST_A}\nRUN --mount=type=bind,from=busybox:1.37,target=/bb true\n", "busybox:1.37"),
    ("a base put together from a build argument",
     f"ARG BASE=python:3.11-slim@{DIGEST_A}\nFROM ${{BASE}}\n", "build argument"),
    ("a stage named before it exists", f"FROM later\nFROM python:3.11-slim@{DIGEST_A} AS later\n", "FROM later"),
    ("an image under the name its own stage takes", "FROM node AS node\nRUN true\n", "FROM node"),
    ("an image under its own stage's number", f"FROM python:3.11-slim@{DIGEST_A}\nFROM 1\n", "FROM 1"),
    ("a second file's own name for the escape", "# escape=`\nFROM `\n  mcr.microsoft.com/windows/nanoserver:ltsc2025\n",
     "nanoserver"),
]


@pytest.mark.parametrize("what, text, named", PLANTS, ids=[p[0] for p in PLANTS])
def test_b1_witness_a_base_not_named_by_tag_and_digest_fails_the_guard(what, text, named):
    problems = base_problems("planted.Dockerfile", text)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], "\n".join(problems)
    assert named in str(refused.value), (what, problems)


def test_b1_witness_what_must_pass_passes():
    text = (f"FROM python:3.11-slim@{DIGEST_A} AS build\n"
            "RUN true\n"
            "FROM build AS runtime\n"
            "COPY --from=build /a /a\n"
            "COPY --from=0 /b /b\n"
            "FROM scratch\n"
            "COPY --from=RUNTIME /c /c\n"
            f"FROM localhost:5000/team/base:1.2@{DIGEST_B}\n")
    assert base_problems("planted.Dockerfile", text) == []
    assert guard_pins(text) == {("python", "3.11-slim", DIGEST_A), ("localhost:5000/team/base", "1.2", DIGEST_B)}
    assert DOCKERFILE_NAME.match("Dockerfile") and DOCKERFILE_NAME.match("tools.Dockerfile")
    assert DOCKERFILE_NAME.match("Dockerfile.gpu") and not DOCKERFILE_NAME.match("dockerfiles.md")


# ---------------------------------------------------------------- B2: the watch

def test_b2_the_script_reads_the_pins_the_guard_reads():
    script = load_script()
    files = dockerfiles()
    assert sorted(script.DEFAULT_DOCKERFILES) == sorted(p.relative_to(REPO).as_posix() for p in files), \
        "the script's default list is the tracked Dockerfiles: a new one is added to it"
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert {(p.name, p.tag, p.digest) for p in script.pins(text)} == guard_pins(text), path.name
    planted = (PLANTS[7][1] + f"FROM localhost:5000/team/base:1.2@{DIGEST_B} AS other\n"
               f"COPY --from=ghcr.io/astral-sh/uv:0.9@{DIGEST_B} /uv /usr/local/bin/uv\n"
               f"RUN --mount=type=bind,from=busybox:1.37@{DIGEST_A},target=/bb true\n"
               "FROM other AS last\nCOPY --from=0 /a /a\nCOPY --from=OTHER /b /b\nFROM scratch\n")
    assert {(p.name, p.tag, p.digest) for p in script.pins(planted)} == guard_pins(planted)
    assert len(guard_pins(planted)) == 4, "non-vacuity: a FROM's, a COPY's and a RUN mount's, each pinned"
    # What is not pinned is read alike too, on every plant the guard names: the same lines, the same images.
    for what, text, _named in PLANTS:
        mine = {(line, image) for line, _how, image in taken_images(text) if not PINNED.match(image)}
        assert set(script.unpinned(text)) == mine, what
    assert script.unpinned(planted) == [(2, "ghcr.io/astral-sh/uv:latest")]
    assert [p.lines for p in script.pins(f"FROM a:1@{DIGEST_A} AS x\nRUN true\nFROM a:1@{DIGEST_A}\n")] == [[1, 3]]


def _outcome(script, text: str, resolve, tmp_path, *extra) -> tuple:
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(text, encoding="utf-8")
    said = []
    code = script.run([str(dockerfile)], resolve=resolve, out=said.append, report_only="--report-only" in extra)
    return code, "\n".join(said)


def test_b2_a_base_that_is_the_tags_own_is_current(tmp_path):
    script = load_script()
    code, said = _outcome(script, f"FROM python:3.11-slim@{DIGEST_A}\n", lambda name, tag: DIGEST_A, tmp_path)
    assert code == 0 and re.search(r"^current\s+python:3\.11-slim\s", said, re.M), said
    assert said.splitlines()[-1].startswith("base image: current"), said


def test_b2_witness_a_registry_that_gives_another_digest_is_behind_and_never_current(tmp_path):
    script = load_script()
    text = f"FROM python:3.11-slim@{DIGEST_A} AS build\nFROM python:3.11-slim@{DIGEST_A}\n"
    code, said = _outcome(script, text, lambda name, tag: DIGEST_B, tmp_path)
    assert code == 1, (code, said)
    assert re.search(r"^behind\s+python:3\.11-slim\s", said, re.M) and DIGEST_A in said and DIGEST_B in said, said
    assert "lines 1, 2" in said and "NOT current" in said.splitlines()[-1], said
    assert not re.search(r"^current\b", said, re.M) and "base image: current" not in said
    code, said = _outcome(script, text, lambda name, tag: DIGEST_B, tmp_path, "--report-only")
    assert code == 0 and "NOT current" in said.splitlines()[-1] and re.search(r"^behind\s", said, re.M), said


def _fails(name, tag):
    raise OSError(5, "the registry did not answer")


@pytest.mark.parametrize("what, resolve", [
    ("the registry does not answer", _fails),
    ("an answer that is no digest", lambda name, tag: "latest"),
    ("an answer of another algorithm", lambda name, tag: "sha512:" + "c" * 128),
    ("no answer", lambda name, tag: None),
    ("an empty answer", lambda name, tag: ""),
], ids=lambda v: v if isinstance(v, str) else "")
def test_b2_witness_a_registry_that_cannot_be_read_is_unreadable_and_never_current(tmp_path, what, resolve):
    script = load_script()
    code, said = _outcome(script, f"FROM python:3.11-slim@{DIGEST_A}\n", resolve, tmp_path)
    assert code == 2, (what, code, said)
    assert re.search(r"^unreadable\s+python:3\.11-slim\b", said, re.M), said
    assert not re.search(r"^current\b", said, re.M) and "NOT current" in said.splitlines()[-1], said
    assert str(tmp_path) not in said.replace(str(tmp_path / "Dockerfile"), ""), "no path but the file's own"


def test_b2_witness_behind_outranks_unreadable_and_nothing_to_check_is_not_current(tmp_path):
    script = load_script()
    two = f"FROM a/one:1@{DIGEST_A}\nFROM b/two:2@{DIGEST_A}\n"
    code, said = _outcome(script, two, lambda name, tag: DIGEST_B if name == "a/one" else None, tmp_path)
    assert code == 1 and re.search(r"^behind\s+a/one:1\s", said, re.M) and re.search(r"^unreadable\s+b/two:2\b", said, re.M)
    for nothing in ("RUN true\n", "FROM scratch\n", ""):
        code, said = _outcome(script, nothing, lambda name, tag: DIGEST_A, tmp_path)
        assert code == 3 and "NOT current" in said.splitlines()[-1], (nothing, code, said)
        code, said = _outcome(script, nothing, lambda name, tag: DIGEST_A, tmp_path, "--report-only")
        assert code == 3, "a report of nothing is not a report: it fails in both modes"
    code, said = _outcome(script, f"FROM python:3.11-slim\nFROM b/two:2@{DIGEST_A}\n", lambda name, tag: DIGEST_A,
                          tmp_path)
    assert code == 3 and "not named by tag and digest" in said, "an unpinned base is not skipped: the check stops"


POSIX_ONLY = pytest.mark.skipif(os.name != "posix", reason="the stand-in for docker is a script with a shebang; the "
                                "script's own decisions are held on every system by the tests above")
STAND_IN = """\
#!{python}
import json, sys, time
words = sys.argv[1:]
open({log!r}, "a", encoding="utf-8").write(json.dumps(words) + "\\n")
mode = {mode!r}
if mode == "hang":
    time.sleep(60)
if mode == "fail":
    sys.stderr.write("ERROR: failed to resolve: registry-1.docker.io: connection refused\\n")
    sys.exit(1)
if mode == "garbage":
    sys.stdout.write("not json")
    sys.exit(0)
print(json.dumps({{"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json", "digest": {digest!r}}}))
if mode == "answer-then-fail":
    sys.exit(1)
"""


def _run_script(tmp_path, mode: str, digest: str, *args) -> tuple:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "docker.log"
    docker = bin_dir / "docker"
    docker.write_text(STAND_IN.format(python=sys.executable, log=str(log), mode=mode, digest=digest), encoding="utf-8")
    docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(f"FROM python:3.11-slim@{DIGEST_A} AS build\n", encoding="utf-8")
    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
    done = _proc.run([sys.executable, str(SCRIPT), "--dockerfile", str(dockerfile), "--timeout", "3", *args],
                     capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=tmp_path,
                     timeout=60)
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    return done.returncode, done.stdout + done.stderr, calls


@POSIX_ONLY
def test_b2_the_script_asks_docker_for_the_tags_manifest_and_reads_its_digest(tmp_path):
    code, said, calls = _run_script(tmp_path, "answer", DIGEST_A)
    assert code == 0 and "base image: current" in said, said
    assert calls == [["buildx", "imagetools", "inspect", "python:3.11-slim", "--format", "{{json .Manifest}}"]], calls
    code, said, _ = _run_script(tmp_path, "answer", DIGEST_B)
    assert code == 1 and DIGEST_B in said and "NOT current" in said, said
    code, said, _ = _run_script(tmp_path, "answer", DIGEST_B, "--report-only")
    assert code == 0 and "NOT current" in said, said


@POSIX_ONLY
@pytest.mark.parametrize("mode", ["fail", "garbage", "hang", "answer-then-fail"])
def test_b2_witness_a_docker_that_fails_answers_nonsense_or_hangs_is_unreadable(tmp_path, mode):
    code, said, calls = _run_script(tmp_path, mode, DIGEST_A)
    assert code == 2 and re.search(r"^unreadable\s+python:3\.11-slim\b", said, re.M), (mode, code, said)
    assert "base image: current" not in said and len(calls) == 1, (mode, said)


# ---------------------------------------------------------------- B3: the workflow

THE_CHECK = "python3 scripts/check_base_image.py"


def workflow_problems(wf: dict) -> list:
    """Every way the workflow is not: started by hand alone, able to read and nothing more, one bounded job on the
    pinned runner whose steps are a checkout and the check, the check's exit code the job's own."""
    problems = []
    on = wf.get("on") or wf.get(True)
    events = [on] if isinstance(on, str) else sorted(on or [], key=str)
    if events != ["workflow_dispatch"]:
        problems.append(f"its triggers are {events}, not workflow_dispatch alone")
    if wf.get("permissions") != {"contents": "read"}:
        problems.append(f"its permissions are {wf.get('permissions')}, not contents: read")
    jobs = wf.get("jobs") or {}
    if len(jobs) != 1:
        return problems + [f"it has {len(jobs)} jobs, not one"]
    (job,) = jobs.values()
    if "permissions" in job:
        problems.append(f"the job has permissions of its own: {job['permissions']}")
    if job.get("runs-on") != "ubuntu-24.04":
        problems.append(f"the job runs on {job.get('runs-on')!r}")
    bound = job.get("timeout-minutes")
    if not isinstance(bound, int) or isinstance(bound, bool) or not 0 < bound <= 15:
        problems.append(f"the job's bound is {bound!r}")
    steps = job.get("steps") or []
    if [str(s.get("uses", "")).split("@")[0] for s in steps if "uses" in s] != ["actions/checkout"]:
        problems.append("its actions are not a checkout alone")
    runs = [str(s["run"]).strip() for s in steps if "run" in s]
    if runs != [THE_CHECK]:
        problems.append(f"its commands are {runs}, not the check alone")
    for step in steps:
        extra = sorted(set(step) - {"uses", "run", "name", "with"})
        if extra:
            problems.append(f"a step carries {extra}: the check's exit code must be the job's")
    return problems


def test_b3_the_workflow_runs_the_check_by_hand_and_can_publish_nothing():
    assert WORKFLOW.is_file(), f"{WORKFLOW} is missing"
    problems = workflow_problems(yaml.safe_load(WORKFLOW.read_text(encoding="utf-8")))
    assert problems == [], problems


B3_PLANTS = [
    ("a failure a shell discards", lambda wf, job: job["steps"][-1].update(run=THE_CHECK + ' || echo "behind"'),
     "not the check alone"),
    ("a step allowed to fail", lambda wf, job: job["steps"][-1].update({"continue-on-error": True}), "continue-on-error"),
    ("a step that runs only sometimes", lambda wf, job: job["steps"][-1].update({"if": "github.ref == 'x'"}), "'if'"),
    ("a clock", lambda wf, job: wf.update({True: {"workflow_dispatch": None, "schedule": [{"cron": "7 3 * * 1"}]}}),
     "schedule"),
    ("leave to write", lambda wf, job: wf.update(permissions={"contents": "write"}), "contents"),
    ("a token for the job", lambda wf, job: job.update(permissions={"id-token": "write"}), "id-token"),
    ("another action", lambda wf, job: job["steps"].insert(1, {"uses": "docker/login-action@v3"}), "checkout alone"),
    ("no bound", lambda wf, job: job.pop("timeout-minutes"), "bound"),
    ("a second command", lambda wf, job: job["steps"].append({"run": "docker push example/x"}), "not the check alone"),
]


@pytest.mark.parametrize("what, plant, named", B3_PLANTS, ids=[p[0] for p in B3_PLANTS])
def test_b3_witness_a_workflow_that_is_any_other_shape_is_named(what, plant, named):
    wf = yaml.safe_load(textwrap.dedent("""\
        on:
          workflow_dispatch:
        permissions:
          contents: read
        jobs:
          base:
            runs-on: ubuntu-24.04
            timeout-minutes: 10
            steps:
              - uses: actions/checkout@v4
              - run: python3 scripts/check_base_image.py
        """))
    assert workflow_problems(wf) == [], "non-vacuity: the unplanted shape holds"
    plant(wf, next(iter(wf["jobs"].values())))
    problems = workflow_problems(wf)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert named in str(refused.value), (what, problems)


# ---------------------------------------------------------------- B9: the build's frontend, declared (W16's verifier, S4)

SYNTAX = re.compile(r"^#\s*syntax\s*=\s*(\S+)", re.M)


def frontend_problems(dockerfile_texts: dict, mapping: str) -> list:
    """A Dockerfile whose `# syntax=` frontend is named without a digest floats; the mapping must say so."""
    floating = sorted(f"{rel}: {m.group(1)}" for rel, text in dockerfile_texts.items()
                      for m in SYNTAX.finditer(text) if "@sha256:" not in m.group(1))
    if floating and "syntax=docker/dockerfile" not in mapping:
        return [f"the build's frontend floats ({floating}) and docs/SECURITY_MAPPING.md does not say so"]
    return []


def test_b9_a_frontend_named_without_a_digest_is_declared():
    texts = {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in dockerfiles()}
    mapping = (REPO / "docs" / "SECURITY_MAPPING.md").read_text(encoding="utf-8")
    assert any(SYNTAX.search(t) for t in texts.values()), "non-vacuity: a Dockerfile names its frontend"
    assert frontend_problems(texts, mapping) == []


def test_b9_witness_an_undeclared_float_is_named():
    found = frontend_problems({"deploy/Dockerfile": "# syntax=docker/dockerfile:1\nFROM x@sha256:" + "0" * 64 + "\n"},
                              "a mapping that says nothing of it")
    assert len(found) == 1 and "does not say so" in found[0], found
