"""CM-3 (run/specs/CM-3.md): a person's own statement, noticed in plain words, shaped, or written in three boxes.

WHAT IS HELD
    S1  The forty registered sentences (tests/fixtures/cm3_sentences.json): each of the thirty is offered, as a row or with all three
        boxes filled; none of the ten is. The table is printed.
    S2  How a sentence with a plain verb is read into the boxes, for the operator's own examples and for each rule the reading has. No
        such sentence makes a row that is ready to keep: English read by a list of words is a guess, and the person sees it.
    S3  What the rule built on "is" shaped before CM-3 it shapes the same: the rows here are the ones `a843eed` made.
    S4  A hedge is refused as it was, but for "mayor" and the month of May where a date is written around it.
    S5  Two facts in one sentence: the first alone is suggested beside the whole, unless it would be left open.
    S6  The offer a turn makes carries the form or the shorter row only where there is one, in the form they would be stored.
    S7  `POST /kb/assert/shape` says what would be kept, or the gate's reason; it makes no statement that writes, and asks no
        model. What it says is what the confirm then keeps.
    S8  `POST /kb/assert/confirm` takes the three parts: the same gate, class, weight, tier, marks and work unit as a sentence's,
        nothing without `confirmed: true`, and a refusal recorded as the others are.
    S9  No word is lost: every word of the sentence stands in one of the boxes, and a number keeps its point.
    S10 An order, an indirect question or a doubt that nothing but a plain verb would notice is not offered.
    S11 No text a client sends makes the reading slow.
WHAT IS NOT HELD
    The page: tests/test_cm3_screens.py. That a reading is right: it is a guess, and stands in boxes for the person to change. And
    that a row of the rule built on "is" is: `The lab uses Celsius and | is | in Leeds` is its reading of that sentence, as before.
"""
from __future__ import annotations

import json
import time

import pytest

from backend.kb.assertion import AssertedTriple, assertion_triples, detect_assertions, looks_like_assertion, one_fact, read_of
from tests._tracked import REPO
from tests.fixtures import cl_rig

SAID = json.loads((REPO / "tests" / "fixtures" / "cm3_sentences.json").read_text(encoding="utf-8"))
JOINED = "NEXUS stores its records in SQLite but will run on Postgres also."


def rows(sentence: str) -> list:
    return [(t.subject, t.relation, t.object) for t in assertion_triples(sentence)]


# ---------------------------------------------------------------- S1

def test_s1_the_forty_registered_sentences():
    assert (len(SAID["offer"]), len(SAID["never"])) == (30, 10)
    row = boxes = 0
    print()
    for sentence in SAID["offer"]:
        (candidate,) = detect_assertions(sentence)
        shaped, read = rows(sentence), read_of(sentence)
        assert shaped or all(read.values()), sentence
        row, boxes = row + bool(shaped), boxes + (not shaped)
        print(f"  {'a row    ' if shaped else 'the boxes'}  {' | '.join(shaped[0] if shaped else read.values()):70s}  {candidate.reason}")
    assert [s for s in SAID["never"] if detect_assertions(s)] == []
    print(f"  {row} have a row, {boxes} open the boxes filled in, 0 of 10 offered that should not be")
    assert (row, boxes) == (5, 25), "the rows are the ones there were before CM-3"


# ---------------------------------------------------------------- S2, S3

@pytest.mark.parametrize("sentence, row", [
    ("NEXUS runs on an RTX 3060.", ("NEXUS", "runs on", "an RTX 3060")),
    ("NEXUS uses Ollama", ("NEXUS", "uses", "Ollama")),
    ("Dana lives in Leeds.", ("Dana", "lives in", "Leeds")),
    ("The gate takes 74 minutes.", ("The gate", "takes", "74 minutes")),
    ("Learning has been frozen since 1 October 2026.", ("Learning", "has been", "frozen since 1 October 2026")),
    ("The bicycle belongs to Dana.", ("The bicycle", "belongs to", "Dana")),
    ("The house has two doors.", ("The house", "has", "two doors")),
    ("The engine never uses the cloud.", ("The engine", "never uses", "the cloud")),
    ("The gate usually takes 74 minutes.", ("The gate", "usually takes", "74 minutes")),
    ("NEXUS no longer uses Chroma.", ("NEXUS", "no longer uses", "Chroma")),
    ("The roof has already been repaired twice.", ("The roof", "has already been", "repaired twice")),
    ("Learning has not been switched on yet.", ("Learning", "has not been", "switched on yet")),
    (JOINED, ("NEXUS", "stores", "its records in SQLite but will run on Postgres also")),
    ("Dana moved to Leeds and has two dogs.", ("Dana moved to Leeds and", "has", "two dogs")),
])
def test_s2_a_plain_verb_fills_the_boxes_and_makes_no_row(sentence, row):
    assert looks_like_assertion(sentence)[0] and tuple(read_of(sentence).values()) == row and rows(sentence) == []


