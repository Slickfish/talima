"""CM-4 (run/specs/CM-4.md) in a real browser: a review of the answer, and apart from it one of each claim it used.

WHAT IS HELD
    R1  On Traces the two are asked apart. "Wrong" for the answer and "This is right" for its claim are two acts: the first names the
        record and says that it is about the answer, the second names the claim. The claim is labelled right, and nothing wrong.
    R2  An answer with no claim to judge can be judged all the same, and the page says why there is none.
    R3  The claims are the ones it used, in words. One it did not use is not among them, nor an association; one the store no
        longer holds is said to be gone and cannot be judged; and where the record does not say which it used, that is said.
    R4  Under the answer in Ask: the same two questions, the same acts; nothing is sent before a click, and what was said is told.
    R5  A review as v1.4.0 made it says that it was said of the claims too.
    R6  What people said of a claim before is told beside it, a person's own statement of it included.
    R7  An act the instance refuses is said to be, under the question it was the answer to.
    R8  No answer, no question: an error, nothing, or a disposed record is not offered for judging.
    R9  A claim's own words are drawn as text, apart from the page's.
SKIPPED, by name, where Playwright is not installed, as tests/test_ui1_screens.py is.
"""
from __future__ import annotations

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="no Playwright: these screens are the gate's browser check")

from tests.test_cm0_small_things import said_by_ollama                                                 # noqa: E402
from tests.test_ui1_said import _in_line                                                                # noqa: E402
from tests.test_ui1_screens import ASKED, browser, console                                              # noqa: E402,F401
from tests.test_ui1_traces import write                                                                 # noqa: E402

expect = sync_api.expect


def opened(console, lid: str):                                                                        # noqa: F811
    page = console.visit(f"/trace?id={lid}")
    expect(page.locator(".record .badge").first).to_be_visible()
    return page.get_by_role("region", name="Was this answer right?"), page.get_by_role("region", name="Are the claims it used right?")


def said_of(console) -> list:                                                                          # noqa: F811
    from backend.learn import labels
    return [(label.claim_id, label.label) for label in labels.labels(console.services.store.conn) if label.kind == labels.OUTCOME]


def sent(console) -> list:                                                                             # noqa: F811
    return [(body["decision"], body["direction"], body["references"], body["magnitude"]) for path, body in console.posted if path == "/outcome/confirm"]


def test_r1_an_answer_is_wrong_and_the_claim_it_used_is_right(console):                                # noqa: F811
    claim = console.state()
    lid = console.ask()
    answer, claims = opened(console, lid)
    expect(claims.locator("li")).to_have_count(1)
    expect(claims.locator(".words")).to_have_text("hobbern yard is_a at grid twelve")
    assert sent(console) == []
    answer.get_by_role("button", name="Wrong", exact=True).click()
    expect(answer.locator(".said")).to_have_text("Recorded: wrong.")
    expect(answer.locator(".reviewed")).to_contain_text("Reviewed wrong")
    claims.get_by_role("button", name="This is right").click()
    expect(claims.locator(".said")).to_have_text("Recorded: this claim is right.")
    assert sent(console) == [("wrong", "contradicting", {"lineage_id": lid, "about": "answer"}, 0),
                             ("right", "confirming", {"belief_ids": [claim], "lineage_id": lid}, 0)]
    assert said_of(console) == [(claim, "confirmed")] and console.record(lid)["review"]["state"] == "wrong"
    expect(claims.locator("li .meta").first).to_contain_text("Said to be right twice, stating it counted, and wrong never.")


def test_r2_an_answer_with_no_claim_can_be_judged_all_the_same(console):                               # noqa: F811
    lid = console.ask("what is the weather today?")
    answer, claims = opened(console, lid)
    expect(claims).to_contain_text("This answer had no source from memory, so there is no claim here to judge.")
    assert claims.get_by_role("button").count() == 0
    answer.get_by_role("button", name="Not sure").click()
    expect(answer.locator(".said")).to_have_text("Recorded: not sure.")
    assert sent(console) == [("not_sure", "neutral", {"lineage_id": lid, "about": "answer"}, 0)] and said_of(console) == []


