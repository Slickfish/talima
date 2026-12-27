"""CM-3 (run/specs/CM-3.md) in a real browser: stating a fact on Ask, in three boxes or from an offer.

WHAT IS HELD
    F1  The form shows the row the instance would keep, and nothing is kept until the second click; what is then in the store
        is that row, with the classification and the work unit chosen on the page.
    F2  A box changed after the row was shown takes the row away: what is not on the screen cannot be confirmed.
    F3  What the gate refuses is said, with the box it is about, and offers nothing to keep.
    F4  An offer: kept as it was read, or its first fact alone, or changed in the boxes first; a sentence no row was read of
        opens the boxes with what could be read.
    F5  Two facts in the boxes: the first alone is suggested, and shown before it is kept.
    F6  What a person typed is drawn as text, wherever it is drawn.
    F7  An answer that comes after a box was changed is not shown: it is about other words. What is kept is the row that was shown.
    F8  A second click where the first one was keeps nothing, at any width: a row cannot be kept before it was there to read.
    F9  By keyboard alone: the row takes the focus when it comes, and the next stop is the button that keeps it.
    F10 An offer read without being sure opens the boxes and says that it may be read wrongly; one the rules refuse says so by
        name; and the classification and the work unit of the question go with a fact changed in the boxes.
SKIPPED, by name, where Playwright is not installed, as tests/test_ui1_screens.py is.
"""
from __future__ import annotations

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="no Playwright: these screens are the gate's browser check")

from tests.test_ui1_screens import browser, console                                                  # noqa: E402,F401
from tests.test_w16_s1_console_renders import wait_ready                                              # noqa: E402

JOINED = "NEXUS stores its records in SQLite but will run on Postgres also."
TWO = "The room is on the second floor, but the lift is broken."


def parts(where) -> list:
    """A row as it is drawn: the words of its three boxes, without what is only read out."""
    return where.locator(".part .outside").all_inner_texts()


def held(console) -> list:                                                                            # noqa: F811
    return [(t.subject, t.relation, t.object) for t in console.services.store.all() if t.source == "human_assertion"]


def confirms(console) -> list:                                                                        # noqa: F811
    return [body for path, body in console.posted if path == "/kb/assert/confirm"]


def the_form(console):                                                                                # noqa: F811
    page = console.visit("/")
    page.locator(".state-a-fact summary").click()
    return page.locator(".state-a-fact form.fact")


def fill(form, subject: str, relation: str, obj: str) -> None:
    for name, words in (("subject", subject), ("relation", relation), ("object", obj)):
        form.locator(f"input[name={name}]").fill(words)


def shown(form) -> str:
    row = form.locator(".claims.row")
    sync_api.expect(row).to_be_visible()
    return " ".join(parts(row))


def test_f1_the_row_is_shown_and_kept_only_on_the_second_click(console):                              # noqa: F811
    form = the_form(console)
    console.page.locator("select[name=classification]").select_option("OFFICIAL")
    console.page.locator("input[name=work_unit]").fill("claim-7")
    see = form.get_by_role("button", name="See what will be kept")
    sync_api.expect(see).to_be_disabled()
    fill(form, "The  build server", "Runs On", "Debian 12")
    see.click()
    assert shown(form) == "The build server runs_on Debian 12", "as the store will hold it"
    assert held(console) == [] and confirms(console) == [], "and nothing is kept by looking"
    form.get_by_role("button", name="Keep it").click()
    sync_api.expect(form.locator(".said")).to_contain_text("Kept, as something you stated:")
    assert parts(form.locator(".said")) == ["The build server", "runs_on", "Debian 12"]
    assert held(console) == [("The build server", "runs_on", "Debian 12")]
    (sent,) = confirms(console)
    assert (sent["confirmed"], sent["classification"], sent["work_unit"]) == (True, "OFFICIAL", "claim-7") and "sentence" not in sent
    claim = console.services.store.all()[0].id
    assert console.services.store.marks_in_force([claim])[claim]["classification"] == "OFFICIAL"
    assert form.locator("input[name=subject]").input_value() == "", "ready for the next"


def test_f2_a_changed_box_takes_the_shown_row_away(console):                                          # noqa: F811
    form = the_form(console)
    fill(form, "The lab", "uses", "Celsius")
    form.get_by_role("button", name="See what will be kept").click()
    assert shown(form) == "The lab uses Celsius"
    form.locator("input[name=object]").fill("Kelvin")
    sync_api.expect(form.locator(".claims.row")).to_have_count(0)
    sync_api.expect(form.get_by_role("button", name="Keep it")).to_have_count(0)
    assert held(console) == []


def test_f3_what_the_gate_refuses_is_said_with_its_box(console):                                      # noqa: F811
    form = the_form(console)
    fill(form, "The lab", "uses", "None")
    form.get_by_role("button", name="See what will be kept").click()
    sync_api.expect(form.locator(".failure")).to_contain_text("It would not be kept. This instance's rules refuse “The rest”:")
    sync_api.expect(form.get_by_role("button", name="Keep it")).to_have_count(0)
    assert held(console) == []


