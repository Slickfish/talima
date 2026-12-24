"""W16 part 7g (run/specs/W16.md E37, E38; the worklist's exit for W16): the mapping has a row for every strategy,
each built with its tests or declared with its reason, and the release notes' section is the mapping's own rows.

Before this the page held four of the eight strategies, its rows said "Declared:" in their names or nothing at all,
and the notes' "Security hardening" section was written by hand beside it: thirteen bullets that agreed with the
page only as long as someone remembered both.

WHAT IS HELD
    G1  The page's shape, by the reader the release itself uses (`scripts/security_notes.py`): a section for each
        of the eight strategies in order, then the limitations beside them; each with a table of four columns,
        Status second; each row `built` or `declared`; the model's version named.
    G2  The rows. A `built` row names at least one test file; a `declared` row says why ("because"); every file a
        row names is a tracked test file that holds a test; a row that names none says `none`.
    G3  The ruling's words. Application control says that adopters whose policy allows only publisher-signed
        executables must allow-list by hash. Patch applications cites SECURITY.md's update policy character for
        character and says the 48-hour window is the adopter's. The page says "supports".
    G4  No claim. In every page README reaches, in the notes and in the generated section, a sentence that holds
        "compliant", "compliance", "certified", "certification", "accredited" or their kin also denies it.
    G5  The notes. The section `run/releases/v1.4.0.md` holds is, character for character, what the script
        writes from the page; `--check` says so with exit 0, and exit 1 with a diff when they differ.
    G6  The release. `release.yml`'s creating step runs the script into the release's notes before the release
        is created, and the dry run prints it; a page that is not the mapping is exit 2 with nothing on standard
        output, so the step stops.
    G7  A reader starting at README finds the page: a page README names points to it (README's own list is held
        byte for byte by Amendment 11 and does not name it: BACKLOG W16-B30, the operator's). And the page keeps
        the rule README's pages keep: a statement that marks something not built names no item id.
    Witnesses: each plants one change the guard's source does not write out, in the real page, notes or step, and
        asserts the guard fails naming it.
WHAT IS NOT HELD
    That a row is true, or that its tests hold what it says: a reader's judgement, and W16's verifier's. That a
    lead sentence reads well alone (it is the row's first sentence, whatever that is). The release workflow has
    not run: the step is held as text and by running the script, never on a runner. The Essential Eight's own
    wording: the page quotes none of it.
"""
from __future__ import annotations

import os
import re
import sys

import pytest
import yaml

from scripts import security_notes as sn
from tests import _proc
from tests._tracked import REPO, tracked
from tests.test_w11_documents import reached, unanswered
from tests.test_w16_release_assets import NOTES as RELEASE_NOTES_FILE
from tests.test_w16_release_assets import POSIX_ONLY, assets, release_steps, run_the_release, run_two_steps
from tests.test_w16_security_policy import POLICY
from tests.test_w16_threat_model import TEST_PATH, tracked_tests

PAGE = REPO / "docs" / "SECURITY_MAPPING.md"
NOTES = REPO / "run" / "releases" / "v1.4.0.md"
WORKFLOW = REPO / ".github" / "workflows" / "release.yml"
SCRIPT = REPO / "scripts" / "security_notes.py"
NONE = "none"
RULING = "whose policy allows only publisher-signed executables must allow-list by hash"
CLAIM = re.compile(r"\b(compliant|compliance|complies|comply|certified|certification|certifies|accredited|"
                   r"accreditation)\b", re.I)
# W16's verifier, S5: "NEXUS meets the Essential Eight at Maturity Level Two" and "conforms to" passed, and one
# negative word anywhere in a sentence excused a claim. A claim to a standard is a verb of meeting it before the
# standard's name; a denial is a negation just before the claim, or "no"/"none" just after it.
STANDARD = r"(?:Essential\s+Eight|maturity\s+level|ASVS|ISM\b|SSDF|SP\s+800-218|SLSA|ISO\s+27001|SOC\s+2)"
CLAIM_TO_A_STANDARD = re.compile(r"\b(meets?|met|meeting|satisf(?:y|ies|ied|ying)|conform(?:s|ed|ing)?\s+(?:to|with)|"
                                 r"conformance\s+(?:to|with)|achiev(?:es?|ed|ing)|attain(?:s|ed|ing)?|"
                                 r"reach(?:es|ed|ing)?|fulfil(?:l?s|led|ling)?|fulfill)\b[^.]{0,40}?\b"
                                 rf"{STANDARD}", re.I)