def test_r3_only_the_claims_it_used_are_asked_about(console):                                          # noqa: F811
    from tests.test_ui1_traces import claim
    used, not_used, gone = console.state(), console.state("brastor gate is at grid nine"), console.state("vemplic mast is at grid two")
    pair = claim(console, "training", source="hippocampus_consolidation", relation="co_activated", obj="recovery")
    lid = write(console, claims=[(used, 0.9, True), (not_used, 0.9, False), (pair, 0.9, True), (gone, 0.9, True)]).lineage_id
    console.services.store.conn.execute("DELETE FROM triples WHERE id = ?", (gone,))
    console.services.store.conn.commit()
    _answer, claims = opened(console, lid)
    expect(claims.locator("li")).to_have_count(2)
    told = claims.inner_text()
    assert "hobbern yard" in told and "brastor" not in told and "co_activated" not in told
    expect(claims.locator("li").nth(1)).to_have_text(f"Claim {gone} is no longer in the store, so nothing can be said of it.")
    assert claims.get_by_role("button").count() == 2 and "The test for that misses some." in told


def test_r3_a_record_that_does_not_say_which_it_used_says_so(console):                                 # noqa: F811
    shown = [console.state(), console.state("brastor gate is at grid nine")]
    old = console.services.lineage.record_turn(query=ASKED, contradictions=[], model_id="an-older-model", response_text="At grid twelve.", prompt_prefix="P",
                                               injected=[{"belief_id": b, "weight_at_injection": 0.9} for b in shown])
    _answer, claims = opened(console, old.lineage_id)
    expect(claims).to_contain_text("The record does not say which claims the answer used: it may have used any of these.")
    claims.locator("li").nth(1).get_by_role("button", name="This is wrong").click()
    expect(claims.locator("li").nth(1).locator(".said")).to_have_text("Recorded: this claim is wrong.")
    assert said_of(console) == [(shown[1], "refuted")], "one claim, and not the other"


def test_r4_the_same_two_questions_stand_under_the_answer_in_ask(console):                             # noqa: F811
    claim = console.state()
    page = console.visit("/")
    page.get_by_label("Your question").fill(ASKED)
    page.get_by_role("button", name="Ask", exact=True).click()
    judge = page.locator(".turn .judge")
    judge.locator("summary").click()
    assert sent(console) == [] and page.get_by_label("The model's answer").is_visible()
    expect(judge.locator("li .words")).to_have_text("hobbern yard is_a at grid twelve")
    judge.get_by_role("button", name="Wrong", exact=True).click()
    expect(judge.locator(".said")).to_have_text("Recorded: wrong.")
    expect(judge.locator(".reviewed")).to_contain_text("Reviewed wrong")
    judge.get_by_role("button", name="This is right").click()
    expect(judge.locator("li .said")).to_have_text("Recorded: this claim is right.")
    (answer, of_claim) = sent(console)
    assert answer[2]["about"] == "answer" and of_claim[2]["belief_ids"] == [claim] and said_of(console) == [(claim, "confirmed")]
    _in_line(page)


def test_r5_a_review_from_before_says_that_it_was_said_of_the_claims_too(console):                     # noqa: F811
    console.state()
    lid = console.ask()
    console.post("/outcome/confirm", event_type="review", decision="right", direction="confirming", references={"lineage_id": lid}, magnitude=0.0, confirmed=True)
    answer, _claims = opened(console, lid)
    expect(answer.locator(".reviewed")).to_contain_text("It was said of each claim the answer used too.")
    answer.get_by_role("button", name="Right", exact=True).click()
    expect(answer.locator(".reviewed")).to_contain_text("2 reviews in all, and the latest counts here")
    assert "each claim" not in answer.locator(".reviewed").inner_text()


def test_r6_what_was_said_of_a_claim_before_is_told_beside_it(console):                                # noqa: F811
    from tests.test_ui1_traces import claim
    read_out = claim(console, "hobbern yard", source="extraction")
    lid = write(console, claims=[(read_out, 0.9, True)]).lineage_id
    _answer, claims = opened(console, lid)
    expect(claims.locator("li")).to_contain_text("Nobody has said whether it is right.")
    for name, words in (("This is wrong", "Said to be right never and wrong once."), ("This is right", "Said to be right once and wrong once.")):
        claims.get_by_role("button", name=name).click()
        expect(claims.locator("li")).to_contain_text(words)


