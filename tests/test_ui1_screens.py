"""UI-1 U5 and U6 (run/specs/UI-1.md): the console's Trace and Ask pages, in a real browser over a live instance.

WHAT IS HELD
    S1  A record is found in the list and opened: its question in a box of its own under the record's id, its sources
        with where each came from and what became of it since, its parts with the record's own checks, and the exact
        request, which is byte for byte the one kept.
    S2  The page computes the request's sha256 itself, from the text it shows, and says so when it is not the record's.
    S3  A character that shows nothing or turns the text is drawn as its code and named; markup in a question is text.
    S4  A review goes to the outcome route with the record as its reference, and is said; with no claim used, none is
        offered, and the page says why.
    S5  The evidence file, with the instance's key file, passes `scripts/nexus_verify.py` with no instance, and holds
        only what was ticked; a signature made later and an outside stamp are told as what they are.
    S6  An instance with several levels asks for one, and shows that one alone.
    S7  Each failure has its own sentence: no record yet, no such record, not signed in, no answer, not accepted.
    S8  Ask shows an answer and leads to its trace; what the instance proposes is confirmed at the page's own route;
        what is kept of a question is kept at its record's level, and above UNOFFICIAL no web search is offered.
    S9  In every one of these, no request left the instance and the page threw nothing (`Console.close`).
What the pages say of each kind of record is `tests/test_ui1_said.py`'s. SKIPPED, by name, where Playwright is not
installed; the gate's browser check is the operator's.
"""
from __future__ import annotations

import json
import sys
import zlib
from urllib.parse import parse_qs, urlsplit

import pytest

from tests import _proc
from tests._tracked import REPO

sync_api = pytest.importorskip("playwright.sync_api", reason="no Playwright: these screens are the gate's browser check")

from tests.fixtures import cl_rig                                   # noqa: E402
from tests.test_w16_s1_console_renders import Served, wait_ready    # noqa: E402

TOKEN = "ui1-screens-token"
H = {"Authorization": f"Bearer {TOKEN}"}
HELD = "hobbern yard is at grid twelve"
ASKED = "where is hobbern yard?"


class Provider(cl_rig.Stub):
    """Answers a question about the yard with the yard's words, and any other with none of them."""

    async def stream_chat(self, model, messages, num_ctx):
        asked = messages[-1]["content"]
        yield "Hobbern yard is at grid twelve." if "hobbern" in asked else "Nothing is recorded on that."


class Console:
    """A served instance and a page of it, with every request and error it made."""

    def __init__(self, browser, tmp_path, monkeypatch):
        from fastapi.testclient import TestClient
        from backend.server import create_app, create_services
        monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
        monkeypatch.setenv("NEXUS_STARTUP_PROBE", "off")
        monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
        self.services = create_services(
            kb_db_path=tmp_path / "kb.db", chroma_dir=tmp_path / "chroma", eval_log_path=tmp_path / "m.jsonl",
            archive_db_path=tmp_path / "archive.db", snapshots_dir=tmp_path / "snapshots", provider=Provider())
        app = create_app(self.services)
        self.client = TestClient(app, base_url="http://localhost")
        self.server = Served(app)
        self.context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        self.outside, self.errors, self.posted = [], [], []
        here = urlsplit(self.server.url)

        def route(r):
            where = urlsplit(r.request.url)
            if (where.scheme, where.netloc) == (here.scheme, here.netloc):
                return r.continue_()
            self.outside.append(r.request.url)
            return r.abort()
        self.context.route("**/*", route)
        self.page = self.context.new_page()
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("dialog", lambda d: (self.errors.append(f"dialog {d.message}"), d.dismiss()))
        self.page.on("request", lambda r: self.posted.append((urlsplit(r.url).path, r.post_data_json))
                     if r.method == "POST" else None)

    def close(self):
        self.context.close()
        self.server.stop()
        assert self.outside == [] and self.errors == [], (self.outside, self.errors)

    def post(self, path: str, **body) -> dict:
        answer = self.client.post(path, headers=H, json=body)
        assert answer.status_code == 200, (path, answer.status_code, answer.text[:300])
        return answer.json()

    def state(self, sentence: str = HELD, **marks) -> int:
        return self.post("/kb/assert/confirm", sentence=sentence, confirmed=True, **marks)["beliefs"][0]["belief_id"]

    def ask(self, message: str = ASKED, **more) -> str:
        """One turn, by the API; its record's id."""
        answer = self.client.post("/chat", headers=H, json={"message": message, **more})
        return next(data["lineage_id"] for event, data in cl_rig._frames(answer) if event == "done")

    def relayed(self, document: dict, **more) -> str:
        """The record of an exchange a harness sent through the interceptor; its id."""
        import hashlib
        import json
        from backend.memory.lineage import REQUEST_ENCODING_HTTP_BODY
        raw = json.dumps(document, ensure_ascii=False).encode("utf-8")
        return self.services.lineage.record_turn(**{
            "query": "", "injected": [], "contradictions": [], "model_id": "m", "response_text": "", "prompt_prefix": "",
            "record_scope": "intercepted", "request_hash": hashlib.sha256(raw).hexdigest(), "request_body": raw,
            "request_body_encoding": REQUEST_ENCODING_HTTP_BODY, **more}).lineage_id

    def record(self, lid: str) -> dict:
        return self.client.get(f"/lineage/{lid}", headers=H).json()

    def seal(self) -> None:
        self.post("/kairos/cycle")

    def visit(self, path: str):
        self.page.goto(self.server.url + path, wait_until="load")
        assert wait_ready(self.page, "document.documentElement.dataset.ready === 'yes'"), f"{path} never became ready"
        return self.page

    def apart(self) -> None:
        """The next question is of another conversation: nothing earlier is part of what its model is shown."""
        from backend.loop.state import NexusLoopState
        self.services.state = NexusLoopState()

    def asked(self):
        """The opened record's question, or why it has none, in the box that says whose words they are."""
        return self.page.locator(".record .question p")

    def sees(self, text: str, timeout: int = 10_000) -> None:
        sync_api.expect(self.page.locator("main")).to_contain_text(text, timeout=timeout)