# A negation of the claim just before it: "cannot be compliant", "is not certified", "no compliance", "makes no claim
# of compliance". A "no" that governs another word ("No doubt, NEXUS complies"; "With no setup, NEXUS is compliant":
# W16's second delta check) denies nothing, and neither does "not only".
# W16's third delta check: "nothing" and "none" deny what follows them in the sentence ("Nothing here is a
# certification or a statement of compliance"), and "no" its next two words ("holds no ISO 27001 certification"),
# unless they are the words "no" governs when it denies nothing ("No doubt", "no setup", "no extra configuration").
_NOT_DENIED_BY_NO = r"(?:extra|further|more|other|question|doubt|effort|work|change|configuration|setup)"
NEGATION_BEFORE = re.compile(r"(?:\b(?:not(?!\s+(?:only|just|merely)\b)|never|cannot|can't|isn't|aren't|nor|neither)\b"
                             r"(?:\s+\S+){0,3}|\b(?:nothing|none)\b(?:\s+\S+){0,8}"
                             rf"|\bno\s+(?!{_NOT_DENIED_BY_NO}\b)\S+(?:\s+(?!{_NOT_DENIED_BY_NO}\b)\S+)?|\bno)\s*$", re.I)
# The adopter's own meeting of a standard is what a page should say: "Whether an adopter reaches Maturity Level Two
# is the adopter's to assess" (W16's second delta check, a true sentence G4 named).
ADOPTER_SUBJECT = re.compile(r"\b(?:adopters?|operators?|organi[sz]ations?|customers?|you)\b(?:\s+\S+){0,2}\s*$", re.I)
# "certifies nothing", "claims conformance to no standard", "complies with none": a denial that is the claim's own
# object, right after it (W16's delta check: "with no extra configuration" and ", no question" denied nothing).
NEGATION_AFTER = re.compile(r"^\s*(?:(?:to|with)\s+)?(?:nothing\b|none\b|no\b(?!\s+(?:extra|further|more|other|"
                            r"question|doubt|effort|work|change|configuration)\b))", re.I)
# "help them meet", "helps an adopter meet": the meeting is the adopter's, which is what a page should say.
THE_ADOPTERS = re.compile(r"\bhelps?\b(?:\s+\S+){0,2}\s*$", re.I)
COMMAND = "python3 scripts/security_notes.py"


def page() -> str:
    return PAGE.read_text(encoding="utf-8")


# ---------------------------------------------------------------- the rules

def row_problems(text: str, files: dict) -> list:
    sections, shape = sn.read(text)
    out = [f"G1: {p}" for p in shape]
    for name, rows in sections:
        for control, status, what, tests in rows:
            named = TEST_PATH.findall(tests)
            if status == "built" and not named:
                out.append(f"G2: {name}: {control!r} is built and names no test")
            if status == "declared" and not re.search(r"\bbecause\b", what, re.I):
                out.append(f"G2: {name}: {control!r} is declared and does not say why (because)")
            if not named and tests != NONE:
                out.append(f"G2: {name}: {control!r} names no test file and does not say {NONE!r}")
            for rel in named:
                if rel not in files:
                    out.append(f"G2: {name}: {control!r} names {rel}, which is no tracked test file")
                elif not files[rel]:
                    out.append(f"G2: {name}: {control!r} names {rel}, which holds no test")
    return out


def word_problems(text: str) -> list:
    sections = dict(sn.read(text)[0])
    out = []
    control = " ".join(what for _c, _s, what, _t in sections.get("Application control", []))
    if RULING not in " ".join(control.split()).lower():
        out.append("G3: Application control does not say that adopters whose policy allows only publisher-signed "
                   "executables must allow-list by hash")
    citing = [what for _c, _s, what, _t in sections.get("Patch applications", []) if POLICY in " ".join(what.split())]
    if not citing:
        out.append("G3: no row of Patch applications cites SECURITY.md's update policy, character for character")
    elif not any("48-hour" in what and "adopter" in what for what in citing):
        out.append("G3: the row that cites the update policy does not say the 48-hour window is the adopter's")
    if not re.search(r"\bsupports?\b", text.split("\n## ", 1)[0]):
        out.append("G3: the page's opening does not say what NEXUS supports")
    return out


def sentences(text: str) -> list:
    flat = re.sub(r"[*`]", "", " ".join(text.split()))
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", flat) if s.strip()]


def claims_in(s: str) -> list:
    """The claims a sentence makes that no negation right beside them denies."""
    found = []
    for m in list(CLAIM.finditer(s)) + list(CLAIM_TO_A_STANDARD.finditer(s)):
        before, after = s[:m.start()], s[m.end(1) if m.lastindex else m.end():]
        if not (NEGATION_BEFORE.search(before) or NEGATION_AFTER.search(after) or THE_ADOPTERS.search(before)
                or (m.re is CLAIM_TO_A_STANDARD and ADOPTER_SUBJECT.search(before))):
            found.append(m.group(0))
    return found


def claim_problems(documents: dict) -> list:
    """A sentence that claims compliance, certification or meeting a standard, undenied, in any of the documents."""
    return [f"G4: {name}: {s[:120]!r}" for name, text in sorted(documents.items())
            for s in sentences(text) if claims_in(s)]


def public_documents() -> dict:
    docs = {rel: (REPO / rel).read_text(encoding="utf-8") for rel in reached()}
    docs["docs/SECURITY_MAPPING.md"] = page()
    docs["the generated section"] = sn.render(page())
    if NOTES.exists():
        docs["run/releases/v1.4.0.md"] = NOTES.read_text(encoding="utf-8")
    return docs


