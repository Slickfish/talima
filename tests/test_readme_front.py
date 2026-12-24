"""Amendment 11 and its addition (the operator, 24 and 26 November): the README's front, for the public repository;
and what no README may say (the operator, 24 December: it still said version 1.0.0 at 1.3.0).

WHAT IS HELD HERE
    F1  The README opens with the heading `# Talima: receipts for AI`; then one sentence; then the clay mark in the
        markup Amendment 11 gives (centred, 96 pixels wide); then three badges, in order the licence, the latest
        release and the specification's version (v1, which the specification's own title states); then the website's
        link; then a quick start of three commands under a heading, with one paragraph after it; then the comparison
        table under the heading "How it compares"; then a rule, and after it NEXUS's section. Until 24 December that
        section was held byte for byte as it stood before the amendment, so nobody could bring it up to date; F6 is
        in its place, with F4 and F7. The README is read as git's index holds it (what a commit made now would hold, whatever the
        working copy's line ends), so a Windows checkout that wrote CRLF reads the same; and it holds no carriage
        return anywhere, in the front or in NEXUS's section.
    F2  The quick start: three commands. The first clones the public repository; the other two run talima-verify
        on files the specification lists as its test vectors (section 14). Each of the two is run here, by this
        Python, in a folder that holds what a clone puts at the paths it names, and must end with
        `talima-verify: VERIFIED` and exit 0.
    F3  The table: five rows, a header and four, the four in order ordinary logs, SCITT receipts, agent audit-trail
        drafts and Talima, each with what it records.
    F4  Every link and image of the README leads somewhere it means: a path is a tracked file of this tree; a link
        outside goes to the public repository, the website, the badge service, RFC 9943 or the agent audit-trail draft.
        And every path it writes in backticks (what is in a folder of this tree, a page, `LICENSE`, `start.py`) is a
        tracked file.
    F5  Companions, each planting what F1 to F4 do not name: another heading; a second sentence; the mark at another
        width; a badge left out, and two badges swapped; another website, and none; NEXUS's section gone; a fourth
        command; a command naming a file no clone holds, and one naming a file the specification does not list as a
        vector; a command that does not verify; a row left out, a row renamed and a row added; a link to another
        host; a CRLF line end in NEXUS's section, a lone CR inside one of its lines, and a CR in the front.
    F6  The README names no release and no date, because either is out of date at the next release: the badge names
        the latest release, read from the public repository when the page is shown, and CHANGELOG.md says what each
        one added. Read, wherever they stand: a number with a point in it; "version" or "release" and a number, or a
        "v" and a number; a month's full name, or a month beside a number; a year; and a day in figures with its year.
        Three things may stand: the lowest Python that `start.py`'s own check takes, the specification's version (its
        title), and a network address. A phrase that only looks like one is answered for, whole and with its reason,
        in ANSWERED, and so is a path or a link that F4 would refuse. Its companions plant releases and dates in forms
        this file does not name.
    F7  Its "Not built yet" names what docs/CONTRACTS.md's own list names, each by that list's name and nothing else;
        one name may stand in no other public page (CL-0's G5), and README says it in the words of its entry.

WHAT IS NOT HELD HERE
    A release or a date told in words ("the first release", "last week"), or in a form F6 does not list: a name and a
    number ("NEXUS 2"), "the 1.x line", "in Dec.", "the 24th", "in '27", "24/12"; and May, which is a word of its own, but
    beside a number or after "in", "since" and the like ("as of May" passes). That what the README says is built, is.
    What the badges show: the badge service reads the public repository when a page is shown. Whether the table is
    fair to the other three: each row says what that kind of record holds, read from its own document (RFC 9943
    for SCITT; `draft-sharif-agent-audit-trail` for the agent audit trail, an individual Internet-Draft), and a
    reader judges the rest. That `git clone` works: no host is called here.
"""
from __future__ import annotations

import ast
import os
import pathlib
import posixpath
import re
import shlex
import shutil
import subprocess
import sys
from collections import namedtuple
from pathlib import PurePosixPath
from urllib.parse import urlsplit

import pytest

import start
from tests import _proc
from tests._tracked import REPO, tracked
from tests.test_w11_documents import not_built_yet

