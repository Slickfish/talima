"""W16 part 7f (run/specs/W16.md E36; the operator's ruling of 26 November): SECURITY.md states the update policy
in the ruling's own words and the reporting route the ruling names, and calls nothing "not built" that is built.

Before this the page had no update policy, said that whether private reporting was switched on "was not checked",
still called the interceptor "not built" two weeks after it shipped, and said a backup never copies the key on the
day a backup gained an option that does.

WHAT IS HELD
    P1  The update policy. One section, "## Update policy", and in it the ruling's sentence, POLICY, character for
        character, once. Nothing else on the page gives a time for a critical vulnerability: any sentence that
        holds "critical" and a number of hours or days is that sentence, or it names the adopter's own window.
    P2  The reporting route. "## Reporting a vulnerability" names the public repository by its address, says that
        private vulnerability reporting is on, and no longer says the setting was not checked.
    P3  "Not built". Every row of the boundary table that says **Not built** names an entry of the list
        `docs/CONTRACTS.md` publishes under "Not built yet" (W11's reader of it), so a row cannot go on calling a
        thing not built after it leaves that list.
    P4  The key's row names the backup's option as `scripts/backup.py` spells it, so the row cannot say again that
        a backup never copies the key.
    P5  No page README reaches says of a backup and the instance's key something with no exception (never, no key,
        does not copy) without naming the option or saying "unless": three pages still said "a backup never
        copies the key" after the option shipped, and P4 read one row of one page.
    Witnesses: each plants one change in the real page that the guard's source does not write out, and asserts
        the guard fails naming it: the policy at 48 hours, without its last clause, twice, moved out of its
        section, a second promise beside it; the old reporting paragraph; another repository; the interceptor's
        old row, verbatim; a "not built" row for a thing that was never on the list; the key's old sentence.
WHAT IS NOT HELD
    That private reporting is on: the page says so on the maintainer's word of 26 November, and nothing here can
    ask GitHub. That a fix arrives in seven days: the sentence itself says there is no guarantee. Rows that are
    stale in words this guard does not read (the bind's row said "warns" where the launcher refuses since part 3b;
    corrected here, and held by nothing).
"""
from __future__ import annotations

import re

import pytest

from scripts.backup import WITH_KEY
from tests._tracked import REPO
from tests.test_public_names import REPOSITORY_URL
from tests.test_w11_documents import not_built_yet, reached

PAGE = "SECURITY.md"
#: The operator's ruling of 26 November 2026, verbatim (RUN_WORKLIST.md).
POLICY = ("A fix or a published workaround for a critical vulnerability within 7 days of a confirmed report, on a "
          "best-effort basis by a single maintainer, with no guarantee.")
POLICY_SECTION, REPORTING_SECTION = "## Update policy", "## Reporting a vulnerability"
# A time, in figures or in words (W16's verifier, S5: "within two days" and "within a week" passed).
A_TIME = re.compile(r"\b(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fourteen|thirty)"
                    r"\s*(?:-\s*)?(?:business\s+)?(?:hours?|hrs?|days?|weeks?|months?)\b"
                    r"|(?<!part\s)\b\d+\s*[hd]\b|\bfortnight\b"         # "48h", "2d"; not "W16 part 6d" (the third)
                    r"|\b(?:next|same)\s+(?:business\s+|working\s+)?day\b|\b(?:the|this)\s+(?:same\s+)?(?:day|week|month)\b",
                    re.I)
# Any severity a promise could be made for (S5: "high-severity ... 24 hours" passed).
SEVERITY = re.compile(r"\b(?:critical|high[- ]severity|severe|urgent)\b", re.I)
# A guarantee, unless it is denied right before it: the ruling's own words are "with no guarantee".
GUARANTEE = re.compile(r"\bguarantee(?:d|s)?\b", re.I)
GUARANTEE_DENIED = re.compile(r"\b(?:no|not|without|never|cannot|can't|doesn't|don't|nothing)\s+(?:\w+\s+){0,2}$", re.I)
# A guarantee whose subject is a signature, a key or a block promises no fix ("a signature guarantees which key sealed a
# block"). W16's second delta check: a list of fix words, D1's way, let "Critical issues are guaranteed to be resolved
# quickly" through.
NOT_A_PROMISE = re.compile(r"\b(?:signatures?|keys?|blocks?|chains?|hash(?:es)?|seals?)\s+(?:\w+\s+)?$", re.I)


