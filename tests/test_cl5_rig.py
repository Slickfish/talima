"""CL-5: the plausibility rig's rule (run/specs/CL-5.md, Q7 and its addendum; economy rule 9).

WHAT IS HELD
    The rule is on an interval: informative only if the mean difference less two standard errors exceeds the
        margin, compared at the four decimals that are printed; under 20 computed worlds the measurement is void.
    A world is a function of its seed: drawn twice it is the same; the registered shape is the spec's (60 entities in
        6 types, 4 relations with a domain and a range, 600 claims, 360 reviewed, five of each plant).
    A development world (seed 1000 and up: the rig's seeds 1 to 40 are not drawn before its run) is graded three
        ways by the harness, with the positives and the two recalls.
    A run that is not worlds 1 to 40 says it is not the measurement; a registered run says whether it matches the
        record.
    The record: `pl.MEASURED` is the registered run's summary, by the rule's own reading; worlds 1 and 2 run again
        give the run's figures to the digit; each page says the difference, its standard error and bound, the
        worlds, the null's reading and both recalls.
WHAT IS NOT HELD
    An instance: the worlds' truth is a type structure by construction.
"""
from __future__ import annotations

import html
import importlib.util
import re
import sys

import pytest

from backend.learn import plausibility as pl
from tests._tracked import REPO, tracked
from tests.fixtures import cl_plaus_worlds

SCRIPTS = REPO / "scripts"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def rig():
    return load("cl_plausibility_rig")


def worlds(differences, *, null=0.5) -> list:
    return [{"seed": n, "computed": True, "null": null, "counts": null, "model": null + d, "difference": d,
             "positives": 150, "training_labels": 290, "held_out_labels": 70, "pairs": 1000,
             "duplicates_found": 1, "reverses_found": 2, "planted_duplicates": 4, "planted_reverses": 5}
            for n, d in enumerate(differences, start=1)]


def test_the_registered_figures_are_the_specs(rig):
    assert (rig.FIRST_WORLD, rig.LAST_WORLD, rig.MARGIN, rig.MIN_COMPUTED) == (1, 40, 0.02, 20)
    assert rig.SCORERS == ("null", "counts", "model")
    d = cl_plaus_worlds.draw(1000)
    assert (len(d.claims), len(d.reviewed), len(d.typed), len(d.duplicates), len(d.reversed)) == (600, 360, 4, 5, 5)
    assert all(a != b for a, b in d.typed), "a relation runs from one type to another"


def test_the_rule_is_the_mean_less_two_standard_errors_over_the_margin(rig):
    s = rig.summarise(worlds([0.10] * 10 + [0.12] * 10))
    assert s["difference"] == 0.11 and s["standard_error"] == round(s["standard_error"], 4)
    assert s["lower_bound"] == round(s["difference"] - 2 * s["standard_error"], 4) and s["informative"] is True
    near = rig.summarise(worlds([0.0, 0.05] * 10))
    assert near["lower_bound"] < 0.02 and near["informative"] is False, "a mean over the margin is not enough"
    flat = rig.summarise(worlds([0.0201] * 20))
    assert flat["standard_error"] == 0.0 and flat["lower_bound"] == 0.0201 and flat["informative"] is True
    at = rig.summarise(worlds([0.02] * 20))
    assert at["informative"] is False, "the margin itself is not over it"


def test_each_recall_is_said_over_its_own_plants(rig):
    s = rig.summarise(worlds([0.1] * 20))
    assert (s["planted_duplicates"], s["planted_reverses"], s["duplicates_found"], s["reverses_found"]) == (80, 100, 20, 40)
    said = rig.summary_lines(s)[-2]
    assert "of 80 planted duplicate pairs the report offered 20; of 100 planted reverses it listed 40" in said


def test_under_twenty_computed_worlds_the_measurement_is_void(rig):
    s = rig.summarise(worlds([0.3] * 19) + [{**worlds([0.0])[0], "seed": 99, "computed": False}])
    assert (s["computed"], s["void"], s["informative"]) == (19, True, False)
    assert "VOID" in rig.summary_lines(s)[0]
    assert rig.summary_lines(rig.summarise([]))[-1] == "informative on the rig: no"