UNTOLD = "Whether more was said at a higher one is not told here."


@pytest.mark.parametrize("act", ["wrong", "right"])
def test_r6_what_was_said_at_a_higher_level_is_said_to_be_untold(console, act):                       # noqa: F811
    """A person who may see more said something of the claim. The record of a lower level does not tell it, and does not say that
    nobody said anything."""
    from tests.test_ui1_traces import claim
    read_out = claim(console, "hobbern yard", source="extraction")
    low, high = (write(console, claims=[(read_out, 0.9, True)], classification=level).lineage_id for level in ("OFFICIAL", "SECRET"))
    direction = {"wrong": "contradicting", "right": "confirming"}[act]
    console.post("/outcome/confirm", event_type="review", decision=act, direction=direction, references={"belief_ids": [read_out], "lineage_id": high},
                 magnitude=0.0, confirmed=True)
    _answer, claims = opened(console, low)
    expect(claims.locator("li")).to_contain_text(f"As far as is told at this record's level, nobody has said whether it is right. {UNTOLD}")
    claims.get_by_role("button", name="This is right").click()
    expect(claims.locator("li")).to_contain_text("As far as is told at this record's level, it was said to be right once and wrong never.")
    expect(claims.locator("li")).to_contain_text(UNTOLD)
    _answer, claims = opened(console, high)
    assert "this record's level" not in claims.locator("li").inner_text() and UNTOLD not in claims.locator("li").inner_text(), "there is none above it"


def test_r6_nothing_is_said_to_have_been_said_at_a_level_it_was_not(console):                         # noqa: F811
    """What was said below the record's level is told to it, and as told, not as said there; and what a higher level holds is not claimed."""
    from tests.test_ui1_traces import claim
    read_out, other = claim(console, "hobbern yard", source="extraction"), claim(console, "brastor gate", source="extraction")
    low, mid = (write(console, claims=[(read_out, 0.9, True)], classification=level).lineage_id for level in ("UNOFFICIAL", "OFFICIAL"))
    write(console, claims=[(other, 0.9, True)], classification="SECRET")                       # something is above, and nothing of this claim
    console.post("/outcome/confirm", event_type="review", decision="wrong", direction="contradicting", references={"belief_ids": [read_out], "lineage_id": low},
                 magnitude=0.0, confirmed=True)
    _answer, claims = opened(console, mid)
    expect(claims.locator("li")).to_contain_text("As far as is told at this record's level, it was said to be right never and wrong once.")
    expect(claims.locator("li")).to_contain_text(UNTOLD)


def test_r6_a_claim_that_was_replaced_is_not_said_to_have_been_called_wrong(console):                  # noqa: F811
    from tests.test_ui1_traces import claim
    read_out = claim(console, "hobbern yard", source="extraction")
    lid = write(console, claims=[(read_out, 0.9, True)]).lineage_id
    console.post("/outcome/confirm", event_type="review", decision="replaced", direction="neutral", references={"belief_ids": [read_out]}, magnitude=0.0,
                 notes="superseded_by: a newer one", confirmed=True)
    _answer, claims = opened(console, lid)
    told = claims.locator("li")
    expect(told).to_contain_text("Counted as right never and as wrong once: being replaced counts as wrong.")
    assert "Said to be" not in told.inner_text()


