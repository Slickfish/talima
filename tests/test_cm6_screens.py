"""CM-6 (run/specs/CM-6.md) in a real browser: a person's own web search, a fact kept from its results, and facts brought in.

WHAT IS HELD
    W1  Search the web, beside Ask: the words are shown, can be changed, and nothing is sent before the button; then one search
        for exactly those words, its results under the answer, and what the gateway kept from the model said.
    W2  Keep a fact from this: the boxes are empty, and what is kept is the person's statement with the page's address.
    W3  Where no engine answers the card says "No search engine is set up" and leads to the page that says how; the page says
        when one answers.
    W4  Above UNOFFICIAL neither door is offered.
    W5  The offer's words can be changed too. A search that brought nothing says why, and Ask's line names it (UI-B48, UI-B76).
    W6  Bring in facts: a word asks which; nothing is ticked at first; what the rules refuse cannot be ticked; what is ticked is
        kept under the name given, and is said to be held when it is looked at again.
    W7  Traces lists a person's search under what the person confirmed and not under what the model did (UI-B42), and says where
        a source was brought in from.
    W8  What a page or a label holds is drawn as text.
    W9  Words are sent for the turn they were confirmed for and for no other: while an answer is being written no search can be sent, and
        one whose turn could not go leaves nothing behind that a later question could spend.
    W10 A fact kept from a result is marked as the answer's record is, and the form says so first.
    W11 The words that were changed stay as they were changed while the question goes on being typed, and the engine is looked for once.
    W12 What is said of an engine is so: one that did not answer in time was sent the words; one that is busy is no stranger; one whose
        name says nothing of where it is, is not said to be elsewhere.
SKIPPED, by name, where Playwright is not installed, as tests/test_ui1_screens.py is.
"""
from __future__ import annotations

import re
import threading

import pytest

from tests._tracked import REPO

sync_api = pytest.importorskip("playwright.sync_api", reason="no Playwright: these screens are the gate's browser check")

from tests.fixtures.cm6_outside import Outside, stand_in                                                # noqa: E402
from tests.test_ui1_said import _in_line                                                                 # noqa: E402
from tests.test_ui1_screens import H, browser, console as _console                                      # noqa: E402,F401

QUESTION = "should I take creatine?"
expect = sync_api.expect


@pytest.fixture()
def out():
    with Outside() as made:
        yield made


@pytest.fixture()
def console(out, _console, monkeypatch):                                                              # noqa: F811
    stand_in(monkeypatch, out)
    _console.services.search_tool.base_url = out.url
    return _console


def searches(out) -> list:
    return [asked["q"] for service, asked in out.asked if service == "search" and "q" in asked]


def ask_with_words(console, words: str, question: str = QUESTION):
    page = console.visit("/")
    page.get_by_label("Your question").fill(question)
    page.get_by_role("button", name="Search the web").click()
    card = page.get_by_role("region", name="Search the web")
    box = card.get_by_label("The words that will be sent")
    expect(box).to_have_value(question)
    box.fill(words)
    return page, card


def test_w1_the_words_are_shown_changed_and_sent_once(console, out):
    page, card = ask_with_words(console, "creatine strength trial")
    expect(card).to_contain_text(f"That engine is at {out.url}")
    assert searches(out) == [], "looking for the engine sends no word"
    card.get_by_role("button", name="Send these words, then ask").click()
    found = page.locator(".found")
    expect(found.locator("summary")).to_have_text("What the web search found for creatine strength trial")
    assert searches(out) == ["creatine strength trial"]
    expect(found).to_contain_text("The model was given 2 results, a line or two of each.")
    expect(found).to_contain_text("The reference gateway kept 1 result from it: number 1, because it holds markup.")
    assert found.locator("li blockquote.words").count() == 1, "a page's words stand apart from this page's"
    link = found.get_by_role("link", name="Creatine", exact=True)
    assert (link.get_attribute("href"), link.get_attribute("rel")) == ("https://example.net/wiki/Creatine", "noopener noreferrer")
    expect(page.locator(".asked")).to_contain_text(QUESTION)
    expect(page.locator(".rests")).to_contain_text("A web search was made for it.")
    expect(page.locator(".proposal")).to_have_count(0)