README = REPO / "README.md"
SPEC = REPO / "docs" / "TALIMA_SPEC.md"
HEADING = "# Talima: receipts for AI"
RULE = "\n\n---\n\n"                               # alone between blank lines: the front ends with the first one
MARK = '<p align="center"><img src="docs/brand/talima-mark-clay.svg" width="96" alt="Talima"></p>'
BADGES = [
    ("Licence", "https://img.shields.io/github/license/Slickfish/talima",
     "https://github.com/Slickfish/talima/blob/main/LICENSE"),
    ("Latest release", "https://img.shields.io/github/v/release/Slickfish/talima",
     "https://github.com/Slickfish/talima/releases/latest"),
    ("Specification: Talima v1", "https://img.shields.io/badge/spec-v1-C2410C", "docs/TALIMA_SPEC.md"),
]
BADGE = re.compile(r"\[!\[([^\]]+)\]\(([^)\s]+)\)\]\(([^)\s]+)\)")
WEBSITE = "Website: [slickfish.github.io](https://slickfish.github.io)"
QUICK_START = "## Quick start: verify the test vectors"
COMPARES = "## How it compares"
CLONE = "git clone https://github.com/Slickfish/talima.git"
ROWS = ["Ordinary logs", "SCITT receipts", "Agent audit-trail drafts", "Talima"]
VERIFIED = "talima-verify: VERIFIED"
LINK = re.compile(r"\]\(([^)\s]+)\)|\b(?:src|href)=\"([^\"]+)\"")
# Where a link outside the tree may go: (scheme, host, the path's first two parts, or None for any path)
OUTSIDE = {("https", "github.com", ("Slickfish", "talima")), ("https", "img.shields.io", None),
           ("https", "slickfish.github.io", ()),
           ("https", "www.rfc-editor.org", ("rfc", "rfc9943")),
           ("https", "datatracker.ietf.org", ("doc", "draft-sharif-agent-audit-trail"))}


def as_git_holds(path, root=REPO) -> bytes:
    """A tracked file's bytes as git's index holds them: what a commit made now would hold, whatever the working
    copy's line ends. Only where git cannot be run at all, the working copy's bytes (declared); where git runs and
    cannot give the file (an unmerged entry, a file not added), the test stops and says so."""
    try:
        done = _proc.run(["git", "cat-file", "blob", f":./{path.relative_to(root).as_posix()}"], cwd=root,
                         capture_output=True, timeout=30)
    except OSError:
        return path.read_bytes()
    assert done.returncode == 0, (f"git cannot give {path.relative_to(root).as_posix()} from its index: "
                                  f"{done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout


def the_readme() -> bytes:
    return as_git_holds(README)


def split(data: bytes) -> tuple:
    """(the front, as text, its rule with it; NEXUS's section, as bytes). With no rule there is no section."""
    front, rule, section = data.partition(RULE.encode("utf-8"))
    return (front + rule).decode("utf-8"), section


def blocks_of(front: str) -> list:
    """The front's blocks, as a blank line separates them."""
    return [block for block in front.strip("\n").split("\n\n")]


def one_sentence(text: str) -> bool:
    """One line that ends a sentence, and no sentence ends inside it."""
    return ("\n" not in text and text.endswith((".", "!", "?"))
            and not re.search(r"[.!?][\"')\]]*\s", text[:-1]))


def table_rows(block: str) -> list:
    """The table's rows, each a list of its cells' text; the delimiter row is not a row."""
    lines = block.split("\n")
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines]
    return [row for n, row in enumerate(rows) if n != 1] if len(lines) > 1 else rows


def links_of(front: str) -> list:
    return [a or b for a, b in LINK.findall(front)]


# What backticks can hold that is a path of this tree: what is in one of its folders, a page, or a file at its top.
WRITTEN = re.compile(r"`((?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+|[A-Z][A-Z_]+\.md|LICENSE|[a-z_-]+\.(?:py|yml|txt))`")
# A phrase of the README that F4 or F6 would refuse and that may stand, whole, and why. None does today.
ANSWERED: dict = {}


def less_answered(text: str, answered: dict) -> str:
    """The text with each answered phrase blanked, its lines where they were."""
    for phrase in answered:
        text = text.replace(phrase, re.sub(r"[^\n]", " ", phrase))
    return text


def path_problems(text: str, files: set) -> list:
    folders = {parts[0] for parts in (PurePosixPath(name).parts for name in files) if len(parts) > 1}
    return [f"`{name}` is written as a path, and is no tracked file" for name in WRITTEN.findall(text) if name not in files
            and (len(parts := PurePosixPath(name).parts) == 1 or parts[0] in folders)]


def link_problems(front: str, files: set) -> list:
    problems = []
    for target in links_of(front):
        parts = urlsplit(target)
        if parts.scheme:
            head = tuple(p for p in parts.path.split("/") if p)[:2]
            if not any(parts.scheme == s and parts.netloc == host and (path is None or head == path)
                       for s, host, path in OUTSIDE):
                problems.append(f"a link outside the tree to a place that OUTSIDE does not hold: {target}")
        elif posixpath.normpath(target) not in files:
            problems.append(f"a link to {target}, which is no tracked file")
    return problems