def creating_steps(workflow_text: str) -> "tuple[str, str]":
    """(the step that creates the release, the dry run's step): each step's `run` text."""
    steps = yaml.safe_load(workflow_text)["jobs"]["release"]["steps"]
    create = [s.get("run", "") for s in steps if "gh release create" in s.get("run", "")]
    dry = [s.get("run", "") for s in steps if s.get("name") == "Dry run"]
    assert len(create) == 1 and len(dry) == 1, "the release job's two last steps were not found"
    return create[0], dry[0]


def step_problems(create: str, dry: str) -> list:
    out = []
    block = re.search(r"\{\n(.*?)\n\s*\} > \"\$RUNNER_TEMP/notes\.md\"", create, re.S)
    lines = [line.strip() for line in (block.group(1) if block else "").splitlines()]
    if COMMAND not in lines:
        out.append("G6: the step that creates the release does not write the script's section into the notes")
    elif create.index(COMMAND) > create.index("gh release create"):
        out.append("G6: the section is written after the release is created")
    if not any(line.strip().startswith(COMMAND) for line in dry.splitlines()):
        out.append("G6: the dry run does not print the section")
    return out


def check(found: list, rule: str) -> None:
    kept = [p for p in found if p.startswith(rule)]
    assert kept == [], "\n".join(kept)


# ---------------------------------------------------------------- the page, the notes and the step as they are

def test_g1_the_page_has_every_strategy_in_order_and_every_row_a_status():
    text = page()
    sections, _shape = sn.read(text)
    counts = {name: len(rows) for name, rows in sections}
    statuses = [status for _n, rows in sections for _c, status, _w, _t in rows]
    print(f"\nG1 population: {len(sections)} sections, {len(statuses)} rows ({statuses.count('built')} built, "
          f"{statuses.count('declared')} declared): {counts}")
    assert [name for name, _r in sections] == list(sn.STRATEGIES) + [sn.OTHER], "non-vacuity: nine sections read"
    assert len(sn.STRATEGIES) == 8 and len(statuses) >= 25 and statuses.count("declared") >= 5, "non-vacuity"
    check(row_problems(text, tracked_tests()), "G1")


def test_g2_a_built_row_names_tests_that_exist_and_a_declared_row_says_why():
    text, files = page(), tracked_tests()
    named = sorted({rel for _n, rows in sn.read(text)[0] for _c, _s, _w, tests in rows for rel in TEST_PATH.findall(tests)})
    print(f"\nG2 population: {len(named)} test files named; {len(files)} tracked test files")
    assert len(named) >= 20, "non-vacuity: the rows' tests"
    check(row_problems(text, files), "G2")


def test_g3_the_page_says_the_rulings_words():
    check(word_problems(page()), "G3")
    assert sn.MODEL in page() and "7 days" in POLICY


def test_g4_no_page_claims_compliance_or_certification():
    docs = public_documents()
    speaking = sorted(name for name, text in docs.items() if any(CLAIM.search(s) for s in sentences(text)))
    print(f"\nG4 population: {len(docs)} documents; a sentence with one of the words in: {speaking}")
    assert len(docs) >= 12 and "docs/SECURITY_MAPPING.md" in speaking, "non-vacuity: the pages, and the denial itself"
    check(claim_problems(docs), "G4")


def test_g5_the_notes_hold_the_section_the_script_writes(capsys):
    if not tracked("run/releases/v1.4.0.md"):
        pytest.skip("this tree keeps no release notes (the public snapshot): the release workflow writes them")
    section = sn.render(page())
    held = sn.held_section(NOTES.read_text(encoding="utf-8"))
    assert held is not None, "the notes hold no Security hardening section"
    assert held == section, "the notes' section is not the mapping's: python scripts/security_notes.py --write " \
                            "run/releases/v1.4.0.md"
    assert sn.main(["--check", str(NOTES)]) == 0, capsys.readouterr()
    lines = [line for line in section.splitlines() if line.startswith("- ")]
    rows = sum(len(rows) for _n, rows in sn.read(page())[0])
    print(f"\nG5: {len(lines)} lines for {rows} rows")
    assert len(lines) == rows >= 25 and all(re.match(r"- \*\*[^*]+: [^*]+\*\* \((built|declared)\)\. \S", line)
                                            for line in lines), "one line a row, each with its status and a lead"


def test_g6_the_release_writes_the_section_into_its_notes_and_stops_on_a_page_that_is_not_the_mapping(tmp_path):
    create, dry = creating_steps(WORKFLOW.read_text(encoding="utf-8"))
    check(step_problems(create, dry), "G6")
    done = _proc.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                     timeout=120)
    assert done.returncode == 0 and done.stdout == sn.render(page()), done.stderr[-800:]
    broken = tmp_path / "mapping.md"
    broken.write_text(page().replace("## Regular backups\n", "## Backups\n"), encoding="utf-8")
    refused = _proc.run([sys.executable, str(SCRIPT), "--mapping", str(broken)], capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=120)
    assert refused.returncode == sn.EXIT_UNREADABLE and refused.stdout == "", (refused.returncode, refused.stdout[:200])
    assert "no section 'Regular backups'" in refused.stderr and "nothing was written" in refused.stderr, refused.stderr