@pytest.fixture(scope="module")
def browser():
    sync_api.expect.set_options(timeout=20_000)      # a busy machine is slow; what must be quick says so (`sees`, W4)
    try:
        with sync_api.sync_playwright() as pw:
            chromium = pw.chromium.launch()
            yield chromium
            chromium.close()
    finally:
        sync_api.expect.set_options(timeout=5_000)


@pytest.fixture
def console(browser, tmp_path, monkeypatch):
    made = Console(browser, tmp_path, monkeypatch)
    try:
        yield made
    finally:
        made.close()


# S1 -------------------------------------------------------------------------------------------------------------

def test_s1_a_record_is_found_and_opened_and_shows_exactly_what_the_model_was_shown(console):
    old = console.state()
    lid = console.ask(accountable="j. rivera", work_unit="case-7")
    other = console.ask("what is the weather today?")
    # the source is replaced after the answer: an act on the claim, not on the record
    console.post("/outcome/confirm", event_type="correction", decision="superseded", direction="contradicting",
                 references={"belief_ids": [old]}, magnitude=0.0, notes="superseded_by: grid nine", confirmed=True)
    page = console.visit("/trace")
    cards = page.locator(".cards .card")
    sync_api.expect(cards).to_have_count(2)
    assert parse_qs(urlsplit(page.url).query)["id"] == [other], "the newest is opened when none is asked for"

    page.get_by_role("searchbox", name="Search the records").fill("hobbern")
    sync_api.expect(cards).to_have_count(1)
    sync_api.expect(cards.first).to_contain_text("1 source superseded since")
    cards.first.click()
    record = page.get_by_role("article", name="Record")
    sync_api.expect(record.get_by_role("heading", level=1)).to_have_text(f"Record {lid}")
    sync_api.expect(console.asked()).to_have_text(ASKED)
    assert parse_qs(urlsplit(page.url).query)["id"] == [lid]
    for said in ("Accountable: j. rivera (as stated, not checked)", "work unit case-7", "Classification not declared",
                 "1 source found in memory", "a source this turn was given has been superseded"):
        sync_api.expect(record).to_contain_text(said)
    row = record.get_by_role("row").nth(1)
    for said in ("hobbern yard", "Stated by a person", "Superseded since", "Yes"):
        sync_api.expect(row).to_contain_text(said)

    kept = console.client.get(f"/lineage/{lid}/request", headers=H).json()
    record.get_by_role("button", name="By part").click()
    parts = record.locator(".part")
    sync_api.expect(parts).to_have_count(len(kept["parts"]))
    assert [p.locator("strong").inner_text() for p in parts.all()] == ["Instructions", "What NEXUS added", "The question"]
    assert record.locator(".part .check.good").count() == 3 and record.locator(".check.bad").count() == 0
    record.get_by_role("button", name="Exact request").click()
    sync_api.expect(record.locator(".computed.same")).to_contain_text(kept["request_hash"])
    assert record.locator("pre.exact").evaluate("e => e.textContent") == kept["raw"] and kept["complete"] is True

    page.go_back()                                       # the record before it, as the address says
    sync_api.expect(console.asked()).to_have_text("what is the weather today?")