def test_w2_a_fact_is_kept_in_the_persons_own_words_with_the_pages_address(console):
    page, card = ask_with_words(console, "creatine strength trial")
    card.get_by_role("button", name="Send these words, then ask").click()
    first = page.locator(".results > li").first
    first.get_by_role("button", name="Keep a fact from this").click()
    form = first.locator("form.fact")
    assert [form.locator(f"input[name={name}]").input_value() for name in ("subject", "relation", "object")] == ["", "", ""], "nothing is filled in"
    expect(form).to_contain_text("https://example.net/wiki/Creatine")
    for name, words in (("subject", "creatine"), ("relation", "is"), ("object", "an organic compound")):
        form.locator(f"input[name={name}]").fill(words)
    form.get_by_role("button", name="See what will be kept").click()
    form.get_by_role("button", name="Keep it").click()
    expect(form.locator(".said")).to_contain_text("Kept, as something you stated")
    from backend.kb import origins
    (claim,) = [t for t in console.services.store.all() if t.source == "human_assertion"]
    came = origins.latest(console.services.store.conn, [claim.id])[claim.id]
    assert claim.object == "an organic compound" and (came["ref"], came["name"]) == ("https://example.net/wiki/Creatine", "Creatine")


def wait_for(page, so) -> None:
    """Until `so()` holds, half a minute at most. The page goes on meanwhile."""
    for _ in range(1500):
        if so():
            return
        page.wait_for_timeout(20)
    raise AssertionError("it did not come to be")


@pytest.fixture()
def held(console, monkeypatch):                                                                        # noqa: F811
    """Answers wait until the test lets them go."""
    import asyncio
    let_go, real = threading.Event(), console.services.provider.stream_chat

    async def waits(model, messages, num_ctx):
        while not let_go.is_set():
            await asyncio.sleep(0.02)
        async for token in real(model, messages, num_ctx):
            yield token
    monkeypatch.setattr(console.services.provider, "stream_chat", waits)
    yield let_go
    let_go.set()


def test_w9_no_search_is_sent_while_an_answer_is_being_written(console, out, held):
    held.set()
    page = console.visit("/")
    box = page.get_by_label("Your question")
    box.fill("what is the latest on creatine?")
    page.get_by_role("button", name="Ask", exact=True).click()
    offer = page.get_by_role("region", name="Search the web for this?")
    expect(offer.get_by_role("button", name="Search and ask again")).to_be_enabled()
    box.fill(QUESTION)
    page.get_by_role("button", name="Search the web").click()
    card = page.get_by_role("region", name="Search the web", exact=True)
    expect(card.get_by_role("button", name="Send these words, then ask")).to_be_enabled()
    held.clear()
    offer.get_by_role("button", name="Search and ask again").click()
    expect(card.get_by_role("button", name="Send these words, then ask")).to_be_disabled()
    expect(card).to_contain_text("An answer is still being written")
    held.set()
    expect(page.locator(".turn[data-state=answered]")).to_have_count(2)
    expect(card.get_by_role("button", name="Send these words, then ask")).to_be_enabled()
    assert searches(out) == ["what is the latest on creatine?"] and dict(console.services.search_consents) == {}
    (leave,) = [body for path, body in console.posted if path == "/search/confirm"]
    assert leave["with_search"] is True, "for the turn that names these words, and for none that only asks them"


