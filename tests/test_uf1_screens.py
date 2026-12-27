"""UF-1 (run/specs/UF-1.md, W3 to W5) in a real browser: an answer's words, a review of it, and the queue.

WHAT IS HELD
    V0  Each kind of record there is (the spec's S3, and what a read can meet), opened: what its page says of the answer's
        words and of judging them, and that no sentence of another kind's stands there.
    V1  The words stand under the question, and are said to be the answer's, only where the sha256 this browser worked
        out from them is the one on the record and the record verifies: whatever the instance says of them. A copy that
        is not the answer is named as that.
    V2  Where there are none, the review panel says so before its buttons, and that a review counts all the same.
    V3  The queue: the oldest answer that waits is opened first, a review leads to the next, and an empty one says so.
    V4  The questions about single claims stand above it until somebody answers them; with the setting off it says which.
SKIPPED, by name, where Playwright is not installed, as tests/test_ui1_screens.py is.
"""
from __future__ import annotations

import hashlib
import json
import zlib

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="no Playwright: these screens are the gate's browser check")

from tests.test_ui1_screens import ASKED, H, browser, console                                      # noqa: E402,F401
from tests.test_ui1_traces import write                                                            # noqa: E402

SAID = "Hobbern yard is at grid twelve."
PROVEN = "This browser computed the sha256 of these words, and it is the one the record holds."
JUDGED = "so this page cannot show you what you would judge."
UNKEPT = f"The answer's words were not kept, {JUDGED}"
UNREAD = f"The answer's words could not be read, {JUDGED}"
COUNTS = "What you say is recorded all the same."


def _told(console, lid: str, **asked) -> "tuple[str, str]":                                           # noqa: F811
    """What the answer's box and the review panel of a record say."""
    page = console.visit(f"/trace?id={lid}" + "".join(f"&{k}={v}" for k, v in asked.items()))
    sync_api.expect(page.locator(".record .badge").first).to_be_visible()
    plain = lambda where: " ".join(where.inner_text().split())                                              # noqa: E731
    box = page.locator(".record .its-answer")
    return plain(box) if box.count() else "", plain(page.get_by_role("region", name="Was this answer right?"))


def _two(console) -> "tuple[str, str]":                                                                      # noqa: F811
    """Two turns of one conversation: the second's request carries the first's answer."""
    console.state()
    return console.ask(), console.ask()


# Every kind of record, and what its page says of the answer and of judging it ------------------------------------------

def _corrupt(console) -> None:                                                                                # noqa: F811
    console.services.lineage.conn.execute("UPDATE answer_bodies SET body = ?", (b"no such stream",))
    console.services.lineage.conn.commit()


def _dispose(console, lid: str) -> str:                                                                       # noqa: F811
    console.seal()
    console.services.lineage.tombstone(lid, chain=console.services.archive_chain, actor={"id": "op", "role": "user", "source": "ui"}, reason="asked to")
    return lid


def _carrying(console, words: str) -> None:                                                                    # noqa: F811
    """A later turn's record whose kept request carries `words` as an earlier answer."""
    from backend.loop.prompt_render import request_bytes_of
    body = request_bytes_of([{"role": "system", "content": "P"}, {"role": "user", "content": "and then?"},
                             {"role": "assistant", "content": words}, {"role": "user", "content": "and now?"}])
    write(console, question=None, request_body=body, request_hash=hashlib.sha256(body).hexdigest())