# A guarantee is the policy's kind when its sentence is about fixes, reports, vulnerabilities or a severity (W16's
# third delta check: "an attestation guarantees that a file was built by this workflow" is no promise of a fix, and
# the second's showed a list of fix words alone was too narrow).
ABOUT_THE_POLICY = re.compile(r"\b(?:fix\w*|patch\w*|workaround\w*|reports?|reported|vulnerabilit\w*|advisor\w*|"
                              r"answer\w*|respon\w*|issues?|CVEs?|bugs?|resolv\w*|clos(?:e|ed|es|ing))\b", re.I)


def undenied_guarantees(s: str) -> list:
    """Each guarantee in a sentence about the policy (a fix, a report, a vulnerability, a severity) that no negation
    just before it denies and whose subject is not a signature, a key or a block (W16's delta checks: one denied
    guarantee no longer excuses another in the same sentence)."""
    if not (ABOUT_THE_POLICY.search(s) or SEVERITY.search(s)):
        return []
    return [m.group(0) for m in GUARANTEE.finditer(s)
            if not GUARANTEE_DENIED.search(s[:m.start()]) and not NOT_A_PROMISE.search(s[:m.start()])]


ADOPTERS = "adopter"                    # a sentence that gives the adopter's own window says whose it is


def page() -> str:
    return (REPO / PAGE).read_text(encoding="utf-8")


def _flat(text: str) -> str:
    return " ".join(text.split())


def section(text: str, heading: str) -> "str | None":
    lines = text.splitlines()
    at = [n for n, line in enumerate(lines) if line.rstrip() == heading]
    if len(at) != 1:
        return None
    end = next((n for n in range(at[0] + 1, len(lines)) if lines[n].startswith("## ")), len(lines))
    return "\n".join(lines[at[0] + 1:end])


def sentences(text: str) -> list:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", _flat(text)) if s.strip()]


def policy_problems(text: str) -> list:
    out = []
    body = section(text, POLICY_SECTION)
    if body is None:
        return [f"P1: the page has no section {POLICY_SECTION!r}, or has it twice"]
    if _flat(body).count(POLICY) != 1:
        out.append(f"P1: {POLICY_SECTION!r} holds the ruling's sentence {_flat(body).count(POLICY)} times, not once")
    if _flat(text).count(POLICY) != _flat(body).count(POLICY):
        out.append("P1: the ruling's sentence stands outside its section")
    rest = _flat(text).replace(POLICY, " ")
    for s in sentences(rest):
        if SEVERITY.search(s) and A_TIME.search(s) and ADOPTERS not in s.lower():
            out.append(f"P1: another sentence gives a time for a critical vulnerability: {s[:110]!r}")
        if undenied_guarantees(s):
            out.append(f"P1: another sentence promises a guarantee the ruling withholds: {s[:110]!r}")
    return out


def reporting_problems(text: str) -> list:
    body = section(text, REPORTING_SECTION)
    if body is None:
        return [f"P2: the page has no section {REPORTING_SECTION!r}, or has it twice"]
    flat, out = _flat(body), []
    if REPOSITORY_URL not in flat:
        out.append(f"P2: the reporting route does not name the public repository ({REPOSITORY_URL})")
    if not re.search(r"private vulnerability reporting is on\b", flat, re.I):
        out.append("P2: the reporting route does not say that private vulnerability reporting is on")
    if re.search(r"not\s+(?:\w+\s+){0,2}checked", flat, re.I):
        out.append("P2: the reporting route still says something was not checked")
    return out


def boundary_rows(text: str) -> list:
    """The cells of each row of the page's boundary table (its header's first cell is Mechanism)."""
    lines = text.splitlines()
    at = next((n for n, line in enumerate(lines) if line.startswith("| Mechanism |")), None)
    if at is None:
        return []
    out = []
    for line in lines[at + 2:]:
        if not line.startswith("|"):
            break
        out.append([c.strip() for c in line.strip().strip("|").split("|")])
    return out


def not_built_problems(text: str, published: list) -> list:
    names = [re.sub(r"^the\s+", "", name, flags=re.I).lower() for name in published]
    out = []
    for cells in boundary_rows(text):
        row = " ".join(cells)
        if re.search(r"\*\*not built\*\*", row, re.I) and not any(name in row.lower() for name in names):
            out.append(f"P3: a row says Not built of something the published list does not name: {cells[0][:80]!r}")
    return out