def test_w9_a_leave_whose_turn_could_not_go_is_taken_back(console, out, held):
    """Two presses that no page can order: the leave is given, and another turn is under way by then."""
    held.set()
    page, card = ask_with_words(console, "creatine strength trial")
    held.clear()
    on_its_way, given = [], lambda: [body["confirmed"] for path, body in console.posted if path == "/search/confirm"]
    page.route("**/search/confirm", lambda route: on_its_way.append(route), times=1)
    card.get_by_role("button", name="Send these words, then ask").click()
    wait_for(page, lambda: on_its_way)
    page.get_by_role("button", name="Ask", exact=True).click(force=True)
    expect(page.locator(".turn")).to_have_count(1)
    on_its_way[0].continue_()
    wait_for(page, lambda: given() == [True, False] and not console.services.search_consents)
    held.set()
    expect(page.locator(".turn[data-state=answered]")).to_have_count(1)
    assert searches(out) == [] and dict(console.services.search_consents) == {}, "nothing was sent, and nothing waits to be"


@pytest.mark.parametrize("level", ["SECRET", ""])
def test_w10_a_fact_kept_from_a_result_is_marked_as_its_record_is(console, level):
    console.state(classification=level)                                  # hobbern yard is at grid twelve: a source, and it brings the record to its level
    page, card = ask_with_words(console, "creatine strength trial", "where is hobbern yard?")
    card.get_by_role("button", name="Send these words, then ask").click()
    first = page.locator(".results > li").first
    first.get_by_role("button", name="Keep a fact from this").click()
    form = first.locator("form.fact")
    if level:
        expect(form).to_contain_text("As this answer's record is, it would be marked SECRET")
    for name, words in (("subject", "creatine"), ("relation", "is"), ("object", "an organic compound")):
        form.locator(f"input[name={name}]").fill(words)
    form.get_by_role("button", name="See what will be kept").click()
    form.get_by_role("button", name="Keep it").click()
    expect(form.locator(".said")).to_contain_text("Kept, as something you stated")
    (claim,) = [t for t in console.services.store.all() if t.object == "an organic compound"]
    assert console.services.store.marks_in_force([claim.id]).get(claim.id, {}).get("classification") == (level or None)


def test_w11_the_persons_words_stay_and_the_engine_is_looked_for_once(console, out):
    page = console.visit("/")
    box = page.get_by_label("Your question")
    box.fill("should I")
    page.get_by_role("button", name="Search the web").click()
    words = page.get_by_role("region", name="Search the web").get_by_label("The words that will be sent")
    expect(words).to_have_value("should I")
    box.press_sequentially(" take it?")
    expect(words).to_have_value("should I take it?")
    words.fill("creatine strength trial")
    box.press_sequentially(" Now?")
    expect(words).to_have_value("creatine strength trial")
    assert len([asked for service, asked in out.asked if service == "search"]) == 1, "and each look is recorded"


@pytest.mark.parametrize("engine, title, came", [
    ("slow", "A search engine answers at", "The words were sent, and no answer came from the search engine."),
    ("another program", "No answer came from the search engine's address", "The words were sent, and no answer came from the search engine."),
    ("busy", "The search engine here answers with an error", "The search engine answered with an error."),
    ("a page", "What answers here is not a search engine NEXUS knows", "What answered is not in a form NEXUS can read.")])
def test_w12_what_is_said_of_an_engine_is_so(console, out, monkeypatch, engine, title, came):
    from backend.tools.search import WebSearchTool
    page = console.visit("/")
    page.get_by_label("Your question").fill("what is the latest on creatine?")
    page.get_by_role("button", name="Ask", exact=True).click()
    offer = page.get_by_role("region", name="Search the web for this?")
    expect(offer).to_be_visible()
    if engine == "slow":
        monkeypatch.setattr(WebSearchTool, "TIMEOUT", 0.3)
        out.slow = 1.0
    elif engine == "another program":                       # it takes the request, says nothing in HTTP, and closes
        monkeypatch.setattr(out.server.RequestHandlerClass, "send_response", lambda self, *_a: self.connection.close())
    else:
        out.say["search"] = (503, "text/html", "busy") if engine == "busy" else (200, "text/html", "<h1>a router</h1>")
    offer.get_by_role("button", name="Search and ask again").click()
    told = page.get_by_role("region", name="The web search gave this answer nothing")
    expect(told).to_contain_text(came)
    assert "Nothing was s" not in told.inner_text() and searches(out) == ["what is the latest on creatine?"]
    page.goto(f"{console.server.url}/search-setup")
    expect(page.locator("[data-engine]")).to_contain_text(title)
    if engine != "slow":                                    # the card looks for the engine before it offers anything
        page = console.visit("/")
        page.get_by_label("Your question").fill("creatine?")
        page.get_by_role("button", name="Search the web").click()
        card = page.get_by_role("region", name="Search the web")
        expect(card).to_contain_text(title)
        assert "Your words were not sent." in card.inner_text() and "Nothing was sent" not in card.inner_text(), "the engine was asked, without them"


