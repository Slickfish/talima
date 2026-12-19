"""A page or a source that cites the register is held to it (W16-B33's verifier and its delta checks, 6 December).

docs/GLOSSARY.md: "BACKLOG" before an id cites that line of the register, a known gap the text is describing.
CLAUDE.md and `after_answer_timeout`'s docstring both cited BACKLOG DIGEST-B1 as a ruling still to come, a day
after it was ruled and in the commit that built it; other citations named, as a gap, a line the register had
closed or fixed.

WHAT IS HELD
    C1  Every `BACKLOG <id>` in a tracked file outside the records and the tests names a line the register holds.
        Where the register marks that line done or ruled, the citation says so in its own words: the register's
        word directly after the id and a comma, as in `BACKLOG W6-B6, closed by W8`. The words are `closed`,
        `fixed` and `resolved` for done (any of the three, in any case) and `ruled` for a ruling. Nothing else
        near the citation counts: not a word before it, later in its parenthesis or in the next sentence. A line
        the register marks neither way is cited freely.
    How the register is read: a line is an entry that begins `- **<id>`. An id is a capital, then letters and
        digits, then one or more hyphenated parts that each begin with a capital or a digit (`W16-B33`, `W3b-F9`,
        `A6-1`). A line is done when the bold head of any of its entries carries one of the three words, not
        directly after `be` or `not` ("MUST be fixed before W4" is a duty), wherever the head breaks its lines,
        or when its entry's body opens a parenthesis with one, capitalised (`(Closed by ...`); it is ruled when a
        head says `ruled` and nothing says done.
    How a citation is read: across line breaks, the comment marks `#`, `--`, `//` and `>` at a line's start, code
        marks and bold. After the first id, each further one joined by a comma, "and", "or" or a stroke is read
        where the register holds it, and the word after the last covers them all.
    Witnesses (PLANTED): against a planted register, each form above is named or passed as its line's state
        says, the guard's assertion failing where one is named; the planted register reads as its entries say; a
        done line taken from the real register at run time, cited as a gap, is named; and the files read are
        git's list, taken a second way, less the records, the tests and what does not decode. No planted id is
        in the register.
WHAT IS NOT HELD
    Shown under LIMITS: a joined token the register does not hold is not read as an id, so a mistyped second id
    passes, and so does any id after it; and a comment whose line ends at the citation's comma, before code that
    begins with the word. Also: a head that speaks of a part ("one half resolved") reads as done, so its citation
    carries the word, and so does a head that denies or defers in other words ("not yet closed", "never fixed",
    "ruled out"); a compound that begins with the word after the comma (`closed-loop`) passes as the word; an id
    followed by a hyphen and more (`W16-B33-style`) is not read as a citation; a closure the register writes in
    neither form; a line the register enters as a heading, a bold paragraph or a range (a citation of one is
    named as no line); a citation wrapped inside a block comment or behind another mark; an id in italics or in
    a link; a stale sentence that cites no line, or names one without "BACKLOG" directly before the id. Whether a
    citation is true beyond the line's state. The records (BACKLOG.md, RUN_*.md, run/, CHANGELOG.md,
    RULINGS_TAKEN_BY_THE_RUN.md) and the tests, which cite a line as it stood on their day. A tree without the
    register (the public one): no test here reads that tree, and each says so.
"""
from __future__ import annotations

import re

import pytest

from tests import _proc
from tests._tracked import REPO, tracked

REGISTER = REPO / "BACKLOG.md"
ID = r"[A-Z][A-Za-z0-9]*(?:-[A-Z0-9][A-Za-z0-9]*)+"
END = r"(?![A-Za-z0-9-])"
ENTRY = re.compile(rf"^- \*\*({ID}){END}(.*?)\*\*(.*?)(?=^- \*\*|^#|\Z)", re.M | re.S)
FIRST = re.compile(rf"\bBACKLOG:? ({ID}){END}")
JOINED = re.compile(rf"(?:, (?:and |or )?| (?:and|or) | ?/ ?)({ID}){END}")
WORD = re.compile(r", ([A-Za-z]+)")
DONE = ("closed", "fixed", "resolved")
RULED = "ruled"
RECORDS = ("BACKLOG.md", "CHANGELOG.md", "RULINGS_TAKEN_BY_THE_RUN.md", "RUN_", "run/", "tests/")
MARK = re.compile(r"^[ \t]*(?:#+|--|//|>)[ \t]?")


def in_a_head(words) -> "re.Pattern":
    return re.compile(rf"(?<!\bbe )(?<!\bnot )\b({'|'.join(words)})\b", re.I)