def test_a_world_is_a_function_of_its_seed():
    a, b = cl_plaus_worlds.draw(1003), cl_plaus_worlds.draw(1003)
    assert a == b and a != cl_plaus_worlds.draw(1004)


def test_a_development_world_is_graded_three_ways_with_its_positives_and_recalls(rig, tmp_path):
    got = rig.measure(1001, root=tmp_path)
    assert got["computed"] is True and got["pairs"] > 0
    assert set(rig.SCORERS) <= set(got) and all(0.0 <= got[k] <= 1.0 for k in rig.SCORERS)
    assert got["difference"] == pytest.approx(got["model"] - got["null"])
    assert got["positives"] >= 100 and got["training_labels"] > got["held_out_labels"] > 0
    assert got["planted_reverses"] == 5 and 1 <= got["planted_duplicates"] <= 5
    assert 0 <= got["duplicates_found"] <= got["planted_duplicates"] and 0 <= got["reverses_found"] <= 5
    assert got["null"] == pytest.approx(0.5, abs=0.15), "every claim at one weight: the null knows little"


def test_a_run_that_is_not_the_registered_worlds_says_so(rig, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["cl_plausibility_rig.py", "--worlds", "1001-1002"])
    monkeypatch.setattr(rig, "measure", lambda seed: worlds([0.05])[0] | {"seed": seed})
    assert rig.main() == 0
    printed = capsys.readouterr().out
    assert printed.splitlines()[0].startswith("store: temporary fixtures made here")
    assert "NOT THE MEASUREMENT: 2 worlds" in printed and "the recorded measurement" not in printed


def test_the_rig_says_whether_a_registered_run_matches_the_record(rig, monkeypatch, capsys):
    from backend.learn import plausibility as pl
    summary = rig.summarise(worlds([0.1] * 40))
    monkeypatch.setattr(pl, "MEASURED", dict(summary), raising=False)
    monkeypatch.setattr(sys, "argv", ["cl_plausibility_rig.py"])
    monkeypatch.setattr(rig, "measure", lambda seed: {"seed": seed, "computed": True})
    monkeypatch.setattr(rig, "summarise", lambda ws: dict(summary))
    monkeypatch.setattr(rig, "world_line", lambda w: f"world {w['seed']}")
    monkeypatch.setattr(rig, "summary_lines", lambda s: [])
    assert rig.main() == 0
    assert capsys.readouterr().out.splitlines()[-1] == \
        "the recorded measurement (backend/learn/plausibility.py, MEASURED): this run matches it"
    monkeypatch.setattr(rig, "summarise", lambda ws: {**summary, "difference": 0.1001})
    assert rig.main() == 0
    assert "THIS RUN DOES NOT MATCH IT" in capsys.readouterr().out


# ---- the record ----------------------------------------------------------------------------------------------------
# Worlds 1 and 2 of the registered run (0d65a7d2, 8 December), at four decimals: what they give again.
RECORDED = {
    1: {"pairs": 1089, "positives": 168, "training_labels": 294, "held_out_labels": 66, "null": 0.405,
        "counts": 0.5, "model": 1.0, "difference": 0.595, "duplicates_found": 0, "reverses_found": 5,
        "planted_duplicates": 5, "planted_reverses": 5},
    2: {"pairs": 1073, "positives": 152, "training_labels": 294, "held_out_labels": 66, "null": 0.3793,
        "counts": 0.5, "model": 1.0, "difference": 0.6207, "duplicates_found": 0, "reverses_found": 5,
        "planted_duplicates": 2, "planted_reverses": 5},
}
PAGES = (("docs/CONTRACTS.md", "**A plausibility report from confirmed claims only (CL-5;"),
         ("CLAUDE.md", "**A plausibility report from confirmed claims only (CL-5;"),
         ("CHANGELOG.md", "- **A plausibility report from confirmed claims only (nothing installed by default; off by default).**"))


@pytest.mark.parametrize("seed", sorted(RECORDED))
def test_a_recorded_world_runs_again_to_the_digit(rig, seed):
    got = rig.measure(seed)
    assert {k: (round(got[k], 4) if isinstance(got[k], float) else got[k]) for k in RECORDED[seed]} == RECORDED[seed]