def _made(console, kind: str, monkeypatch, tmp_path) -> str:                                                  # noqa: F811
    held = console.state()
    used = {"claims": [(held, 0.9, True)]}
    of_a_client = {"response_text": SAID, "answer_text": SAID, "record_scope": "mcp_block", **used}
    long = "A sentence of the answer. " * 80
    if kind in ("kept", "a client's, kept", "a copy that cannot be read"):
        monkeypatch.setenv("NEXUS_KEEP_ANSWERS", "on")
    if kind == "in the capture":
        monkeypatch.setenv("NEXUS_CITATION_CAPTURE", "on")
        monkeypatch.setenv("NEXUS_CITATION_CAPTURE_PATH", str(tmp_path / "capture.jsonl"))
    if kind.startswith("a client's"):
        return write(console, **of_a_client).lineage_id
    if kind == "too long":
        return write(console, response_text=long, answer_text=long, **used).lineage_id
    if kind == "older than the answer's own hash":
        lid = write(console, response_text=SAID, **used).lineage_id
        assert console.record(lid)["answer_hash"] is None, "the reply's hash alone, as before C-38"
        _carrying(console, SAID)
        return lid
    if kind == "a first build's, with no answer":
        return write(console, response_text="", injected=[{"belief_id": held, "weight_at_injection": 0.9, "tier_at_injection": 2}]).lineage_id
    if kind == "an exchange":
        return console.relayed({"messages": [{"role": "user", "content": "where?"}]}, response_bytes=b'{"type": "message"}', injected=[{"belief_id": held, "weight_at_injection": 0.9,
                                                                                                "tier_at_injection": 2, "cited": True}])
    lid = console.ask()
    if kind == "in a later request":
        console.ask()
    if kind == "in a higher turn's request alone":
        console.ask(classification="SECRET")
    if kind == "a copy that cannot be read":
        _corrupt(console)
    if kind == "a read that fails":
        console.page.route("**/lineage/*/answer", lambda route: route.fulfill(status=500, body="no"))
    return _dispose(console, lid) if kind == "disposed" else lid


@pytest.mark.parametrize("kind, box, panel", [
    ("in a later request", ("The answer", SAID, PROVEN, "They were found in a later request of its conversation."), ()),
    ("kept", ("The answer", SAID, PROVEN, "They were found in the copy this instance kept beside the record."), ()),
    ("in the capture", ("The answer", SAID, PROVEN, "They were found in this instance's citation capture."), ()),
    ("a client's, kept", ("The answer the client reported", SAID, PROVEN, "in the copy this instance kept beside the record."), ()),
    ("a client's", ("The answer the client reported", "Its words were not kept.", "which kept its hash alone."), (UNKEPT, COUNTS)),
    ("older than the answer's own hash", ("The answer", SAID, PROVEN, "They were found in a later request of its conversation."), ()),
    ("not kept", ("The answer", "Its words were not kept.", "no request kept since, at this record's level, carries them."), (UNKEPT, COUNTS)),
    ("in a higher turn's request alone", ("The answer", "Its words were not kept.", "no request kept since, at this record's level, carries them."),
     (UNKEPT, COUNTS)),
    ("too long", ("The answer", "Its words were not kept.", "longer than 1,800 characters"), (UNKEPT, COUNTS)),
    ("a copy that cannot be read", ("The answer", "Its words could not be read.", "does not decompress"), (UNREAD, COUNTS)),
    ("a read that fails", ("The answer", "Its words could not be read.", "HTTP 500"), (UNREAD, COUNTS)),
    ("a first build's, with no answer", None, ("No answer came, so there is nothing here to judge.",)),
    ("an exchange", None, (f"What came back is told by its hash alone, {JUDGED}", COUNTS)),
    ("disposed", None, ("The record was disposed of, so there is nothing left here to judge.",)),
])
def test_v0_each_kind_of_record_says_what_is_so_of_its_answer(console, monkeypatch, tmp_path, kind, box, panel):     # noqa: F811
    """`box`: its heading and each thing it must say. No sentence that is another kind's stands beside them."""
    from backend.answer_view import NO_WORDS
    lid = _made(console, kind, monkeypatch, tmp_path)
    page = console.visit(f"/trace?id={lid}")
    sync_api.expect(page.locator(".record .badge").first).to_be_visible()
    shown = page.locator(".record .its-answer")
    if box is None:
        assert shown.count() == 0
    else:
        heading, *says = box
        assert shown.locator("h2").inner_text() == heading
        told = " ".join(shown.inner_text().split())
        assert all(words in told for words in says), told
        others = {"Its words were not kept", "Its words could not be read", PROVEN, "later request of its", "copy this instance kept", "citation capture",
                  "SECRET", *(sentence for sentence in NO_WORDS.values() if not any(words in sentence for words in says))}
        assert [o for o in others if o in told and not any(o in words for words in says)] == [], told
    if kind == "disposed":
        told = " ".join(page.locator(".record .disposed").inner_text().split())
        assert "can still stand in the requests kept of later turns" in told and "is not kept" not in told
    judged = " ".join(page.get_by_role("region", name="Was this answer right?").inner_text().split())
    assert all(words in judged for words in panel), judged
    assert ("judge" in judged) == bool(panel), judged