def test_s1_the_list_reads_further_back_and_says_how_far_it_got(console, monkeypatch):
    from backend import traces
    monkeypatch.setattr(traces, "READ_MAX", 2)
    first = console.ask()
    for n in range(4):
        console.ask(f"what of number {n}?")
    page = console.visit("/trace?q=hobbern")
    console.sees("Nothing matched in the newest 2 records, back to")
    page.get_by_role("button", name="Read further back").click()
    console.sees("Nothing matched in the newest 4 records, back to")
    page.get_by_role("button", name="Read further back").click()
    card = page.locator(".cards .card")
    sync_api.expect(card).to_have_count(1)
    assert first in card.get_attribute("href")


# S2 -------------------------------------------------------------------------------------------------------------

def test_s1_back_puts_the_search_that_page_was_reached_with_in_the_box_again(console):
    console.state()
    console.ask()
    first = console.ask("who runs the vemplic yard?")
    page = console.visit("/trace?q=vemplic")
    page.locator(".card", has_text="vemplic").click()
    page.get_by_role("searchbox").fill("where")
    sync_api.expect(page.locator(".cards .card")).to_contain_text(["where is hobbern yard?"])
    page.locator(".card", has_text="where is hobbern").click()
    page.get_by_role("searchbox").fill("yard")
    sync_api.expect(page.locator(".cards .card")).to_have_count(2)
    page.go_back()
    sync_api.expect(page.get_by_role("searchbox")).to_have_value("where")
    sync_api.expect(page.locator(".cards .card")).to_have_count(1)
    page.go_back()
    sync_api.expect(page.get_by_role("searchbox")).to_have_value("vemplic")
    sync_api.expect(page.locator(".cards .card")).to_have_attribute("href", f"/trace?id={first}")
    page.go_forward()
    sync_api.expect(page.get_by_role("searchbox")).to_have_value("where")
    page.go_forward()
    sync_api.expect(page.get_by_role("searchbox")).to_have_value("yard")


def test_s1_what_is_typed_as_a_search_starts_stays_in_the_box(console):
    """The search is asked for and the box is typed in before the page has drawn either."""
    console.state()
    console.ask()
    page = console.visit("/trace")
    page.get_by_role("searchbox").evaluate("""async (box) => {
        const type = (words) => { box.value = words; box.dispatchEvent(new Event("input", { bubbles: true })); };
        const drawn = () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
        type("where"); await drawn();
        box.form.requestSubmit(); type("where is");
    }""")
    assert wait_ready(page, "new URLSearchParams(location.search).get('q') === 'where is'"), "the longer search was asked for"
    sync_api.expect(page.get_by_role("searchbox")).to_have_value("where is")


def test_s1_a_source_whose_prominence_nobody_recorded_is_shown_with_none(console):
    """A record of an older build, or of another harness, may lack it: the page says so and shows the rest."""
    console.state()
    lid = console.ask()

    def without(route):
        got = route.fetch().json()
        for source in got["injected"]:
            del source["weight_at_injection"]
        route.fulfill(json=got)
    console.context.route(f"**/lineage/{lid}", without)
    page = console.visit(f"/trace?id={lid}")
    sync_api.expect(page.locator("tbody .number")).to_have_text("Not recorded")
    sync_api.expect(page.locator("#did")).to_be_visible()


def test_s2_a_copy_that_is_not_the_records_request_is_said_by_the_page_itself(console):
    lid = console.ask()
    held = console.record(lid)["request_hash"]
    conn = console.services.store.conn
    conn.execute("UPDATE request_bodies SET body = ? WHERE request_hash = ?",
                 (zlib.compress(b'[{"content":"something else","role":"user"}]'), held))
    conn.commit()
    page = console.visit(f"/trace?id={lid}")
    console.sees("these bytes do not hash to the record's request_hash")
    sync_api.expect(console.asked()).to_have_text("The kept request does not match the record's hash.")
    assert "every message that was sent" not in page.locator(".record").inner_text()
    page.get_by_role("button", name="By part").click()
    sync_api.expect(page.locator(".check.bad")).to_have_text("does not match the record's query_hash")
    assert page.locator(".check.good").count() == 0
    page.get_by_role("button", name="Exact request").click()
    sync_api.expect(page.locator(".computed.other")).to_contain_text("it is NOT the one the record holds")
    assert page.locator(".computed.same").count() == 0
    sync_api.expect(page.locator("pre.exact")).to_contain_text("something else")