@pytest.mark.parametrize("sentence, read", [
    ("It takes an hour.", {"subject": "", "relation": "takes", "object": "an hour"}),
    ("Renal clearance accounted for 18% of the total.", {"subject": "Renal clearance", "relation": "accounted for", "object": "18% of the total"}),
    ("About 412ms in the placebo arm.", {"subject": "", "relation": "", "object": "About 412ms in the placebo arm"}),
])
def test_s2_what_is_noticed_and_not_shaped_is_read_as_far_as_it_goes(sentence, read):
    assert looks_like_assertion(sentence)[0] and rows(sentence) == [] and read_of(sentence) == read


@pytest.mark.parametrize("sentence", ["Our stores sell bread.", "The supports hold the roof up.", "Dana's uses for it vary a lot."])
def test_s2_a_verb_that_is_a_noun_there_is_none(sentence):
    assert detect_assertions(sentence) == []


@pytest.mark.parametrize("sentence, row", [
    ("The meeting room is on the second floor.", ("The meeting room", "is", "on the second floor")),
    ("The contract was signed on 3 March 2026.", ("The contract", "was", "signed on 3 March 2026")),
    ("Our two sites are Leeds and Cork.", ("Our two sites", "are", "Leeds and Cork")),
    ("The pump showed 4.2 bar this morning.", ("The pump", "showed", "4.2 bar this morning")),
    ("The mean QTc change was 11.4ms at 600mg.", ("The mean QTc change", "was", "11.4ms at 600mg")),
    ("At the 600mg dose, the mean change was 11.4ms, exceeding the threshold.", ("the mean change at 600mg dose", "was", "11.4ms")),
    ("The lab that uses Celsius is in Leeds.", ("The lab that uses Celsius", "is", "in Leeds")),
    ("It is 5 degrees in the hall.", ("It", "is", "5 degrees in the hall")),
    ("The stores are open until nine.", ("The stores", "are", "open until nine")),
    ("The uses of iron are many.", ("The uses of iron", "are", "many")),
    ("Baseline QTc measured 412ms in the placebo arm.", ("Baseline QTc", "measured", "412ms in the placebo arm")),
    ("The kit that contains a torch and a map is in the hall.", ("The kit that contains a torch and a map", "is", "in the hall")),
    ("The server that runs on Debian and hosts the archive was replaced in March.", ("The server that runs on Debian and hosts the archive", "was", "replaced in March")),
    ("The grocery stores and pharmacies are open until nine.", ("The grocery stores and pharmacies", "are", "open until nine")),
    ("Dose increases and decreases were reported in 12 patients.", ("Dose increases and decreases", "were", "reported in 12 patients")),
    ("Dana, who lives in Leeds and works in York, is the treasurer.", ("Dana, who lives in Leeds and works in York", "is", "the treasurer")),
    ("Everyone who uses the lift and the stairs was told on 4 June.", ("Everyone who uses the lift and the stairs", "was", "told on 4 June")),
    ("Patients whose dose increases and then falls are excluded.", ("Patients whose dose increases and then falls", "are", "excluded")),
    ("The dog that has fleas and the cat were treated in March.", ("The dog that has fleas and the cat", "were", "treated in March")),
    ("The mean of increases and decreases was 4 units.", ("The mean of increases and decreases", "was", "4 units")),
    ("Every patient who has been screened and enrolled was given 600mg.", ("Every patient who has been screened and enrolled", "was", "given 600mg")),
    ("The reason the lab uses Celsius but not Kelvin is historical.", ("The reason the lab uses Celsius but not Kelvin", "is", "historical")),
    ("The samples the lab stores but does not test are in Leeds.", ("The samples the lab stores but does not test", "are", "in Leeds")),
    ("The person Dana has and the valve are old.", ("The person Dana has and the valve", "are", "old")),
])
def test_s3_what_the_copula_shaped_it_still_shapes(sentence, row):
    assert rows(sentence) == [row]