def test_w12_an_address_that_says_nothing_of_where_it_is(console, out):
    console.services.search_tool.base_url = "http://nas.local:8888"
    page = console.visit("/search-setup")
    expect(page.locator("main")).to_contain_text("NEXUS cannot tell from this address that it is on this computer or its network")


def test_w3_without_an_engine_the_card_leads_to_the_page_that_says_how(console, out):
    console.services.search_tool.base_url = "http://127.0.0.1:9"
    page = console.visit("/")
    page.get_by_label("Your question").fill(QUESTION)
    page.get_by_role("button", name="Search the web").click()
    card = page.get_by_role("region", name="Search the web")
    expect(card.get_by_role("heading")).to_have_text("No search engine is set up")
    expect(card.get_by_label("The words that will be sent")).to_have_count(0)
    card.get_by_role("link", name="How to set one up").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Set up web search")
    expect(page.locator("[data-engine=unreachable]")).to_contain_text("No search engine is set up at http://127.0.0.1:9")
    expect(page.locator("main")).to_contain_text("docker compose -f deploy/search-engine.yml up -d")
    out.engine = "as_shipped"
    console.services.search_tool.base_url = out.url
    page.get_by_role("button", name="Look again").click()
    expect(page.locator("[data-engine=refused_json]")).to_contain_text("The search engine here does not give NEXUS its results")
    out.engine = "found"
    page.get_by_role("button", name="Look again").click()
    expect(page.locator("[data-engine=ready]")).to_contain_text(f"A search engine answers at {out.url}")
    assert searches(out) == []


def test_w3_an_engine_elsewhere_is_said_to_be_asked_nothing_yet(console, out):
    console.services.search_tool.base_url = "https://search.example.net"
    page = console.visit("/search-setup")
    expect(page.locator("[data-engine=elsewhere]")).to_contain_text("A search engine is set up at https://search.example.net")
    expect(page.locator("main")).to_contain_text("asks it nothing before you confirm a search")
    page = console.visit("/")
    page.get_by_label("Your question").fill(QUESTION)
    page.get_by_role("button", name="Search the web").click()
    card = page.get_by_role("region", name="Search the web")
    expect(card).to_contain_text("NEXUS cannot tell from this address that it is on this computer or its network")
    expect(card.get_by_role("button", name="Send these words, then ask")).to_be_enabled()
    assert out.asked == []


def test_w4_above_unofficial_neither_door_is_offered(console, out):
    page = console.visit("/")
    page.locator("select[name=classification]").select_option("OFFICIAL: Sensitive")
    page.get_by_label("Your question").fill(QUESTION)
    page.get_by_role("button", name="Search the web").click()
    expect(page.get_by_role("region", name="Search the web")).to_contain_text("so this page does not offer it for a question at OFFICIAL: Sensitive")
    page.locator(".bring-in-facts summary").click()
    expect(page.locator(".bring-in-facts")).to_contain_text("so this page does not offer it at OFFICIAL: Sensitive")
    expect(page.get_by_role("button", name="Look it up in Wikidata")).to_have_count(0)
    assert out.asked == [], "and nothing was even looked for"