def test_the_record_is_the_rules_reading_of_the_run(rig):
    m = pl.MEASURED
    assert (m["worlds"], m["computed"], m["void"], m["margin"], m["rule"]) == (40, 40, False, 0.02, rig.RULE)
    assert m["lower_bound"] == round(m["difference"] - 2 * m["standard_error"], 4) and m["informative"] is True
    assert m["model_better_in"] + m["null_better_in"] == m["computed"]
    assert m["model"] - m["null"] == pytest.approx(m["difference"], abs=1.5e-4), \
        "every world computed: the mean of the differences, each mean rounded once to four decimals"
    assert m["duplicates_found"] <= m["planted_duplicates"] and m["reverses_found"] <= m["planted_reverses"]


def page_problems(texts: dict, measured: dict) -> list:
    """Each page's paragraph says the difference, its standard error and the worlds; beyond the changelog, the bound,
    the null's reading and both recalls."""
    problems = []
    for page, head in PAGES:
        text = texts.get(page)
        if text is None:
            continue                            # a tree that does not hold the page (the public one, CLAUDE.md)
        if head not in text:
            problems.append(f"{page}: no paragraph headed {head!r}")
            continue
        paragraph = " ".join(text[text.index(head):].split("\n\n")[0].split())
        wanted = [("the difference", f"+{measured['difference']}"),
                  ("its standard error", f"{measured['standard_error']:.4f}"),
                  ("the worlds", f"{measured['worlds']} worlds")]
        if page != "CHANGELOG.md":
            wanted += [("the bound", f"+{measured['lower_bound']}"), ("the null", f"{measured['null']}"),
                       ("the duplicates' recall", f"none of the {measured['planted_duplicates']}"),
                       ("the reverses' recall", f"{measured['reverses_found']} of the {measured['planted_reverses']}")]
        for what, value in wanted:
            if value not in paragraph:
                problems.append(f"{page}: {what} ({value}) is not in its paragraph")
    return problems


def pages() -> dict:
    return {page: (REPO / page).read_text(encoding="utf-8") for page, _head in PAGES if tracked(page)}


def test_the_pages_say_the_recorded_figures():
    assert pl.MEASURED["duplicates_found"] == 0, "the pages say 'none of the': a recall of any other count says it"
    assert page_problems(pages(), pl.MEASURED) == []


# The sentences checkpoint 2's verifier found false once CL-5 named its model in the record and listed reversed
# claims by a margin: (page, where the sentence starts, the words it must hold).
NAMED_SENTENCES = (
    ("docs/CONTRACTS.md", "# + learned_components,", ("plausibility",)),
    ("docs/CONTRACTS.md", "learned**: `learned_components`", ("plausibility",)),
    ("docs/CONTRACTS.md", "lists under `reversed`", ("margin",)),
    ("docs/INTEGRATION_REFERENCE.md", "lists under `reversed`", ("margin",)),
    ("docs/INTEGRATION_REFERENCE.html", "lists under <code>reversed</code>", ("margin",)),
    ("docs/INTEGRATION_REFERENCE.md", "5: CL-3 — `learned_components`", ("plausibility",)),
    ("docs/INTEGRATION_REFERENCE.html", "5: CL-3 — <code>learned_components</code>", ("plausibility",)),
    ("CLAUDE.md", "**The record names what learned**", ("plausibility",)),
)
# What a sentence says, read wherever it starts (delta check 1: a sentence found by its opening can keep a false
# clause beside the word it must hold) and whatever its words' case or markup (delta check 2: a phrase list passed
# "a scorer" in place of "a learned component", the phrase capitalised or with a tag inside it, and a reversed
# sentence with its margin taken out), and whatever its other words (delta check 3: a rule keyed on the planted
# words passed a reverse that "outranks", a scorer that "reorders"). With tags stripped and case folded: (a sentence
# naming this, and saying this, must say that).
SENTENCE_RULES = (
    (re.compile(r"learned_components|\blearned components?\b"),
     re.compile(r"\bdeal(?:s|t|ing)?\b|\bonly when\b"), "took part"),
    (re.compile(r"\breversed\b"), re.compile(r"\brevers(?:e|al)\b"), "margin"),
)
CLAUSE_PAGES = ("docs/CONTRACTS.md", "docs/INTEGRATION_REFERENCE.md", "docs/INTEGRATION_REFERENCE.html", "CLAUDE.md",
                "CHANGELOG.md", "docs/TALIMA_SPEC.md")