def front_problems(data: bytes, files: set, spec_title: "str | None" = None, answered: "dict | None" = None) -> list:
    """Every way the README's front is not F1's, F3's and F4's; empty when it is. The specification's title is
    read from the tree unless one is given."""
    front, section = split(data)
    problems = []
    returns = data.count(b"\r")
    if returns:
        problems.append(f"the README holds {returns} carriage return(s): it is committed with LF line ends alone")
    if not front.endswith(RULE) or section.startswith(b"\n"):
        problems.append("the front does not end with a rule, alone between blank lines, before NEXUS's section")
    if b"\n# NEXUS\n" not in section:
        problems.append("after the rule is no section of NEXUS's own")
    blocks = blocks_of(front)
    shape = ["heading", "sentence", "mark", "badges", "the website", "quick start", "the commands", "a paragraph",
             "the table's heading", "the table", "a rule"]
    if len(blocks) != len(shape):
        return problems + [f"the front has {len(blocks)} blocks, not the {len(shape)} it is made of: "
                           f"{[b.split(chr(10))[0][:40] for b in blocks]}"]
    heading, sentence, mark, badges, website, quick, commands, paragraph, compares, table, _rule = blocks
    if heading != HEADING:
        problems.append(f"the first heading is {heading!r}, not {HEADING!r}")
    if not one_sentence(sentence):
        problems.append(f"after the heading is not one sentence: {sentence!r}")
    if mark != MARK:
        problems.append(f"after the sentence is not the clay mark in Amendment 11's markup: {mark!r}")
    found = BADGE.findall(badges)
    if found != BADGES or " ".join(f"[![{a}]({i})]({t})" for a, i, t in found) != badges:
        problems.append(f"the badges are not the licence, the latest release and the specification's version, in "
                        f"that order and alone: {found}")
    if website != WEBSITE:
        problems.append(f"after the badges is not the website's link: {website!r}")
    if quick != QUICK_START:
        problems.append(f"the quick start's heading is {quick!r}")
    lines = commands.split("\n")
    if lines[0] != "```sh" or lines[-1] != "```" or len(lines) != 5:
        problems.append(f"the quick start is not one block of three commands: {lines}")
    if paragraph.startswith(("#", "|", "```", "<")):
        problems.append(f"after the commands is not a paragraph: {paragraph[:60]!r}")
    if compares != COMPARES:
        problems.append(f"the table's heading is {compares!r}")
    rows = table_rows(table)
    if len(rows) != 5 or rows[0] != ["", "What it records"] or [r[0] for r in rows[1:]] != ROWS \
            or any(len(r) != 2 or not r[1] for r in rows):
        problems.append(f"the table is not a header and the four rows {ROWS}, each with what it records: "
                        f"{[r[:1] for r in rows]}")
    if spec_title is None:
        spec_title = SPEC.read_text(encoding="utf-8").split("\n", 1)[0]
    if spec_title.split(":")[0] != "# Talima v1":
        problems.append(f"the specification's title does not state version 1: {spec_title!r}")
    whole = less_answered(data.decode("utf-8"), ANSWERED if answered is None else answered)
    return problems + link_problems(whole, files) + path_problems(whole, files)


# F6. A number with a point in it, wherever it stands (`python3.11`, `v.1.3.0`, `nexus-1.3.0.mcpb`); a version or a
# release and its number; a month beside a number, or alone where it is no other word; a year; a day in figures.
NUMBER = re.compile(r"(?<!\d)(?<!\d\.)\d+(?:\.\d+)+(?!\d)")
NAMED = re.compile(r"\b(?:versions?|releases?)\s+\d+\b(?!\.\d)|\bv\.?\d+\b(?!\.\d)", re.I)
MONTH = ("(?i:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|"
         "Nov(?:ember)?|Dec(?:ember)?)|May")
ALONE = "January|February|March|April|June|July|August|September|October|November|December"
DATE = re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?[\s-]+(?:of\s+)?(?:{MONTH})\b|\b(?:{MONTH})\.?[\s-]+(?:the\s+)?['\u2019]?\d+|"
                  rf"\b(?i:{ALONE})\b|\b(?:in|since|until|by|last|this|next|early|late|mid)\s+May\b|\b(?:19|20)\d\d\b|"
                  r"(?<![\d./-])\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}(?![./-]?\d)")