def test_g6_on_an_interpreter_with_no_packages_the_script_prints_the_section_and_nothing_else():
    """The release job runs the script on a bare runner, with nothing installed, and standard output is the
    release's notes: a child with no site-packages (`-S`) prints the section, byte for byte, and whatever it has
    to say about a missing package goes to standard error."""
    done = _proc.run([sys.executable, "-S", str(SCRIPT)], capture_output=True, timeout=120)
    assert done.returncode == 0, done.stderr[-600:]
    assert done.stdout == sn.render(page()).encode("utf-8"), done.stdout[:300]
    packages = _proc.run([sys.executable, "-S", "-c", "import yaml"], capture_output=True, timeout=120)
    assert packages.returncode != 0, "non-vacuity: -S did not take the installed packages away"


def test_g6_the_section_is_written_as_utf8_with_lf_ends_whatever_the_consoles_encoding(tmp_path):
    """A page whose row holds a character outside ASCII, printed by a child whose standard output is ASCII (a C
    locale's, or a Windows console's code page for what it cannot hold): the bytes are the section's, in UTF-8."""
    row = _row(page(), "built")
    mapping = tmp_path / "mapping.md"
    mapping.write_text(_swap(page(), row, row.replace("| built | ", "| built | Section \u00a7 3 of the page says so, and ", 1)),
                       encoding="utf-8")
    wanted = sn.render(mapping.read_text(encoding="utf-8"))
    assert "\u00a7" in wanted, "non-vacuity: the character is in the section"
    done = _proc.run([sys.executable, str(SCRIPT), "--mapping", str(mapping)], capture_output=True, timeout=120,
                     env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"})
    assert done.returncode == 0, done.stderr[-600:]
    assert done.stdout == wanted.encode("utf-8"), done.stdout[:200]


@POSIX_ONLY
def test_g6_the_notes_a_release_is_created_with_hold_the_section_above_the_sha256_list(tmp_path):
    """The release job's own two steps, run as R4 runs them: the notes `gh release create` is given."""
    _folder, digests = assets(tmp_path)
    gate, created, made, printed = run_the_release(tmp_path, digests)
    assert (gate, created) == (0, 0) and [c for c in made if c[:2] == ["release", "create"]], printed
    notes = (tmp_path / RELEASE_NOTES_FILE).read_text(encoding="utf-8")
    assert sn.held_section(notes) == sn.render(page()), notes[:600]
    assert notes.index(sn.HEADING) < notes.index("sha256 of each file"), "the section is not above the list"


@POSIX_ONLY
def test_g6_witness_when_the_page_is_not_the_mapping_the_step_fails_and_no_release_is_created(tmp_path):
    """The creating step as it is, its script pointed at a page with a strategy's section renamed."""
    _folder, digests = assets(tmp_path)
    gate, create = release_steps()
    broken = tmp_path / "not-the-mapping.md"
    broken.write_text(page().replace("## Regular backups\n", "## Backups\n"), encoding="utf-8")
    assert create["run"].count(COMMAND + "\n") == 1
    text = create["run"].replace(COMMAND + "\n", f"{COMMAND} --mapping {broken}\n")
    first, second, made, printed = run_two_steps(tmp_path, gate["run"], text, digests)
    assert first == 0 and second not in (0, None), (first, second, printed)
    assert not [c for c in made if c[:2] == ["release", "create"]], f"a release was created without the section: {made}"
    assert "no section 'Regular backups'" in printed, printed


def pointing(pages: dict) -> list:
    """The pages, of those README names, that name the mapping."""
    return sorted(rel for rel, text in pages.items() if rel != "README.md" and "`docs/SECURITY_MAPPING.md`" in text)


def test_g7_a_page_readme_names_points_to_the_mapping_and_the_page_names_no_item_as_not_built():
    pages = {rel: (REPO / rel).read_text(encoding="utf-8") for rel in reached()}
    found = pointing(pages)
    print(f"\nG7: of {len(pages)} pages README names, the mapping is named by: {found}")
    assert "SECURITY.md" in found and len(found) >= 2, f"a reader starting at README is not sent to the mapping: {found}"
    assert unanswered({"docs/SECURITY_MAPPING.md": page()}, set()) == []


def test_g7_witness_a_row_that_calls_an_item_not_built_is_named():
    row = _row(page(), "declared")
    planted = _swap(page(), row, row.replace("| declared | ", "| declared | The keystore (W17) is not built yet, and ", 1))
    found = unanswered({"docs/SECURITY_MAPPING.md": planted}, set())
    with pytest.raises(AssertionError):
        assert found == [], found
    assert found[0][0] == "docs/SECURITY_MAPPING.md" and found[0][2] == ["W17"], found


def test_g7_witness_pages_that_do_not_name_the_mapping_send_no_reader_to_it():
    pages = {rel: (REPO / rel).read_text(encoding="utf-8").replace("`docs/SECURITY_MAPPING.md`", "the mapping")
             for rel in reached()}
    assert pointing(pages) == []


# ---------------------------------------------------------------- witnesses

def _swap(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, (old[:60], text.count(old))
    return text.replace(old, new)


def _row(text: str, status: str, n: int = 0) -> str:
    """The n-th row with `status`, as the page writes it."""
    rows = [line for line in text.splitlines(keepends=True) if re.match(rf"\| [^|]+ \| {status} \|", line)]
    assert len(rows) > n, f"the page has no row number {n} with the status {status}"
    return rows[n]


def _tests_cell(row: str, new: str) -> str:
    return row.rsplit("|", 2)[0] + f"| {new} |\n"


def _policy_row(text: str) -> str:
    return next(line for line in text.splitlines(keepends=True) if "within 7 days of a confirmed report" in line)


PAGE_PLANTS = {
    # name: (rule, the planted page from the real one, what the guard must say)
    "a strategy with no section": ("G1", lambda t: _swap(t, "## Office macros\n", "## Documents\n"), "no section 'Office macros'"),
    "two strategies in the other order": (
        "G1", lambda t: _swap(_swap(_swap(t, "## Patch operating systems\n", "## \0\n"), "## Regular backups\n",
                                    "## Patch operating systems\n"), "## \0\n", "## Regular backups\n"),
        "out of order at"),
    "a section given twice": (
        "G1", lambda t: t + "\n## Regular backups\n\n| Control | Status | What | Its tests |\n|---|---|---|---|\n| X | built | "
                            "Y. | none |\n", "is given twice"),
    "a status the page does not define": (
        "G1", lambda t: _swap(t, _row(t, "built"), _row(t, "built").replace("| built |", "| partial |", 1)), "has the status 'partial'"),
    "a row with a cell missing": (
        "G1", lambda t: _swap(t, _row(t, "built", 1), _row(t, "built", 1).rsplit("|", 2)[0] + "|\n"), "cells, not 4"),
    "the model's version gone": ("G1", lambda t: t.replace(sn.MODEL, "last year"), "does not name the model"),
    "a built row with no test": (
        "G2", lambda t: _swap(t, _row(t, "built", 2), _tests_cell(_row(t, "built", 2), NONE)), "is built and names no test"),
    "a declared row that does not say why": (
        "G2", lambda t: _swap(t, _row(t, "declared"), re.sub(r"\bbecause\b", "and", _row(t, "declared"), flags=re.I)),
        "is declared and does not say why"),
    "a row whose tests cell is prose": (
        "G2", lambda t: _swap(t, _row(t, "declared", 1), _tests_cell(_row(t, "declared", 1), "the release's notes say so")),
        f"names no test file and does not say {NONE!r}"),
    "a test that does not exist": (
        "G2", lambda t: _swap(t, _row(t, "built", 3), _tests_cell(_row(t, "built", 3), "`tests/test_w16_not_written.py`")),
        "which is no tracked test file"),
    "a tracked file that holds no test": (
        "G2", lambda t: _swap(t, _row(t, "built", 3), _tests_cell(_row(t, "built", 3), "`tests/_proc.py`")), "which holds no test"),
    "the ruling softened": (
        "G3", lambda t: _swap(t, "must allow-list by hash", "may wish to allow-list by hash"), "must allow-list by hash"),
    "the policy paraphrased": (
        "G3", lambda t: _swap(t, _policy_row(t), _policy_row(t).replace("within 7 days", "within a week")),
        "cites SECURITY.md's update policy"),
    "the adopter's window dropped": (
        "G3", lambda t: _swap(t, _policy_row(t), _policy_row(t).replace("48-hour", "short")), "48-hour window is the adopter's"),
    "an opening that promises more than support": (
        "G3", lambda t: _swap(t, "What NEXUS does is support an adopter's", "What NEXUS does is take over an adopter's"),
        "does not say what NEXUS supports"),
}


@pytest.mark.parametrize("plant", sorted(PAGE_PLANTS))
def test_witness_a_page_that_breaks_one_rule_fails_naming_it(plant):
    rule, make, said = PAGE_PLANTS[plant]
    text, files = page(), tracked_tests()
    found = (lambda t: word_problems(t) if rule == "G3" else row_problems(t, files))
    check(found(text), rule)                                   # non-vacuity: the page as it is holds the rule
    planted = make(text)
    assert planted != text, "the plant changed nothing"
    with pytest.raises(AssertionError) as failed:
        check(found(planted), rule)
    assert said in str(failed.value), f"{plant}: the guard failed without naming it:\n{failed.value}"


CLAIMS = {
    "meeting a maturity level": "NEXUS meets the Essential Eight at Maturity Level Two.",
    "conforming to a standard": "The console conforms to OWASP ASVS 5.0 at Level 2.",
    "a denial far from the claim": "NEXUS is compliant with the Essential Eight, with no further work.",
    "a no that denies nothing": "NEXUS is Essential Eight compliant with no extra configuration.",
    "a no after a comma": "NEXUS is compliant, no question.",
    "not only": "NEXUS is not only compliant but certified.",
    "another verb": "NEXUS fulfils the Essential Eight at every maturity level.",
    # The second delta check's paraphrases, written against D1's rule, which passed each (its finding 5).
    "a no that governs another word": "No doubt, NEXUS complies with the Essential Eight.",
    "a no before the subject": "With no setup, NEXUS is compliant with the Essential Eight.",
    "the past tense": "NEXUS met the Essential Eight at Maturity Level Two.",
    "a plain claim": "NEXUS is compliant with the Essential Eight.",
    "a level": "This release is certified to Maturity Level Two.",
    "a noun": "Compliance with the Essential Eight comes built in.",
    "an accreditation": "The console is IRAP accredited.",
    "a claim after a denial's sentence": "Software cannot be compliant with it. NEXUS complies anyway.",
}
DENIALS = ("Software cannot be compliant with it.", "NEXUS is not certified by anyone.",
           "No certification is claimed, and none is implied.", "NEXUS claims conformance to no standard.",
           "A workaround can help an adopter meet the window (the Essential Eight's 48-hour one).",
           "Whether an adopter reaches Maturity Level Two is the adopter's to assess.",
           "NEXUS makes no claim of compliance with any standard.",
           # The third delta check's sentences, which D2's rule named.
           "NEXUS holds no ISO 27001 certification.", "No formal certification is claimed.",
           "Nothing here is a certification or a statement of compliance.")


@pytest.mark.parametrize("plant", sorted(CLAIMS))
def test_witness_a_sentence_that_claims_compliance_is_named(plant):
    docs = {"docs/SECURITY_MAPPING.md": page()}
    check(claim_problems(docs), "G4")
    docs["docs/SECURITY_MAPPING.md"] += "\n" + CLAIMS[plant] + "\n"
    with pytest.raises(AssertionError) as failed:
        check(claim_problems(docs), "G4")
    assert CLAIMS[plant].split(". ")[-1][:40] in str(failed.value), str(failed.value)


def test_witness_a_denial_is_no_claim():
    assert claim_problems({"a page": "\n".join(DENIALS)}) == []


NOTES_PLANTS = {
    "a line edited by hand": lambda s: s.replace("(built).", "(built and audited).", 1),
    "a line taken out": lambda s: "\n".join(line for n, line in enumerate(s.splitlines()) if n != 4) + "\n",
    "a line added by hand": lambda s: s + "- **Regular backups: Offsite copies** (built). Every backup is copied offsite.\n",
    "the opening rewritten": lambda s: s.replace("NEXUS supports an adopter's controls.", "NEXUS hardens your estate.", 1),
}


@pytest.mark.parametrize("plant", sorted(NOTES_PLANTS))
def test_witness_notes_that_differ_from_the_mapping_are_refused_with_a_diff(plant, tmp_path, capsys):
    section = sn.render(page())
    notes = tmp_path / "notes.md"
    notes.write_text("NEXUS v9.9.9.\n\n" + section + "\n**The verifier.** As it was.\n", encoding="utf-8")
    assert sn.main(["--check", str(notes)]) == 0, "non-vacuity: the script's own section checks"
    capsys.readouterr()
    planted = NOTES_PLANTS[plant](section)
    assert planted != section
    notes.write_text("NEXUS v9.9.9.\n\n" + planted + "\n**The verifier.** As it was.\n", encoding="utf-8")
    assert sn.main(["--check", str(notes)]) == sn.EXIT_DIFFERS
    said = capsys.readouterr()
    assert said.out.startswith("--- ") and "does not hold the mapping's section" in said.err, said
    assert sn.main(["--write", str(notes)]) == 0 and sn.main(["--check", str(notes)]) == 0
    assert notes.read_text(encoding="utf-8") == "NEXUS v9.9.9.\n\n" + section + "\n**The verifier.** As it was.\n"


def test_witness_a_row_changed_in_the_page_leaves_the_notes_behind(tmp_path, capsys):
    text = page()
    notes, mapping = tmp_path / "notes.md", tmp_path / "mapping.md"
    notes.write_text(sn.render(text), encoding="utf-8")
    row = _row(text, "built")
    mapping.write_text(_swap(text, row, row.replace("| built |", "| declared |", 1)), encoding="utf-8")
    assert sn.main(["--mapping", str(mapping), "--check", str(notes)]) == sn.EXIT_DIFFERS
    assert "(declared)" in capsys.readouterr().out


STEP_PLANTS = {
    "the notes without the section": (lambda c, d: (c.replace(COMMAND + "\n", "", 1), d), "does not write the script's section"),
    "the section written after the release": (
        lambda c, d: (c.replace(COMMAND + "\n", "", 1) + "\n" + COMMAND + " >> \"$RUNNER_TEMP/notes.md\"\n", d),
        "does not write the script's section"),
    "the section printed beside the notes, not into them": (
        lambda c, d: (c.replace(COMMAND + "\n", "", 1).replace("gh release create", COMMAND + "\ngh release create", 1), d),
        "does not write the script's section"),
    "a dry run that shows no section": (lambda c, d: (c, d.replace(COMMAND, "true", 1)), "the dry run does not print the section"),
    "the release created before its notes are written": (
        lambda c, d: ("\n".join([line for line in c.splitlines() if line.startswith("gh release create")]
                                + [line for line in c.splitlines() if not line.startswith("gh release create")]) + "\n", d),
        "the section is written after the release is created"),
}


@pytest.mark.parametrize("plant", sorted(STEP_PLANTS))
def test_witness_a_release_step_that_leaves_the_section_out_is_named(plant):
    make, said = STEP_PLANTS[plant]
    create, dry = creating_steps(WORKFLOW.read_text(encoding="utf-8"))
    check(step_problems(create, dry), "G6")
    planted = make(create, dry)
    assert planted != (create, dry), "the plant changed nothing"
    with pytest.raises(AssertionError) as failed:
        check(step_problems(*planted), "G6")
    assert said in str(failed.value), str(failed.value)


# ---------------------------------------------------------------- G8: every row's status, pinned (W16's verifier, S5)

#: Each row of the mapping and its status. A row added, taken out, renamed or given another status fails until this
#: is edited too: the status of a control is a recorded decision, not a word a guard reads (`declared` renamed
#: `built` passed G2 on any named test).
MAPPING_STATUSES = {
    ('Application control', 'Every file of a release is attested'): 'built',
    ('Application control', 'The sha256 of every file is published'): 'built',
    ('Application control', 'The image is signed'): 'built',
    ('Application control', "No publisher's signature"): 'declared',
    ('Patch applications', 'The update policy'): 'built',
    ('Patch applications', "The release's audit, and what the image ships"): 'built',
    ('Patch applications', "The image's pip"): 'built',
    ('Patch applications', 'A dependency changes only for an advisory'): 'built',
    ('Patch applications', 'Eight advisories ship answered, not fixed'): 'declared',   # Four, Eight, Nine (Rulings 17, 23), less Pillow's (UF-0)
    ('Patch applications', "The SBOM's reach"): 'declared',
    ('Office macros', 'No document is opened'): 'declared',
    ('User application hardening', 'The security headers'): 'built',
    ('User application hardening', 'No script from another host'): 'built',
    ('User application hardening', 'The Host rule'): 'built',
    ('Restrict administrative privileges', "The console's session in place of the token"): 'built',
    ('Restrict administrative privileges', 'Reads that return store content need the token'): 'built',
    ('Restrict administrative privileges', 'A read-only token'): 'built',
    # W16-B31 (5 December): "The console's page gives its session to whoever fetches it", declared, became this, built.
    ('Restrict administrative privileges', "The console's session on this machine only"): 'built',
    ('Restrict administrative privileges', 'No accounts of its own'): 'declared',
    ('Patch operating systems', 'The base image is named by digest, and watched'): 'built',
    ('Patch operating systems', 'Nothing rebuilds by itself'): 'declared',
    ('Multi-factor authentication', 'A second factor'): 'declared',
    ('Multi-factor authentication', 'An owner needs proxy mode'): 'built',
    ('Regular backups', 'A backup made by the wrong client is refused'): 'built',
    ('Regular backups', "A backup leaves the instance's key out, and says so"): 'built',
    ('Regular backups', 'The restore drill'): 'built',
    ('The other declared limitations, each answered', 'No encryption at rest'): 'declared',
    ('The other declared limitations, each answered', "The key file is its owner's alone"): 'built',
    ('The other declared limitations, each answered', 'A copied key is revoked'): 'built',
    ('The other declared limitations, each answered', "No keystore of the operating system's"): 'declared',
    ('The other declared limitations, each answered', 'No TLS of its own'): 'built',
    ('The other declared limitations, each answered', 'A signature proves who sealed, not when'): 'declared',
    ('The other declared limitations, each answered', "The verifier's strict mode"): 'built',
    ('The other declared limitations, each answered', 'No independent review'): 'declared',
}


def status_problems(text: str) -> list:
    found = {(name, control): status for name, rows in sn.read(text)[0] for control, status, _w, _t in rows}
    out = [f"G8: {k} is {found[k]!r} where the pin says {MAPPING_STATUSES[k]!r}" for k in sorted(found)
           if k in MAPPING_STATUSES and found[k] != MAPPING_STATUSES[k]]
    out += [f"G8: {k} is a row the pin does not hold" for k in sorted(set(found) - set(MAPPING_STATUSES))]
    out += [f"G8: {k} is pinned and is no row" for k in sorted(set(MAPPING_STATUSES) - set(found))]
    return out


def test_g8_every_rows_status_is_the_pinned_one():
    assert len(MAPPING_STATUSES) >= 30, "non-vacuity"
    assert status_problems(page()) == []


@pytest.mark.parametrize("plant", ["declared-made-built", "a-row-renamed"])
def test_g8_witness_a_status_flipped_or_a_row_renamed_is_named(plant):
    text = page()
    if plant == "declared-made-built":
        row = _row(text, "declared")
        planted, said = _swap(text, row, row.replace("| declared |", "| built |", 1)), "where the pin says 'declared'"
    else:
        row = _row(text, "built")
        name = row.split("|")[1].strip()
        planted, said = _swap(text, row, row.replace(f"| {name} |", f"| {name}, renamed |", 1)), "is pinned and is no row"
    found = status_problems(planted)
    with pytest.raises(AssertionError):
        assert found == [], found
    assert any(said in p for p in found), found


# ---------------------------------------------------------------- a second table, and the script's edges (S5, S7)

def test_witness_a_section_that_holds_a_second_table_is_not_the_mapping():
    """A row in a second table of a section was read by neither the guard nor the notes."""
    planted = _swap(page(), "## Office macros\n", "## Office macros\n\n| A | Status | B | C |\n|---|---|---|---|\n"
                    "| Hidden control | built | A row nobody reads. | none |\n\nBetween the tables.\n")
    found = sn.read(planted)[1]
    assert any("holds a second table" in p for p in found), found


@pytest.mark.parametrize("cell, lead", [
    ("Caddy serves it, e.g. Caddy at the edge, and nothing else. More follows.",
     "Caddy serves it, e.g. Caddy at the edge, and nothing else."),
    ("The proxy, i.e. Caddy, adds transport. More.", "The proxy, i.e. Caddy, adds transport."),
], ids=["e.g.", "i.e."])
def test_witness_a_lead_is_not_cut_at_an_abbreviation(cell, lead):
    assert sn.lead(cell) == lead


def test_witness_write_leaves_a_hand_written_list_after_the_section(tmp_path):
    section = sn.render(page())
    notes = tmp_path / "notes.md"
    written = "NEXUS v9.9.9.\n\n" + section + "- A line written by hand, after the section.\n\n**Next.** As it was.\n"
    notes.write_text(written, encoding="utf-8")
    assert sn.main(["--write", str(notes)]) == 0
    assert notes.read_text(encoding="utf-8") == written, "--write took a hand-written line into the section"


# ---------------------------------------------------------------- G10: the jobs that build (W16's delta check, M5)

#: The image job builds the image and the list of what it ships, a file of the release, and signs and attests the
#: image. So "the jobs that build may only read" (or "cannot sign") is true only of jobs named by what they build
#: that is not the image: the bundles and the two binaries. W16's second delta check: naming the image elsewhere in
#: the sentence excused it, "the release's files" took in the image's list, and "No job that builds holds the id
#: token" was not read.
_NOT_THE_IMAGE = r"(?!\s+(?:the\s+)?(?:desktop\s+)?(?:bundles?|binar(?:y|ies)|two\s+binaries|verifier|interceptor)\b)"
BUILDERS_CANNOT_SIGN = re.compile(
    rf"\bjobs?\s+that\s+build\w*\b{_NOT_THE_IMAGE}[^.;]{{0,80}}?\b(?:cannot\s+sign|can't\s+sign|may\s+only\s+read|"
    r"only\s+reads?|read-only|holds?\s+no\s+(?:id|signing))"
    rf"|\bno\s+jobs?\s+that\s+build\w*\b{_NOT_THE_IMAGE}[^.;]{{0,80}}?\b(?:holds?|has|have|gets?|can|may)\b[^.;]{{0,20}}?"
    r"\b(?:id\s+token|token|sign\w*|write\w*)", re.I)


def builder_problems(documents: dict) -> list:
    out = []
    for name, text in sorted(documents.items()):
        for s in re.split(r"(?<=[.!?])\s+", " ".join(re.sub(r"(?m)^\s*#\s?", "", text).split())):
            if BUILDERS_CANNOT_SIGN.search(s):
                out.append(f"G10: {name}: {s[:120]!r}")
    return out


def test_g10_no_page_says_every_job_that_builds_cannot_sign():
    workflow = WORKFLOW.relative_to(REPO).as_posix()
    docs = {**public_documents(), workflow: WORKFLOW.read_text(encoding="utf-8")}
    speaking = sorted(n for n, t in docs.items() if re.search(r"\bjobs?\s+that\s+build", " ".join(t.split()), re.I))
    print(f"\nG10 population: {len(docs)} documents; speaking of the jobs that build: {speaking}")
    assert workflow in speaking, "non-vacuity"
    assert builder_problems(docs) == []


def test_g10_witness_the_claim_in_other_words_is_named():
    assert len(builder_problems({"a page": "Every job that builds is read-only."})) == 1
    # The second delta check's sentences, which D1's rule passed (its findings 3 and 5).
    assert len(builder_problems({"a page": "No job that builds holds the id token."})) == 1
    assert len(builder_problems({"a page": "The jobs that build cannot sign, and the image is pushed last."})) == 1
    assert len(builder_problems({"a page": "The jobs that build the release's files may only read."})) == 1
    assert builder_problems({"a page": "The jobs that build the bundles and the two binaries may only read; the image "
                                       "job signs its image."}) == []