def test_s2_the_page_works_the_hash_out_from_the_text_it_shows_and_takes_nobodys_word_for_it(console):
    lid = console.ask()

    def altered(route):
        answer = route.fetch()
        body = answer.json()
        assert body["verified"] is True and "hobbern" in body["raw"]
        route.fulfill(response=answer, json={**body, "raw": body["raw"].replace("hobbern", "vemplic")})
    console.context.route(f"**/lineage/{lid}/request", altered)
    page = console.visit(f"/trace?id={lid}")
    page.get_by_role("button", name="Exact request").click()
    sync_api.expect(page.locator("pre.exact")).to_contain_text("vemplic")
    sync_api.expect(page.locator(".computed.other")).to_contain_text("it is NOT the one the record holds")


# S3 -------------------------------------------------------------------------------------------------------------

def test_s3_a_character_that_shows_nothing_is_drawn_and_markup_is_text(console):
    planted = "where is it?\u202e\u200b\U000e0041\u3164\ufe0f <img src=x onerror=alert(1)><b>bold</b>"
    lid = console.ask(planted)
    page = console.visit(f"/trace?id={lid}")
    sync_api.expect(console.asked()).to_have_text("where is it?U+202EU+200BU+E0041U+3164U+FE0F <img src=x onerror=alert(1)><b>bold</b>")
    assert console.asked().locator(".unseen").evaluate_all("all => all.map(e => e.title)") == [
        "right-to-left override", "zero-width space", 'tag character, which spells "A"', "a character that shows nothing",
        "variation selector 16"], "a letter that is blank, and a mark, are neither format nor control characters"
    page.get_by_role("button", name="By part").click()
    asked = page.locator(".part").last
    sync_api.expect(asked.get_by_role("note")).to_contain_text("5 characters here show nothing on a screen")
    page.get_by_role("button", name="Exact request").click()
    sync_api.expect(page.locator(".computed.same")).to_be_visible()
    assert page.locator("main img, main b").count() == 0
    sync_api.expect(page.locator(".card .unseen").first).to_be_visible()


def test_s3_a_record_gives_the_last_words_a_person_wrote_as_its_card_does(console):
    """A harness's request most often ends with a tool's result, sent as a user's: no one asked that."""
    lid = console.relayed({"model": "m", "messages": [
        {"role": "user", "content": "find the yard"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "find", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "grid twelve"}]}]})
    page = console.visit(f"/trace?id={lid}")
    sync_api.expect(page.get_by_role("region", name="The last words sent as a user's").locator("p")).to_have_text("find the yard")
    sync_api.expect(page.locator(".card-question")).to_have_text("find the yard")
    page.get_by_role("button", name="By part").click()
    sync_api.expect(page.locator(".part").last).to_contain_text("grid twelve")


#: The text on the page that shows nothing or turns what follows it, and the text from outside that stands in no box of
#: its own: in one, it can neither turn nor cover the page's words beside it.
LOOSE = """() => {
  const unseen = /[\\p{Cc}\\p{Cf}\\p{Cs}\\p{Co}\\p{Cn}\\p{Zl}\\p{Zp}\\p{Default_Ignorable_Code_Point}\\u2800]/u;
  const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), found = {raw: [], loose: [], boxed: 0};
  for (let node = texts.nextNode(); node; node = texts.nextNode()) {
    if (unseen.test(node.data.replace(/[\\n\\t]/g, ""))) found.raw.push(node.data);
    if (!node.data.includes("plant")) continue;
    const box = node.parentElement.closest(".card-question") || node.parentElement.closest(".outside, .exact");
    const drawn = box && getComputedStyle(box);
    if (drawn && ["clip", "hidden", "auto"].includes(drawn.overflowY) && drawn.display !== "inline") found.boxed += 1;
    else found.loose.push(node.data);
  }
  return found;
}"""