def the_python_floor() -> str:
    """The lowest Python `start.py` takes, asked of its own check."""
    version = namedtuple("version", "major minor micro")
    return "3." + str(min(minor for minor in range(60) if start.check_python_version(version(3, minor, 0))[0]))


def the_specifications_version() -> str:
    """`v1`: the word after the specification's name in its title."""
    return SPEC.read_text(encoding="utf-8").split("\n", 1)[0].split(":")[0].split()[-1]


def an_address(number: str) -> bool:
    parts = number.split(".")
    return len(parts) == 4 and all(int(part) < 256 for part in parts)


def stale_problems(data: bytes, answered: "dict | None" = None) -> list:
    """F6: every release's number and every date in the README, with its line; empty when there is none."""
    text, floor, spec = data.decode("utf-8"), the_python_floor(), the_specifications_version()
    answered = ANSWERED if answered is None else answered
    problems = [f"ANSWERED holds {phrase!r}, which the README does not say" for phrase in answered if phrase not in text]
    text = less_answered(text, answered)
    found = [(m.start(), m.group(0), "a release's number") for m in NUMBER.finditer(text)
             if m.group(0) != floor and not an_address(m.group(0))]
    found += [(m.start(), m.group(0), "a release's number") for m in NAMED.finditer(text) if m.group(0) != spec]
    found += [(m.start(), m.group(0), "a date") for m in DATE.finditer(text)]
    return problems + [f"line {text.count(chr(10), 0, at) + 1}: {' '.join(what.split())!r} reads as {kind}, which is out of date "
                       f"at the next release; if it is neither, answer for its phrase in ANSWERED" for at, what, kind in sorted(found)]


NOT_BUILT = "**Not built yet**"
IN_OTHER_WORDS = {"Continuous learning": "learning from confirmed outcomes on its own"}       # tests/test_cl0_guards.py, G5


def not_built_problems(data: bytes, names: "list | None" = None) -> list:
    """F7: the README's list against docs/CONTRACTS.md's, by the names that list gives in bold."""
    names = not_built_yet() if names is None else names
    paragraph = next((b for b in data.decode("utf-8").split("\n\n") if b.startswith(NOT_BUILT)), "")
    said = " ".join(paragraph.split()).partition("): ")[2].partition(". ")[0]
    items = [item.strip().removeprefix("and ") for item in said.split(";")]
    wanted = [IN_OTHER_WORDS.get(name, name if name[1:2].isupper() else name[0].lower() + name[1:]) for name in names]
    return ([f"not named: {name}" for name in wanted if name not in items]
            + [f"named, and not on the list: {item}" for item in items if item not in wanted])


def tracked_files() -> set:
    return {p.relative_to(REPO).as_posix() for p in tracked()}


def the_vectors() -> set:
    """The files the specification's section 14 lists, as paths of this tree."""
    text = SPEC.read_text(encoding="utf-8")
    section = text.split("## 14. Conformance and test vectors", 1)[1].split("\n## ", 1)[0]
    names = re.findall(r"^\| `([^`]+)` \|", section, re.M)
    return {posixpath.normpath(posixpath.join("tests/fixtures/tb_golden", name)) for name in names}


def the_commands(data: bytes) -> list:
    front, _section = split(data)
    block = next(b for b in blocks_of(front) if b.startswith("```sh\n"))
    return block.split("\n")[1:-1]


def command_problems(commands: list, files: set, vectors: set) -> list:
    """F2 without running anything: three commands, a clone of the public repository and two that run talima-verify
    on vectors of the specification, every path a clone holds."""
    problems = []
    if len(commands) != 3:
        problems.append(f"{len(commands)} commands, not three")
    if not commands or commands[0] != CLONE:
        problems.append(f"the first command is not {CLONE!r}")
    for line in commands[1:]:
        argv = shlex.split(line)
        if argv[:2] != ["python3", "talima/scripts/talima_verify.py"]:
            problems.append(f"not talima-verify run from the clone: {line}")
            continue
        paths = [PurePosixPath(a) for a in argv[2:] if PurePosixPath(a).parts[0] == "talima"]
        for path in paths:
            inside = PurePosixPath(*path.parts[1:]).as_posix()
            if inside not in files:
                problems.append(f"{line}: names {path}, which a clone does not hold")
            elif inside not in vectors:
                problems.append(f"{line}: names {path}, which the specification does not list as a test vector")
        if not paths:
            problems.append(f"{line}: names no file of the clone")
    return problems