def register_lines(text: str) -> dict:
    """id -> the state the register gives the line: one of its words for done, `ruled`, or None. Every entry of
    an id is read (some are entered twice), each head whole and on one line, so that a line break inside "MUST
    be fixed" changes nothing, and each body for a parenthesis that opens with the word."""
    entries: dict = {}
    for ident, head, body in ENTRY.findall(text):
        entries.setdefault(ident, []).append((" ".join(head.split()), body))
    lines = {}
    for ident, parts in entries.items():
        done = [m.group(1).lower() for head, body in parts
                for m in (*in_a_head(DONE).finditer(head),
                          *re.finditer(rf"\(({'|'.join(word.capitalize() for word in DONE)})\b", body))]
        ruled = any(in_a_head((RULED,)).search(head) for head, _body in parts)
        lines[ident] = done[0] if done else (RULED if ruled else None)
    return lines


def fold(text: str) -> str:
    """The text on one line: each line less a comment mark at its start, code marks and bold dropped."""
    joined = " ".join(MARK.sub("", line) for line in text.splitlines())
    return " ".join(joined.replace("`", "").replace("**", "").split())


def citations(text: str, lines: dict) -> list:
    """(the ids one "BACKLOG" cites, the word after them and a comma or None) for every citation in the text."""
    flat, found = fold(text), []
    for first in FIRST.finditer(flat):
        ids, at = [first.group(1)], first.end()
        while True:
            more = JOINED.match(flat, at)
            if not more or more.group(1) not in lines:
                break
            ids.append(more.group(1))
            at = more.end()
        word = WORD.match(flat, at)
        found.append((ids, word.group(1).lower() if word else None))
    return found


def says(word: "str | None", state: str) -> bool:
    return word == RULED if state == RULED else word in DONE


def citation_problems(texts: dict, lines: dict) -> list:
    problems = []
    for name in sorted(texts):
        for ids, word in citations(texts[name], lines):
            for ident in ids:
                if ident not in lines:
                    problems.append(f"{name}: BACKLOG {ident} is no line of the register")
                elif lines[ident] and not says(word, lines[ident]):
                    problems.append(f"{name}: BACKLOG {ident} is {lines[ident]} in the register and its citation "
                                    f"does not say so: write `BACKLOG {ident}, {lines[ident]} ...` "
                                    f"(the word after it is {word!r})")
    return problems


def population() -> dict:
    """Every tracked file that reads as text, less the records and the tests."""
    texts = {}
    for path in tracked("."):
        name = path.relative_to(REPO).as_posix()
        if name.startswith(RECORDS) or not path.is_file():
            continue
        try:
            texts[name] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
    return texts


def the_register() -> dict:
    if not REGISTER.exists():
        pytest.skip("this tree holds no register (the public tree): there is nothing to hold a citation to")
    return register_lines(REGISTER.read_text(encoding="utf-8"))


def test_c1_every_citation_of_the_register_agrees_with_it():
    lines, texts = the_register(), population()
    cited = [(name, ident) for name, text in texts.items() for ids, _word in citations(text, lines) for ident in ids]
    marked = {ident: state for ident, state in lines.items() if state}
    where = {name.split("/")[0] for name, _ident in cited}
    print(f"\nC1: {len(texts)} texts, {len(cited)} citations of {len({i for _n, i in cited})} lines in "
          f"{sorted(where)}; the register holds {len(lines)} lines with an id, {len(marked)} of them done or ruled")
    assert len(cited) >= 25 and len(lines) >= 250 and len(marked) >= 15, "non-vacuity: citations, lines, states"
    assert {"backend", "deploy", "docs", "scripts", "CLAUDE.md"} <= where, f"non-vacuity: what is read ({where})"
    assert sum(1 for _name, ident in cited if lines.get(ident)) >= 8, "non-vacuity: done lines are cited, in the form"
    problems = citation_problems(texts, lines)
    assert not problems, "\n".join(problems)