def test_v0_an_unsealed_records_words_are_not_said_to_be_sealed(console):                                     # noqa: F811
    """Its hash can still be changed together with the words, and the badge above says so; so the box must not say that
    the words are the ones that were sealed, before or after they are."""
    first, _ = _two(console)
    box, _review = _told(console, first)
    assert "Not sealed yet" in console.page.locator(".record").inner_text()
    assert PROVEN in box and "seal" not in box


# V1 -------------------------------------------------------------------------------------------------------------

def test_v1_an_answer_a_later_request_carries_is_shown_and_proven_by_this_browser(console):                 # noqa: F811
    first, last = _two(console)
    box, review = _told(console, first)
    assert SAID in box and PROVEN in box and "They were found in a later request of its conversation." in box
    assert hashlib.sha256(SAID.encode()).hexdigest() == console.record(first)["answer_hash"], "and it is, worked out here too"
    assert "not kept" not in review and "This is about the answer as a whole, and says nothing of any claim." in review
    box, review = _told(console, last)
    assert "Its words were not kept." in box and PROVEN not in box and SAID not in box
    assert UNKEPT in review


def _served(console, **changed) -> None:                                                                     # noqa: F811
    """The instance's word for the answer, changed on its way to the page."""
    def also(route):
        got = route.fetch()
        route.fulfill(response=got, body=json.dumps({**got.json(), **changed}))
    console.page.route("**/lineage/*/answer", also)


@pytest.mark.parametrize("words", ["Hobbern yard is at grid nine.", "Hobbern yard is at grid twelve. ", ""],
                         ids=["other words", "one space more", "no words at all"])
def test_v1_words_the_instance_vouches_for_and_that_are_not_the_answers_are_named(console, words):           # noqa: F811
    """The page takes nobody's word for it: `verified` is true in what it is given, and so is the hash beside it."""
    first, _ = _two(console)
    console.seal()
    _served(console, words=words, verified=True, hash=hashlib.sha256(words.encode()).hexdigest())
    box, review = _told(console, first)
    assert "The copy kept of this answer is NOT the answer this record holds the hash of" in box and PROVEN not in box
    assert hashlib.sha256(words.encode()).hexdigest() in box and console.record(first)["answer_hash"] in box, "both hashes are shown"
    assert console.page.locator(".record .its-answer .quoted:not(.altered)").count() == 0, "and not drawn as the answer is"
    assert "What is kept of the answer is not what was answered" in review and COUNTS in review


def test_v1_a_kept_copy_someone_changed_is_named(console, monkeypatch):                                      # noqa: F811
    monkeypatch.setenv("NEXUS_KEEP_ANSWERS", "on")
    console.state()
    lid = console.ask()
    box, review = _told(console, lid)
    assert SAID in box and PROVEN in box and "in the copy this instance kept beside the record" in box and "not kept" not in review
    console.seal()                                               # until it is, the record could be the one that was changed
    conn = console.services.lineage.conn
    conn.execute("UPDATE answer_bodies SET body = ?", (zlib.compress(b"Hobbern yard is gone."),))
    conn.commit()
    box, review = _told(console, lid)
    assert "NOT the answer this record holds the hash of" in box and "Hobbern yard is gone." in box and PROVEN not in box
    assert "What is kept of the answer is not what was answered" in review