def as_a_clone(folder, commands: list) -> None:
    """Lay out under `folder/talima` what a clone holds at the paths the commands name, and the scripts beside the
    verifier (it loads its other half from its own folder)."""
    wanted = {p.relative_to(REPO).as_posix() for p in tracked("scripts/*.py")}
    for line in commands[1:]:
        wanted |= {PurePosixPath(*PurePosixPath(a).parts[1:]).as_posix() for a in shlex.split(line)[2:]
                   if PurePosixPath(a).parts[0] == "talima" and len(PurePosixPath(a).parts) > 1}
    for rel in sorted(wanted):
        source = REPO / rel
        if source.is_file():
            target = folder / "talima" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


def run_problems(commands: list, folder) -> list:
    """F2, run: each command after the clone, by this Python, from `folder`; each must end with VERIFIED."""
    as_a_clone(folder, commands)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    problems = []
    for line in commands[1:]:
        argv = shlex.split(line)
        done = _proc.run([sys.executable, *argv[1:]], cwd=folder, env=env, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=120)
        last = (done.stdout.strip().splitlines() or [""])[-1]
        if done.returncode != 0 or last != VERIFIED:
            problems.append(f"{line}: exit {done.returncode}, last line {last!r}")
    return problems


def test_f1_the_front_is_the_amendments_and_nexus_section_follows():
    assert front_problems(the_readme(), tracked_files()) == []


def test_f2_the_quick_starts_three_commands_verify_the_specifications_vectors(tmp_path):
    commands = the_commands(the_readme())
    assert command_problems(commands, tracked_files(), the_vectors()) == []
    assert run_problems(commands, tmp_path) == []


def test_f6_the_readme_names_no_release_and_no_date():
    data = the_readme()
    assert data.decode("utf-8").count(the_python_floor()) >= 3, "non-vacuity: the numbers are read, and one may stand"
    assert stale_problems(data) == []


def test_f7_what_is_not_built_yet_is_what_the_contracts_list_names():
    contracts = " ".join((REPO / "docs" / "CONTRACTS.md").read_text(encoding="utf-8").split())
    assert len(not_built_yet()) >= 5, "non-vacuity: the list is read"
    assert not_built_problems(the_readme()) == []
    for name, words in IN_OTHER_WORDS.items():
        assert name in not_built_yet() and f"**{name}**: NEXUS does not {words.replace('learning', 'learn', 1)}." in contracts, name


# --- F5: the companions -----------------------------------------------------------------------------------------

def planted(old: str, new: str) -> bytes:
    data = the_readme()
    front, section = split(data)
    assert front.count(old) == 1, f"the plant's anchor is not in the front once: {old!r}"
    return front.replace(old, new, 1).encode("utf-8") + section


FRONT_PLANTS = [
    ("another heading", HEADING + "\n", "# Talima\n", "the first heading is"),
    ("a second sentence", "said.\n", "said. It is open.\n", "after the heading is not one sentence"),
    ("the mark at another width", 'width="96"', 'width="128"', "after the sentence is not the clay mark"),
    ("a badge left out", " [![Latest release](https://img.shields.io/github/v/release/Slickfish/talima)]"
     "(https://github.com/Slickfish/talima/releases/latest)", "", "the badges are not"),
    ("a row left out", "\n| Ordinary logs |", "\n| Ordinary logs (left out) |", "the table is not"),
    ("a row renamed", "| SCITT receipts |", "| Transparency receipts |", "the table is not"),
    ("a row added", "\n| Talima |", "\n| Signed logs | Lines, each signed. |\n| Talima |", "the table is not"),
    ("a link to another host", "https://github.com/Slickfish/talima/releases/latest",
     "https://example.invalid/talima/releases", "a link outside the tree to a place that OUTSIDE does not hold"),
    ("a link to no file", "](docs/TALIMA_SPEC.md)", "](docs/TALIMA_SPECIFICATION.md)", "which is no tracked file"),
    # the verifier's V7: a plant for each check the others did not reach
    ("another kind of rule before NEXUS's section", "\n---\n\n", "\n***\n\n", "the front does not end with a rule"),
    ("a second blank line before NEXUS's section", "\n---\n\n", "\n---\n\n\n", "the front does not end with a rule"),
    ("the rule against the table", "|\n\n---\n\n", "|\n---\n\n", "the front does not end with a rule"),
    ("another quick-start heading", QUICK_START + "\n", "## Quick start\n", "the quick start's heading is"),
    ("the commands in another kind of block", "```sh\n", "```bash\n", "is not one block of three commands"),
    ("a heading where the paragraph after the commands stands", "\nThe second and third commands",
     "\n## The second and third commands", "after the commands is not a paragraph"),
    ("another table heading", COMPARES + "\n", "## Comparison\n", "the table's heading is"),
    ("another website", "(https://slickfish.github.io)", "(https://slickfish.example)", "is not the website's link"),
    ("a page of the website that nobody meant", "(https://slickfish.github.io)", "(https://slickfish.github.io/old)",
     "a link outside the tree to a place that OUTSIDE does not hold"),
    ("no website", WEBSITE + "\n\n", "", "the front has 10 blocks"),
]


