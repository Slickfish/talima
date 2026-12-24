"""W16 part 6b (run/specs/W16.md E28; exit condition 6): the image's own pip, upgraded for its advisories, and since UF its
setuptools too.

The image is built on `python:3.11-slim`, whose ensurepip gives every venv pip 24.0, and whose own interpreter
holds another. On 4 December the audit of what the image ships (`pip-audit` over `pip freeze --all` of the built
image) named pip 24.0 for six advisories, each fixed by a later pip. `requirements.txt` does not name pip, and a
pin there would break `pip install -r requirements.txt` on Windows, where pip cannot replace itself unless it is
run as `python -m pip`. So the pin is the image's: both stages of deploy/Dockerfile upgrade their interpreter's pip
to one exact version, the build stage before it installs anything else.

**setuptools** (UF, 24 December) stands beside it in both, at 79.0.1. A requirement of `llama-index-core` took the venv's to a
later one until UF-0 dropped that package; nothing does now, and the audit of the image built then refused two advisories
that later versions fix. PyInstaller, which `requirements.txt` names, needs one, so it is taken up and not out.

WHAT IS HELD
    P1  Every `pip install` in a tracked Dockerfile installs a requirements file (`-r`) or exact pins
        (`name==version`), and nothing that floats. The population is printed; zero fails.
    P2  The image's pip. Each stage that starts from an image (not from a stage of the file) upgrades its
        interpreter's pip to IMAGE_PIP's version, by `python -m pip`, and in the build stage that is the first
        thing pip installs. IMAGE_PIP names the advisories the upgrade was made for (S8's shape: a CVE or a GHSA
        id), the version it left and the one it took; a pin in the file that is not the table's fails, both ways.
    P3  The image's setuptools, in each of the same stages: IMAGE_SETUPTOOLS's version and no other, by the pip that stage
        has upgraded, and nothing the stage installs after it names another.
    Witnesses. P1: a floating name, a lower bound, a URL, an editable path, a bare upgrade of pip (`--upgrade pip`).
        P2: a stage that does not upgrade; one that upgrades after installing the requirements; one that upgrades
        with `pip` and not `python -m pip`; a bump the table does not describe; a table entry that is no advisory. P3: a
        stage that leaves the base's; one that takes another version; one that takes it by the old pip; a later line that
        takes it down again.
WHAT IS NOT HELD
    That the advisories are real, or that the version taken fixes them: the release's audit reads the built image
    (tests/test_w16_release_audit.py), and the run's evidence is that audit on the image built from this file.
    ensurepip's own bundled wheel of pip 24.0, an archive in the base that nothing installs. `requirements.txt`
    (S8).
"""
from __future__ import annotations

import re
import shlex

import pytest

from tests._tracked import REPO
from tests.test_w16_base_image import dockerfiles, instructions
from tests.test_w16_s8_dependencies_for_a_reason import ADVISORY

# The upgrade, and why (the audit of 4 December on the image built from b891c7e; run/specs/W16.md E28).
IMAGE_PIP = {
    "from": "24.0", "to": "26.3",
    "advisories": ["CVE-2025-8869", "CVE-2026-1703", "CVE-2026-3219", "CVE-2026-6357", "CVE-2026-8643",
                   "CVE-2026-13346"],
}
# The two the audit refused on the image built from f0cc6e7 (24 December): a source archive packed on macOS, and a wheel's
# old way in on Windows. Neither is anything this image does; both have a version that fixes them.
IMAGE_SETUPTOOLS = {"from": "79.0.1", "to": "84.2.1", "advisories": ["CVE-2026-59890", "GHSA-xmj3-9gf7-h52w"]}
EXACT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[A-Za-z0-9._,-]+\])?==[A-Za-z0-9][A-Za-z0-9.!+_-]*$")
TAKES_A_VALUE = {"-r", "--requirement", "-c", "--constraint", "-i", "--index-url", "--extra-index-url", "--cert",
                 "--target", "-t", "--prefix", "--root", "--python-version", "--platform", "--implementation",
                 "--abi", "--progress-bar", "--trusted-host", "--find-links", "-f", "--retries", "--timeout"}