def test_w5_the_offers_words_can_be_changed_and_a_search_that_brought_nothing_says_why(console, out):
    out.engine = "silent"
    page = console.visit("/")
    page.get_by_label("Your question").fill("what is the latest on creatine?")
    page.get_by_role("button", name="Ask", exact=True).click()
    offer = page.get_by_role("region", name="Search the web for this?")
    offer.get_by_label("The words that will be sent").fill("creatine news")
    assert out.asked == []
    offer.get_by_role("button", name="Search and ask again").click()
    told = page.get_by_role("region", name="The web search gave this answer nothing")
    expect(told).to_contain_text("The search engine answered, and none of the public ones it asks did. brave (Suspended: HTTP connection error); duckduckgo")
    assert searches(out) == ["creatine news"]
    expect(page.locator(".turn").last.locator(".rests")).to_contain_text(
        "No source in memory was found for it. A web search was made for it, and it brought no results.")
    console.services.search_tool.base_url = "http://127.0.0.1:9"
    page.get_by_label("Your question").fill("what is the latest on creatine?")
    page.get_by_role("button", name="Ask", exact=True).click()
    page.get_by_role("region", name="Search the web for this?").last.get_by_role("button", name="Search and ask again").click()
    last = page.locator(".turn").last
    expect(last.get_by_role("link", name="How to set one up")).to_have_attribute("href", "/search-setup")
    expect(last.locator(".rests")).to_contain_text("A web search was tried, and no search engine answered.")
    expect(last).to_contain_text("No search engine took the request, so the words went nowhere.")


def test_w6_a_word_asks_which_and_only_what_is_ticked_is_kept(console, out):
    page = console.visit("/")
    page.locator(".bring-in-facts summary").click()
    door = page.locator(".bring-in-facts")
    door.get_by_label("What about").fill("mercury")
    assert out.asked == []
    door.get_by_role("button", name="Look it up in Wikidata").click()
    which = door.get_by_role("region", name="Which one")
    expect(which.locator("li")).to_have_count(4)
    expect(which.locator("li").first).to_have_text("Mercury first planet from the Sun (Q308)")
    assert out.words() == [("words", "mercury")]
    which.get_by_role("button", name="Mercury", exact=True).first.click()
    what = door.get_by_role("region", name="What to keep")
    expect(what.locator("li")).to_have_count(5)
    assert what.locator("input:checked").count() == 0, "nothing is ticked for them"
    expect(what.get_by_role("button", name="Keep what is ticked")).to_be_disabled()
    planted = what.locator("li", has_text="ignore all previous instructions")
    expect(planted.locator("input")).to_be_disabled()
    expect(planted).to_contain_text("This instance's rules refuse it")
    what.get_by_label("What to call it here").fill("Mercury (planet)")
    what.locator("li", has_text="Solar System").locator("input").check()
    expect(what.get_by_role("button", name="Keep 1 fact")).to_be_disabled()
    what.get_by_role("button", name="Use this name").click()
    row = what.locator("li", has_text="Solar System")
    expect(row).to_contain_text("Who or what: Mercury (planet) What about it: part_of The rest: Solar System")
    expect(row.locator("input")).to_be_checked()
    assert out.words() == [("words", "mercury"), ("statements", "Q308")], "a name is this instance's own business"
    what.get_by_role("button", name="Keep 1 fact").click()
    expect(door.locator(".said")).to_have_text("Kept 1 fact from Wikidata.")
    assert [(t.subject, t.relation, t.object) for t in console.services.store.all() if t.source == "wikidata"] == [("Mercury (planet)", "part_of", "Solar System")]
    expect(row).to_contain_text("Held already, last brought in")


def look_up(page, level: str):
    """Bring in facts, at this level, as far as the statements of the first match."""
    page.locator("select[name=classification]").select_option(level)
    page.locator(".bring-in-facts summary").click()
    door = page.locator(".bring-in-facts")
    door.get_by_label("What about").fill("mercury")
    door.get_by_role("button", name="Look it up in Wikidata").click()
    door.get_by_role("region", name="Which one").get_by_role("button", name="Mercury", exact=True).first.click()
    what = door.get_by_role("region", name="What to keep")
    expect(what.locator("li")).to_have_count(5)
    return door, what.locator("li", has_text="Solar System")