@pytest.mark.parametrize("what, old, new, named", FRONT_PLANTS, ids=[p[0].replace(" ", "-") for p in FRONT_PLANTS])
def test_f5_companions_a_front_that_is_not_the_amendments_is_named(what, old, new, named):
    found = front_problems(planted(old, new), tracked_files())
    assert any(named in p for p in found), (what, found)


def test_f5_companion_a_specification_of_another_version_is_named():
    found = front_problems(the_readme(), tracked_files(), spec_title="# Talima v2: the record and verification "
                                                                     "specification")
    assert found == ["the specification's title does not state version 1: '# Talima v2: the record and "
                     "verification specification'"], found


def test_f5_companion_two_badges_swapped_are_named():
    data = the_readme()
    front, section = split(data)
    found = BADGE.findall(front)
    first, second = (f"[![{a}]({i})]({t})" for a, i, t in found[:2])
    swapped = front.replace(first + " " + second, second + " " + first, 1).encode("utf-8") + section
    assert any("the badges are not" in p for p in front_problems(swapped, tracked_files()))


def test_f5_companion_a_readme_without_nexus_section_is_named():
    front, _section = split(the_readme())
    found = front_problems(front.encode("utf-8"), tracked_files())
    assert found == ["after the rule is no section of NEXUS's own"], found


@pytest.mark.parametrize("sentence, named", [
    ("Version 1.4.0 is the one these pages describe.", "'1.4.0'"),
    ("The console came with v.1.6.0 of it.", "'1.6.0'"),
    ("Everything here is of release 2 of the engine.", "'release 2'"),
    ("The interceptor needs V3 or later.", "'V3'"),
    ("Last tried on 24-Feb-28.", "'24-Feb'"),
    ("Last tried in October.", "'October'"),
    ("Last tried in october '27.", '"october \'27"'),
    ("Last tried on the 9 april run.", "'9 april'"),
    ("Last tried in late May.", "'late May'"),
    ("It was read again at version 2.0.", "'2.0'"),
    ("Since v1.10.2 the record says more.", "'1.10.2'"),
    ("Take `nexus-1.5.1-linux-x86_64.mcpb` from the release.", "'1.5.1'"),
    ("Python 3.12 or later.", "'3.12'"),
    ("The suite last ran there on 3 February 2027.", "'3 February'"),
    ("The suite last ran there on the 3rd\nof February.", "'3rd of February'"),
    ("Read again in Mar. 27.", "'Mar. 27'"),
    ("Read again on 2027-01-05.", "'2027'"),
    ("Read again on 5/1/27.", "'5/1/27'"),
    ("Windows was last tried in the spring of 2028.", "'2028'"),
])
def test_f6_companions_a_release_or_a_date_is_named_with_its_line(sentence, named):
    """Each planted where Status stands, in a README that has none: that line is named, and no other."""
    data = the_readme()
    text = data.decode("utf-8")
    assert text.count("\n## Status\n\n") == 1
    line = text[:text.index("\n## Status\n\n")].count("\n") + 4
    found = stale_problems(text.replace("\n## Status\n\n", f"\n## Status\n\n{sentence}\n\n", 1).encode("utf-8"))
    assert found and all(p.startswith((f"line {line}: ", f"line {line + 1}: ")) for p in found), (sentence, found)
    assert any(p.startswith(f"line {line}: {named} reads as ") for p in found), (sentence, found)


def test_f6_companion_a_phrase_that_only_looks_like_one_is_answered_for_whole():
    data = the_readme()
    text = data.decode("utf-8").replace("\nThe terms are in `LICENSE`.\n", "\nThe terms are Apache License 2.0's, in `LICENSE`.\n", 1)
    assert text != data.decode("utf-8") and len(stale_problems(text.encode("utf-8"))) == 1
    answered = {"Apache License 2.0": "the licence's own name"}
    assert stale_problems(text.encode("utf-8"), answered) == []
    assert stale_problems(data, answered) == ["ANSWERED holds 'Apache License 2.0', which the README does not say"]
    beside = text.replace("Apache License 2.0's", "Apache License 2.0's, as of 2.1").encode("utf-8")
    assert len(stale_problems(beside, answered)) == 1, "the phrase is answered for, and not its line"