PLANTED_REGISTER = """
## A planted register

- **ZQ-B1 (recorded; the verifier's).** An open line. Its port is closed by default, which closes nothing here.
- **ZQ-B2 (the operator's; ruled 1 January: (b), not placed by that day's order).** A ruled line.
- **ZQ-B3 (closed by ZQ: the fourth layer reads it).** A closed line.
- **ZQ-B4 (the operator's; ruled 1 January: (a); closed 2 January).** A line ruled, then closed.
- **ZQ3b-B5 (should-fix; the verifier).** A line whose closure is written in its body. Fix sketch: one sentence.
  (Closed by the documentation session: the sentence is there.)
- **ZQ-B6 (should-fix; found at the close).** A line entered twice, and open in this entry.
- **ZQ-B6 fixed (2 January, the operator's decision).** Its second entry says what became of it.
- **ZQ-B7 (the operator's; one half of it
  resolved by `abc1234`).** A head that runs over two lines and speaks of a part.
- **ZQ-B8 (should-fix; the part not built).** An open line whose head says built.
- **ZQ-B10 fixed (3 January).** A line whose first entry says what became of it.
- **ZQ-B10 (should-fix; found at the close).** Its second entry is the finding, as it stood.
- **ZQ-B11 (should-fix for ZQ; MUST be fixed before ZR; the verifier).** A duty, not a state.
- **ZQ-B12 (recorded; not closed by the sweep, and not resolved since).** A closure denied.
- **ZQ-B13 (recorded).** An open line whose body has the word in passing (fixed in the next part, it was hoped).
- **ZQ-B14 (Closed 4 January, by the sweep).** A head that writes the word with a capital.
- **ZQ-B15 (should-fix for ZQ; the verifier and the critic agree that it MUST be
  fixed before ZR).** A duty whose head breaks its line inside the duty.
- **ZQ-B16 (recorded; looked at by the sweep and not
  closed by it).** A closure denied across a line break.
- **Route-inventory ratchet (an afternoon).** An entry with no id.
"""
STATES = {"ZQ-B1": None, "ZQ-B2": "ruled", "ZQ-B3": "closed", "ZQ-B4": "closed", "ZQ3b-B5": "closed",
          "ZQ-B6": "fixed", "ZQ-B7": "resolved", "ZQ-B8": None, "ZQ-B10": "fixed", "ZQ-B11": None, "ZQ-B12": None,
          "ZQ-B13": None, "ZQ-B14": "closed", "ZQ-B15": None, "ZQ-B16": None}
