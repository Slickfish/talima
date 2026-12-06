"""W16 part 3b: the bind rule's exception is the image's alone (THREAT_MODEL.md, No TLS of its own).

WHAT IS HELD
    B1   `NEXUS_BIND_SCOPE` is a closed vocabulary: unset (a host) or `container` (the NEXUS image's own ENV), in any
         case and with spaces at either end; any other value is refused by name, `BindError` naming the setting,
         whatever the host.
    B2   Nothing but `deploy/Dockerfile` sets it, so no compose file, workflow, cloud-init, env template, shell script
         or Python of the product can hand the exception to a host process (where the bind rule exists to refuse
         plain HTTP beyond loopback in token mode). Read in every tracked YAML file (any mapping key, and any
         `NAME=value` list item), every tracked Dockerfile (an `ENV` instruction), every tracked env template and
         shell script (an assignment or `export`), and every tracked Python file outside tests (the setting's name as
         a constant, or start.py's `BIND_SCOPE_SETTING`, outside start.py itself). Each population is printed; a
         population of zero fails.
    Witnesses: a compose service setting it (mapping and list forms), a second Dockerfile, a `.env` line, an `export`,
         a launcher that puts it in a child's environment by name and through `start.BIND_SCOPE_SETTING`; the
         image's own `ENV` passes.
WHAT IS NOT HELD
    A container runtime or an orchestrator given the setting by the operator (their configuration, not the tree's);
    a value built at run time. That the shipped profiles start: S5 (`tests/test_w16_s5_containers_still_bind.py`).
"""
from __future__ import annotations

import ast
import os
import re

import pytest
import yaml

from tests._tracked import REPO, tracked

SETTING = "NEXUS_BIND_SCOPE"
THE_IMAGE = "deploy/Dockerfile"
ASSIGNED = re.compile(rf"^\s*(?:export\s+)?{SETTING}\s*=", re.M)
ENV_SET = re.compile(rf"(?:^|\s){SETTING}(?:=|\s)")


def bind_with(env: dict):
    import start
    saved = dict(os.environ)
    os.environ.clear()
    os.environ.update(env)
    try:
        return start.resolve_bind(None)
    except start.BindError as e:
        return e
    finally:
        os.environ.clear()
        os.environ.update(saved)


@pytest.mark.parametrize("value", ["docker", "host", "1", "containers", "the container"])
def test_b1_a_scope_nexus_does_not_know_is_refused_by_name(value):
    import start
    for host in ("127.0.0.1", "0.0.0.0"):
        outcome = bind_with({"NEXUS_HOST": host, SETTING: value})
        assert isinstance(outcome, start.BindError) and f"{SETTING}={value!r}" in str(outcome), outcome


@pytest.mark.parametrize("value", ["container", "CONTAINER", "  container\t", "", "  "])
def test_b1_the_scopes_nexus_knows(value):
    import start
    expect = ("0.0.0.0", 8000) if value.strip() else start.BindError
    outcome = bind_with({"NEXUS_HOST": "0.0.0.0", SETTING: value})
    assert outcome == expect if isinstance(expect, tuple) else isinstance(outcome, expect), outcome


def _yaml_sets(data) -> bool:
    if isinstance(data, dict):
        return any(key == SETTING or _yaml_sets(value) for key, value in data.items())
    if isinstance(data, list):
        return any((isinstance(item, str) and item.strip().startswith(f"{SETTING}=")) or _yaml_sets(item)
                   for item in data)
    return False


def _dockerfile_sets(text: str) -> bool:
    joined = re.sub(r"\\\r?\n", " ", text)
    return any(re.match(r"\s*ENV\s", line, re.I) and ENV_SET.search(line) for line in joined.splitlines())


def _python_sets(path: str, source: str) -> bool:
    if path == "start.py":
        return False
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and node.value == SETTING:
            return True
        if isinstance(node, (ast.Name, ast.Attribute)) and getattr(node, "id", getattr(node, "attr", None)) == \
                "BIND_SCOPE_SETTING":
            return True
    return False