@pytest.mark.parametrize("sentence", [
    "Set `LLM_BACKEND` to `stub`, and `OLLAMA_URL` to where it listens.", "A question marked `SECRET` is a `POST` of `application/json`.",
    "The image is `ghcr.io/slickfish/talima`, and the profile listens on 10.0.0.10, 172.16.0.10 or 10.10.10.10.",
    "It writes `credential.json` beside `identity.json`, and counts to 2048 or 1,234.",
])
def test_f4_f6_companions_an_ordinary_sentence_is_refused_by_neither(sentence):
    front, section = split(the_readme())
    text = front.encode("utf-8") + section.replace(b"\n## Status\n\n", f"\n## Status\n\n{sentence}\n\n".encode("utf-8"), 1)
    if "2048" in sentence:
        assert [p.split(" reads as")[0].split(": ")[1] for p in stale_problems(text)] == ["'2048'"], "a year's own shape: answered for"
        assert stale_problems(text, {"2048 or 1,234": "a count"}) == []
    else:
        assert stale_problems(text) == [], sentence
    assert front_problems(text, tracked_files()) == [], sentence


def test_f4_companion_a_path_of_an_instance_and_a_link_elsewhere_are_answered_for():
    front, section = split(the_readme())
    said = "The store is `data/kb.db`; get [Ollama](https://ollama.com)."
    text = front.encode("utf-8") + section.replace(b"\n## Status\n\n", f"\n## Status\n\n{said}\n\n".encode("utf-8"), 1)
    assert len(front_problems(text, tracked_files())) == 2, front_problems(text, tracked_files())
    answered = {"`data/kb.db`": "an instance's own store", "[Ollama](https://ollama.com)": "the model server's own page"}
    assert front_problems(text, tracked_files(), answered=answered) == []


def test_f7_companions_a_name_missing_and_a_name_too_many_are_named():
    data, names = the_readme(), not_built_yet()
    assert not_built_problems(data, names + ["MCP over HTTP"]) == ["not named: MCP over HTTP"]
    assert not_built_problems(data, names + ["A tide table"]) == ["not named: a tide table"]
    assert not_built_problems(data, names[1:]) == [f"named, and not on the list: {names[0][0].lower() + names[0][1:]}"]
    assert len(not_built_problems(data.replace(NOT_BUILT.encode(), b"**Later**"), names)) >= len(names)


@pytest.mark.parametrize("what, old, new, named", [
    ("a path to nothing", "`docs/REFERENCE_GATEWAY.md`", "`docs/REFERENCE_GATEWAYS.md`", "`docs/REFERENCE_GATEWAYS.md` is written as a path"),
    ("a program that is not there", "`scripts/uat_simulate.py`", "`scripts/uat_simulated.py`", "`scripts/uat_simulated.py` is written as a path"),
    ("a page that is not there", "`THREAT_MODEL.md`", "`THREATS.md`", "`THREATS.md` is written as a path"),
    ("a link elsewhere", "](docs/CONTRACTS.md)", "](https://example.invalid/contracts)", "a link outside the tree to a place"),
])
def test_f4_companions_a_path_or_a_link_of_nexus_section_that_leads_nowhere_is_named(what, old, new, named):
    front, section = split(the_readme())
    assert old.encode("utf-8") in section, what
    found = front_problems(front.encode("utf-8") + section.replace(old.encode("utf-8"), new.encode("utf-8")), tracked_files())
    assert found and all(named in p for p in found), (what, found)


def test_f6_companion_the_floor_moves_with_start_py(monkeypatch):
    """The README's `3.11` stands because `start.py` takes 3.11: when its check moves, the README is named."""
    was = the_python_floor()
    major, minor = was.split(".")
    monkeypatch.setattr(start, "check_python_version", lambda v=None: (v.minor > int(minor), "a later floor"))
    assert the_python_floor() == f"{major}.{int(minor) + 1}"
    assert any(f"{was!r} reads as a release's number" in p for p in stale_problems(the_readme()))