def key_row_problems(text: str) -> list:
    rows = [cells for cells in boundary_rows(text) if cells and "instance key" in cells[0].lower()]
    if len(rows) != 1:
        return [f"P4: the boundary table has {len(rows)} rows for the instance key, not one"]
    row = " ".join(rows[0])
    out = []
    if f"`{WITH_KEY}`" not in row:
        out.append(f"P4: the instance key's row does not name the backup's option, `{WITH_KEY}`")
    if re.search(r"backup\s+never\s+copies", row, re.I):
        out.append("P4: the instance key's row says a backup never copies the key")
    return out


_VERB = r"(?:cop(?:y|ies)|holds?|carr(?:y|ies)|includes?|contains?|takes?)"
NO_EXCEPTION = re.compile(
    rf"\bbackups?\b[^.;:()]{{0,30}}\b(?:never|does not|do not|cannot)\s+{_VERB}\b[^.;:()]{{0,40}}\b(?:key|it|private one)\b"
    rf"|\bbackups?\b[^.;:()]{{0,30}}\bholds? no (?:copy of (?:the|a) )?key\b"
    rf"|\bkeys?\b[^.;:()]{{0,30}}\b(?:is|are) (?:never|not) (?:copied|held|carried|included|taken)\b[^.;:()]{{0,40}}\bbackups?\b",
    re.I)


# W16's verifier, M4: two shapes a sentence alone does not hold. A list item that names the key and then says it is
# "Never in a backup", and a sentence that lists what a backup holds "but the instance key".
NEVER_IN_A_BACKUP = re.compile(r"\bkeys?\b.{0,240}?\bnever\s+in\s+(?:a|any)\s+backups?\b", re.I)
# A dot inside a file's name (`backup.py`, `.env`) ends no sentence.
BUT_THE_KEY = re.compile(r"\bbackups?\b(?:[^.]|\.(?=\w)){0,200}\bbut\s+the\s+instance(?:'s)?\s+key\b", re.I)


def blocks(text: str) -> list:
    """The page's paragraphs and list items, each flattened: a list item with its continuation lines is one."""
    out, current = [], []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith(("- ", "* ", "| ", "#")):
            if current:
                out.append(" ".join(current))
            current = [line.strip()] if line.strip() else []
        else:
            current.append(line.strip())
    if current:
        out.append(" ".join(current))
    return [re.sub(r"[*`]", "", " ".join(b.split())) for b in out]


def backup_key_problems(documents: dict) -> list:
    """Each sentence, in any of the pages, that says a backup never copies or holds the key (in the shapes
    NO_EXCEPTION and BUT_THE_KEY read), and each paragraph or list item NEVER_IN_A_BACKUP reads, without naming the
    option or saying "unless"."""
    out = []
    for rel, text in sorted(documents.items()):
        flat = re.sub(r"[*]", "", _flat(text))
        for s in re.split(r"(?<=[.!?])\s+", flat):
            if (NO_EXCEPTION.search(s) or BUT_THE_KEY.search(s)) and WITH_KEY not in s and "unless" not in s.lower():
                out.append(f"P5: {rel} says of a backup and the key, with no word of {WITH_KEY}: {s.strip()[:110]!r}")
        for b in blocks(text):
            if NEVER_IN_A_BACKUP.search(b) and WITH_KEY not in b and "unless" not in b.lower():
                out.append(f"P5: {rel} says of a backup and the key, with no word of {WITH_KEY}: {b.strip()[:110]!r}")
    return out


def reached_pages() -> dict:
    return {rel: (REPO / rel).read_text(encoding="utf-8") for rel in reached()}


def problems(text: str) -> list:
    return (policy_problems(text) + reporting_problems(text) + not_built_problems(text, not_built_yet())
            + key_row_problems(text))


def check(text: str, rule: str) -> None:
    found = [p for p in problems(text) if p.startswith(rule)]
    assert found == [], "\n".join(found)


# ---------------------------------------------------------------- the page as it is

def test_p1_the_update_policy_is_the_rulings_sentence_once_and_no_other_promise_stands_beside_it():
    check(page(), "P1")
    assert POLICY.count("7 days") == 1 and POLICY.endswith("with no guarantee."), "the ruling's own words"


def test_p2_the_reporting_route_names_the_public_repository_and_says_private_reporting_is_on():
    check(page(), "P2")


def test_p3_a_not_built_row_names_an_entry_of_the_published_list():
    text, published = page(), not_built_yet()
    marked = [c[0] for c in boundary_rows(text) if re.search(r"\*\*not built\*\*", " ".join(c), re.I)]
    print(f"\nP3 population: {len(boundary_rows(text))} rows, {len(marked)} marked Not built: {marked}; "
          f"the published list: {published}")
    assert len(boundary_rows(text)) >= 15 and marked, "non-vacuity: the table, and at least one row marked Not built"
    check(text, "P3")