def shell_commands(text: str) -> list:
    """The commands of a RUN's text, as lists of words: the text of an `sh -c '...'` is read as the shell reads it,
    and `;`, `&&`, `||` and `|` end a command. A word a shell would expand (`$X`) is kept as written."""
    try:
        words = shlex.split(text, posix=True)
    except ValueError:
        return [["<unreadable>"]]
    for n, word in enumerate(words[:-1]):
        if word in ("-c", "-ec", "-euc", "-eu") and n >= 1 and words[n - 1].rsplit("/", 1)[-1] in ("sh", "bash", "dash"):
            return shell_commands(words[n + 1])
    lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    commands, current = [], []
    for word in lexer:
        if set(word) <= set(";&|"):
            if current:
                commands.append(current)
            current = []
        else:
            current.append(word)
    return commands + ([current] if current else [])


def pip_installs(text: str) -> list:
    """(line, stage number, how pip was called, what it was asked to install) for every `pip install` of the file.
    How: the words before `install`. What: its operands, a `-r FILE` kept as `-r FILE`, options aside."""
    found, stage = [], -1
    for line, keyword, rest in instructions(text):
        if keyword == "FROM":
            stage += 1
            continue
        if keyword != "RUN":
            continue
        rest = re.sub(r"^(?:--\S+\s+)+", "", rest)                       # the RUN's own flags (--mount=...)
        for command in shell_commands(rest):
            if "install" not in command:
                continue
            at = command.index("install")
            caller = command[:at]
            if not any(word.rsplit("/", 1)[-1].startswith("pip") for word in caller):
                continue
            operands, words = [], iter(command[at + 1:])
            for word in words:
                if word in ("-r", "--requirement"):
                    operands.append("-r " + next(words, ""))
                elif word in TAKES_A_VALUE:
                    next(words, None)
                elif word.startswith("-"):
                    if word in ("-U", "--upgrade", "-e", "--editable"):
                        operands.append(word)
                else:
                    operands.append(word)
            found.append((line, stage, caller, operands))
    return found


def floating_problems(name: str, text: str) -> list:
    problems = []
    for line, _stage, _caller, operands in pip_installs(text):
        if not [o for o in operands if not o.startswith("-") or o.startswith("-r ")]:
            problems.append(f"{name}:{line}: a pip install that names nothing to install")
        for operand in operands:
            if operand.startswith("-r ") and operand[3:]:
                continue
            if not EXACT.match(operand):
                problems.append(f"{name}:{line}: pip install {operand!r} is neither a requirements file nor an "
                                "exact pin (name==version)")
    return problems


def table_problems(table: dict) -> list:
    problems = []
    for key in ("from", "to"):
        if not re.fullmatch(r"\d+(?:\.\d+)+", str(table.get(key, ""))):
            problems.append(f"the table's {key!r} is no version: {table.get(key)!r}")
    advisories = table.get("advisories") or []
    if not advisories:
        problems.append("the table names no advisory: an upgrade is made for one")
    return problems + [f"the table's {a!r} is no CVE or GHSA id" for a in advisories if not ADVISORY.fullmatch(str(a))]


def stages_on_an_image(text: str) -> list:
    """The numbers of the stages that start from an image, and not from a stage of the file."""
    from_images = []
    stage = -1
    names = set()
    for _line, keyword, rest in instructions(text):
        if keyword == "FROM":
            stage += 1
            words = [w for w in rest.split() if not w.startswith("--")]
            if words and words[0].lower() not in names and words[0].lower() != "scratch":
                from_images.append(stage)                            # a stage that starts from an image
            if len(words) >= 3 and words[1].upper() == "AS":
                names.add(words[2].lower())
            names.add(str(stage))
    return from_images


