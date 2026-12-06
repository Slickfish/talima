"""W16 part 7e (run/specs/W16.md E36): every limitation THREAT_MODEL.md states carries one status of a closed set,
and the hardening table follows the limitations row for row.

Before this the limitations were a list in which "built", "none of NEXUS's own" and "off by default" stood in
brackets, in words chosen for each, and a hardening list of seven items followed five of them. A reader could not
tell which limitations stay, which were narrowed and which are gone, and nothing failed when one was added with no
word at all.

WHAT IS HELD
    T1  The list. Every top-level list item of "Known limitations, each with its status" opens with a bold name
        and, straight after it, `*Status: <word>.*`, the word one of STATUSES, once. No name twice. The section's
        own table defines exactly those words. And each status keeps its promise in the item's own text: a
        `reduced` limitation says "What is left"; a `closed` one does not (something left is `reduced`); a
        `declared` one names "the supported answer"; a `by design` one "the alternative".
    T2  The table. "Hardening: what is built against each limitation" has one row a limitation, in the list's
        order, each with the list's name and the list's status.
    T3  The tests. A `closed` or `reduced` row names at least one test file; every file a row names is a tracked
        test file that holds a test; a row that names none says `none`.
    Witnesses: each plants one change in the real document (so everything else of it holds) that the guard's
        source does not write out, and asserts the guard fails naming it: a limitation with no status, a status
        outside the set, the right word in another case, two statuses, a name twice, a promise not kept (three),
        a definition gone, a row missing, a row for no limitation, two rows swapped, a row's status changed, a
        reduced row with no test, a test that does not exist, a tracked file that holds no test.
WHAT IS NOT HELD
    That a status is the right one, that a named test holds what its row says, or that the list is complete: a
    reader's judgement, and W16's verifier's. That the words after "What is left" are true.
"""
from __future__ import annotations

import ast
import functools
import re
from collections import Counter

import pytest

from tests._tracked import REPO, tracked

DOCUMENT = "THREAT_MODEL.md"
STATUSES = ("closed", "reduced", "declared", "by design")
LIMITS = "## Known limitations, each with its status"
TABLE = "## Hardening: what is built against each limitation"
ITEM = re.compile(r"^- \*\*(?P<name>[^*]+?)\.\*\* \*Status: (?P<status>[^*]*?)\.\*(?P<body>.*)$", re.S)
PROMISES = {                      # status -> (the phrase, whether the item must hold it)
    "reduced": ("What is left", True),
    "closed": ("What is left", False),
    "declared": ("supported answer", True),
    "by design": ("alternative", True),
}
TEST_PATH = re.compile(r"`(tests/[A-Za-z0-9_./-]+)`")
NONE = "none"


def document() -> str:
    return (REPO / DOCUMENT).read_text(encoding="utf-8")


def section(text: str, heading: str) -> "str | None":
    """The lines under `heading` up to the next heading of its level; None when the document has no such heading,
    or has it twice."""
    lines = text.splitlines()
    at = [n for n, line in enumerate(lines) if line.rstrip() == heading]
    if len(at) != 1:
        return None
    end = next((n for n in range(at[0] + 1, len(lines)) if lines[n].startswith("## ")), len(lines))
    return "\n".join(lines[at[0] + 1:end])


def list_items(body: str) -> list:
    """Each top-level list item with its continuation lines, joined by single spaces."""
    items, current = [], None
    for line in body.splitlines():
        if line.startswith("- "):
            current = [line]
            items.append(current)
        elif current is not None and line.startswith(" ") and line.strip():
            current.append(line.strip())
        else:
            current = None
    return [" ".join(parts) for parts in items]


def rows(body: str, first_cell: str) -> "list | None":
    """The cells of each row of the table whose header's first cell is `first_cell`; None when there is none."""
    lines = body.splitlines()
    for n, line in enumerate(lines):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.lstrip().startswith("|") and cells and cells[0] == first_cell:
            out = []
            for row in lines[n + 2:]:
                if not row.lstrip().startswith("|"):
                    break
                out.append([c.strip() for c in row.strip().strip("|").split("|")])
            return out
    return None