BLOCK_END = re.compile(r"</(?:tr|p|li|h[1-6]|pre|div|table|dd|dt|blockquote)\s*>", re.IGNORECASE)
TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>]*)?/?>")
BREAK = re.compile(r"\n\s*\n|(?<![Ee]\.g\.)(?<![Ii]\.e\.)(?<=[.!?])\s+|\n(?=\s*(?:\||[-*] ))")


def page_sentences(text: str) -> list:
    """A page's sentences, with tags stripped and case folded: broken at blank lines, sentence ends (not "e.g." or
    "i.e."), table rows and list items, and block-closing tags; a table row is one sentence, its cells joined, so a
    field's name stays with its description (delta check 3)."""
    plain = html.unescape(TAG.sub(" ", BLOCK_END.sub("\n\n", text)))
    return [s for s in (" ".join(part.split()).casefold() for part in BREAK.split(plain)) if s]


def clause_problems(texts: dict) -> list:
    return [f"{page}: a sentence naming {names.pattern.split('|')[0]!r} and saying {says.pattern!r} does not say "
            f"{must!r}: {sentence[:100]!r}"
            for page in CLAUSE_PAGES if page in texts for sentence in page_sentences(texts[page])
            for names, says, must in SENTENCE_RULES
            if names.search(sentence) and says.search(sentence) and must not in sentence]


ENDS = (". ", ".\n", "\n\n", "</td>", " |", "\n                       # learning")


def sentence_problems(texts: dict) -> list:
    problems = []
    for page, start, words in NAMED_SENTENCES:
        text = texts.get(page)
        if text is None:
            continue
        if start not in text:
            problems.append(f"{page}: no sentence starts {start!r}")
            continue
        i = text.index(start)
        j = min((k for k in (text.find(end, i + len(start)) for end in ENDS) if k >= 0), default=len(text))
        sentence = " ".join(text[i:j].split())
        for word in words:
            if word not in sentence:
                problems.append(f"{page}: the sentence at {start!r} does not say {word!r}: {sentence[:90]}")
    return problems



def held_pages(names) -> dict:
    """The pages this tree holds: the public snapshot holds no CLAUDE.md (run/public/build_public.py)."""
    return {page: (REPO / page).read_text(encoding="utf-8") for page in names if tracked(page)}


def without_claude_md(texts: dict) -> dict:
    return {page: text for page, text in texts.items() if page != "CLAUDE.md"}


def named_and_clause_checks(texts: dict, every: dict) -> None:
    assert sentence_problems(texts) == []
    old = {**texts, "docs/CONTRACTS.md": texts["docs/CONTRACTS.md"].replace(
        "lists under `reversed`", "lists under `reversed` the claims whose reverse scores higher than they do. X", 1)}
    assert [p for p in sentence_problems(old) if "reversed" in p], "witness: the old sentence is named"
    assert clause_problems(every) == []
    planted = {**every, "docs/CONTRACTS.md": every["docs/CONTRACTS.md"] + "\nThe reversed list holds the claims "
                                                                         "whose reverse scores higher than they do.\n"}
    found = clause_problems(planted)
    assert len(found) == 1 and found[0].startswith("docs/CONTRACTS.md: "), found


def test_the_pages_say_the_record_names_the_plausibility_model_and_reversed_lists_by_the_margin():
    named_and_clause_checks(held_pages(page for page, _s, _w in NAMED_SENTENCES), held_pages(CLAUSE_PAGES))


def test_the_page_checks_hold_in_a_tree_without_claude_md():
    """CL-5's delta check 2: the public snapshot publishes tests/ and not CLAUDE.md, and the witness planted into
    CLAUDE.md raised KeyError there. The checks run on the pages a tree holds and plant into pages every tree
    holds."""
    named_and_clause_checks(without_claude_md(held_pages(page for page, _s, _w in NAMED_SENTENCES)),
                            without_claude_md(held_pages(CLAUSE_PAGES)))


IR_LEARNED = ("`learned_components`, only when a learned component took part in the turn: `{scorer, projection}` when "
              "a scorer dealt its retrieval order;")
IR_LEARNED_HTML = ("<code>learned_components</code>, only when a learned component took part in the turn: "
                   "<code>{scorer, projection}</code> when a scorer dealt its retrieval order;")