PLANTED = [
    # a line the register marks neither way is cited freely
    ("The second address is not tried (BACKLOG ZQ-B1).", None),
    ("An open line whose head says built (BACKLOG ZQ-B8).", None),
    ("A duty is not a state (BACKLOG ZQ-B11).", None),
    ("Nor is a closure denied (BACKLOG ZQ-B12).", None),
    ("Nor a word in passing in the line's body (BACKLOG ZQ-B13).", None),
    ("Nor a duty whose head breaks its line (BACKLOG ZQ-B15).", None),
    ("Nor a denial whose head breaks its line (BACKLOG ZQ-B16).", None),
    # a ruled line: `ruled`, directly after the id and a comma
    ("The default stays as it is until the operator decides (BACKLOG ZQ-B2).", "ZQ-B2 is ruled"),
    ("The default stays for now (BACKLOG ZQ-B2, ruled on 1 January and not built yet).", None),
    ("The default stays (BACKLOG ZQ-B2, never overruled).", "ZQ-B2 is ruled"),
    ("The default stays (BACKLOG ZQ-B2, the operator's ruling of 1 January).", "ZQ-B2 is ruled"),
    ("A ruled line called closed is not what the register says (BACKLOG ZQ-B2, closed).", "ZQ-B2 is ruled"),
    # a done line: one of the register's three words, in any case, directly after the id and a comma
    ("The rewrite is seen now (BACKLOG ZQ-B3, closed by ZQ).", None),
    ("The rewrite is seen now (BACKLOG ZQ-B3, Closed by it).", None),
    ("Any of the three words says done (BACKLOG ZQ-B3, fixed).", None),
    ("It was ruled, and the page stops there (BACKLOG ZQ-B4, ruled on 1 January).", "ZQ-B4 is closed"),
    ("# so a record rewritten with its seal cleared is not seen\n# (BACKLOG\n# ZQ-B3), and neither is a deletion.",
     "ZQ-B3 is closed"),
    ("# the rewrite is seen now (BACKLOG\n# ZQ-B3,\n# closed by ZQ), and so is a deletion.", None),
    ("-- a gap the query works round (BACKLOG\n-- ZQ-B3) in SQL", "ZQ-B3 is closed"),
    ("// the same in another mark (BACKLOG\n// ZQ-B3, resolved)", None),
    ("// and named in it (BACKLOG\n// ZQ-B3) where it does not say so", "ZQ-B3 is closed"),
    ("> a quoted gap (BACKLOG\n> ZQ-B3) that wraps", "ZQ-B3 is closed"),
    # nothing else near the citation counts
    ("A semicolon is not the form (BACKLOG ZQ-B3; closed by it).", "ZQ-B3 is closed"),
    ("Nor is the word with no comma (BACKLOG ZQ-B3 closed).", "ZQ-B3 is closed"),
    ("Nor a word that holds it (BACKLOG ZQ-B3, disclosed).", "ZQ-B3 is closed"),
    ("Nor the word a little later (BACKLOG ZQ-B3, long closed).", "ZQ-B3 is closed"),
    ("That fails closed, and the page says so (it fails closed; BACKLOG ZQ-B3).", "ZQ-B3 is closed"),
    ("Closed long ago, says the sentence, not the citation (BACKLOG ZQ-B3).", "ZQ-B3 is closed"),
    ("The word in the next sentence excuses nothing (BACKLOG ZQ-B3). That line is closed.", "ZQ-B3 is closed"),
    ("A later comma is not the citation's (BACKLOG ZQ-B3) and the port, closed by default, stays so.",
     "ZQ-B3 is closed"),
    ("The outer parenthesis says it (closed, it says; and the inner cites (BACKLOG ZQ-B3)).", "ZQ-B3 is closed"),
    ("BACKLOG ZQ-B3 was closed by ZQ.", "ZQ-B3 is closed"),
    ("See BACKLOG ZQ-B3. It is closed.", "ZQ-B3 is closed"),
    ('"""See BACKLOG ZQ-B3 for the gap."""\nif unit.closed:\n    pass', "ZQ-B3 is closed"),
    ("- A gap this page describes (BACKLOG ZQ-B3,\n- closed, says the next item", "ZQ-B3 is closed"),
    ("* A gap in a starred item (BACKLOG ZQ-B3,\n* closed, says the next item", "ZQ-B3 is closed"),
    ("| a row | a gap (BACKLOG ZQ-B3, |\n| closed | the next row |", "ZQ-B3 is closed"),
    ("# the rewrite is not seen (BACKLOG ZQ-B3)\nclosed = True", "ZQ-B3 is closed"),
    # every id of a citation: after the first, each joined by a comma, "and", "or" or a stroke
    ("Two lines in one citation (BACKLOG ZQ-B1 and ZQ-B3).", "ZQ-B3 is closed"),
    ("Two lines in one citation (BACKLOG ZQ-B1 or ZQ-B3).", "ZQ-B3 is closed"),
    ("Two lines in one citation (BACKLOG ZQ-B1, ZQ-B3).", "ZQ-B3 is closed"),
    ("Two lines in one citation (BACKLOG ZQ-B1/ZQ-B3).", "ZQ-B3 is closed"),
    ("Two lines in one citation (BACKLOG ZQ-B1 / ZQ-B3).", "ZQ-B3 is closed"),
    ("Three lines in one citation (BACKLOG ZQ-B1, ZQ-B8, or ZQ-B3).", "ZQ-B3 is closed"),
    ("Three lines in one citation (BACKLOG ZQ-B1, ZQ-B8, and ZQ-B3).", "ZQ-B3 is closed"),
    ("The done line first of two (BACKLOG ZQ-B3, ZQ-B1).", "ZQ-B3 is closed"),
    ("The word after the list covers the list (BACKLOG ZQ-B3, ZQ-B1, closed).", None),
    ("The word after the list covers the list (BACKLOG ZQ-B1 and ZQ-B3, closed by ZQ).", None),
    ("A second citation in one sentence (BACKLOG ZQ-B1), and the one that matters (BACKLOG ZQ-B3).",
     "ZQ-B3 is closed"),
    ("What follows a comma is an id only where the register holds it (BACKLOG ZQ-B1, CVE-2026-45829).", None),
    ("The same after a word (BACKLOG ZQ-B1 and Sec-Fetch-Site).", None),
    ("The same for an encoding (BACKLOG ZQ-B1, UTF-8 only).", None),
    ("And it is no word for done (BACKLOG ZQ-B3, CVE-2026-45829).", "ZQ-B3 is closed"),
    # every way the register writes an id or a closure
    ("An id with a small letter (BACKLOG ZQ3b-B5).", "ZQ3b-B5 is closed"),
    ("An id with a small letter (BACKLOG ZQ3b-B5, closed by the documentation).", None),
    ("A line entered twice (BACKLOG ZQ-B6).", "ZQ-B6 is fixed"),
    ("A line entered twice (BACKLOG ZQ-B6, fixed on 2 January).", None),
    ("A line whose first entry is the closing one (BACKLOG ZQ-B10).", "ZQ-B10 is fixed"),
    ("A head over two lines (BACKLOG ZQ-B7).", "ZQ-B7 is resolved"),
    ("A head that writes the word with a capital (BACKLOG ZQ-B14).", "ZQ-B14 is closed"),
    # code marks and bold
    ("In code marks (`BACKLOG ZQ-B3`).", "ZQ-B3 is closed"),
    ("In bold (**BACKLOG ZQ-B3**).", "ZQ-B3 is closed"),
    ("The id alone in code marks (BACKLOG `ZQ-B3`).", "ZQ-B3 is closed"),
    ("The id alone in bold (BACKLOG **ZQ-B3**).", "ZQ-B3 is closed"),
    ("After a colon (BACKLOG: ZQ-B3).", "ZQ-B3 is closed"),
    # an id the register does not hold
    ("A line nobody entered (BACKLOG ZQ-B9).", "ZQ-B9 is no line"),
    ("A line nobody entered (BACKLOG ZQ9c-B9).", "ZQ9c-B9 is no line"),
]
LIMITS = [
    # WHAT IS NOT HELD, shown
    ("A joined token the register does not hold is not read as an id (BACKLOG ZQ-B1, ZQ-B9).", None),
    ("# a citation whose line ends at its comma (BACKLOG ZQ-B3,\nclosed = True  # and code that begins with the word",
     None),
]


