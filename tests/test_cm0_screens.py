"""CM-0 (run/specs/CM-0.md, A3) in a real browser: a record whose answer was an error of Ollama's, before 1.3.0.

WHAT IS HELD
    E1  Its page says that no answer came and which error it was, in the steps and in what the model did, says that this
        browser found the error's text to have the hash the record holds, marks no source as used, and says before a review
        that there is nothing to judge.
    E2  Where the instance names an error whose text has another hash, the page does not repeat it, and does not say before a
        review that no answer came: the record's own hash is what is believed. What it does say of an error is read out of
        the text it checked, whatever else the instance says beside it. Where this browser computes no hash, it says whose
        word it is.
    Witness: an ordinary answer's page says none of it.
SKIPPED, by name, where Playwright is not installed, as tests/test_ui1_screens.py is.
"""
from __future__ import annotations

import hashlib
import json

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="no Playwright: these screens are the gate's browser check")

from tests.test_cm0_small_things import MODEL, said_by_ollama                                        # noqa: E402
from tests.test_ui1_screens import browser, console                                                  # noqa: E402,F401
from tests.test_ui1_traces import write                                                               # noqa: E402

SAID = "Hobbern yard is at grid twelve."
NO_ANSWER = f"No answer came. Ollama answered with an error: Model not found in Ollama: '{MODEL}'. Fix: ollama pull {MODEL}"
CHECKED = "This browser worked out the sha256 of that text, and it is the same."
TAKEN = "Before 1.3.0 such an error was taken for the answer"


def region(page, name: str) -> str:
    return " ".join(page.get_by_role("region", name=name).inner_text().split())


def opened(console, lid: str):                                                                        # noqa: F811
    page = console.visit(f"/trace?id={lid}")
    sync_api.expect(page.locator(".record .badge").first).to_be_visible()
    return page


def an_error(console, cited=False) -> str:                                                            # noqa: F811
    text = said_by_ollama(404, MODEL)
    return write(console, model_id=MODEL, response_text=text, answer_text=text, claims=[(console.state(), 0.9, cited)]).lineage_id


def test_e1_the_page_says_that_no_answer_came_and_which_error_it_was(console):                         # noqa: F811
    lid = an_error(console, cited=True)
    page = opened(console, lid)
    did = region(page, "What the model did")
    assert NO_ANSWER in did and TAKEN in did and CHECKED in did, did
    assert hashlib.sha256(said_by_ollama(404, MODEL).encode()).hexdigest() in did
    assert "An error came back, and no answer" in region(page, "Steps")
    assert page.get_by_role("region", name="The answer", exact=True).count() == 0, "there is none to show"
    told = region(page, "Was this answer right?")
    assert "No answer came, so there is nothing here to judge." in told, told
    sources = page.get_by_role("region", name="What was sent").locator("table").first
    assert "No answer" in " ".join(sources.inner_text().split()), "and its source is not said to be used"


def test_e1_witness_an_ordinary_answers_page_says_none_of_it(console):                                 # noqa: F811
    record = write(console, model_id=MODEL, response_text=SAID, answer_text=SAID, claims=[(console.state(), 0.9, True)])
    page = opened(console, record.lineage_id)
    whole = " ".join(page.locator(".record").inner_text().split())
    assert "No answer came" not in whole and "Before 1.3.0" not in whole and "An answer came back" in whole


@pytest.mark.parametrize("instead", ["another text", "no hash here"])
def test_e2_the_records_own_hash_is_what_is_believed(console, instead):                                # noqa: F811
    lid = an_error(console, cited=True)
    page = console.page
    if instead == "no hash here":
        page.add_init_script("Object.defineProperty(window.crypto, 'subtle', { value: undefined });")
    else:
        def tell(route):
            body = route.fetch().json()
            body["server_error"] = {"status": 500, "said": "a planted error", "reply": "a planted reply"}
            route.fulfill(json=body)
        page.route(f"**/lineage/{lid}", tell)
    did = region(opened(console, lid), "What the model did")
    if instead == "no hash here":
        assert NO_ANSWER in did and "The instance says that it is the text's." in did and CHECKED not in did, did
    else:
        assert "planted" not in did and "No answer came" not in did, did
        assert "No answer came" not in region(page, "Was this answer right?")


def test_e2_what_is_said_of_the_error_is_read_out_of_the_text_that_was_checked(console):               # noqa: F811
    lid = an_error(console)

    def tell(route):
        body = route.fetch().json()
        body["server_error"].update(status=500, said="planted: the disk is full")
        route.fulfill(json=body)
    console.page.route(f"**/lineage/{lid}", tell)
    did = region(opened(console, lid), "What the model did")
    assert NO_ANSWER in did and CHECKED in did and "planted" not in did and "500" not in did, did