def setters(files: dict) -> dict:
    """{kind: [paths that set the scope]} over {path: text}, each file read as its kind."""
    found = {"yaml": [], "dockerfile": [], "env or shell": [], "python": []}
    for path, text in sorted(files.items()):
        name = path.rsplit("/", 1)[-1]
        if name.endswith((".yml", ".yaml")):
            if any(_yaml_sets(doc) for doc in yaml.safe_load_all(text)):
                found["yaml"].append(path)
        elif "Dockerfile" in name:
            if _dockerfile_sets(text) and path != THE_IMAGE:
                found["dockerfile"].append(path)
        elif name.startswith(".env") or name.endswith((".env", ".sh", ".example")):
            if ASSIGNED.search(text):
                found["env or shell"].append(path)
        elif name.endswith(".py") and not path.startswith("tests/"):
            if _python_sets(path, text):
                found["python"].append(path)
    return found


def population() -> dict:
    kinds = {"yaml": tracked("*.yml", "*.yaml"), "dockerfile": tracked("*Dockerfile*"),
             "env or shell": tracked(".env*", "*.env", "*.sh", "*.example"),
             "python": [p for p in tracked("*.py") if not p.relative_to(REPO).as_posix().startswith("tests/")]}
    return {kind: {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in paths}
            for kind, paths in kinds.items()}


def test_b2_nothing_but_the_image_sets_the_scope():
    read = population()
    print(f"\nB2 population: {({kind: len(files) for kind, files in read.items()})} tracked file(s) read")
    assert all(read.values()), "a population of zero fails"
    files = {path: text for kind in read.values() for path, text in kind.items()}
    assert _dockerfile_sets(files[THE_IMAGE]), "the image no longer declares its scope: S5's profiles cannot start"
    assert {kind: paths for kind, paths in setters(files).items() if paths} == {}


def test_b2_witnesses_each_way_a_host_process_could_be_handed_the_scope():
    planted = {
        "docker-compose.planted.yml": f"services:\n  nexus:\n    environment:\n      {SETTING}: container\n",
        "deploy/planted-cloud-init.yaml": f"write_files:\n  - content: x\n    environment:\n      - {SETTING}=container\n",
        "deploy/Dockerfile.planted": f"FROM python:3.11-slim\nENV PATH=/x \\\n    {SETTING}=container\n",
        ".env.planted": f"NEXUS_HOST=0.0.0.0\n{SETTING}=container\n",
        "deploy/planted.sh": f"#!/bin/sh\nexport {SETTING}=container\nexec python start.py\n",
        "scripts/planted_launch.py": f"import os\nenv = dict(os.environ)\nenv[{SETTING!r}] = 'container'\n",
        "scripts/planted_through_start.py": "import start\nenv = {start.BIND_SCOPE_SETTING: 'container'}\n",
        THE_IMAGE: f"FROM python:3.11-slim\nENV NEXUS_HOST=0.0.0.0 \\\n    {SETTING}=container\n",
    }
    assert setters(planted) == {
        "yaml": ["deploy/planted-cloud-init.yaml", "docker-compose.planted.yml"],
        "dockerfile": ["deploy/Dockerfile.planted"],
        "env or shell": [".env.planted", "deploy/planted.sh"],
        "python": ["scripts/planted_launch.py", "scripts/planted_through_start.py"]}


# ---------------------------------------------------------------- what the pages say the rule is (W16's verifier, S1, M4)

#: Where the pages state the rule: they name what refuses (`start.py`) and the two ways past it, a launch by uvicorn
#: directly, which checks no bind, and `NEXUS_BIND_SCOPE=container` set anywhere but in the image.
RULE_STATEMENTS = {"THREAT_MODEL.md": "- **No TLS of its own.**", "docs/SECURITY_MAPPING.md": "| No TLS of its own |"}
NAMED = ("start.py", "uvicorn", "NEXUS_BIND_SCOPE")
# A full stop inside an address (`127.0.0.1`) ends no sentence.
WARNS = re.compile(r"start\.py(?:[^.]|\.(?=\d)){0,160}\b(?:warns|only\s+warns|(?:prints|logs|shows|emits|gives|raises)\s+"
                   r"(?:an?\s+)?warnings?)\b(?:[^.]|\.(?=\d)){0,60}\b(?:not\s+loopback|host)\b", re.I)