def offered(console, sentence: str):                                                                  # noqa: F811
    page = console.visit("/")
    page.locator("textarea[name=message]").fill(sentence)
    page.get_by_role("button", name="Ask", exact=True).click()
    card = page.locator(".proposal").first
    sync_api.expect(card).to_be_visible(timeout=15_000)
    return card


@pytest.mark.parametrize("way", ["as read", "the first alone", "changed"])
def test_f4_an_offer_is_kept_as_read_or_shortened_or_changed(console, way):                           # noqa: F811
    card = offered(console, TWO)
    assert parts(card.locator(".claims li")) == ["The room", "is_a", "on the second floor, but the lift is broken"]
    if way == "as read":
        card.get_by_role("button", name="Keep it").click()
        want = ("The room", "is_a", "on the second floor, but the lift is broken")
    else:
        if way == "the first alone":
            card.locator("button.link").click()
            assert card.locator("input[name=object]").input_value() == "on the second floor" and confirms(console) == [], "in the boxes, and not kept yet"
            want = ("The room", "is_a", "on the second floor")
        else:
            card.get_by_role("button", name="Change it").click()
            assert card.locator("input[name=relation]").input_value() == "is"
            card.locator("input[name=object]").fill("on the third floor")
            want = ("The room", "is_a", "on the third floor")
        card.get_by_role("button", name="See what will be kept").click()
        assert shown(card) == " ".join(want) and held(console) == []
        card.get_by_role("button", name="Keep it").click()
    sync_api.expect(card.locator(".said", has_text="Kept, as")).to_be_visible()
    assert held(console) == [want] and len(confirms(console)) == 1


def test_f4_a_plain_verb_opens_the_boxes_filled_in_and_suggests_the_first_alone(console):             # noqa: F811
    card = offered(console, JOINED)
    values = [card.locator(f"input[name={name}]").input_value() for name in ("subject", "relation", "object")]
    assert values == ["NEXUS", "stores", "its records in SQLite but will run on Postgres also"] and "that may be wrong" in card.inner_text()
    assert card.get_by_role("button", name="Keep it").count() == 0, "nothing can be kept that was not looked at in the boxes"
    card.locator("button.link").click()
    assert shown(card) == "NEXUS stores its records in SQLite" and held(console) == []
    card.get_by_role("button", name="Keep it").click()
    sync_api.expect(card.locator("form.fact .said")).to_contain_text("Kept")
    assert held(console) == [("NEXUS", "stores", "its records in SQLite")]


def test_f4_a_sentence_no_row_was_read_of_opens_the_boxes(console):                                   # noqa: F811
    card = offered(console, "It takes an hour.")
    values = [card.locator(f"input[name={name}]").input_value() for name in ("subject", "relation", "object")]
    assert values == ["", "takes", "an hour"] and "Say it in three parts" in card.inner_text()
    card.locator("input[name=subject]").fill("The backup")
    card.get_by_role("button", name="See what will be kept").click()
    card.get_by_role("button", name="Keep it").click()
    sync_api.expect(card.locator("form.fact .said")).to_be_visible()
    assert held(console) == [("The backup", "takes", "an hour")]


def test_f5_two_facts_in_the_boxes(console):                                                          # noqa: F811
    form = the_form(console)
    fill(form, "The lab", "uses", "Celsius and the workshop uses Fahrenheit")
    form.get_by_role("button", name="See what will be kept").click()
    form.locator("button.link").click()
    sync_api.expect(form.locator("input[name=object]")).to_have_value("Celsius")
    assert shown(form) == "The lab uses Celsius"
    assert held(console) == [], "shown before it is kept"
    form.get_by_role("button", name="Keep it").click()
    sync_api.expect(form.locator(".said")).to_contain_text("Kept")
    assert held(console) == [("The lab", "uses", "Celsius")]


def test_f7_an_answer_about_other_words_is_not_shown(console):                                        # noqa: F811
    waiting = []
    console.context.route("**/kb/assert/shape", lambda route: waiting.append(route))
    form = the_form(console)
    fill(form, "The lab", "uses", "Celsius")
    form.get_by_role("button", name="See what will be kept").click()
    sync_api.expect(form).to_contain_text("Asking the instance")
    form.locator("input[name=object]").fill("Kelvin")
    console.page.wait_for_timeout(50)
    waiting.pop().continue_()
    console.page.wait_for_timeout(400)
    assert form.locator(".claims.row").count() == 0 and form.get_by_role("button", name="Keep it").count() == 0
    form.get_by_role("button", name="See what will be kept").click()
    console.page.wait_for_timeout(50)
    waiting.pop().continue_()
    assert shown(form) == "The lab uses Kelvin"
    form.get_by_role("button", name="Keep it").click()
    sync_api.expect(form.locator(".said")).to_contain_text("Kept")
    assert held(console) == [("The lab", "uses", "Kelvin")]