def image_setuptools_problems(name: str, text: str, table: dict) -> list:
    """Every way a stage built on an image does not leave its interpreter with the table's setuptools; [] when each does."""
    problems, wanted = table_problems(table), f"setuptools=={table.get('to')}"
    for at in stages_on_an_image(text):
        installs = [(caller, operands) for _line, stage, caller, operands in pip_installs(text) if stage == at]
        named = [(n, o) for n, (_caller, operands) in enumerate(installs) for o in operands if re.match(r"(?i)setuptools(?![\w.-])", o)]
        if not named:
            problems.append(f"{name}: stage {at} starts from an image and keeps the setuptools it brings, {table.get('from')}")
        elif [o for _n, o in named] != [wanted]:
            problems.append(f"{name}: stage {at} takes setuptools to {[o for _n, o in named]}, and the table says {wanted}")
        elif not any(o.lower().startswith("pip==") for _caller, operands in installs[:named[0][0]] for o in operands):
            problems.append(f"{name}: stage {at} takes setuptools by a pip it has not upgraded yet")
    return problems


def image_pip_problems(name: str, text: str, table: dict) -> list:
    """Every way the file's stages do not upgrade their pip as the table says; [] when each does."""
    problems, stages, from_images = table_problems(table), {}, stages_on_an_image(text)
    for line, at, caller, operands in pip_installs(text):
        stages.setdefault(at, []).append((line, caller, operands))
    wanted = f"pip=={table.get('to')}"
    for at in from_images:
        installs = stages.get(at, [])
        upgrades = [(n, i) for n, i in enumerate(installs) if any(o.lower().startswith("pip==") for o in i[2])]
        if not upgrades:
            problems.append(f"{name}: stage {at} starts from an image and does not upgrade its pip to {wanted}")
            continue
        for n, (line, caller, operands) in upgrades:
            pins = [o for o in operands if o.lower().startswith("pip==")]
            if pins != [wanted]:
                problems.append(f"{name}:{line}: the stage's pip is taken to {pins}, and the table says {wanted}")
            if caller[-2:] != ["-m", "pip"] or not caller[0].rsplit("/", 1)[-1].startswith("python"):
                problems.append(f"{name}:{line}: pip is upgraded by {' '.join(caller)!r}, not by `python -m pip` "
                                "(a pip that replaces itself)")
            if operands != pins:
                problems.append(f"{name}:{line}: the upgrade installs {operands}, not pip alone")
        if upgrades[0][0] != 0:
            first = installs[0]
            problems.append(f"{name}:{first[0]}: stage {at} installs {first[2]} before it upgrades its pip")
    return problems


def _files() -> list:
    return [(p.relative_to(REPO).as_posix(), p.read_text(encoding="utf-8")) for p in dockerfiles()]


def test_p1_every_pip_install_in_a_dockerfile_is_a_requirements_file_or_an_exact_pin():
    files = _files()
    population = [(name, line, operands) for name, text in files for line, _s, _c, operands in pip_installs(text)]
    print(f"\nP1 population: {len(population)} pip install(s) in {len(files)} Dockerfile(s): {population}")
    assert population, "a population of zero fails"
    assert {name for name, _line, _operands in population} >= {"deploy/Dockerfile"}, "the image's own file is read"
    problems = [p for name, text in files for p in floating_problems(name, text)]
    assert problems == [], "\n".join(problems)


def test_p2_each_stage_built_on_an_image_upgrades_its_pip_to_the_tables_pin_first():
    files = _files()
    assert files, "a population of zero fails"
    problems = [p for name, text in files for p in image_pip_problems(name, text, IMAGE_PIP)]
    assert problems == [], "\n".join(problems)
    assert IMAGE_PIP["from"] != IMAGE_PIP["to"]