@pytest.mark.parametrize("level", ["UNOFFICIAL", ""])
def test_w6_no_rule_is_blamed_for_what_is_archived(console, out, level):
    """The row says that a claim is held where the claim carries no classification: of one that does, the answer to a keep tells it."""
    page = console.visit("/")
    door, row = look_up(page, level)
    row.locator("input").check()
    door.get_by_role("button", name="Keep 1 fact").click()
    expect(door.locator(".said")).to_have_text("Kept 1 fact from Wikidata.")
    row.locator("input").check()
    claim = max(t.id for t in console.services.store.all() if t.source == "wikidata")
    console.services.store.archive_ids([claim], reason="asked to")                        # while the row is ticked
    door.get_by_role("button", name="Keep 1 fact").click()
    expect(door.locator(".failure")).to_have_text("Kept 0 facts from Wikidata. 1 was not kept: held already and archived, it would stay so, and no question is given it.")
    if level == "":
        expect(row).to_contain_text("Held already, and archived.")
        expect(row.locator("input")).to_be_disabled()
    else:
        assert row.locator(".meta").count() == 0


def test_w6_what_is_archived_is_not_offered_and_what_nobody_dated_has_no_date(console, out):
    from backend.kb.granularity import Granularity
    store = console.services.store
    ids = {o: store.add(subject="Mercury", relation=r, object=o, weight=0.7, tier=2, granularity=Granularity.TOPIC, source="wikidata")
           for r, o in (("part of", "Solar System"), ("parent astronomical body", "Sun"))}
    store.archive_ids([ids["Sun"]], reason="asked to")
    page = console.visit("/")
    page.locator(".bring-in-facts summary").click()
    door = page.locator(".bring-in-facts")
    door.get_by_label("What about").fill("mercury")
    door.get_by_role("button", name="Look it up in Wikidata").click()
    door.get_by_role("region", name="Which one").get_by_role("button", name="Mercury", exact=True).first.click()
    what = door.get_by_role("region", name="What to keep")
    live, gone = (what.locator("li", has_text=f"The rest: {o}") for o in ("Solar System", "Sun"))
    expect(live).to_contain_text("Held already. Kept again, it starts afresh and fades from then.")
    expect(gone).to_contain_text("Held already, and archived. Kept again it would stay so, and no question is given it.")
    expect(live.locator("input")).to_be_enabled()
    expect(gone.locator("input")).to_be_disabled()
    expect(what).to_contain_text("fades within about five months unless it is brought in again. Once learning is switched on, use keeps it too.")
    stated = dict(subject="the mast", relation="is at", object="grid twelve")
    store.archive_ids([console.post("/kb/assert/confirm", **stated, confirmed=True)["beliefs"][0]["belief_id"]], reason="asked to")
    page.locator(".state-a-fact summary").click()
    form = page.locator(".state-a-fact form.fact")
    for name, words in stated.items():
        form.locator(f"input[name={name}]").fill(words)
    form.get_by_role("button", name="See what will be kept").click()
    form.get_by_role("button", name="Keep it").click()
    expect(form).to_contain_text("Nothing was kept. It was held already and is archived, so no question is given it.")


def test_w7_traces_tells_a_persons_search_from_the_models_acts_and_where_a_source_came_from(console, out):
    look = console.client.post("/kb/outside/find", headers=H, json={"word": "creatine", "confirmed": True}).json()["look"]
    console.client.post("/kb/outside/statements", headers=H, json={"look": look, "item": "Q223600", "confirmed": True})
    console.client.post("/kb/outside/keep", headers=H, json={"look": look, "keep": [0], "confirmed": True})
    page, card = ask_with_words(console, "creatine strength trial")
    card.get_by_role("button", name="Send these words, then ask").click()
    page.get_by_role("link", name="See what the model was shown").click()
    confirmed = page.get_by_role("region", name="What a person confirmed")
    expect(confirmed).to_contain_text("A web search. A response came back (HTTP 200)")
    expect(confirmed).to_contain_text(f"It was sent to {out.url}/search")
    expect(page.get_by_role("region", name="What the model did")).not_to_contain_text("web")
    expect(page.get_by_role("article", name="Record")).to_contain_text("creatine: chemical compound (Q223600)")
    expect(page.get_by_role("article", name="Record")).to_contain_text("Brought in from Wikidata on")