def test_p4_the_keys_row_names_the_backups_option_as_the_script_spells_it():
    check(page(), "P4")


def test_p5_no_page_says_a_backup_never_copies_the_key():
    pages = reached_pages()
    speaking = sorted(rel for rel, text in pages.items() if WITH_KEY in text)
    print(f"\nP5 population: {len(pages)} pages README reaches; the option is named in: {speaking}")
    assert len(pages) >= 12 and len(speaking) >= 3, "non-vacuity: the pages, and the option named in several"
    found = backup_key_problems(pages)
    assert found == [], "\n".join(found)


@pytest.mark.parametrize("sentence", [
    "A backup never copies the instance's private key: a restored instance makes a new one.",
    "**A backup never copies the key**: a backup restored into service makes a new key at its first use.",
    "The backups hold no key.",
    "A key is not copied into any backup.",
    "A restore makes a new key, because a backup never copies the private one.",
    "A backup does not carry the key.",
    "- `instance_key.json`, the instance's signing key: whoever holds it can sign as the instance. Never in a backup.",
    "Backups (`scripts/backup.py`): copies of the stores, every asset above but the instance key and `.env`.",
], ids=["as the first-run page had it", "as the runbook had it", "in other words", "the other way round",
        "as the integration reference had it", "with another verb", "as the threat model's asset had it",
        "as the threat model's backups had it"])
def test_p5_witness_a_sentence_that_allows_no_exception_is_named(sentence):
    pages = reached_pages()
    assert backup_key_problems(pages) == []
    found = backup_key_problems({**pages, "docs/FIRST_RUN.md": pages["docs/FIRST_RUN.md"] + "\n" + sentence + "\n"})
    with pytest.raises(AssertionError):
        assert found == [], found
    assert len(found) >= 1 and all(p.startswith("P5: docs/FIRST_RUN.md") for p in found), found


def test_p5_witness_a_sentence_that_names_the_option_or_says_unless_passes():
    honest = (f"A backup holds no copy of the key unless it is made with the option.\n"
              f"A backup leaves the key out; one made with `{WITH_KEY}` holds a copy and is kept as the key is.\n"
              "A restore from such a backup makes a new key at its first need.\n")
    assert backup_key_problems({"a page": honest}) == []


# ---------------------------------------------------------------- witnesses