def test_s3_nothing_from_outside_can_turn_or_cover_the_pages_own_words(console):
    """Each of a record's outside words, with a character that turns the text after it and marks that pile up."""
    def plant(name: str) -> str:
        return f"plant {name}\u202e\u2066" + "\u0301" * 60
    held = console.state()
    lid = console.relayed(
        {"model": plant("model"), plant("field"): 1, "messages": [{"role": plant("role"), "content": plant("earlier")},
                                                                  {"role": "user", "content": plant("question")}]},
        model_id=plant("model"), work_unit_id=plant("unit"), scope=plant("scope"), accountable_identity=plant("person"),
        injected=[{"belief_id": held, "weight_at_injection": 0.9, "tier_at_injection": 1, "cited": True}])
    conn = console.services.lineage.conn
    conn.execute("UPDATE triples SET subject = ?, archived = 1, archive_reason = ? WHERE id = ?",
                 (plant("source"), plant("reason"), held))
    conn.commit()
    console.services.lineage.action_requested({
        "action_id": "a1", "kind": plant("tool"), "evidence_class": "intercepted", "method": "POST", "target": plant("target"),
        "request_hash": "0" * 64, "credentials_json": "[]", "lineage_id": lid, "trigger_route": "intercept:/v1/messages",
        "accountable_identity": None, "identity_mechanism": None, "identity_salt": None, "identity_commitment": None,
        "signature_key_id": None, "signature": None, "requested_at": 1.0, "state": "completed"})
    page = console.visit(f"/trace?id={lid}")
    names = {"model", "unit", "scope", "person", "source", "reason", "tool", "target", "question"}
    for view, more in (("By source", names), ("By part", names - {"source", "reason"} | {"role", "earlier", "field"}),
                       ("Exact request", names - {"source", "reason"})):
        page.get_by_role("button", name=view).click()
        console.sees("plant model")
        shown = page.locator("main").inner_text()
        assert {name for name in more if f"plant {name}" not in shown} == set(), f"{view}: each is on the page"
        found = page.evaluate(LOOSE)
        assert found["raw"] == [] and found["loose"] == [] and found["boxed"] >= len(more), (view, found)


# S4 -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("button,decision,direction", [
    ("Right", "right", "confirming"), ("Wrong", "wrong", "contradicting"), ("Not sure", "not_sure", "neutral")])
def test_s4_a_review_is_recorded_against_the_record_and_said(console, button, decision, direction):
    console.state()
    lid = console.ask()
    page = console.visit(f"/trace?id={lid}")
    console.sees("This is about the answer as a whole, and says nothing of any claim.")
    assert console.posted == [], "nothing is sent before the click"
    page.get_by_role("button", name=button, exact=True).click()
    console.sees(f"Recorded: {button.lower()}.")
    assert console.posted == [("/outcome/confirm", {
        "event_type": "review", "decision": decision, "direction": direction, "references": {"lineage_id": lid, "about": "answer"},
        "magnitude": 0, "confirmed": True})]
    assert console.record(lid)["review"]["state"] == decision
    sync_api.expect(page.locator(".card .reviewed")).to_have_text(f"Reviewed: {button.lower()}")


@pytest.mark.parametrize("sentences, card, did, counted", [
    ([HELD], "1 source, use not recorded", "The record does not say whether the answer used its one source.",
     "The record does not say which claims the answer used: it may have used this one."),
    ([HELD, "brastor gate is at grid nine"], "2 sources, use not recorded",
     "The record does not say which of its 2 sources the answer used.",
     "The record does not say which claims the answer used: it may have used any of these."),
], ids=["one", "two"])
def test_s4_a_record_from_before_use_was_recorded_says_so_and_can_be_reviewed(console, sentences, card, did, counted):
    """The first builds' records have no used flag: every claim one was shown can be judged beside it."""
    shown = [console.state(sentence) for sentence in sentences]
    old = console.services.lineage.record_turn(
        query=ASKED, contradictions=[], model_id="an-older-model", response_text="At grid twelve.", prompt_prefix="P",
        injected=[{"belief_id": b, "weight_at_injection": 0.9} for b in shown])
    page = console.visit(f"/trace?id={old.lineage_id}")
    sync_api.expect(page.locator(".card")).to_contain_text(card)
    console.sees(did)
    console.sees(counted)
    assert page.locator("tbody tr td:nth-child(4)").all_inner_texts() == ["Not recorded"] * len(shown)
    for claim in page.locator(".judged li").all():
        claim.get_by_role("button", name="This is right").click()
        sync_api.expect(claim.locator(".said")).to_have_text("Recorded: this claim is right.")
    from backend.learn import labels
    assert {label.claim_id for label in labels.labels(console.services.store.conn) if label.kind == labels.OUTCOME} == set(shown), "each claim is labelled"