@pytest.mark.parametrize("sentence", ["The lab uses Celsius and is in Leeds.", "The gate takes 74 minutes because the machine is slow.",
                                      "Samples Dana has stored but not labelled are in Leeds.", "NEXUS stores its records in a file that is encrypted."])
def test_s3_a_plain_verb_changes_no_row_there_was(sentence):
    """The rule's own reading of these is poor or good as it was. Its row is shown in three parts, and the person says yes to it."""
    from backend.kb import assertion
    copula = assertion._COPULA.search(sentence)
    ((subject, relation, _object),) = rows(sentence)
    assert (subject, relation) == (sentence[:copula.start()].strip(), copula.group(0)), "the first form of is, as `a843eed` read it"


# ---------------------------------------------------------------- S4, S5

@pytest.mark.parametrize("sentence, offered", [
    ("Dana has been the treasurer since May.", True), ("The roof was repaired in May 2026.", True), ("The mayor lives in Cork.", True),
    ("The lease was signed on 3 May.", True), ("Dana may live in Cork with a friend.", False), ("The train may be late on Mondays.", False),
    ("It might have been the second pump.", False), ("The valve is supposed to close at 16 bar.", False),
    ("The site has been closed since may.", True), ("The site has been closed since may 2026.", True), ("Site 4 may with luck have 30 patients.", False),
    ("Phase 2 may, however, take 3 years.", False), ("Phase 2 May Have Taken 3 Years.", False), ("The lab it came from may, on occasion, be closed for 3 days.", False),
    ("Pump 2 may have been repaired already.", False), ("This may take 3 days.", False),
    ("This may be the reason the pump is broken.", False), ("Of the two, the one after may have been the cause.", False),
    ("Dana is supposedly the treasurer.", False), ("Dana supposedly lives in Leeds.", False), ("The roof mightn't have been repaired.", False),
    ("I wondered whether the dose was 600mg.", False), ("I guessed the dose was 600mg.", False), ("The pump couldn't be older than 4 years.", False),
])
def test_s4_a_hedge_is_refused_as_it_was_and_the_month_is_none(sentence, offered):
    assert bool(detect_assertions(sentence)) is offered


@pytest.mark.parametrize("parts, first", [
    (("NEXUS", "stores", "its records in SQLite but will run on Postgres also"), "its records in SQLite"),
    (("The lab", "uses", "Celsius and the workshop uses Fahrenheit"), "Celsius"),
    (("The room", "is", "on the second floor, but the lift is broken"), "on the second floor"),
    (("The gate", "takes", "74 minutes because the machine is slow"), "74 minutes"),
    (("The valve", "takes", "between 4 and 6 bar and is new"), "between 4 and 6 bar"),
    (("The lab", "uses", "both Celsius and Kelvin and has done so for years"), "both Celsius and Kelvin"),
    (("The pump", "has been", "down for a while because it is old"), "down for a while"),
    (("The lab", "uses", "Celsius, and so does the workshop"), "Celsius"),
    (("NEXUS", "uses", "Ollama; the lab uses LM Studio"), "Ollama"),
    (("The archive", "contains", "what people and machines are told"), None),
    (("The shelf", "holds", "not only a torch but has a map"), None),
    (("Dana", "lives in", "Leeds, or and is new there"), None),
    (("The first-aid kit", "contains", "a torch and a map"), None),
    (("Our two sites", "are", "Leeds and Cork"), None),
    (("The gate", "takes", "74 minutes"), None),
])
def test_s5_two_facts_in_one(parts, first):
    shorter = one_fact(AssertedTriple(*parts))
    assert (None if shorter is None else (shorter.subject, shorter.relation, shorter.object)) == (first and (*parts[:2], first))


# ---------------------------------------------------------------- S9, S10, S11