@functools.lru_cache(maxsize=1)
def tracked_tests() -> dict:
    """{tracked test file: whether it holds a test function}, by AST."""
    out = {}
    for path in tracked("tests/*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        out[path.relative_to(REPO).as_posix()] = any(
            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_") for n in ast.walk(tree))
    return out


def limitations(text: str) -> "tuple[list, list]":
    """([(name, status, body)], problems) for the list."""
    body = section(text, LIMITS)
    if body is None:
        return [], [f"T1: the document has no section {LIMITS!r}, or has it twice"]
    found, problems = [], []
    for item in list_items(body):
        m = ITEM.match(item)
        if m is None:
            problems.append(f"T1: a limitation does not open with a bold name and one status: {item[:70]!r}")
            continue
        name, status, rest = m.group("name"), m.group("status"), m.group("body")
        found.append((name, status, rest))
        if status not in STATUSES:
            problems.append(f"T1: {name!r} carries the status {status!r}, which is not one of {STATUSES}")
            continue
        if "*Status:" in rest:
            problems.append(f"T1: {name!r} states a status twice")
        phrase, wanted = PROMISES[status]
        if (phrase in rest) != wanted:
            problems.append(f"T1: {name!r} is {status} and " + (f"does not say {phrase!r}" if wanted else
                                                                  f"says {phrase!r}: something left is `reduced`"))
    for name, n in sorted(Counter(name for name, _s, _b in found).items()):
        if n > 1:
            problems.append(f"T1: the name {name!r} is given to {n} limitations")
    defined = rows(body, "Status")
    words = sorted(cells[0].strip("`") for cells in defined) if defined else []
    if words != sorted(STATUSES):
        problems.append(f"T1: the section's table defines {words}, not exactly {sorted(STATUSES)}")
    return found, problems


def problems(text: str, files: "dict | None" = None) -> list:
    """Everything that does not hold of the document, each line opening with its rule."""
    files = tracked_tests() if files is None else files
    found, out = limitations(text)
    body = section(text, TABLE)
    table = rows(body, "Limitation") if body is not None else None
    if table is None:
        return out + [f"T2: the document has no section {TABLE!r} with a table whose first column is Limitation"]
    names = [name for name, _s, _b in found]
    status_of = {name: status for name, status, _b in found}
    in_table = [cells[0] for cells in table]
    for name in names:
        if name not in in_table:
            out.append(f"T2: the table has no row for the limitation {name!r}")
    for name in in_table:
        if name not in names:
            out.append(f"T2: the table has a row for {name!r}, which is no limitation of the list")
    shared = [n for n in in_table if n in names]
    if shared != [n for n in names if n in in_table]:
        first = next(i for i, (a, b) in enumerate(zip(shared, [n for n in names if n in in_table])) if a != b)
        out.append(f"T2: the table's order leaves the list's at {shared[first]!r}")
    for cells in table:
        if len(cells) != 4:
            out.append(f"T2: the row for {cells[0]!r} has {len(cells)} cells, not 4")
            continue
        name, status, _built, tests = cells
        if name in status_of and status != status_of[name]:
            out.append(f"T2: the row for {name!r} says {status!r} where the list says {status_of[name]!r}")
        named = TEST_PATH.findall(tests)
        if not named and tests != NONE:
            out.append(f"T3: the row for {name!r} names no test file and does not say {NONE!r}: {tests[:60]!r}")
        if not named and status_of.get(name, status) in ("closed", "reduced"):
            out.append(f"T3: the row for {name!r} is {status_of.get(name, status)} and names no test of what was built")
        for rel in named:
            if rel not in files:
                out.append(f"T3: the row for {name!r} names {rel}, which is no tracked test file")
            elif not files[rel]:
                out.append(f"T3: the row for {name!r} names {rel}, which holds no test")
    return out


def check(text: str, rule: str, files: "dict | None" = None) -> None:
    found = [p for p in problems(text, files) if p.startswith(rule)]
    assert found == [], "\n".join(found)


# ---------------------------------------------------------------- the document as it is

def test_t1_every_limitation_carries_one_status_of_the_closed_set_and_keeps_its_promise():
    text = document()
    found, _problems = limitations(text)
    by_status = Counter(status for _n, status, _b in found)
    print(f"\nT1 population: {len(found)} limitations: {dict(by_status)}")
    assert len(found) >= 12, f"non-vacuity: {len(found)} limitations were read"
    assert all(by_status[s] for s in ("reduced", "declared", "by design")), f"non-vacuity: {dict(by_status)}"
    check(text, "T1")


def test_t2_the_hardening_table_follows_the_limitations_row_for_row():
    text = document()
    table = rows(section(text, TABLE) or "", "Limitation")
    print(f"\nT2 population: {len(table or [])} rows")
    assert table and len(table) >= 12, "non-vacuity: the table was not read"
    check(text, "T2")


def test_t3_a_closed_or_reduced_row_names_tests_that_exist_and_hold_a_test():
    text, files = document(), tracked_tests()
    table = rows(section(text, TABLE) or "", "Limitation") or []
    named = sorted({rel for cells in table for rel in TEST_PATH.findall(cells[-1])})
    print(f"\nT3 population: {len(named)} test files named by {len(table)} rows; {len(files)} tracked test files")
    assert len(named) >= 15 and len(files) >= 200, "non-vacuity: the rows' tests and the tracked tests"
    check(text, "T3", files)


# ---------------------------------------------------------------- witnesses

def _item(text: str, name: str) -> str:
    """The list item of the limitation `name`, as the document writes it (its lines)."""
    lines, out = text.splitlines(keepends=True), []
    for line in lines:
        if line.startswith(f"- **{name}.**"):
            out = [line]
        elif out and line.startswith(" ") and line.strip():
            out.append(line)
        elif out:
            break
    assert out, f"the document has no limitation named {name!r}"
    return "".join(out)


def _row(text: str, name: str) -> str:
    line = next((x for x in text.splitlines(keepends=True) if x.startswith(f"| {name} |")), None)
    assert line, f"the table has no row for {name!r}"
    return line


def _swap(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, (old[:60], text.count(old))
    return text.replace(old, new)


def _first(text: str, status: str) -> str:
    """The name of the first limitation of the list with `status`."""
    name = next((n for n, s, _b in limitations(text)[0] if s == status), None)
    assert name, f"the document has no {status} limitation to plant in"
    return name


def _restated(text: str, name: str, status: str, new: str) -> str:
    return _swap(text, f"- **{name}.** *Status: {status}.*", f"- **{name}.** {new}")


def _without(text: str, name: str, phrase: str) -> str:
    item = _item(text, name)
    assert phrase in item
    return _swap(text, item, item.replace(phrase, "And"))


def _one_more(text: str) -> str:
    """A limitation the table has no row for, written after the list's last item."""
    last = _item(text, limitations(text)[0][-1][0])
    return _swap(text, last, last + "- **No rate limit of its own.** *Status: declared.* The supported answer is the "
                 "proxy's.\n")


def _rows_swapped(text: str) -> str:
    table = rows(section(text, TABLE), "Limitation")
    a, b = _row(text, table[1][0]), _row(text, table[2][0])
    return _swap(text, a + b, b + a)


def _row_status(text: str, status: str, new: str) -> str:
    row = _row(text, _first(text, status))
    return _swap(text, row, row.replace(f"| {status} |", f"| {new} |", 1))


def _row_tests(text: str, status: str, new: str) -> str:
    row = _row(text, _first(text, status))
    return _swap(text, row, row.rsplit("|", 2)[0] + f"| {new} |\n")


PLANTS = {
    # name: (rule, the planted document from the real one, what the guard must say)
    "a limitation with no status": (
        "T1", lambda t: _restated(t, _first(t, "reduced"), "reduced", ""), "does not open with a bold name and one status"),
    "a status outside the set": (
        "T1", lambda t: _restated(t, _first(t, "reduced"), "reduced", "*Status: mitigated.*"), "'mitigated', which is not one of"),
    "the right word in another case": (
        "T1", lambda t: _restated(t, _first(t, "declared"), "declared", "*Status: Declared.*"), "'Declared', which is not one of"),
    "a status in the name's brackets, as the list had it": (
        "T1", lambda t: _swap(t, f"- **{_first(t, 'declared')}.** *Status: declared.*",
                              f"- **{_first(t, 'declared')} (declared).**"), "does not open with a bold name and one status"),
    "two statuses": (
        "T1", lambda t: _restated(t, _first(t, "reduced"), "reduced", "*Status: reduced.* *Status: closed.*"),
        "states a status twice"),
    "a name twice": (
        "T1", lambda t: t.replace(_item(t, _first(t, "by design")), _item(t, _first(t, "by design")) * 2), "is given to 2 limitations"),
    "a reduced limitation that does not say what is left": (
        "T1", lambda t: _without(t, _first(t, "reduced"), "What is left"), "is reduced and does not say 'What is left'"),
    "a declared limitation with no answer named": (
        "T1", lambda t: _without(t, _first(t, "declared"), "supported answer"), "is declared and does not say"),
    "a limitation called closed with something left": (
        "T1", lambda t: _restated(t, _first(t, "reduced"), "reduced", "*Status: closed.*"), "something left is `reduced`"),
    "a definition taken out of the section's table": (
        "T1", lambda t: _swap(t, next(x for x in t.splitlines(keepends=True) if x.startswith("| `by design` |")), ""),
        "defines ['closed', 'declared', 'reduced'], not exactly"),
    "a limitation added to the list with no row": (
        "T2", _one_more, "has no row for the limitation 'No rate limit of its own'"),
    "a row for no limitation": (
        "T2", lambda t: t.rstrip("\n") + "\n| No audit of the audit | declared | Nothing | none |\n",
        "a row for 'No audit of the audit', which is no limitation"),
    "two rows swapped": ("T2", _rows_swapped, "the table's order leaves the list's at"),
    "a row whose status moved": (
        "T2", lambda t: _row_status(t, "declared", "reduced"), "says 'reduced' where the list says 'declared'"),
    "a reduced row with no test": (
        "T3", lambda t: _row_tests(t, "reduced", NONE), "is reduced and names no test of what was built"),
    "a row whose tests cell is left empty": (
        "T3", lambda t: _row_tests(t, "declared", ""), f"names no test file and does not say {NONE!r}"),
    "a test that does not exist": (
        "T3", lambda t: _row_tests(t, "reduced", "`tests/test_w16_nothing_of_the_kind.py`"), "which is no tracked test file"),
    "a tracked file that holds no test": (
        "T3", lambda t: _row_tests(t, "reduced", "`tests/_tracked.py`"), "tests/_tracked.py, which holds no test"),
}


@pytest.mark.parametrize("plant", sorted(PLANTS))
def test_witness_a_document_that_breaks_one_rule_fails_naming_it(plant):
    rule, make, said = PLANTS[plant]
    text, files = document(), tracked_tests()
    check(text, rule, files)                                   # non-vacuity: the document as it is holds the rule
    planted = make(text)
    assert planted != text, "the plant changed nothing"
    with pytest.raises(AssertionError) as failed:
        check(planted, rule, files)
    assert said in str(failed.value), f"{plant}: the guard failed without naming it:\n{failed.value}"


# ---------------------------------------------------------------- T4: every limitation's status, pinned (W16's verifier)

#: Each limitation and its status. A status changed, or a limitation added, taken out or renamed, fails until this is
#: edited too (`reduced` renamed `closed` passed T1 once "What is left" read "What remains").
LIMITATION_STATUSES = {
    'Open reads in token mode': 'reduced',
    'No TLS of its own': 'reduced',
    'One shared operator token, no per-user identity': 'reduced',
    'No logins and no second factor of its own': 'declared',
    "The operator token rode the console's page": 'closed',
    # W16-B31 (the operator's ruling of 5 December): "served to whoever fetches its page", declared, became this,
    # reduced: the session to a local client alone, the token once beyond loopback.
    "The console's session beyond loopback": 'reduced',
    'A page under another name could reach the console': 'closed',
    "A declared name is trusted as the instance's own": 'declared',
    'No encryption at rest': 'declared',
    'The instance key sits beside the store': 'reduced',
    'An undisclosed field is hidden jointly, not alone': 'by design',
    'A signature proves who sealed, not when': 'declared',
    'A signed request names its sender': 'by design',
    "A release's origin rests on the repository": 'reduced',
    'What ships is what resolved on the day': 'reduced',
    'No independent review': 'declared',
}


def pin_problems(text: str) -> list:
    found = {name: status for name, status, _b in limitations(text)[0]}
    out = [f"T4: {name!r} is {found[name]!r} where the pin says {LIMITATION_STATUSES[name]!r}" for name in sorted(found)
           if name in LIMITATION_STATUSES and found[name] != LIMITATION_STATUSES[name]]
    out += [f"T4: {name!r} is a limitation the pin does not hold" for name in sorted(set(found) - set(LIMITATION_STATUSES))]
    out += [f"T4: {name!r} is pinned and is no limitation" for name in sorted(set(LIMITATION_STATUSES) - set(found))]
    return out


def test_t4_every_limitations_status_is_the_pinned_one():
    assert len(LIMITATION_STATUSES) >= 12, "non-vacuity"
    assert pin_problems(document()) == []


def test_t4_witness_reduced_made_closed_with_what_is_left_reworded_is_named():
    text = document()
    name = _first(text, "reduced")
    item = _item(text, name)
    planted = _swap(text, item, item.replace("What is left", "What remains").replace(
        f"- **{name}.** *Status: reduced.*", f"- **{name}.** *Status: closed.*"))
    check(planted, "T1")                       # the flip passes T1's promise: only the pin can see it
    found = pin_problems(planted)
    with pytest.raises(AssertionError):
        assert found == [], found
    assert any("where the pin says 'reduced'" in p for p in found), found