def test_r7_a_second_press_of_the_same_word_is_not_a_second_act(console):                              # noqa: F811
    console.state()
    lid = console.ask()
    page = console.visit(f"/trace?id={lid}")
    for box, name in (("Are the claims it used right?", "This is right"), ("Was this answer right?", "Wrong")):
        button = page.get_by_role("region", name=box).get_by_role("button", name=name, exact=True)
        at = button.bounding_box()
        for wait in (0, 130, 400):                                    # a double click, and one more by a hand that saw nothing move
            page.wait_for_timeout(wait)
            page.mouse.click(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
        expect(page.get_by_role("region", name=box).locator(".said")).to_be_visible()
    page.wait_for_timeout(300)
    assert [decision for decision, *_ in sent(console)] == ["right", "wrong"]
    page.get_by_role("region", name="Are the claims it used right?").get_by_role("button", name="This is wrong").click()
    expect(page.get_by_role("region", name="Are the claims it used right?").locator(".said")).to_have_text("Recorded: this claim is wrong.")
    assert len(sent(console)) == 3, "another word is another act"


@pytest.mark.parametrize("lost", ["on its way back", "by a failure after it was written"])
def test_r7_an_act_whose_answer_was_lost_is_not_said_to_be_unrecorded(console, lost):                  # noqa: F811
    from tests.test_ui1_traces import claim
    read_out = claim(console, "hobbern yard", source="extraction")
    lid = write(console, claims=[(read_out, 0.9, True)]).lineage_id
    _answer, claims = opened(console, lid)

    def lose(route):
        console.post("/outcome/confirm", **route.request.post_data_json)                 # the instance has it, and has recorded it
        route.abort() if lost == "on its way back" else route.fulfill(status=500, body="")
    console.context.route("**/outcome/confirm", lose)
    claims.get_by_role("button", name="This is wrong").click()
    alert = claims.locator("[role=alert]")
    expect(alert).to_contain_text("Whether this was recorded is not known.")
    expect(alert).to_contain_text("The record was read again since, and what stands here is what it says now.")
    expect(claims.locator("li")).to_contain_text("Said to be right never and wrong once.")              # there it is
    assert ("HTTP 500" in alert.inner_text()) is (lost != "on its way back")
    assert "Not recorded" not in alert.inner_text() and "try again" not in alert.inner_text()


def judged_on(console, where: str) -> tuple:                                                            # noqa: F811
    """(the box about the answer, the box about its claims) of one answer that used a claim: beside its record, or under it in Ask."""
    from tests.test_ui1_traces import claim
    if where == "Traces":
        read_out = claim(console, "hobbern yard", source="extraction")
        return opened(console, write(console, claims=[(read_out, 0.9, True)]).lineage_id)
    console.state()
    page = console.visit("/")
    page.get_by_label("Your question").fill(ASKED)
    page.get_by_role("button", name="Ask", exact=True).click()
    box = page.locator(".turn .judge")
    box.locator("summary").click()
    return box, box


STALE = "The record could not be read again, so what stands here may be from before the last act."
BOTH = pytest.mark.parametrize("where", ["Traces", "Ask"])


def stopped(console, *, act: bool) -> None:                                                             # noqa: F811
    """The instance answers nothing from here on: an act on its way is written (`act`), and nobody hears of it."""
    def lose(route):
        if act:
            console.post("/outcome/confirm", **route.request.post_data_json)
        route.abort()
    console.context.route("**/lineage/**", lambda route: route.abort())
    console.context.route("**/outcome/confirm", lose)


@BOTH
def test_r7_where_the_record_cannot_be_read_again_either_the_page_says_so_and_keeps_it(console, where):   # noqa: F811
    """The instance stopped with the act on its way: nothing was read again, and what the page shows is from before."""
    _answer, box = judged_on(console, where)
    stopped(console, act=False)
    box.get_by_role("button", name="This is wrong").click()
    alert = box.locator("[role=alert]", has_text="Whether this was recorded")
    expect(alert).to_contain_text("Whether this was recorded is not known. The instance's answer did not arrive.")
    expect(box.get_by_text(STALE).first).to_be_visible()
    assert box.locator("li .words").is_visible() and "was read again" not in alert.inner_text(), "and the record stays"


@BOTH
def test_r7_a_later_reading_brings_every_sentence_level(console, where):                               # noqa: F811
    """The verdict was written and nobody heard of it; then the instance is back, and the act on the claim reads the record again."""
    answer, claims = judged_on(console, where)
    stopped(console, act=True)
    answer.get_by_role("button", name="Wrong", exact=True).click()
    expect(answer.get_by_text(STALE).first).to_be_visible()
    console.context.unroute("**/lineage/**")
    console.context.unroute("**/outcome/confirm")
    claims.get_by_role("button", name="This is right").click()
    expect(answer.locator(".reviewed")).to_contain_text("Reviewed wrong")
    assert console.page.get_by_text(STALE).count() == 0
    expect(answer.locator("[role=alert]")).to_contain_text("The record was read again since, and what stands here is what it says now.")


@BOTH
def test_r7_a_recorded_act_that_the_record_cannot_be_read_after_says_so(console, where):               # noqa: F811
    _answer, claims = judged_on(console, where)
    console.context.route("**/lineage/**", lambda route: route.abort())
    claims.get_by_role("button", name="This is wrong").click()
    expect(claims.locator("li .said")).to_have_text("Recorded: this claim is wrong.")
    expect(claims.get_by_text(STALE).first).to_be_visible()


@BOTH
def test_r7_what_was_said_before_does_not_stand_beside_the_act_while_it_is_read_again(console, where):   # noqa: F811
    """Recorded, and the reading takes its time: the line above says that it is being read, not that nobody has said anything."""
    _answer, claims = judged_on(console, where)
    held, line = [], claims.locator("li .meta").first
    before = line.inner_text()
    console.context.route("**/lineage/**", lambda route: held.append(route))
    claims.get_by_role("button", name="This is wrong").click()
    expect(claims.locator("li .said")).to_have_text("Recorded: this claim is wrong.")
    expect(line).to_have_text("What has been said of it is being read again.")
    console.context.unroute("**/lineage/**")
    for route in held:
        route.continue_()
    expect(line).to_contain_text("and wrong once")
    assert "and wrong once" not in before


@BOTH
def test_r7_an_earlier_reading_that_ends_later_is_not_shown(console, where):                          # noqa: F811
    _answer, claims = judged_on(console, where)
    held, line = [], claims.locator("li .meta").first
    console.context.route("**/lineage/**", lambda route: held.append((route, route.fetch())))            # what it said when it was asked
    claims.get_by_role("button", name="This is right").click()
    expect(claims.locator("li .said")).to_have_text("Recorded: this claim is right.")
    console.page.wait_for_timeout(600)                                 # the whole of the first reading is held
    first = len(held)
    claims.get_by_role("button", name="This is wrong").click()
    expect(claims.locator("li .said")).to_have_text("Recorded: this claim is wrong.")
    console.page.wait_for_timeout(600)
    assert 0 < first < len(held)
    for route, response in held[first:]:
        route.fulfill(response=response)
    expect(line).to_contain_text("and wrong once")
    for route, response in held[:first]:
        route.fulfill(response=response)
    console.page.wait_for_timeout(300)
    assert "and wrong once" in line.inner_text(), "the second act is not taken off the page by the first one's reading"


def test_r4_a_claim_judged_under_one_answer_is_judged_under_every_other_that_used_it(console):        # noqa: F811
    from tests.test_ui1_traces import claim
    claim(console, "hobbern yard", source="wikidata")
    page = console.visit("/")
    for _ in range(2):
        page.get_by_label("Your question").fill(ASKED)
        page.get_by_role("button", name="Ask", exact=True).click()
        expect(page.locator(".turn .judge").nth(_)).to_be_visible()
    boxes = page.locator(".turn .judge")
    for n in range(2):
        boxes.nth(n).locator("summary").click()
        expect(boxes.nth(n).locator("li .meta").first).to_contain_text("Nobody has said whether it is right.")
    boxes.nth(1).get_by_role("button", name="This is wrong").click()
    for n in range(2):
        expect(boxes.nth(n).locator("li .meta").first).to_contain_text("Said to be right never and wrong once.")
    boxes.nth(0).get_by_role("button", name="Right", exact=True).click()
    expect(boxes.nth(0).locator(".reviewed")).to_contain_text("Reviewed right")
    assert boxes.nth(1).locator(".reviewed").count() == 0, "a verdict is on its own answer"


@BOTH
def test_r7_while_it_is_being_read_again_that_is_what_is_said_and_no_word_can_be_pressed(console, where):   # noqa: F811
    _answer, claims = judged_on(console, where)
    held = []
    console.context.route("**/lineage/**", lambda route: held.append(route))
    console.context.route("**/outcome/confirm", lambda route: route.abort())
    claims.get_by_role("button", name="This is wrong").click()
    alert = claims.locator("[role=alert]", has_text="Whether this was recorded")
    expect(alert).to_contain_text("The record is being read again.")
    assert "was read again" not in alert.inner_text() and all(b.is_disabled() for b in claims.locator("li").get_by_role("button").all())
    console.context.unroute("**/lineage/**")
    for route in held:
        route.continue_()
    expect(alert).to_contain_text("The record was read again since, and what stands here is what it says now.")
    assert all(b.is_enabled() for b in claims.locator("li").get_by_role("button").all())


@pytest.mark.parametrize("how", ["another record", "back"])
def test_r10_a_late_answer_leaves_a_person_where_they_are(console, how):                               # noqa: F811
    """The act was sent from one record, and the person went on to another before its answer came."""
    console.state()
    first = console.ask(classification="SECRET")
    console.apart()
    second = console.ask(classification="OFFICIAL")
    page = console.visit(f"/trace?id={second}&classification=OFFICIAL")
    record, held = page.locator(".record"), []
    expect(record).to_contain_text(second)
    page.evaluate("(to) => { history.pushState(null, '', to); dispatchEvent(new PopStateEvent('popstate')); }", f"/trace?id={first}&classification=SECRET")
    expect(record).to_contain_text(first)
    console.context.route("**/outcome/confirm", lambda route: held.append(route))
    page.get_by_role("region", name="Was this answer right?").get_by_role("button", name="Right", exact=True).click()
    page.wait_for_timeout(100)
    if how == "back":
        page.go_back()
    else:
        page.evaluate("(to) => { history.pushState(null, '', to); dispatchEvent(new PopStateEvent('popstate')); }", f"/trace?id={second}&classification=OFFICIAL")
    expect(record).to_contain_text(second)
    held[0].continue_()
    page.wait_for_timeout(700)
    assert second in record.inner_text() and first not in record.inner_text(), record.inner_text()[:200]
    assert second in page.url and "SECRET" not in page.url


def test_r7_a_refusal_stands_under_its_own_question(console):                                          # noqa: F811
    console.state()
    lid = console.ask()
    answer, claims = opened(console, lid)
    console.context.route("**/outcome/confirm", lambda route: route.fulfill(status=422, json={"error": "no_answer", "hint": "nothing to judge"}))
    answer.get_by_role("button", name="Right", exact=True).click()
    expect(answer.locator("[role=alert]")).to_contain_text("Not recorded.")
    assert claims.locator("[role=alert]").count() == 0 and answer.locator(".said").count() == 0


@pytest.mark.parametrize("kind", ["an error", "nothing", "disposed"])
def test_r8_where_no_answer_came_nothing_is_asked(console, kind):                                      # noqa: F811
    from tests.test_uf1_screens import _dispose
    b = console.state()
    text = {"an error": said_by_ollama(404, "vemplic:9b"), "nothing": ""}.get(kind, "At grid twelve.")
    lid = write(console, model_id="vemplic:9b", response_text=text, answer_text=text, claims=[(b, 0.9, True)]).lineage_id
    if kind == "disposed":
        _dispose(console, lid)
    answer, claims = opened(console, lid)
    assert all(button.is_disabled() for button in answer.get_by_role("button").all()) and claims.count() == 0
    expect(answer).to_contain_text("so there is nothing")


def test_r9_a_claims_words_are_text_and_stand_apart(console):                                          # noqa: F811
    from tests.test_ui1_traces import claim
    planted = claim(console, "hobbern yard", source="wikidata")
    console.services.store.conn.execute("UPDATE triples SET subject = ?, object = ? WHERE id = ?", (            # a row from before the gate refused markup
        "hobbern yard <img src=x onerror=alert(1)>", "Reviewed right‮", planted))
    console.services.store.conn.commit()
    lid = write(console, claims=[(planted, 0.9, True)]).lineage_id
    _answer, claims = opened(console, lid)
    words = claims.locator(".words")
    expect(words).to_contain_text("<img src=x")
    assert claims.locator("img").count() == 0 and "‮" not in claims.inner_text() and console.errors == []
    assert words.evaluate("(e) => parseFloat(getComputedStyle(e).borderLeftWidth)") >= 3
    _in_line(console.page)