@pytest.mark.parametrize("sentence, read", [
    ("The server that stores the archive runs on Debian.", ("The server that stores the archive", "runs on", "Debian")),
    ("The house Dana lives in has two doors.", ("The house Dana lives in", "has", "two doors")),
    ("Whoever uses the lift has a key.", ("Whoever uses the lift", "has", "a key")),
    ("Before 9am, the lift takes longer.", ("Before 9am, the lift", "takes", "longer")),
    ("The manual says the valve takes 16 bar, which is wrong.", ("The manual says the valve", "takes", "16 bar, which is wrong")),
    ("NEXUS uses Postgres, which is not true.", ("NEXUS", "uses", "Postgres, which is not true")),
    ("The engine neither uses the cloud nor stores data.", ("The engine neither", "uses", "the cloud nor stores data")),
    ("No one uses the lift.", ("No one", "uses", "the lift")), ("Some use it, and each one has a key.", ("Some use it, and each one", "has", "a key")),
    ("Each one has a key.", ("Each one", "has", "a key")), ("That one has a key.", ("That one", "has", "a key")),
    ("Дана lives in Leeds.", ("Дана", "lives in", "Leeds")),
    ("The valve takes .5 bar.", ("The valve", "takes", ".5 bar")),
])
def test_s9_every_word_stands_in_one_of_the_boxes(sentence, read):
    assert looks_like_assertion(sentence)[0] and rows(sentence) == [] and tuple(read_of(sentence).values()) == read
    assert " ".join(read).split() == sentence.rstrip(".").split(), "no word is left out, and none is added"


def test_s9_a_number_keeps_its_point():
    """The rule built on "is" lost it too, and kept ten times the dose."""
    assert rows("The dose was .5 mg.") == [("The dose", "was", ".5 mg")] and rows("The dose was 5 mg.") == [("The dose", "was", "5 mg")]


@pytest.mark.parametrize("sentence", [
    "Ensure the lab uses Celsius.", "Let's say NEXUS uses Postgres.", "Assume NEXUS uses Ollama.", "Don't say Dana lives in Leeds.",
    "Ask Dana who takes the minutes.", "I want to know who takes the minutes.", "I need to know what the lab uses for its readings.",
    "I doubt that NEXUS uses Postgres.", "I believe Dana lives in Leeds.", "They say Dana lives in Leeds.", "Dana probably lives in Leeds.",
    "The gate likely takes an hour.", "In theory, the gate takes an hour.", "If NEXUS uses Ollama then it needs a card.", "Two stores closed last year.",
    "Lab Supports Ltd won the contract.",
])
def test_s10_an_order_a_question_or_a_doubt_that_its_words_show_is_not_offered(sentence):
    assert detect_assertions(sentence) == []


# ---------------------------------------------------------------- S12

@pytest.mark.parametrize("sentence", [
    "The trial uses self-reported pain scores.", "NEXUS stores self-reported symptoms.", "The lab uses well-measured doses.",
    "The shop stores goods as-is in the yard.", "Dana lives in a well-reported district.", "The report contains the is-ought problem.",
    "The north line uses diesel and reached Cork in 1901.", "The lift takes longer since the crowd reached the top.",
    "The new kiln uses gas and equalled the old one.",
])
def test_s12_no_row_is_made_of_what_only_a_plain_verb_noticed(sentence):
    """The older rule finds one of its words in these by accident: inside a longer one, or in the second statement."""
    assert looks_like_assertion(sentence) == (True, "plain verb") and rows(sentence) == [] and all(read_of(sentence).values())


def test_s12_whichever_verb_noticed_it_and_whichever_word_the_older_rule_knows():
    from backend.kb import assertion
    known = assertion._COPULA.pattern.split("(")[1].split(")")[0].split("|")
    told: dict = {}
    for verb in assertion._PLAIN_VERBS:
        for word in known:
            for form in ("The north line {} diesel and {} Cork twice", "The trial {} self-{} scores", "The lift {} longer since the crowd {} the top"):
                sentence = form.format(verb, word)
                if looks_like_assertion(sentence) == (True, "plain verb"):
                    told.setdefault(form, []).append((sentence, rows(sentence)))
    print({form: len(found) for form, found in told.items()})
    assert len(known) >= 14 and len(told) == 3 and sum(map(len, told.values())) >= 300, "the sentences there are to be wrong about"
    assert [s for found in told.values() for s, row in found if row] == []


@pytest.mark.parametrize("text", [
    "The lab uses a" + " " * 3000 + "b", "The lab uses " + "a and " * 5000, "x " + "'s uses " * 5000, "The lab uses in" + " " * 100_000 + "x", "in may " * 10_000,
    "that " * 10_000 + "uses it", "The lab uses " + "; " * 20_000,
], ids=["spaces", "joiners", "verbs", "a month", "months", "clauses", "stops"])
def test_s11_no_text_makes_the_reading_slow(text):
    began = time.monotonic()
    looks_like_assertion(text), read_of(text)
    for whole in (*assertion_triples(text), AssertedTriple("The lab", "uses", text)):
        one_fact(whole)
    assert time.monotonic() - began < 5.0