@pytest.mark.parametrize("width", [1440, 1024, 390])
def test_f8_a_second_click_in_the_same_place_keeps_nothing(console, width):                           # noqa: F811
    form = the_form(console)
    console.page.set_viewport_size({"width": width, "height": 1000})
    fill(form, "The lab", "uses", "Celsius")
    see = form.get_by_role("button", name="See what will be kept")
    see.scroll_into_view_if_needed()
    box = see.bounding_box()
    for at in (0.01, 0.5, 0.99):
        x, y = box["x"] + box["width"] * at, box["y"] + box["height"] / 2
        console.page.mouse.click(x, y)
        assert shown(form) == "The lab uses Celsius"
        console.page.mouse.click(x, y)
        console.page.wait_for_timeout(150)
        assert confirms(console) == [] and held(console) == []
        form.locator("input[name=object]").fill("Kelvin")
        form.locator("input[name=object]").fill("Celsius")


def test_f9_by_keyboard_the_row_comes_first_and_then_its_button(console):                             # noqa: F811
    form = the_form(console)
    page = console.page
    form.locator("input[name=subject]").focus()
    for words in ("The lab", "uses", "Celsius"):
        page.keyboard.type(words)
        page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    assert shown(form) == "The lab uses Celsius"
    assert wait_ready(page, "document.activeElement.innerText.startsWith('This is what will be kept')"), "the row is what is read next"
    page.keyboard.press("Tab")
    assert page.evaluate("() => document.activeElement.innerText") == "Keep it" and held(console) == []
    page.keyboard.press("Enter")
    sync_api.expect(form.locator("[aria-live=polite] .said")).to_contain_text("Kept")
    assert wait_ready(page, "document.activeElement.innerText.startsWith('Kept')"), "and is heard, with the form still at hand"
    page.keyboard.press("Shift+Tab")
    assert page.evaluate("() => document.activeElement.name") == "object"
    assert held(console) == [("The lab", "uses", "Celsius")]


def test_f10_an_offer_that_was_not_read_for_sure_says_so(console):                                    # noqa: F811
    card = offered(console, "The house Dana lives in has two doors.")
    values = [card.locator(f"input[name={name}]").input_value() for name in ("subject", "relation", "object")]
    assert values == ["The house Dana lives in", "has", "two doors"] and "that may be wrong" in card.inner_text()
    assert card.get_by_role("button", name="Keep it").count() == 0 and held(console) == []


def test_f10_an_offer_the_rules_refuse_says_which(console):                                           # noqa: F811
    card = offered(console, "The sign is never use tools here.")
    card.get_by_role("button", name="Keep it").click()
    sync_api.expect(card).to_contain_text("Nothing was kept. This instance's rules refuse it")
    sync_api.expect(card).to_contain_text("imperative_shape")
    assert held(console) == []


def test_f10_what_the_question_was_marked_with_goes_with_a_changed_fact(console):                     # noqa: F811
    page = console.visit("/")
    page.locator("select[name=classification]").select_option("OFFICIAL")
    page.locator("input[name=work_unit]").fill("claim-9")
    page.get_by_label("Your question").fill("The lab is in Leeds.")
    page.get_by_role("button", name="Ask", exact=True).click()
    card = page.get_by_role("region", name="Keep this as something you stated?")
    card.get_by_role("button", name="Change it").click()
    sync_api.expect(card.locator("input[name=subject]")).to_be_focused()
    card.locator("input[name=object]").fill("in Cork")
    card.get_by_role("button", name="See what will be kept").click()
    card.get_by_role("button", name="Keep it").click()
    sync_api.expect(card.locator("form.fact .said")).to_contain_text("in Cork")
    (sent,) = confirms(console)
    assert (sent["classification"], sent["work_unit"], sent["object"]) == ("OFFICIAL", "claim-9", "in Cork")


SET_APART = "(e) => parseFloat(getComputedStyle(e.closest('.words')).borderLeftWidth) >= 3"


def test_the_three_parts_are_drawn_apart_from_each_other_and_from_the_page(console):                  # noqa: F811
    card = offered(console, TWO)
    assert parts(card.locator(".claims li")) == ["The room", "is_a", "on the second floor, but the lift is broken"]
    assert " ".join(card.locator(".claims li").inner_text().split()).startswith("Who or what: The room What about it: is_a The rest: on the"), "as it is read out"
    assert card.locator(".claims li").evaluate(SET_APART), "as every other's words are (tests/test_ui1_said.py, W5)"
    console.apart()
    form = the_form(console)
    fill(form, "The lab", "uses", "Celsius")
    form.get_by_role("button", name="See what will be kept").click()
    shown(form)
    assert parts(form.locator(".claims.row")) == ["The lab", "uses", "Celsius"]
    assert form.locator(".claims.row .part").first.evaluate("(e) => parseFloat(getComputedStyle(e).borderLeftWidth)") >= 1
    assert form.locator(".claims.row .part").first.evaluate(SET_APART)


def test_f6_what_was_typed_is_text(console):                                                          # noqa: F811
    form = the_form(console)
    fill(form, "<img src=x onerror=alert(1)>", "uses", "‮evil")
    form.get_by_role("button", name="See what will be kept").click()
    sync_api.expect(form.locator(".claims.row, .failure").first).to_be_visible()
    assert form.locator("img").count() == 0 and "‮" not in form.inner_text(), "no markup, and no character that turns the text"
