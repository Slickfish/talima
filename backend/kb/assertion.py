"""Packet O.2b — the path by which a person's own statement becomes a belief.

WHY THIS MODULE EXISTS
======================
F.0.4 established that there is **no ingest path for user-asserted content
anywhere in the codebase**, and F.4 was blocked on the design decision. An
hour of real use made it the most consequential defect in the system: the
operator stated a threshold-exceeding finding in their own words, the store
learned five textbook facts about what a QT interval is, and the later answer
omitted the finding because it had never become a belief.

`agentic_loop.py` extracts from the ASSISTANT'S OWN ANSWER. The substrate
learned what the model said about the input, not what the user said.

THE THREE DECISIONS, AND THE REASONING
======================================
**Recognition: detected, then CONFIRMED.** Not inferred silently. The error
costs are not comparable — a false negative costs a restatement, a false
positive costs a permanent belief in a substrate whose founding law is that
beliefs are never deleted (Law 4, I-9). O.2a measured 0/20 false positives on
a corpus written for the purpose, and said plainly that this means "the
corpus I imagined contains no counterexample". Detection proposes; the person
decides. That is Law 3, and it reuses the pattern `/kb/dedup/confirm` and
`/search/confirm` already established.

**Class: `asserted`, FIRST in the ordering, slowest decay.** F.3 ranked
evidence by external referent, and a named person stating a fact about their
own trial has the strongest referent the system holds — stronger than
Wikidata, which is a third party that can be wrong. Nothing should out-persist
it. See `tiered_store.CLASS_DECAY_PER_DAY`.

**Shape: THIS MODULE decides the triple, not the user's free text.** Two
reasons, both measured in O.2a:

  1. The gate will not guard it. A lenient class accepts a whole sentence as
     a term — measured: the operator's sentence is refused under `extraction`
     for `copula:was` and ACCEPTED under `external`.
  2. `search_terms` matches subject and object ONLY; the relation column is
     never searched (`tiered_store.py:483`). Measured, with the belief stored:
     QTc in subject -> retrieved, QTc in RELATION -> NOT retrieved. A triple
     shaped the wrong way is stored and invisible.

So the shaping rule is: **the qualifier and the measured quantity both land in
subject/object, never in the relation.** `_shape` is written to that rule and
`test_the_shape_keeps_the_salient_terms_where_retrieval_looks` pins it.

PROVENANCE — AN OPEN QUESTION, RECORDED NOT INVENTED
====================================================
There is no actor column, anywhere. `triples` carries `source` only, which is
class-level rather than actor-level, and `source` is inside the UNIQUE key, so
a per-actor value (`asserted:alice`) would fragment the constraint and
multiply rows per claim. For a single-operator local system that is defensible
and it is what ships. It is NOT defensible for a second user, and the seam
spec's attribution requirement assumes an answer's evidence can be attributed
— so today the strongest evidence class is the least attributable. Logged as
an open question rather than solved by guesswork.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from backend.kb.vocabulary import DEFAULT_RELATIONS

# The one source value this path writes. Registered in
# `tiered_store.SOURCE_CLASS` so it cannot decay as an unclassified default.
HUMAN_SOURCE = "human_assertion"

# Arrival prominence. Deliberately tier 1, matching `offline_fixture` rather
# than claiming tier 0: O.4 is investigating tier-on-arrival across the whole
# store and this must not pre-empt it. Tier 1 already outranks extraction's
# tier 2, which is what the acceptance test needs.
ASSERTION_TIER = 1
ASSERTION_WEIGHT = 0.95

# ---------------------------------------------------------------------------
# Recognition
# ---------------------------------------------------------------------------
# Measured in O.2a on 12 assertions and 20 non-assertions in the operator's
# register: recall 10/12, false positives 0/20. The two misses are recorded
# honestly in the report — one was a boundary bug in this very regex, found by
# measuring rather than by reading, and fixed below.

_INTERROGATIVE = frozenset({
    "what", "why", "how", "when", "where", "who", "which", "whose", "whom",
    "is", "are", "was", "were", "do", "does", "did", "can", "could",
    "should", "would", "will", "may", "might", "has", "have", "had",
})
_IMPERATIVE = frozenset({
    "summarise", "summarize", "list", "show", "explain", "tell", "give",
    "find", "search", "compare", "write", "draft", "check", "remember",
    "forget", "add", "remove", "update", "run", "open", "describe",
    "analyse", "analyze", "review", "consider", "look", "make", "create",
    "generate", "help", "let", "please", "try", "use", "set", "get", "put",
    "take", "go", "stop", "continue",
})
_FINITE = frozenset({
    "is", "are", "was", "were", "has", "have", "had", "shows", "showed",
    "exceeds", "exceeded", "measured", "reported", "found", "observed",
    "increased", "decreased", "remains", "remained", "equals", "causes",
    "caused", "produces", "produced", "indicates", "indicated",
    "demonstrates", "demonstrated", "occurs", "occurred", "means",
    "withdrew", "accounted", "enrolled", "recorded",
})
_HEDGE = ("might", "could", "possibly", "perhaps", "maybe",
          "i think", "i wonder", "not sure", "presumably", "i guess",
          "suppose")
# CM-3 — a hedge is found in a longer word too, as before ("supposedly", "couldn't"), but for `may`, which was found in "mayor" and
# in the month, so that "since May" was a maybe. It is the month only where a date is written around it. Anything else is a maybe.
_MAY = re.compile(r"\bmay\b", re.I)
_DATED = re.compile(r"\b(?:in|since|until|till|by|before|after|from|during|of|last|next|early|late|mid)[ -]$", re.I)
_A_DAY = re.compile(r"(?<![\w.])(?:[12]?\d|3[01])(?:st|nd|rd|th)? $")
_ENDS = re.compile(r"[.!)]?$|,? \d{4}\b")
_GOES_ON = re.compile(r"[.!)]?$|,? \d{4}\b|[,;:]|(?! (?:be|have|not|well|never|also|still|only|yet|just|even|already|soon|need|take|cause|use|run)\b) [a-z]")

# A number with a unit. NOTE the trailing `(?![a-z0-9])` and not `\b`: `\b`
# after `%` can never match, because `%` is a non-word character and there is
# no boundary between it and a following space. That bug silently dropped
# "accounted for 18% of total elimination" from the O.2a measurement, and it
# is the same class as K.4's `\w*error` matching `terror` — found by measuring
# the rule, not by reading it.
_MEASUREMENT = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|ms|kg|ml|%|mmhg|hz|nm|mm|cm|units?|"
    r"years?|months?|days?|hours?|minutes?|patients?|subjects?|sites?|fold)"
    r"(?![a-z0-9])", re.I)

_TOKEN = re.compile(r"[a-z0-9.'%-]+")


# CM-3 (run/specs/CM-3.md) — the plain verbs that make a statement, closed: the operator's six, and the relations that
# extraction is offered, which are verbs in the third person; the `is…` ones are the copula's, below.
_PLAIN_VERBS = ("runs on", "uses", "lives in", "stores", "takes",
                *(r.replace("_", " ") for r in DEFAULT_RELATIONS if not r.startswith("is_")))
# What can stand between the subject and its verb and changes what is said. It stays with the verb, in the relation: left
# on the subject it would spoil the name, and dropped it would turn "never uses" round.
_ADVERBS = ("never", "no longer", "rarely", "seldom", "hardly", "usually", "normally", "often", "sometimes", "always", "now",
            "currently", "still", "already", "also", "only", "just", "mostly", "typically", "generally")
_ADVERB = "(?:" + "|".join(_ADVERBS) + ")"
_PLAIN = re.compile(rf"\b(?:{_ADVERB} )?(?:(?:has|have) (?:(?:not|{_ADVERB}) )?been|"
                    + "|".join(sorted(_PLAIN_VERBS, key=len, reverse=True)) + r")\b", re.I)
_A_VERB = re.compile(r"\b(?:" + "|".join(sorted((*_FINITE, "am", "be", "will", "would", "can", "cannot", "does", "do", "did", "must", "should", "shall",
                                                "says", "said"), key=len, reverse=True)) + r")\b", re.I)
_FINITE_AND_ON = re.compile(r"\b(?:" + "|".join(sorted(_FINITE, key=len, reverse=True)) + r")\b(?: (?:for|in|on|to|by|from|at|of)\b)?", re.I)
_VERB_FIRST = re.compile(f"(?:{_A_VERB.pattern}|{_PLAIN.pattern})", re.I)
# Words that open a clause inside a subject: the next verb is that clause's own.
_CLAUSE = re.compile(r"\b(?:who|whom|whose|which|that|what|whoever|whichever|whatever|where|when|whether|why|how|if|because|"
                     r"although|though|(?<!\ba )while|whereas|unless)\b", re.I)
# A noun spelt like one of the verbs has nothing before it but one of these, or a possessive.
_BARE = frozenset({"the", "a", "an", "my", "our", "your", "his", "her", "its", "their", "all", "some", "no", "every", "each", "two",
                   "three", "four", "five", "six", "seven", "eight", "nine", "ten", "both", "many", "several", "few", "most", "more", "other",
                   "various", "double"})
# A statement about one of these alone says of what to nobody who reads it later.
_PRONOUNS = frozenset({"i", "we", "you", "he", "she", "it", "they", "this", "that", "these", "those", "there"})
# A sentence that nothing but a plain verb would have noticed, and that states nothing: an order, a condition, a doubt, or
# what somebody thinks or says.
_OPENS_NO_STATEMENT = frozenset({
    "ensure", "verify", "confirm", "assume", "imagine", "say", "ask", "note", "pretend", "believe", "guess", "hope", "wish", "think",
    "know", "see", "read", "call", "let's", "lets", "don't", "never", "if", "when", "unless", "whether", "once", "because", "although",
    "though", "while", "suppose", "keep", "i", "we", "you", "they", *_IMPERATIVE})
_DOUBT = re.compile(r"\b(?:probably|likely|apparently|allegedly|reportedly|seemingly|hopefully|arguably|theoretically|in theory|seems?|"
                    r"appears?)\b", re.I)
_LONGEST = 600                  # characters of a sentence that are read for a plain verb: nothing longer is one fact
_PLAIN_ALONE = "plain verb"     # why a sentence was noticed, where nothing but a plain verb would have noticed it


@dataclass(frozen=True)      # Law 1
class AssertionCandidate:
    """One sentence a person appears to have asserted. A candidate only —
    nothing becomes a belief until it is confirmed."""
    text: str
    reason: str              # why it was proposed, shown to the user


@dataclass(frozen=True)      # Law 1
class AssertedTriple:
    subject: str
    relation: str
    object: str
    weight: float = ASSERTION_WEIGHT
    tier: int = ASSERTION_TIER


def looks_like_assertion(text: str) -> tuple[bool, str]:
    """(is a candidate, why). The `why` is returned for both answers, so a
    refusal can be shown rather than merely applied — I-6."""
    t = (text or "").strip()
    if not t:
        return False, "empty"
    low = t.lower()
    toks = _TOKEN.findall(low)
    if not toks:
        return False, "no tokens"
    if t.rstrip().endswith("?"):
        return False, "question"
    if toks[0] in _INTERROGATIVE:
        return False, f"opens with interrogative or auxiliary '{toks[0]}'"
    if toks[0] in _IMPERATIVE:
        return False, f"opens with imperative '{toks[0]}'"
    if any(h in low for h in _HEDGE) or _may_be(re.sub(r"\s+", " ", t)):
        return False, "hedged — a maybe is not an assertion"
    has_measure = bool(_MEASUREMENT.search(t))
    has_finite = any(v in toks for v in _FINITE)
    has_plain = _states(_clean(t))
    if not (has_finite or has_measure or has_plain):
        return False, "no finite verb and no measurement"
    if len(toks) < 4 and not has_plain:
        return False, "too short to be a claim"
    return True, "measurement" if has_measure else "finite verb" if has_finite else _PLAIN_ALONE


def _may_be(text: str) -> bool:
    """Whether `may` is said anywhere in the sentence as a maybe, and not as the month."""
    for m in _MAY.finditer(text):
        before, after = text[max(0, m.start() - 12):m.start()], text[m.end():m.end() + 12]
        dated = _DATED.search(before) or _A_DAY.search(before)
        written = m.group(0) == "May" and (dated and _GOES_ON.match(after) or re.match(r",? \d{4}\b", after))
        if not (written or (_DATED.search(before) and _ENDS.match(after))):
            return True
    return False


def detect_assertions(message: str) -> list[AssertionCandidate]:
    """Candidate assertions in one user message, sentence by sentence.

    A message is rarely all one thing — a paragraph may carry one claim and
    three questions — so this splits before judging. O.2a named exactly this
    as untested at the time; splitting is the response.
    """
    out: list[AssertionCandidate] = []
    for raw in re.split(r"(?<=[.!?])\s+", (message or "").strip()):
        sentence = raw.strip()
        if not sentence:
            continue
        ok, why = looks_like_assertion(sentence)
        if ok:
            out.append(AssertionCandidate(text=sentence, reason=why))
    return out


# ---------------------------------------------------------------------------
# Shaping — O.2b decides the triple
# ---------------------------------------------------------------------------

_COPULA = re.compile(
    r"\b(was|were|is|are|measured|showed|shows|exceeded|exceeds|"
    r"reached|reported|remained|equals|equalled)\b", re.I)
# A leading qualifier: "At the 600mg supratherapeutic dose, ..." — the part
# that says under what conditions the claim holds. It must survive into the
# SUBJECT, because it carries the dose and retrieval only searches subject
# and object.
_QUALIFIER = re.compile(r"^\s*(?:at|in|for|under|during|with|after|before)\s+"
                        r"(?:the\s+)?(?P<q>[^,]{2,80}),\s*", re.I)
_TRAILING_CLAUSE = re.compile(r",\s*(?:exceeding|which|thereby|and\s+so)\b.*$",
                              re.I)


def _clean(s: str) -> str:
    said = re.sub(r"\s+", " ", s).strip(" ,.;:").strip()
    # CM-3 — a stop that opens a number is the number's: ".5 bar" was kept as "5 bar".
    return "." + said if said[:1].isdigit() and re.match(r"[ ,;:]*\.\d", s) else said


def _words(phrase: str) -> list[str]:
    return re.findall(r"[\w.'%-]+", phrase.lower().replace("’", "'"))


def _reading(text: str) -> "re.Match | None":
    """The plain verb that is the statement's own, as far as a list of words can tell. It is a reading, and can be wrong:
    nothing is kept by it, a person is shown it in three boxes. A clause inside the subject ("the server that stores the
    archive") takes the next verb, and so does one with no word to open it ("the house Dana lives in has two doors"):
    another verb follows it at once. A noun spelt like a verb is passed over where what stands before it shows it: an
    article, a count, a possessive, or its own capital."""
    if len(text) > _LONGEST:
        return None
    owed = at = 0
    for m in _PLAIN.finditer(text):
        before, after = _clean(text[:m.start()]), _clean(text[m.end():])
        if (not before or not after or set(_words(before)) <= _BARE or re.search(r"['’]s?$", before)
                or (m.group(0)[0].isupper() and not text.isupper())):
            continue
        opened = [c for c in _CLAUSE.finditer(text, at, m.start()) if c.start() or c.group(0).lower() != "that"]
        owed, at = owed + len(opened), m.end()
        if owed:
            owed -= 1
        elif not _VERB_FIRST.match(after):
            return m
    return None


def _states(text: str) -> bool:
    """Whether a plain verb makes this a statement: it has one of its own, and is no order, condition or doubt."""
    m = _reading(text)
    if m is None:
        return False
    said = _words(text[:m.start()])               # "They use" is read as far as it goes; "They say Dana lives in" is not theirs
    return not (len(said) > 1 and said[0] in _OPENS_NO_STATEMENT) and not _DOUBT.search(text, 0, m.start())


def read_of(sentence: str) -> dict:
    """CM-3 — what could be read of a statement that the rule below makes no row of: the form's three boxes, filled as far as
    it goes, with every word of it in one of them. A pronoun's place is left empty, for the person to say who or what."""
    text = _clean(sentence)
    m = _reading(text) or _FINITE_AND_ON.search(text, 0, _LONGEST)
    if m is None:
        return {"subject": "", "relation": "", "object": text}
    subject = _clean(text[:m.start()])
    return {"subject": "" if subject.lower() in _PRONOUNS else subject, "relation": m.group(0).lower(), "object": _clean(text[m.end():])}


def as_read(sentence: str) -> "AssertedTriple | None":
    """What `read_of` put in the boxes, where it filled all three."""
    read = read_of(sentence)
    return AssertedTriple(**read) if all(read.values()) else None


# What joins a second statement to a first, and what shows that one follows: a verb of its own.
_JOINER = re.compile(r" ?;|,?(?: and| but)? (?:but|and|while|whereas|although|though|because|so)(?= )", re.I)
# A first part that only the second would finish: a clause, or a pair with one of its two.
_LEFT_OPEN = re.compile(rf"{_CLAUSE.pattern}|\b(?:between|both|either|neither|not only)\b(?!.*\b(?:and|or|nor)\b)|\b(?:and|or|nor)$", re.I)


def one_fact(whole: AssertedTriple) -> "AssertedTriple | None":
    """CM-3 — the first fact alone, where a row's object goes on to state a second; None where it states one, or where the first
    would be left open. A suggestion, and it can be a poor one: it is put in the boxes, and the person keeps it from there or
    keeps the whole."""
    said = _clean(whole.object)
    if len(said) > _LONGEST:
        return None
    joins = list(_JOINER.finditer(said))
    for m, until in zip(joins, [n.start() for n in joins[1:]] + [len(said)]):
        if _A_VERB.search(said, m.end(), until) or _PLAIN.search(said, m.end(), until):
            first = _clean(said[:m.start()])
            return replace(whole, object=first) if first and not _LEFT_OPEN.search(first) else None
    return None


def assertion_triples(sentence: str) -> list[AssertedTriple]:
    """Shape one asserted sentence into triples, or return [] if it cannot.

    Returning [] is a real answer and the safe one: a confirmed assertion that
    cannot be shaped stores nothing, which is better than storing a triple
    nobody meant. The caller reports the empty result rather than hiding it.

    THE SHAPING RULE, and the reason for it: the qualifier and the measured
    quantity must both end up in SUBJECT or OBJECT, never in the relation,
    because `search_terms` does not search relations. A triple with the only
    distinguishing term in its relation is stored and unfindable.
    """
    text = _clean(sentence)
    # CM-3 — what only a plain verb noticed is read into the form's boxes (`read_of`), and is no row, whatever the words below
    # would find in it: they would find it inside a longer word ("self-reported"), or in the second of two statements.
    if not text or looks_like_assertion(sentence) == (True, _PLAIN_ALONE):
        return []

    qualifier = ""
    m = _QUALIFIER.match(text)
    if m:
        qualifier = _clean(m.group("q"))
        text = text[m.end():]

    # drop a trailing "..., exceeding the threshold" — it is commentary on the
    # claim rather than part of it, and it would otherwise pad the object.
    text = _TRAILING_CLAUSE.sub("", text)
    text = _clean(text)

    verb = _COPULA.search(text)
    if not verb:
        return []
    subject = _clean(text[:verb.start()])
    object_ = _clean(text[verb.end():])
    if not subject or not object_:
        return []

    if qualifier:
        # Appended, not prefixed: the head of the phrase stays first, which is
        # what a reader scans and what a LIKE query on a leading term matches.
        subject = f"{subject} at {qualifier}"

    relation = re.sub(r"[^a-z0-9]+", "_", verb.group(1).lower()).strip("_")
    return [AssertedTriple(subject=subject, relation=relation, object=object_)]