MARGIN = "lists under `reversed` the claims whose reverse scores higher by more than the training margin"


def test_witness_a_sentence_is_read_for_what_it_says_not_for_a_phrase():
    """CL-5's delta check 2: R1's own row with "a scorer" in place of "a learned component" passed, and so did the
    phrase capitalised or with a tag inside it, and CONTRACTS.md's and CLAUDE.md's reversed sentences with the
    margin taken out. With tags stripped and case folded, a sentence naming `learned_components` and a deal must say
    "took part", and one naming `reversed` and the reverse's score must say "margin"."""
    every = held_pages(CLAUSE_PAGES)
    plants = [("docs/INTEGRATION_REFERENCE.md", IR_LEARNED,
               "`learned_components` `{scorer, projection}`, only when a scorer dealt the turn's retrieval order;"),
              ("docs/INTEGRATION_REFERENCE.html", IR_LEARNED_HTML,
               "<code>learned_components</code> <code>{scorer, projection}</code>, Only When <em>A Learned "
               "Component</em> Dealt The Turn's Retrieval Order;"),
              ("docs/CONTRACTS.md", MARGIN, "lists under `reversed` the claims whose reverse scores higher")]
    if "CLAUDE.md" in every:
        plants.append(("CLAUDE.md", MARGIN, "lists under `reversed` the claims whose reverse scores higher"))
    assert clause_problems(every) == []
    for page, was, planted in plants:
        assert every[page].count(was) == 1, (page, was)
        found = clause_problems({**every, page: every[page].replace(was, planted, 1)})
        assert len(found) == 1 and found[0].startswith(f"{page}: "), (page, found)
    # R3's mutants: the rule reads the class, not the planted words: a learned component by its plain name, a deal
    # in another tense, a reverse that outscores; and a sentence that does say "took part" through markup passes.
    for sentence in ("The record's field is set only when a learned component deals the order.",
                     "The review lists under `reversed` the claims whose reverse outscores them."):
        found = clause_problems({**every, "docs/CONTRACTS.md": every["docs/CONTRACTS.md"] + "\n\n" + sentence + "\n"})
        assert len(found) == 1 and found[0].startswith("docs/CONTRACTS.md: "), (sentence, found)
    marked = every["docs/INTEGRATION_REFERENCE.html"].replace(
        "only when a learned component took part in the turn", "only when a learned component took&nbsp;<em>part</em> "
                                                               "in the turn", 1)
    assert marked != every["docs/INTEGRATION_REFERENCE.html"]
    assert clause_problems({**every, "docs/INTEGRATION_REFERENCE.html": marked}) == []


TALIMA_ROW = ("A learned component took part in the answer: the scorer that dealt the order of what was retrieved (its "
              "version and, when it has one, its projection's), the plausibility model that scored the claims "
              "extracted from it (its version), or both")


def test_witness_a_table_row_and_a_sentence_with_an_abbreviation_are_each_read_whole():
    """CL-5's delta check 3: the rule broke a table row at its cells and a sentence after "e.g.", so a field's name
    was cut off from its description. TALIMA_SPEC's row with the scorer's clause alone, a `reversed` row and a
    sentence with "e.g." in it all passed, and R2's check named all three. A row is one sentence; "e.g." and "i.e."
    end none."""
    every = held_pages(CLAUSE_PAGES)
    assert every["docs/TALIMA_SPEC.md"].count(TALIMA_ROW) == 1
    for page, planted in (
            ("docs/TALIMA_SPEC.md", every["docs/TALIMA_SPEC.md"].replace(TALIMA_ROW, (
                "The scorer that dealt the order of what was retrieved for the answer: its version and, when it has "
                "one, its projection's"), 1)),
            ("docs/CONTRACTS.md", every["docs/CONTRACTS.md"] + "\n\n| `reversed` | array | The claims whose reverse "
                                                               "scores higher than they do |\n"),
            ("docs/CONTRACTS.md", every["docs/CONTRACTS.md"] + "\n\nThe read lists under `reversed` (e.g. a claim and "
                                                               "its flip) the claims whose reverse scores higher than "
                                                               "they do.\n")):
        found = clause_problems({**every, page: planted})
        assert len(found) == 1 and found[0].startswith(f"{page}: "), (page, found)