def test_s4_with_no_claim_used_there_is_none_to_judge_and_the_answer_can_be(console):
    page = console.visit(f"/trace?id={console.ask('what is the weather today?')}")
    console.sees("so there is no claim here to judge")
    assert all(page.get_by_role("button", name=name, exact=True).is_enabled() for name in ("Right", "Wrong", "Not sure"))
    assert page.get_by_role("button", name="This is right").count() == 0


# S5 -------------------------------------------------------------------------------------------------------------

def test_s5_the_evidence_file_is_checked_with_no_instance_and_holds_only_what_was_ticked(console, tmp_path):
    console.state()
    lid = console.ask(accountable="j. rivera")
    page = console.visit(f"/trace?id={lid}")
    console.sees("The record is not sealed yet. Evidence can be made of it once it is.")
    console.seal()
    page.reload()
    console.sees("signed as it was sealed")
    console.sees("No outside authority has stamped when: its time is this instance's own word.")
    assert page.get_by_text("the file cannot say so").count() == 0, "nothing was marked since"
    page.get_by_role("checkbox", name="The model", exact=True).uncheck()
    page.get_by_role("checkbox", name="Who is accountable for it").check()
    files = {}
    for button in ("Make the evidence file", "Make the instance's key file"):
        with page.expect_download() as made:
            page.get_by_role("button", name=button).click()
        files[button] = tmp_path / made.value.suggested_filename
        made.value.save_as(files[button])
    evidence, key = files.values()
    assert set(json.loads(evidence.read_text(encoding="utf-8"))["disclosed"]) == {"ts", "accountable_identity"}
    ran = _proc.run([sys.executable, "-I", "-X", "utf8", str(REPO / "scripts" / "nexus_verify.py"), str(evidence),
                     "--identity", str(key)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert ran.returncode == 0 and "nexus-verify: VERIFIED" in ran.stdout, ran.stdout + ran.stderr
    assert 'DISCLOSED accountable_identity = "j. rivera"' in ran.stdout and "model_id" not in ran.stdout


def test_s5_a_later_signature_and_an_outside_stamp_are_told_as_what_they_are(console):
    """A block appended unsigned is signed when evidence is first asked for; an authority's stamp is shown, not checked here."""
    lid = console.ask()
    console.seal()

    def otherwise(route):
        got = route.fetch().json()
        route.fulfill(json={**got, "signatures": [{**got["signatures"][0], "signed": "issue"}], "anchors": [{"block_index": 1}]})
    console.context.route(f"**/lineage/{lid}/credential", otherwise)
    console.visit(f"/trace?id={lid}")
    console.sees("signed after it was sealed, when this evidence was asked for")
    console.sees("It carries an outside authority's stamp of when, which talima-verify checks with that authority's certificate.")


def test_s5_the_evidence_of_a_disposed_record_offers_what_is_left_of_it(console, tmp_path):
    lid = console.ask(accountable="j. rivera")
    console.seal()
    console.services.lineage.tombstone(lid, chain=console.services.archive_chain, reason="a request for erasure",
                                       actor={"id": "steward-1", "role": "steward", "source": "test"})
    page = console.visit(f"/trace?id={lid}")
    button = page.get_by_role("button", name="Make the evidence file")
    sync_api.expect(button).to_be_visible()
    assert page.locator("input[name=disclose]").evaluate_all("all => all.map(e => e.value)") == ["ts", "injected", "lineage_id"]
    with page.expect_download() as made:
        button.click()
    made.value.save_as(tmp_path / "evidence.json")
    assert set(json.loads((tmp_path / "evidence.json").read_text(encoding="utf-8"))["disclosed"]) == {"ts"}


# S6 -------------------------------------------------------------------------------------------------------------

def test_s6_an_instance_with_several_levels_asks_for_one_and_shows_it_alone(console):
    plain = console.ask("what is the weather today?")
    marked = console.ask("what is the vemplic mast?", classification="SECRET")
    console.apart()
    page = console.visit("/trace")
    console.sees("This instance holds records at several levels, and a list shows one. Choose it:")
    assert page.locator(".cards .card").count() == 0
    chooser = page.locator("select[name=classification]")
    assert chooser.locator("option").all_inner_texts() == ["Choose a level", "SECRET", "not declared"]
    for level, lid in (("SECRET", marked), ("not declared", plain)):
        chooser.select_option(level)
        card = page.locator(".cards .card")
        sync_api.expect(card).to_have_count(1)
        sync_api.expect(card).to_have_attribute("href", f"/trace?id={lid}")
    page = console.visit(f"/trace?id={marked}&classification=SECRET")
    sync_api.expect(page.locator(".record .badge.level")).to_have_text("SECRET")


def test_s6_a_record_whose_source_was_marked_since_says_so_and_is_listed_at_that_marking(console):
    console.state()
    lid = console.ask()
    late = "Its classification was not declared when it was written. One of its sources has been marked SECRET since."
    page = console.visit(f"/trace?id={lid}")
    sync_api.expect(page.locator(".record .badge", has_text="Classification not declared")).to_be_visible()
    assert page.locator(".record .warn").count() == 0
    console.state(classification="SECRET")
    page = console.visit(f"/trace?id={lid}")
    sync_api.expect(page.locator(".record .warn")).to_have_text(late)
    sync_api.expect(page.locator(".record .badge.level")).to_have_text("SECRET")
    sync_api.expect(page.locator(".cards .card")).to_have_attribute("href", f"/trace?id={lid}")
    sync_api.expect(page.locator("tbody")).to_contain_text("Classification: none then, SECRET now")
    console.seal()
    page = console.visit(f"/trace?id={lid}")
    console.sees("This record is at SECRET now, and the file cannot say so. It carries what was sealed, with no classification in it.")


# S7 -------------------------------------------------------------------------------------------------------------

def test_s7_each_failure_has_its_own_sentence(console):
    page = console.visit("/trace")
    console.sees("No record yet. Ask a question, and its record appears here.")
    console.ask()
    page = console.visit("/trace?id=nobody")
    console.sees("This instance holds no record with that id.")
    page = console.visit("/trace?flag=gleaming")
    console.sees("The instance did not accept this: unknown flag. It takes: any, superseded_source, ")
    page = console.visit("/trace?q=zzz")
    console.sees("Nothing matched, in the whole record.")
    console.context.clear_cookies()
    page.get_by_role("searchbox").fill("yard")
    console.sees("This page is not signed in to the instance. Reload the page to sign in.")
    page.route("**/lineage/search*", lambda r: r.abort())
    page.get_by_role("searchbox").fill("yards")
    console.sees("The instance did not answer. Check that it is running, then try again.")


def test_s7_a_record_with_no_kept_request_says_why(console, monkeypatch):
    monkeypatch.setenv("NEXUS_KEEP_REQUESTS", "off")
    page = console.visit(f"/trace?id={console.ask()}")
    sync_api.expect(console.asked()).to_have_text("No request was kept: keeping was off.")
    page.get_by_role("button", name="Exact request").click()
    console.sees("NEXUS_KEEP_REQUESTS was off when the record was written, so no request was kept.")


# S8 -------------------------------------------------------------------------------------------------------------

def _type(page, text: str) -> None:
    page.get_by_role("textbox", name="Your question").fill(text)
    page.get_by_role("button", name="Ask", exact=True).click()


def test_s8_ask_shows_the_answer_and_leads_to_its_trace(console):
    console.state(classification="OFFICIAL")
    page = console.visit("/")
    page.locator("select[name=classification]").select_option("OFFICIAL")
    page.locator("input[name=work_unit]").fill("case-7")
    page.locator("input[name=accountable]").fill("j. rivera")
    _type(page, ASKED)
    console.sees("Hobbern yard is at grid twelve.")
    console.sees("It was shown 1 source from memory and uses the words of 1.")
    sync_api.expect(page.locator(".rests .badge.level")).to_have_text("OFFICIAL")
    page.get_by_role("link", name="See what the model was shown").click()
    sync_api.expect(console.asked()).to_have_text(ASKED)
    held = console.record(parse_qs(urlsplit(page.url).query)["id"][0])
    assert (held["classification"], held["work_unit_id"], held["accountable_identity"]) == ("OFFICIAL", "case-7", "j. rivera")


def test_s8_ask_says_that_earlier_turns_are_shown_to_the_model_and_counts_no_answers(console):
    """What was said since the instance started is part of what it is shown, and nothing on the page says so but this.
    It counts turns: one whose model's server failed was no answer, and its question is in the conversation too."""
    page = console.visit("/")
    sync_api.expect(page.get_by_role("button", name="Ask")).to_be_visible()
    assert "since it started" not in page.locator("main").inner_text()
    console.ask(); console.ask("what is hobbern yard like?")
    console.visit("/")
    console.sees("This instance has completed 2 turns since it started, and what was said in the latest of them can be part of what the model is shown.")


def test_s8_what_is_stated_is_kept_only_when_confirmed_and_with_the_questions_marking(console):
    page = console.visit("/")
    page.locator("select[name=classification]").select_option("SECRET")
    _type(page, "The vemplic mast is at grid nine.")
    offer = page.get_by_role("region", name="Keep this as something you stated?")
    sync_api.expect(offer).to_contain_text("As this answer's record is, it would be marked SECRET")
    kept = lambda: console.services.store.conn.execute(                                          # noqa: E731
        "SELECT COUNT(*) AS n FROM triples WHERE source = 'human_assertion'").fetchone()["n"]
    assert kept() == 0 and [path for path, _ in console.posted] == ["/chat"]
    offer.get_by_role("button", name="Keep it").click()
    sync_api.expect(offer).to_contain_text("Kept, as 1 claim.")
    assert console.posted[-1][0] == "/kb/assert/confirm" and console.posted[-1][1]["classification"] == "SECRET"
    assert kept() == 1 and console.services.store.turn_levels() == ["SECRET"]


def test_s8_a_claims_question_goes_to_the_pages_own_route_whatever_the_offer_names(console):
    bid = console.state()
    answers = {say: {"event_type": "label_question", "decision": say, "direction": to, "references": {"belief_ids": [bid]},
                     "magnitude": 0.0, "confirmed": True} for say, to in (("right", "confirming"), ("wrong", "contradicting"))}
    console.services.pending_alerts.append({                     # where the idle cycle queues one, for the next turn
        "event": "kb_pressure_alert", "type": "label_question", "action": "proposed", "domain": "kb",
        "endpoint": "/kb/dedup/confirm", "belief_id": bid, "subject": "hobbern yard", "relation": "is_a",
        "object": "at grid twelve", "source": "human_assertion", "rests_on": 2, "answers": answers})
    page = console.visit("/")
    _type(page, "what is the weather today?")
    card = page.get_by_role("region", name="Is this claim right?")
    sync_api.expect(card).to_contain_text("It was given as a source in 2 turns.")
    card.get_by_role("button", name="Wrong").click()
    sync_api.expect(card).to_contain_text("Recorded: wrong.")
    assert console.posted[-1] == ("/outcome/confirm", {**answers["wrong"], "magnitude": 0})


def test_s8_a_web_search_is_asked_for_by_name_and_never_for_a_marked_question(console):
    page = console.visit("/")
    page.locator("select[name=classification]").select_option("SECRET")
    _type(page, "what is the latest vemplic news today?")
    card = page.get_by_role("region", name="A web search could help")
    sync_api.expect(card).to_contain_text("so this page does not offer it for a record at SECRET")
    assert card.get_by_role("button").all_inner_texts() == ["Dismiss"]
    console.apart()
    page = console.visit("/")
    _type(page, "what is the latest quillon news today?")
    card = page.get_by_role("region", name="Search the web for this?")
    sync_api.expect(card).to_contain_text("These words leave this instance")
    sync_api.expect(card.get_by_label("The words that will be sent")).to_have_value("what is the latest quillon news today?")
    card.get_by_role("button", name="Search and ask again").click()
    sync_api.expect(page.locator(".turn")).to_have_count(2)
    sync_api.expect(page.locator(".turn[data-state=answered]")).to_have_count(2)
    sent = [(path, body.get("query") or body.get("message")) for path, body in console.posted][-3:]
    assert sent == [(path, "what is the latest quillon news today?") for path in ("/chat", "/search/confirm", "/chat")]


def test_s8_an_answer_that_never_finished_is_said_and_so_is_a_refusal(console, monkeypatch):
    page = console.visit("/")
    page.locator("input[name=scope]").fill("x" * 5000)
    _type(page, ASKED)
    sync_api.expect(page.locator(".turn .failure")).to_contain_text(
        "The instance did not accept this: scope too long. It takes at most")
    page.locator("input[name=scope]").fill("")

    async def broken(self, model, messages, num_ctx):
        raise OSError("the model is not there")
        yield ""
    monkeypatch.setattr(Provider, "stream_chat", broken)
    _type(page, ASKED)
    sync_api.expect(page.locator(".turn .failure").last).to_contain_text("No finished answer came back. Traces shows whether the question was recorded; if the instance failed, its log says why.")