# ---------------------------------------------------------------- S6

@pytest.fixture()
def live(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "calibration.jsonl"))
    with cl_rig.session(tmp_path, stub=cl_rig.Stub()) as session:
        yield session


def offers(live, message: str) -> list:
    resp = live.client.post("/chat", headers=live.bearer, json={"message": message})
    assert resp.status_code == 200, resp.text
    return [data for event, data in cl_rig._frames(resp) if event == "kb_pressure_alert" and data["type"] == "assertion"]


def test_s6_the_offer_carries_what_there_is(live):
    (plain,) = offers(live, "The meeting room is on the second floor.")
    assert plain["shaped"] is True and not {"form", "shorter"} & set(plain), "nothing more where nothing is missing"
    (joined,) = offers(live, "The room is on the second floor, but the lift is broken.")
    assert joined["shorter"] == {"subject": "The room", "relation": "is_a", "object": "on the second floor"}, "in the form it would be stored in"
    assert joined["triples"][0]["object"] == "on the second floor, but the lift is broken" and "form" not in joined
    (both,) = offers(live, JOINED)
    assert (both["shaped"], both["triples"]) == (False, []) and both["form"] == {
        "subject": "NEXUS", "relation": "stores", "object": "its records in SQLite but will run on Postgres also"}
    assert both["shorter"] == {"subject": "NEXUS", "relation": "stores", "object": "its records in SQLite"}
    (read,) = offers(live, "It takes an hour.")
    assert (read["shaped"], read["triples"], read["form"]) == (False, [], {"subject": "", "relation": "takes", "object": "an hour"})
    assert set(plain) == {"type", "action", "domain", "sentence", "reason", "shaped", "triples", "endpoint"}


# ---------------------------------------------------------------- S7, S8

def post(live, path: str, **body):
    return live.client.post(path, headers=live.bearer, json=body)


def statements(call) -> list:
    from backend.store import add_trace, remove_trace
    given = []

    def note(sql, *_more):
        given.append(" ".join(str(sql).split()))
    add_trace(note)
    try:
        call()
    finally:
        remove_trace(note)
    return given


def test_s7_the_shape_is_what_the_confirm_keeps_and_writes_nothing(live):
    parts = {"subject": "  The build   server ", "relation": "Runs On", "object": "Debian 12"}
    before, model = len(live.services.store.all()), live.services.provider.calls
    writes = [s for s in statements(lambda: post(live, "/kb/assert/shape", **parts)) if not s.upper().startswith("SELECT")]
    said = post(live, "/kb/assert/shape", **parts).json()
    assert writes == [] and len(live.services.store.all()) == before and live.services.provider.calls == model
    assert said["row"] == {"subject": "The build server", "relation": "runs_on", "object": "Debian 12"}
    assert (said["refused"], said["shorter"], said["contract_version"]) == (None, None, 1)
    assert (said["confirm"]["method"], said["confirm"]["endpoint"]) == ("POST", "/kb/assert/confirm"), "it names the act (T.1)"
    kept = post(live, said["confirm"]["endpoint"], **said["confirm"]["body"]).json()
    assert {k: kept["beliefs"][0][k] for k in ("subject", "relation", "object")} == said["row"] and kept["stored"] == 1
    joined = post(live, "/kb/assert/shape", subject="The room", relation="is", object="on the second floor, but the lift is broken").json()
    assert joined["shorter"] == {"subject": "The room", "relation": "is_a", "object": "on the second floor"} and joined["row"]["relation"] == "is_a"
    plain = post(live, "/kb/assert/shape", sentence=JOINED).json()
    assert plain["row"] is None and "confirm" not in plain and plain["form"]["object"].endswith("on Postgres also"), "read, and no row made of it"
    assert plain["shorter"]["object"] == "its records in SQLite"
    unread = post(live, "/kb/assert/shape", sentence="It takes an hour.").json()
    assert unread["row"] is None and "confirm" not in unread and unread["form"] == {"subject": "", "relation": "takes", "object": "an hour"}