@pytest.mark.parametrize("text,named", PLANTED + LIMITS)
def test_c1_witness_a_planted_citation_is_named_by_its_lines_state(text, named):
    problems = citation_problems({"planted.md": text}, register_lines(PLANTED_REGISTER))
    if named is None:
        assert not problems, problems
        return
    assert len(problems) == 1 and f"BACKLOG {named}" in problems[0], problems
    with pytest.raises(AssertionError):
        assert not problems, "\n".join(problems)


def test_c1_witness_the_planted_register_is_read_as_its_entries_say():
    assert register_lines(PLANTED_REGISTER) == STATES


def test_c1_witness_a_done_line_of_the_real_register_cited_as_a_gap_is_named():
    lines = the_register()
    done = next(ident for ident, state in lines.items() if state in DONE)
    texts = {**population(), "planted.md": f"A gap this page describes, as it stood (BACKLOG {done})."}
    problems = citation_problems(texts, lines)
    planted = [p for p in problems if p.startswith("planted.md")]
    assert len(planted) == 1 and f"BACKLOG {done} is " in planted[0], problems
    with pytest.raises(AssertionError):
        assert not problems, "\n".join(problems)


def test_c1_witness_the_files_read_are_gits_list_less_the_records_the_tests_and_what_does_not_decode():
    """Derived a second way, from git's own list, so a population cut by suffix or by folder is named. The records
    and the tests are left out of both lists by the one constant: what it names is the docstring's to say."""
    the_register()                                   # the public tree holds no register: nothing is read there
    listed = _proc.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True, timeout=60).stdout
    want, undecoded = set(), 0
    for raw in filter(None, listed.split(b"\0")):
        name = raw.decode("utf-8")
        if name.startswith(RECORDS) or not (REPO / name).is_file():
            continue
        try:
            (REPO / name).read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            undecoded += 1
            continue
        want.add(name)
    got = set(population())
    print(f"\nC1: {len(got)} files read; {undecoded} tracked files do not decode")
    assert got == want, sorted(got ^ want)[:10]
    assert len(got) >= 300 and undecoded >= 1
    for kind, prefix in {"a workflow": ".github/workflows/", "a deployment file": "deploy/Caddyfile",
                         "a script": "scripts/", "a source": "backend/", "a page": "docs/"}.items():
        assert any(name.startswith(prefix) for name in got), f"{kind} is not read"


@pytest.mark.parametrize("reads_the_tree", [
    test_c1_every_citation_of_the_register_agrees_with_it,
    test_c1_witness_a_done_line_of_the_real_register_cited_as_a_gap_is_named,
    test_c1_witness_the_files_read_are_gits_list_less_the_records_the_tests_and_what_does_not_decode,
], ids=lambda test: test.__name__)
def test_c1_witness_in_a_tree_without_the_register_no_test_reads_the_tree(monkeypatch, tmp_path, reads_the_tree):
    """The public tree, stood in for: with no register to read, each test that reads the tree skips and says why."""
    import sys
    monkeypatch.setattr(sys.modules[__name__], "REGISTER", tmp_path / "no-register-here.md")
    with pytest.raises(pytest.skip.Exception, match="holds no register"):
        reads_the_tree()