@pytest.mark.parametrize("how, why", [
    ("the record", "The record does not verify"),
    ("an unsealed record, and its own hash with it", "The record is not sealed yet, and a change made to it together with its hash would not show"),
    ("the copy, and the check cannot be read", "The record could not be checked"),
])
def test_v1_where_the_record_cannot_say_it_was_not_changed_nothing_says_that_the_copy_was(console, monkeypatch, how, why):      # noqa: F811
    """They do not match, and what was changed is the record's in the first two and the copy in the third: the page cannot
    tell, says why, and blames neither. The route's own word for it is true in each."""
    from backend.memory.lineage import LineageStore, _hash_payload_from_row
    monkeypatch.setenv("NEXUS_KEEP_ANSWERS", "on")
    console.state()
    lid = console.ask()
    conn = console.services.lineage.conn
    if how.startswith("the copy"):
        console.seal()
        conn.execute("UPDATE answer_bodies SET body = ?", (zlib.compress(b"Hobbern yard is gone."),))
        console.page.route("**/lineage/*/verify", lambda route: route.fulfill(status=500, body=""))
    else:
        conn.execute("UPDATE lineage_records SET answer_hash = ? WHERE lineage_id = ?", ("0" * 64, lid))
        if how.startswith("an unsealed"):
            row = conn.execute("SELECT * FROM lineage_records WHERE lineage_id = ?", (lid,)).fetchone()
            conn.execute("UPDATE lineage_records SET record_hash = ? WHERE lineage_id = ?",
                         (LineageStore.compute_record_hash(_hash_payload_from_row(row)), lid))
    conn.commit()
    box, review = _told(console, lid)
    assert "The copy kept of this answer and this record do not match" in box
    assert f"{why}, so nothing here tells which of the two was changed." in box
    assert "NOT the answer" not in box and PROVEN not in box and "is not what was answered" not in review and "verify" not in review
    assert f"What is kept of the answer does not match the record. Nothing here shows what was answered, {JUDGED}" in review and COUNTS in review
    told = console.client.get(f"/lineage/{lid}/answer", headers=H).json()
    assert told["verified"] is False and "Where the record is sealed and verifies, it was the copy" in told["why"]


def test_v1_the_words_of_a_record_that_does_not_verify_prove_nothing(console):                               # noqa: F811
    first, _ = _two(console)
    conn = console.services.lineage.conn
    conn.execute("UPDATE lineage_records SET model_id = 'another' WHERE lineage_id = ?", (first,))
    conn.commit()
    box, review = _told(console, first)
    assert SAID in box and "and the record does not verify: they are no proof of what was answered." in box and PROVEN not in box
    assert "nothing proves that they are the ones that were given" in review


def test_v1_a_browser_that_computes_no_hash_says_whose_word_it_is(console):                                  # noqa: F811
    first, _ = _two(console)
    console.seal()
    console.page.add_init_script("Object.defineProperty(window, 'crypto', { value: {} });")
    box, _review = _told(console, first)
    assert SAID in box and "The instance says that these words have the hash the record holds." in box and PROVEN not in box
    _served(console, words="Hobbern yard is gone.", verified=False)
    assert "NOT the answer this record holds the hash of" in _told(console, first)[0]


# V2 -------------------------------------------------------------------------------------------------------------

def test_v2_the_panel_says_that_the_words_were_not_kept_before_it_offers_a_verdict(console):                 # noqa: F811
    _first, last = _two(console)
    _box, review = _told(console, last)
    assert f"{UNKEPT} {COUNTS}" in review
    assert review.index(UNKEPT) < review.index("Right Wrong Not sure") < review.index("This is about the answer as a whole"), review
    console.page.get_by_role("button", name="Wrong", exact=True).click()
    console.sees("Recorded: wrong.")
    assert console.record(last)["review"]["state"] == "wrong", "and it does count"