BASE = "python:3.11-slim@sha256:" + "a" * 64
GOOD = (f"FROM {BASE} AS build\n"
        "RUN python -m venv /opt/venv\n"
        "RUN --mount=type=secret,id=ca sh -c 'if [ -s /ca ]; then export PIP_CERT=/ca; fi; \\\n"
        "    /opt/venv/bin/python -m pip install pip==26.3 && /opt/venv/bin/python -m pip install -r /tmp/requirements.txt'\n"
        f"FROM {BASE} AS runtime\n"
        "RUN /usr/local/bin/python -m pip install --no-cache-dir pip==26.3\n"
        "COPY --from=build /opt/venv /opt/venv\n"
        "FROM runtime AS debug\n"
        "RUN echo no pip here\n")


def test_p_non_vacuity_the_good_shape_holds_and_its_installs_are_read():
    assert floating_problems("planted", GOOD) == [] and image_pip_problems("planted", GOOD, IMAGE_PIP) == []
    read = [(stage, " ".join(caller), operands) for _line, stage, caller, operands in pip_installs(GOOD)]
    assert read == [(0, "/opt/venv/bin/python -m pip", ["pip==26.3"]),
                    (0, "/opt/venv/bin/python -m pip", ["-r /tmp/requirements.txt"]),
                    (1, "/usr/local/bin/python -m pip", ["pip==26.3"])], read


P1_PLANTS = [
    ("a floating name", "RUN pip install requests\n", "'requests'"),
    ("a lower bound", "RUN /opt/venv/bin/pip install 'uvicorn>=0.27'\n", "uvicorn>=0.27"),
    ("a compatible release", "RUN pip3 install fastapi~=0.110\n", "fastapi~=0.110"),
    ("an archive by URL", "RUN pip install https://example.org/pkg-1.0.tar.gz\n", "example.org"),
    ("an editable path", "RUN pip install -e .\n", "'-e'"),
    ("pip upgraded to whatever is newest", "RUN python -m pip install --upgrade pip\n", "'--upgrade'"),
    ("a float after a pin, in one shell", "RUN sh -c 'pip install a==1 && pip install b'\n", "'b'"),
    ("nothing named", "RUN pip install --no-cache-dir\n", "names nothing"),
]


@pytest.mark.parametrize("what, line, named", P1_PLANTS, ids=[p[0] for p in P1_PLANTS])
def test_p1_witness_a_pip_install_that_floats_is_named(what, line, named):
    problems = floating_problems("planted", GOOD + line)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], "\n".join(problems)
    assert named in str(refused.value), (what, problems)


def _swap(old: str, new: str) -> str:
    assert GOOD.count(old) == 1, old
    return GOOD.replace(old, new)


P2_PLANTS = [
    ("the runtime stage does not upgrade",
     _swap("RUN /usr/local/bin/python -m pip install --no-cache-dir pip==26.3\n", ""), "stage 1"),
    ("the build stage does not upgrade",
     _swap("/opt/venv/bin/python -m pip install pip==26.3 && ", ""), "stage 0"),
    ("the requirements installed by the old pip, the upgrade after",
     _swap("/opt/venv/bin/python -m pip install pip==26.3 && /opt/venv/bin/python -m pip install -r /tmp/requirements.txt",
           "/opt/venv/bin/python -m pip install -r /tmp/requirements.txt && /opt/venv/bin/python -m pip install pip==26.3"),
     "before it upgrades"),
    ("upgraded by pip itself", _swap("/usr/local/bin/python -m pip install --no-cache-dir pip==26.3",
                                     "/usr/local/bin/pip install --no-cache-dir pip==26.3"), "python -m pip"),
    ("a bump the table does not describe", _swap("/usr/local/bin/python -m pip install --no-cache-dir pip==26.3",
                                                 "/usr/local/bin/python -m pip install --no-cache-dir pip==26.4"),
     "pip==26.4"),
    ("something else upgraded with it", _swap("--no-cache-dir pip==26.3", "--no-cache-dir pip==26.3 setuptools==84.2.1"),
     "not pip alone"),
]