def test_witness_the_rule_reads_any_mention_of_the_reverse_and_any_only_when():
    """CL-5's delta check 3: the rule fired on the planted words, so a false sentence in other words passed: the
    claims that score lower than their reverse, a reversal that outranks, and a scorer that reorders. A sentence naming
    `reversed` that mentions the reverse at all must say the margin; one naming `learned_components` that says "only
    when" must say "took part"."""
    every = held_pages(CLAUSE_PAGES)
    for sentence in ("The read lists under `reversed` the claims that score lower than their reverse.",
                     "Under `reversed`: every claim its reversal outranks.",
                     "`learned_components` is set only when an installed scorer reorders the turn's retrieval."):
        found = clause_problems({**every, "docs/CONTRACTS.md": every["docs/CONTRACTS.md"] + "\n\n" + sentence + "\n"})
        assert len(found) == 1 and found[0].startswith("docs/CONTRACTS.md: "), (sentence, found)


def test_a_page_is_read_as_its_sentences_with_tags_stripped_entities_read_and_case_folded():
    """R3's mutants and CL-5's delta check 3: what the page rule reads, on a small page. A block-closing tag, a table
    row, a list item, a sentence end and a blank line each end a sentence; a table cell does not, nor "e.g." or "i.e.";
    tags are stripped, entities read and case folded."""
    page = ("<table><tr><td>One <em>Took</em>&nbsp;part</td><td>two dealt</td></tr></table>\n"
            "| three | four |\n- five. Six\n- seven\n\neight\nnine, e.g. ten. I.e. eleven")
    assert page_sentences(page) == ["one took part two dealt", "| three | four |", "- five.", "six", "- seven",
                                    "eight nine, e.g. ten.", "i.e. eleven"]


def test_witness_a_page_with_another_figure_or_without_its_paragraph_is_named():
    texts = pages()
    other = {**texts, "docs/CONTRACTS.md": texts["docs/CONTRACTS.md"].replace("+0.6266", "+0.6662")}
    assert page_problems(other, pl.MEASURED) == ["docs/CONTRACTS.md: the difference (+0.6266) is not in its paragraph"]
    held = [page for page in ("docs/CONTRACTS.md", "CLAUDE.md") if page in texts]   # no CLAUDE.md in the public tree
    assert held[0] == "docs/CONTRACTS.md", "non-vacuity: a page every tree holds"
    for page in held:
        rosier = {**texts, page: texts[page].replace("none of the 189", "most of the 189")}
        assert page_problems(rosier, pl.MEASURED) == [f"{page}: the duplicates' recall (none of the 189) is not in its "
                                                      "paragraph"]
    gone = {**texts, "CHANGELOG.md": texts["CHANGELOG.md"].replace(PAGES[2][1], "- **A report.**")}
    assert page_problems(gone, pl.MEASURED) == [f"CHANGELOG.md: no paragraph headed {PAGES[2][1]!r}"]


def test_claude_md_is_read_only_where_git_tracks_it(tmp_path, monkeypatch):
    """v1.2.0's verifier (must-fix 6) and its first delta check (M4): whether CLAUDE.md is read was decided by a file
    of that name lying in the tree, so a public checkout holding a contributor's own untracked CLAUDE.md failed these
    tests. Git decides, and git is asked: a temporary index without CLAUDE.md, the file left on disk."""
    import os
    from tests import _proc
    if not (REPO / "CLAUDE.md").is_file() or not tracked("CLAUDE.md"):
        pytest.skip("this tree neither holds nor tracks a CLAUDE.md to hide from git")
    index = tmp_path / "index"
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    for argv in (["git", "read-tree", "HEAD"], ["git", "rm", "--cached", "-q", "CLAUDE.md"]):
        done = _proc.run(argv, cwd=REPO, env=env, timeout=60, capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
        assert done.returncode == 0, (argv, done.stderr)
    monkeypatch.setenv("GIT_INDEX_FILE", str(index))
    assert not tracked("CLAUDE.md") and tracked("docs/CONTRACTS.md"), "git, asked, no longer tracks CLAUDE.md"
    for held in (pages(), held_pages(("docs/CONTRACTS.md", "CLAUDE.md"))):
        assert "CLAUDE.md" not in held and "docs/CONTRACTS.md" in held, sorted(held)