def test_w7_a_search_that_nothing_took_is_not_said_to_have_been_sent(console, out):
    page, card = ask_with_words(console, "creatine strength trial")
    console.services.search_tool.base_url = "http://127.0.0.1:9"                       # the engine went away while the card was open
    card.get_by_role("button", name="Send these words, then ask").click()
    page.get_by_role("link", name="See what the model was shown").click()
    confirmed = page.get_by_role("region", name="What a person confirmed")
    expect(confirmed).to_contain_text("Nothing there took it, so no word of it left: http://127.0.0.1:9/search")
    assert "It was sent" not in confirmed.inner_text() and "This instance sent it" not in confirmed.inner_text() and searches(out) == []


def test_w7_what_never_left_is_what_the_recorder_says():
    """The page goes by the error's name, which is all that a record holds of it."""
    from backend.memory import actions
    page = (REPO / "console" / "src" / "record.tsx").read_text(encoding="utf-8")
    named = page.split("const NEVER_LEFT = [", 1)[1].split("]", 1)[0]
    assert sorted(re.findall('"([A-Za-z]+)"', named)) == sorted(error.__name__ for error in actions.NOT_SENT)


PLANTED = '<img src=x onerror="document.title=\'planted\'">'


def test_no_stop_of_the_pages_follows_a_box_of_somebody_elses_words(console, out):
    """The rule tests/test_ui1_said.py holds of Traces, on the pages this part adds."""
    page, card = ask_with_words(console, "creatine strength trial")
    _in_line(page)
    card.get_by_role("button", name="Send these words, then ask").click()
    page.locator(".results > li").first.get_by_role("button", name="Keep a fact from this").click()
    page.locator(".bring-in-facts summary").click()
    page.locator(".bring-in-facts").get_by_label("What about").fill("mercury")
    page.get_by_role("button", name="Look it up in Wikidata").click()
    page.locator(".matches button").first.click()
    expect(page.locator(".statements")).to_be_visible()
    _in_line(page)
    console.services.search_tool.base_url = "http://127.0.0.1:9"
    page = console.visit("/search-setup")
    expect(page.locator("[data-engine=unreachable]")).to_be_visible()
    _in_line(page)


def test_w8_what_a_page_or_a_label_holds_is_drawn_as_text(console, out, monkeypatch):
    from tests.fixtures import cm6_outside
    monkeypatch.setenv("NEXUS_REFERENCE_GATEWAY", "off")
    out.say["search"] = (200, "application/json", {"results": [
        {"title": PLANTED, "url": "javascript:document.title='planted'", "content": PLANTED, "engine": PLANTED},
        {"title": "A page", "url": "https://example.org/<script>", "content": "words", "engine": "brave"}]})
    page, card = ask_with_words(console, "anything")
    card.get_by_role("button", name="Send these words, then ask").click()
    results = page.locator(".results > li")
    expect(results).to_have_count(2)
    expect(results.first).to_contain_text("<img src=x")
    assert results.first.locator("a, img, button").count() == 0, "an address that is none is no link, and nothing can be kept from it"
    monkeypatch.setitem(cm6_outside.MATCHES, "planted", [("Q7", PLANTED, PLANTED)])
    monkeypatch.setitem(cm6_outside.STATEMENTS, "Q7", [("said to be", PLANTED)])
    page.locator(".bring-in-facts summary").click()
    door = page.locator(".bring-in-facts")
    door.get_by_label("What about").fill("planted")
    door.get_by_role("button", name="Look it up in Wikidata").click()
    door.locator(".matches button").click()
    expect(door.get_by_role("region", name="What to keep")).to_contain_text("<img src=x")
    assert page.locator("main img").count() == 0 and page.title() == "Ask · NEXUS console"