def _swap(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, (old[:60], text.count(old))
    return text.replace(old, new)


def _policy_line(text: str) -> str:
    """The ruling's sentence as the page breaks it across lines."""
    words = POLICY.split()
    m = re.search(r"\s+".join(re.escape(w) for w in words), text)
    assert m, "the page does not hold the ruling's sentence"
    return m.group(0)


def _key_row(text: str) -> str:
    return next(line for line in text.splitlines(keepends=True) if line.startswith("| **The instance key**"))


OLD_REPORTING = ("Open a private security advisory on the GitHub repository (Security → Advisories → \"Report a "
                 "vulnerability\"), or\ncontact the maintainer directly. Whether private vulnerability reporting is "
                 "switched on for the repository was not\nchecked when this was written. Please do not file a public "
                 "issue for an exploitable bug.\n")
OLD_INTERCEPTOR_ROW = ("| **The interceptor's credential pass-through** | **Not built**: the interceptor is not built "
                       "yet (`docs/CONTRACTS.md`, \"Not built yet\"). | |\n")
OLD_KEY_SENTENCE = "A stolen backup holds no key: a backup never copies it, and a restore makes a new one."


def _last_row(text: str) -> str:
    rows = [line for line in text.splitlines(keepends=True) if line.startswith("| **")]
    return rows[-1]


PLANTS = {
    "the policy at 48 hours": (
        "P1", lambda t: _swap(t, _policy_line(t), _policy_line(t).replace("7 days", "48 hours")), "not once"),
    "the policy without its last clause": (
        "P1", lambda t: _swap(t, _policy_line(t), _policy_line(t).replace(", with no guarantee", "")), "not once"),
    "the policy twice in its section": (
        "P1", lambda t: _swap(t, _policy_line(t), _policy_line(t) + " " + POLICY), "2 times, not once"),
    "the policy moved under another heading": (
        "P1", lambda t: _swap(t, _policy_line(t), "See below.") + "\n## Later\n\n" + POLICY + "\n", "0 times, not once"),
    "the policy quoted again elsewhere": (
        "P1", lambda t: t + "\n## Later\n\n" + POLICY + "\n", "stands outside its section"),
    "a second promise beside it": (
        "P1", lambda t: t + "\nA critical bug in the verifier is fixed within 24 hours.\n",
        "another sentence gives a time for a critical vulnerability"),
    "a time in words": (
        "P1", lambda t: t + "\nA critical fix ships within two days.\n", "another sentence gives a time"),
    "a week, guaranteed": (
        "P1", lambda t: t + "\nA critical report is answered within a week, guaranteed.\n", "promises a guarantee"),
    "another word for critical": (
        "P1", lambda t: t + "\nHigh-severity reports are answered in 24 hours.\n", "another sentence gives a time"),
    # The second delta check's sentences, which D1's rule passed (its finding 4).
    "a guarantee with no fix word": (
        "P1", lambda t: t + "\nCritical issues are guaranteed to be resolved quickly.\n", "promises a guarantee"),
    "a guarantee of a closed CVE": (
        "P1", lambda t: t + "\nWe guarantee every critical CVE is closed within the week.\n", "promises a guarantee"),
    "hours as a figure and a letter": (
        "P1", lambda t: t + "\nCritical fixes ship within 48h.\n", "another sentence gives a time"),
    "a fortnight": (
        "P1", lambda t: t + "\nA critical report is answered within a fortnight.\n", "another sentence gives a time"),
    "hours abbreviated": (
        "P1", lambda t: t + "\nCritical fixes ship within 48 hrs.\n", "another sentence gives a time"),
    "the next business day": (
        "P1", lambda t: t + "\nA critical report is answered the next business day.\n", "another sentence gives a time"),
    "a denied guarantee beside one that is not": (
        "P1", lambda t: t + "\nThere is no guarantee for the CLI, but every server report is guaranteed an answer.\n",
        "promises a guarantee"),
    "the old reporting paragraph": (
        "P2", lambda t: _swap(t, section(t, REPORTING_SECTION).strip("\n") + "\n", OLD_REPORTING),
        "does not say that private vulnerability reporting is on"),
    "another repository": (
        "P2", lambda t: t.replace(REPOSITORY_URL, "https://github.com/example/elsewhere"),
        "does not name the public repository"),
    "the route says it was not checked": (
        "P2", lambda t: _swap(t, f"{REPORTING_SECTION}\n", f"{REPORTING_SECTION}\n\nThis was not yet checked.\n"),
        "still says something was not checked"),
    "the interceptor's old row, verbatim": (
        "P3", lambda t: _swap(t, _last_row(t), OLD_INTERCEPTOR_ROW + _last_row(t)), "The interceptor's credential"),
    "a not-built row for a thing never on the list": (
        "P3", lambda t: _swap(t, _last_row(t), "| **Anchoring to a second authority** | **Not Built**: one authority "
                              "is asked. | |\n" + _last_row(t)), "Anchoring to a second authority"),
    "the key's old sentence": (
        "P4", lambda t: _swap(t, _key_row(t), _key_row(t).replace(" | ", f" | {OLD_KEY_SENTENCE} ", 1)),
        "says a backup never copies the key"),
    "the key's row without the option": (
        "P4", lambda t: _swap(t, _key_row(t), _key_row(t).replace(f"`{WITH_KEY}`", "an option")),
        "does not name the backup's option"),
}


@pytest.mark.parametrize("plant", sorted(PLANTS))
def test_witness_a_page_that_breaks_one_rule_fails_naming_it(plant):
    rule, make, said = PLANTS[plant]
    text = page()
    check(text, rule)                                          # non-vacuity: the page as it is holds the rule
    planted = make(text)
    assert planted != text, "the plant changed nothing"
    with pytest.raises(AssertionError) as failed:
        check(planted, rule)
    assert said in str(failed.value), f"{plant}: the guard failed without naming it:\n{failed.value}"


def test_p1_witness_a_guarantee_about_no_fix_is_no_promise():
    assert undenied_guarantees("A signature guarantees which key sealed a block.") == []


#: True sentences P1 must not name (W16's third delta check).
P1_TRUE = ("A fix for a critical vulnerability ships in a release whose files are attested (W16 part 6d).",
           "An attestation guarantees that a file was built by this workflow at its tag.",
           "SameSite=Strict guarantees the cookie is not sent with a request from another site.",
           "We cannot guarantee a fix time for a critical report.", "Nothing here is guaranteed for a critical vulnerability.")


@pytest.mark.parametrize("sentence", P1_TRUE)
def test_p1_witness_a_true_sentence_is_not_named(sentence):
    text = page()
    assert policy_problems(text + "\n" + sentence + "\n") == policy_problems(text) == []