@pytest.mark.parametrize("what, text, named", P2_PLANTS, ids=[p[0] for p in P2_PLANTS])
def test_p2_witness_a_stage_whose_pip_is_not_upgraded_as_the_table_says_is_named(what, text, named):
    problems = image_pip_problems("planted", text, IMAGE_PIP)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], "\n".join(problems)
    assert named in str(refused.value), (what, problems)


@pytest.mark.parametrize("what, table, named", [
    ("no advisory named", {**IMAGE_PIP, "advisories": []}, "names no advisory"),
    ("a reason that is no advisory", {**IMAGE_PIP, "advisories": ["a security fix"]}, "no CVE or GHSA id"),
    ("a table left behind by a bump", {**IMAGE_PIP, "to": "26.2"}, "pip==26.2"),
    ("no version", {**IMAGE_PIP, "to": "latest"}, "no version"),
], ids=lambda v: v if isinstance(v, str) else "")
def test_p2_witness_a_table_that_does_not_describe_the_upgrade_is_named(what, table, named):
    problems = image_pip_problems("planted", GOOD, table)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], "\n".join(problems)
    assert named in str(refused.value), (what, problems)


# ---------------------------------------------------------------- P3, setuptools

def test_p3_each_stage_built_on_an_image_takes_its_setuptools_to_the_tables_pin():
    files = _files()
    assert files and any(stages_on_an_image(text) for _name, text in files), "a population of zero fails"
    problems = [p for name, text in files for p in image_setuptools_problems(name, text, IMAGE_SETUPTOOLS)]
    assert problems == [], "\n".join(problems)


TOOLED = GOOD.replace("pip==26.3 && ", "pip==26.3 && /opt/venv/bin/python -m pip install setuptools==84.2.1 && ").replace(
    "--no-cache-dir pip==26.3\n", "--no-cache-dir pip==26.3\nRUN /usr/local/bin/python -m pip install setuptools==84.2.1\n")


def _tooled(old: str, new: str) -> str:
    assert TOOLED.count(old) == 1, old
    return TOOLED.replace(old, new)


@pytest.mark.parametrize("text, named", [
    (GOOD, "stage 1 starts from an image and keeps the setuptools it brings, 79.0.1"),
    (_tooled("RUN /usr/local/bin/python -m pip install setuptools==84.2.1\n", ""), "stage 1 starts from an image and keeps"),
    (_tooled("RUN /usr/local/bin/python -m pip install setuptools==84.2.1", "RUN /usr/local/bin/python -m pip install setuptools==83.0.0"),
     "['setuptools==83.0.0'], and the table says setuptools==84.2.1"),
    (_tooled("/opt/venv/bin/python -m pip install pip==26.3 && /opt/venv/bin/python -m pip install setuptools==84.2.1 && ",
             "/opt/venv/bin/python -m pip install setuptools==84.2.1 && /opt/venv/bin/python -m pip install pip==26.3 && "),
     "stage 0 takes setuptools by a pip it has not upgraded yet"),
    (_tooled("-r /tmp/requirements.txt", "-r /tmp/requirements.txt 'Setuptools<81'"), "'Setuptools<81'"),
], ids=["neither stage", "the runtime's interpreter alone", "another version", "by the old pip", "taken down again by a later line"])
def test_p3_witness_a_stage_that_ships_another_setuptools_is_named(text, named):
    assert image_setuptools_problems("planted", TOOLED, IMAGE_SETUPTOOLS) == [], "the shape that holds"
    problems = image_setuptools_problems("planted", text, IMAGE_SETUPTOOLS)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], "\n".join(problems)
    assert named in str(refused.value), problems


def test_p3_witness_a_package_whose_name_only_begins_so_is_not_taken_for_it():
    assert image_setuptools_problems("planted", _tooled("-r /tmp/requirements.txt", "setuptools-scm==8.0"), IMAGE_SETUPTOOLS) == []
    assert "no CVE or GHSA id" in "".join(image_setuptools_problems("planted", TOOLED, {**IMAGE_SETUPTOOLS, "advisories": ["newer"]}))
