"""CM-2 (run/specs/CM-2.md, D6) in a real browser: a question that everything was withheld from does not look like an empty memory.

WHAT IS HELD
    F1  An empty memory is told as it was, on Ask, on the record's page and in the list.
    F2  Where only the instance's own answers matched, all three say that nothing stated did, and how many were left out.
    F3  Associations at 0.00 are said to be that, and one of a thing is one.
    F4  Under a floor, where something stated may be among what was left out, no page says that nothing stated matched.
    F5  A record from before 1.5.0 counted what its search had kept: at least so many, and not that nothing stated matched.
    F6  An answer that had sources says under them how many more were left out; one that nothing was left out of says nothing.
    F7  Where this instance holds a claim marked above the level a count goes up to, each page says that it is not told of, and up to which
        level: also where the record has come to stand above that level since. What an earlier release counted over every level is told by
        no page below one.
SKIPPED, by name, where Playwright is not installed, as tests/test_ui1_screens.py is.
"""
from __future__ import annotations

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="no Playwright: these screens are the gate's browser check")

from backend.classification import SourceMarks                                                       # noqa: E402
from backend.kb.granularity import Granularity                                                       # noqa: E402
from tests.test_ui1_screens import browser, console                                                  # noqa: E402,F401
from tests.test_ui1_traces import write                                                              # noqa: E402

ASKED = "what is a kestrel?"
STATED_NONE = "Nothing you or an outside source stated matched."
EMPTY = ("No source in memory was found for it.", "No source was found in memory for this question.", "No source found in memory")


def remember(console, n: int, source: str = "extraction", relation: str = "has_part", weight: float = 0.6, word: str = "part",      # noqa: F811
             level: "str | None" = None) -> None:
    for i in range(n):
        console.services.store.add(subject="kestrel", relation=relation, object=f"{word} {i:02d}", weight=weight, tier=2,
                                   granularity=Granularity.TOPIC, source=source,
                                   marks=SourceMarks(classification=level, route="test") if level else None)


def on_ask(console) -> str:                                                                          # noqa: F811
    page = console.visit("/")
    page.get_by_label("Your question").fill(ASKED)
    page.get_by_role("button", name="Ask", exact=True).click()
    sync_api.expect(page.locator(".rests")).to_contain_text(".")               # its record has been read
    return " ".join(page.locator(".rests").inner_text().split())


def on_traces(console, lid: str) -> str:                                                             # noqa: F811
    page = console.visit(f"/trace?id={lid}")
    sync_api.expect(page.locator(".record .badge").first).to_be_visible()
    return " ".join(page.locator(".record").inner_text().split())


def in_the_list(console) -> str:                                                                     # noqa: F811
    page = console.visit("/trace")
    sync_api.expect(page.locator("main ul li").first).to_be_visible()
    return " ".join(page.locator("main ul").first.inner_text().split())


def everywhere(console) -> tuple:                                                                    # noqa: F811
    said = on_ask(console)
    return said, on_traces(console, newest(console)), in_the_list(console)


def newest(console) -> str:                                                                          # noqa: F811
    return console.services.lineage.recent(limit=1)[0].lineage_id


def test_f1_an_empty_memory_is_told_as_it_was(console):                                              # noqa: F811
    ask, traces, listed = everywhere(console)
    assert EMPTY[0] in ask and EMPTY[1] in traces and EMPTY[2] in traces and "No source from memory" in listed
    assert "left out" not in ask + traces + listed


def test_f2_a_memory_of_its_own_answers_alone(console):                                              # noqa: F811
    remember(console, 14)
    ask, traces, listed = everywhere(console)
    said = f"{STATED_NONE} 14 unconfirmed statements from earlier answers were left out."
    assert said in ask and said in traces and "What memory held on it was left out" in traces, (ask, traces)
    assert "14 matches in memory left out" in listed, listed
    assert not [words for words in EMPTY if words in ask + traces]


def test_f2_the_list_can_be_narrowed_to_them(console):                                               # noqa: F811
    console.ask("what is an osprey?")
    remember(console, 2)
    console.ask(ASKED)
    page = console.visit("/trace")
    cards = page.locator("main ul").first
    sync_api.expect(cards).to_contain_text("what is an osprey?")
    page.get_by_role("button", name="Memory left out").click()
    sync_api.expect(cards).not_to_contain_text("what is an osprey?")
    assert ASKED in cards.inner_text()


def test_f3_associations_at_nothing_and_one_of_a_thing(console):                                     # noqa: F811
    remember(console, 1)
    remember(console, 3, source="hippocampus_consolidation", relation="co_activated", weight=0.001, word="thing")
    ask, traces, _ = everywhere(console)
    said = f"{STATED_NONE} 1 unconfirmed statement from an earlier answer and 3 associations worth 0.00 were left out."
    assert said in ask and said in traces, ask