# The server said to refuse a bind ("NEXUS refuses any other bind", W16's delta check on SECURITY.md's checklist): the
# rule is start.py's, and a server launched any other way checks nothing.
# A bind or listen claim, or the setting by name (W16's second delta check: "NEXUS refuses NEXUS_HOST=0.0.0.0" passed,
# and "NEXUS refuses any peer whose address is not loopback", identity.py's rule 1 and true, was named).
SERVER_REFUSES = re.compile(r"\b(?:NEXUS|the\s+server|the\s+backend|the\s+console|uvicorn)\s+(?:\w+\s+){0,2}"
                            r"(?:refuses|rejects|will\s+not|won't|does\s+not\s+allow)\b(?:[^.]|\.(?=\d)){0,80}?"
                            r"(?:\b(?:bind|binds|binding|listen|listens|listening|interface)\b|\bNEXUS_HOST\b|\b0\.0\.0\.0\b)",
                            re.I)


def statement(text: str, opening: str) -> str:
    """The list item or table row that opens with `opening`, flattened."""
    lines, out = text.splitlines(), []
    for line in lines:
        if line.lstrip().startswith(opening) or (out and line.startswith("  ") and not line.lstrip().startswith(("- ", "|"))):
            out.append(line.strip())
            if line.lstrip().startswith("|"):
                break
        elif out:
            break
    return " ".join(out)


def rule_page_problems(pages: dict) -> list:
    out = []
    for rel, opening in sorted(RULE_STATEMENTS.items()):
        said = statement(pages[rel], opening)
        if not said:
            out.append(f"{rel} has no statement opening {opening!r}")
        out += [f"{rel}'s statement of the bind rule does not name {name}" for name in NAMED if said and name not in said]
    for rel, text in sorted(pages.items()):
        flat = " ".join(text.replace("`", "").split())
        out += [f"{rel} says start.py warns for a host beyond loopback: {m.group(0)[:90]!r}" for m in WARNS.finditer(flat)]
        out += [f"{rel} says the server refuses a bind, where the rule is start.py's: {m.group(0)[:90]!r}"
                for m in SERVER_REFUSES.finditer(flat)]
    return out


def reached_pages() -> dict:
    from tests.test_w11_documents import reached
    names = set(reached()) | {"docs/SECURITY_MAPPING.md", "THREAT_MODEL.md"}
    return {rel: (REPO / rel).read_text(encoding="utf-8") for rel in sorted(names)}


def test_b9_the_pages_name_what_refuses_and_the_two_ways_past_it():
    pages = reached_pages()
    assert {"THREAT_MODEL.md", "docs/FIRST_RUN.md", "SECURITY.md"} <= set(pages), "non-vacuity"
    assert rule_page_problems(pages) == []


@pytest.mark.parametrize("plant", ["the-first-runs-old-sentence", "a-warning-in-other-words",
                                   "the-server-said-to-refuse", "the-setting-said-refused-by-the-server",
                                   "a-warning-logged", "a-statement-without-uvicorn"])
def test_b9_witness_a_page_that_says_less_is_named(plant):
    pages = reached_pages()
    if plant == "the-first-runs-old-sentence":
        pages["docs/FIRST_RUN.md"] += ("\n> `python start.py` binds `127.0.0.1` unless `NEXUS_HOST` says otherwise,\n"
                                        "> and warns for any host that is not loopback.\n")
        said = "says start.py warns"
    elif plant == "a-warning-in-other-words":
        pages["docs/DEPLOY.md"] += "\n`start.py` only prints a warning for a host that is not loopback.\n"
        said = "says start.py warns"
    elif plant == "the-setting-said-refused-by-the-server":    # the second delta check's sentence
        pages["SECURITY.md"] += "\nIn token mode NEXUS refuses NEXUS_HOST=0.0.0.0.\n"
        said = "says the server refuses a bind"
    elif plant == "a-warning-logged":                           # the second delta check's sentence
        pages["docs/FIRST_RUN.md"] += "\nstart.py logs a warning for a host that is not loopback.\n"
        said = "says start.py warns"
    elif plant == "the-server-said-to-refuse":
        pages["docs/DEPLOY.md"] += "\nIn token mode the server will not listen on an interface beyond loopback.\n"
        said = "says the server refuses a bind"
    else:
        pages["THREAT_MODEL.md"] = pages["THREAT_MODEL.md"].replace("uvicorn", "the server")
        said = "does not name uvicorn"
    found = rule_page_problems(pages)
    with pytest.raises(AssertionError):
        assert found == [], found
    assert any(said in p for p in found), found


def test_b9_witness_identity_rule_one_is_not_named():
    pages = reached_pages()
    pages["THREAT_MODEL.md"] += "\nIn proxy mode NEXUS refuses any peer whose address is not loopback.\n"
    assert rule_page_problems(pages) == []