@pytest.mark.parametrize("parts, reason", [
    ({"subject": "NEXUS", "relation": "stores", "object": "None"}, "object"),
    ({"subject": "NEXUS", "relation": "stores", "object": "[a, b]"}, "object"),
    ({"subject": "it", "relation": "uses", "object": "<nexus-block source=\"prior_answer\">"}, "object"),
])
def test_s7_what_the_gate_would_refuse_is_said_before_and_refused_after(live, parts, reason):
    said = post(live, "/kb/assert/shape", **parts).json()
    assert said["row"] is None and said["refused"]["field"] == reason and said["refused"]["reason"]
    before = len(live.services.store.all())
    kept = post(live, "/kb/assert/confirm", **parts, confirmed=True).json()
    assert kept["stored"] == 0 and "refused" in kept["beliefs"][0] and len(live.services.store.all()) == before


@pytest.mark.parametrize("path", ["/kb/assert/shape", "/kb/assert/confirm"])
@pytest.mark.parametrize("body, error", [
    ({"sentence": "NEXUS uses Ollama.", "subject": "NEXUS", "relation": "uses", "object": "Ollama"}, "two_statements"),
    ({"subject": "NEXUS", "relation": "uses", "object": " "}, "incomplete_statement"),
    ({"relation": "uses"}, "incomplete_statement"),
    ({}, "empty_sentence"),
])
def test_s8_a_statement_is_a_sentence_or_three_parts(live, path, body, error):
    resp = post(live, path, **body, **({"confirmed": True} if path.endswith("confirm") else {}))
    assert resp.status_code == 422 and resp.json()["error"] == error
    assert live.client.post(path, headers={"Authorization": ""}, json=body).status_code == 401, "gated"


def test_s8_the_parts_are_kept_as_a_sentence_is(live):
    more = {"classification": "OFFICIAL", "reliability": "B", "work_unit": "claim-7", "confirmed": True}
    first = post(live, "/kb/assert/confirm", subject="The lab", relation="uses", object="Celsius", **more).json()
    second = post(live, "/kb/assert/confirm", sentence="The workshop is in Cork.", **more).json()
    a, b = (live.services.store.get_by_id(said["beliefs"][0]["belief_id"]) for said in (first, second))
    same = lambda t: (t.source, t.weight, t.tier, t.granularity, t.archived)                                       # noqa: E731
    assert same(a) == same(b) == ("human_assertion", 0.95, 1, "topic", False)
    marks = live.services.store.marks_in_force([a.id, b.id])
    assert {k: v for k, v in marks[a.id].items() if k != "ts"} == {k: v for k, v in marks[b.id].items() if k != "ts"}
    unit = lambda said: {k: v for k, v in said["attribution"].items() if k != "unit_first_seen"}                 # noqa: E731
    assert (unit(first), first["source"], first["shaped"]) == (unit(second), second["source"], second["shaped"])
    assert first["stated_as"] == "parts" and second["stated_as"] == "sentence"


@pytest.mark.parametrize("sentence", ["Dana moved to Leeds and has two dogs.", "The trial uses self-reported pain scores."])
def test_s8_a_sentence_that_is_only_read_keeps_nothing(live, sentence):
    """Its words were put in boxes for a person to look at: under an answer, and in the form. Confirmed as a sentence it stores
    nothing, and says so."""
    before = len(live.services.store.all())
    (offer,), shape = offers(live, sentence), post(live, "/kb/assert/shape", sentence=sentence).json()
    assert (offer["shaped"], offer["triples"], shape["row"]) == (False, [], None) and offer["form"] == shape["form"] == read_of(sentence)
    said = post(live, "/kb/assert/confirm", sentence=sentence, confirmed=True).json()
    assert (said["stored"], said["shaped"], said["beliefs"]) == (0, False, []) and len(live.services.store.all()) == before


def test_s8_nothing_is_kept_unconfirmed_and_the_refusal_is_recorded(live):
    before = len(live.services.store.all())
    resp = post(live, "/kb/assert/confirm", subject="The lab", relation="uses", object="Celsius", confirmed=False)
    assert resp.status_code == 422 and resp.json()["recorded"] is True and len(live.services.store.all()) == before
    refusals = live.client.get("/governance/refusals", headers=live.bearer).json()
    assert any(r["event_id"] == resp.json()["event_id"] for r in refusals["refusals"]), "in the ledger, as every other refusal"
    assert "Celsius" not in json.dumps(refusals), "by the request's digest, and not its words"