def test_f5_companions_a_command_that_is_not_the_quick_starts_is_named(tmp_path):
    commands, files, vectors = the_commands(the_readme()), tracked_files(), the_vectors()
    assert command_problems(commands + [commands[1]], files, vectors) == ["4 commands, not three"]
    missing = [commands[0], commands[1].replace("credential.json", "credential_nope.json"), commands[2]]
    assert any("which a clone does not hold" in p for p in command_problems(missing, files, vectors))
    not_a_vector = [commands[0], commands[1].replace("tests/fixtures/tb_golden/credential.json",
                                                     "tests/fixtures/tb_golden/proof.json"), commands[2]]
    assert any("does not list as a test vector" in p for p in command_problems(not_a_vector, files, vectors))
    assert "tests/fixtures/tb_golden/proof.json" in files
    another_clone = ["git clone https://github.com/someone/else.git", commands[1], commands[2]]
    assert command_problems(another_clone, files, vectors) == [f"the first command is not {CLONE!r}"]
    other_program = [commands[0], commands[1].replace("talima_verify.py", "nexus_verify.py"), commands[2]]
    assert any("not talima-verify run from the clone" in p for p in command_problems(other_program, files, vectors))
    no_file = [commands[0], "python3 talima/scripts/talima_verify.py --help", commands[2]]
    assert command_problems(no_file, files, vectors) == ["python3 talima/scripts/talima_verify.py --help: names no "
                                                         "file of the clone"]
    unpinned = [commands[0], " ".join(shlex.split(commands[1])[:3]), commands[2]]
    assert command_problems(unpinned, files, vectors) == []
    found = run_problems(unpinned, tmp_path)
    assert len(found) == 1 and found[0].endswith("exit 1, last line 'talima-verify: NOT VERIFIED (1 failure(s))'"), \
        found


def test_f5_companions_a_carriage_return_anywhere_is_named():
    """Delta check 1's D6 and delta check 2's E1 and E2: a CRLF line end and a lone CR in NEXUS's section, and a CR
    in the front, each planted in the bytes read."""
    data = the_readme()
    inside = len(data) - len(split(data)[1]) // 2
    line_end, space = data.index(b"\n", inside), data.index(b" ", inside)
    assert data[space - 1:space] not in (b"\n", b"\r") and data[space + 1:space + 2] not in (b"\n", b"\r")
    front_line_end = data.index(b"\n", data.index(b"The second and third commands"))
    for planted, what in ((data[:line_end] + b"\r" + data[line_end:], "a CRLF in NEXUS's section"),
                          (data[:space] + b"\r" + data[space + 1:], "a lone CR in NEXUS's section"),
                          (data[:front_line_end] + b"\r" + data[front_line_end:], "a CR in the front")):
        assert planted.count(b"\r") == 1, what
        found = front_problems(planted, tracked_files())
        assert any(p.startswith("the README holds 1 carriage return(s)") for p in found), (what, found)


def test_f5_companion_the_bytes_read_are_the_index_not_the_working_copy(tmp_path):
    """A repository of the test's own whose working copy differs from its index: the reader gives the index's bytes,
    not the working copy's however read (delta check 2's E3: a reader that turned the working copy's CRLF into LF
    passed the earlier witness); and a file git cannot give stops the test (E8)."""
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    clean.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    for argv in (["git", "init", "-q", str(tmp_path)],):
        assert _proc.run(argv, cwd=tmp_path, env=clean, capture_output=True, timeout=60).returncode == 0
    path = tmp_path / "file.txt"
    path.write_bytes(b"as staged\r\n")
    assert _proc.run(["git", "add", "file.txt"], cwd=tmp_path, env=clean, capture_output=True,
                     timeout=60).returncode == 0
    path.write_bytes(b"as the working copy has it\n")
    assert as_git_holds(path, root=tmp_path) == b"as staged\r\n", "the bytes read are not the index's"
    other = tmp_path / "not-added.txt"
    other.write_bytes(b"x\n")
    with pytest.raises(AssertionError, match="git cannot give not-added.txt from its index"):
        as_git_holds(other, root=tmp_path)
    # The last delta check's F3: the folder given may be below the repository's top; the path is read from it.
    inner = tmp_path / "inner"
    inner.mkdir()
    (inner / "file.txt").write_bytes(b"inside\n")
    assert _proc.run(["git", "add", "inner/file.txt"], cwd=tmp_path, env=clean, capture_output=True,
                     timeout=60).returncode == 0
    assert as_git_holds(inner / "file.txt", root=inner) == b"inside\n"


def test_f5_companion_the_file_is_read_only_through_the_reader_of_the_index():
    """The last delta check's F4: the_readme read the working copy and every test passed on a checkout whose
    working copy is the index's. Read by AST: each reads through as_git_holds and touches no file itself."""
    tree = ast.parse(pathlib.Path(__file__).read_text(encoding="utf-8"))
    for site in ('the_readme',):
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == site)
        calls = {getattr(c.func, "attr", getattr(c.func, "id", "")) for c in ast.walk(function)
                 if isinstance(c, ast.Call)}
        assert "as_git_holds" in calls and not calls & {"read_bytes", "read_text", "open"}, (site, sorted(calls))