def test_f3_one_alone_was(console):                                                                  # noqa: F811
    remember(console, 1)
    assert f"{STATED_NONE} 1 unconfirmed statement from an earlier answer was left out." in on_ask(console)


def test_f4_under_a_floor_it_is_not_said_that_nothing_stated_matched(console, monkeypatch):          # noqa: F811
    monkeypatch.setenv("NEXUS_INJECTION_MIN_WEIGHT", "0.5")
    remember(console, 2)
    remember(console, 1, source="wikidata", relation="is_a", weight=0.2, word="small falcon")
    ask, traces, _ = everywhere(console)
    said = "Nothing that matched was given. 2 unconfirmed statements from earlier answers and 1 row under the floor of 0.5 were left out."
    assert said in ask and said in traces and STATED_NONE not in ask + traces, ask


def test_f5_a_record_of_an_earlier_release_says_at_least(console):                                   # noqa: F811
    lid = write(console, question=ASKED, claims=[], context={"render": "ba.4-narrow-src", "hash": "0" * 64, "activation": [],
                                                             "self_extraction": "omit", "withheld": {"under_floor": 0, "unconfirmed": 80}}).lineage_id
    traces = on_traces(console, lid)
    assert "Nothing that matched was given. At least 80 unconfirmed statements from earlier answers were left out." in traces, traces
    assert STATED_NONE not in traces
    page = console.page
    assert "At least 80 matches in memory left out" in " ".join(page.locator(".stands-out").inner_text().split())
    assert "At least 80 matches in memory left out" in in_the_list(console)


UNTOLD = "Whether a claim that carries a classification was left out is not told here."


def test_f7_what_a_higher_level_holds_is_not_counted_and_that_is_said(console):                      # noqa: F811
    remember(console, 3, word="higher", level="SECRET")
    ask, traces, listed = everywhere(console)
    assert f"{EMPTY[0]} {UNTOLD}" in ask and f"{EMPTY[1]} {UNTOLD}" in traces, (ask, traces)
    assert "were left out" not in ask + traces and "in memory left out" not in traces + listed and "What memory held on it" not in traces
    remember(console, 2)
    ask, traces, listed = everywhere(console)
    said = f"{STATED_NONE} 2 unconfirmed statements from earlier answers were left out. {UNTOLD}"
    assert said in ask and said in traces and "2 matches in memory left out" in listed, (ask, traces)
    console.services.store.add(subject="kestrel", relation="is_a", object="small falcon", weight=0.8, tier=1, granularity=Granularity.TOPIC,
                               source="human_assertion")
    lid = console.ask(ASKED)
    console.services.store.add(subject="kestrel", relation="is_a", object="small falcon", weight=0.8, tier=1, granularity=Granularity.TOPIC,
                               source="human_assertion", marks=SourceMarks(classification="SECRET", route="test"))
    assert console.record(lid)["marking_in_force"] == "SECRET", "its source was marked since, and nothing is above it now"
    assert f"2 unconfirmed statements from earlier answers were left out. {UNTOLD}" in on_traces(console, lid)


def test_f7_where_nothing_was_counted_beside_a_source_it_is_said_too(console):                       # noqa: F811
    """One stated source, and three claims of a higher level left out: a count of none is no word that none was."""
    remember(console, 1, source="human_assertion", relation="is_a", weight=0.8, word="small falcon")
    without = on_traces(console, console.ask(ASKED))
    remember(console, 3, word="higher", level="SECRET")
    traces = on_traces(console, console.ask(ASKED))
    assert "left out" not in without and "small falcon" in traces and UNTOLD in traces and "were left out" not in traces, traces


def test_f7_what_an_earlier_release_counted_over_every_level_is_not_told_below_one(console):         # noqa: F811
    remember(console, 3, word="higher", level="SECRET")
    lid = write(console, question=ASKED, claims=[], context={"render": "ba.4-narrow-src", "hash": "0" * 64, "activation": [],
                                                             "self_extraction": "omit", "withheld": {"under_floor": 0, "unconfirmed": 3}}).lineage_id
    traces, listed = on_traces(console, lid), in_the_list(console)
    assert f"{EMPTY[1]} Its count of what was left out is over every level, and is not told here." in traces, traces
    assert "At least" not in traces + listed and "in memory left out" not in traces + listed


def test_f6_an_answer_with_sources_says_how_many_more_were_left_out(console):                        # noqa: F811
    remember(console, 1, source="wikidata", relation="is_a", weight=0.8, word="small falcon")
    without = on_traces(console, console.ask(ASKED))
    remember(console, 14)
    console.apart()
    traces = on_traces(console, console.ask(ASKED))
    assert "left out" not in without and "small falcon" in without
    assert "14 unconfirmed statements from earlier answers were left out." in traces and STATED_NONE not in traces and "small falcon" in traces