def test_v2_an_answer_that_used_no_claim_can_be_judged_and_is_warned_of_alike(console):                      # noqa: F811
    """Until CM-4 no review of it could be recorded, so nothing was said of judging it."""
    lid = console.ask("what is the weather today?")
    _box, review = _told(console, lid)
    assert f"{UNKEPT} {COUNTS}" in review
    console.page.get_by_role("button", name="Right", exact=True).click()
    console.sees("Recorded: right.")
    assert console.record(lid)["review"]["state"] == "right"


# V3 -------------------------------------------------------------------------------------------------------------

def test_v3_the_queue_leads_from_the_oldest_answer_to_the_next_until_none_waits(console):                    # noqa: F811
    first, last = _two(console)
    console.apart()
    console.ask("what is the weather today?")                           # of another conversation, and it used no claim: it does not wait
    page = console.visit("/trace")
    page.get_by_role("button", name="To review, oldest first").click()
    cards = page.locator(".cards .card")
    sync_api.expect(cards).to_have_count(2)
    assert [c.get_attribute("href").split("id=")[1] for c in cards.all()] == [first, last]
    assert ["Its answer can be read" in cards.nth(0).inner_text(), "Its answer cannot be shown" in cards.nth(1).inner_text()] == [True, True]
    cards.nth(0).click()
    console.sees(PROVEN)
    page.get_by_role("button", name="Right", exact=True).click()
    page.get_by_role("button", name="Go to the next one").click()
    sync_api.expect(page.locator(".record h1")).to_contain_text(last)
    sync_api.expect(cards).to_have_count(1)
    page.get_by_role("button", name="Not sure").click()
    page.get_by_role("button", name="Go to the next one").click()
    console.sees("No answer waits for a review that would count.")
    assert [console.record(lid)["review"]["state"] for lid in (first, last)] == ["right", "not_sure"]


def test_v3_a_narrowed_queue_that_matches_nothing_does_not_say_that_nothing_waits(console):                   # noqa: F811
    _two(console)
    for narrowed in ("q=vemplic", "flag=superseded_source", "model=another", "q=vemplic&classification=not%20declared"):
        page = console.visit(f"/trace?review=awaiting&{narrowed}")
        empty = page.locator(".records .empty, .list .empty, main p.empty").first
        sync_api.expect(empty).to_contain_text("Nothing matched among the answers that wait for a review")
        assert "No answer waits" not in page.locator("main").inner_text(), narrowed
    page = console.visit("/trace?review=awaiting")
    sync_api.expect(page.locator(".cards .card")).to_have_count(2)


def test_v3_outside_the_queue_a_review_offers_no_next_one(console):                                          # noqa: F811
    first, _ = _two(console)
    _told(console, first)
    console.page.get_by_role("button", name="Right", exact=True).click()
    console.sees("Recorded: right.")
    assert console.page.get_by_role("button", name="Go to the next one").count() == 0


# V4 -------------------------------------------------------------------------------------------------------------

def test_v4_a_question_nobody_answered_stands_above_the_queue_until_somebody_does(console, monkeypatch):     # noqa: F811
    held = console.state()
    console.ask()
    page = console.visit("/trace?review=awaiting")
    console.sees("This instance asks no questions about single claims: NEXUS_LABEL_QUESTIONS is off.")
    monkeypatch.setenv("NEXUS_LABEL_QUESTIONS", "on")
    console.seal()
    console.ask("what is the weather today?")                                              # the turn that shows it in Ask
    page = console.visit("/trace?review=awaiting")
    card = page.get_by_role("region", name="Is this claim right?")
    sync_api.expect(card).to_contain_text("hobbern yard")
    card.get_by_role("button", name="Right").click()
    sync_api.expect(card).to_contain_text("Recorded: right.")
    posted = [body for path, body in console.posted if path == "/outcome/confirm"]
    assert posted[-1]["references"] == {"belief_ids": [held]} and posted[-1]["confirmed"] is True
    page = console.visit("/trace?review=awaiting")
    sync_api.expect(page.locator(".cards .card")).to_have_count(1)
    assert page.get_by_role("region", name="Is this claim right?").count() == 0
    assert console.client.get("/outcome/questions", headers=H).json()["questions"] == []
