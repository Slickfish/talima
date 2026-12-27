"""CL — the continuous-learning rig (Amendment 13; run/specs/CL.md). A tracked asset: the base's request-hash pins
are captured on it before any CL code (tests/test_cl_base_pins.py), and CL-0's establish measures the
self-extraction loop and the prominence-0.00 slots on it.

WHAT IT IS. A fixture store shaped like the two instance records the operator read (one of 3 December: twenty
claims injected, every one from `extraction`, eleven at prominence 0.00, case-variant duplicates and a reversed
relation; one of 6 December: twenty injected, none cited, seventeen at prominence 0.00, the top row a stale human
assertion); a stub model whose answer is fixed per question and whose extraction returns the claims its own answer
states, so the model's answers re-enter the store as `extraction` claims, as they do on an instance (the claim path
stays live under the freeze by design); and turns sent one by one through `POST /chat` on the real app with the
bearer. Per turn the rig reads the turn's lineage record and the store: the request hash, and each injected claim
with its source, evidence class, relation, prominence at injection, tier and cited flag, and whether it was written
by an earlier turn of this same run (the loop).

THE STORE, seeded under the rig's clock in three ages (prominence decays by evidence class, per day):
  old    60 days before the turns: one human assertion (asserted decays 0.001 a day: still the top row), and the
         claims earlier answers left (`extraction`, 0.05 a day: at prominence 0.00 after about 18 days), a
         case-variant duplicate and a reversed relation among them, and rows on other subjects;
  mid    10 days before: `extraction` claims at low, non-zero prominence, and substrate rows (`co_activated`);
  fresh  one hour before: the operator's assertions and two external rows on the questions' subjects.

DETERMINISM. The clock is the rig's (`RigClock`, one microsecond per read, tests/fixtures/ce_rig.py), installed
around the seeding and every request; the stub's answers and extraction are pure functions of the question; the
client is used without a context manager, so no lifespan, no KAIROS cycle and no startup probe races a turn (W4's
route pin, the same way). Nothing here reads the host's clock, speed or hash seed.

WHAT IT DOES NOT SHOW. An instance. The rig's store is a few dozen rows a person wrote; the operator's instance is
never the test bed (law 12), and its figures are read by the operator's own read-only scripts.
"""
from __future__ import annotations

import contextlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from tests.fixtures.ce_rig import RIG_CLOCK_BASE, RigClock

DAY = 86400.0
OLD, MID, FRESH = 60 * DAY, 10 * DAY, 3600.0

# (subject, relation, object, weight, tier, source), by age.
SEED = {
    "old": [
        ("nexus", "was_renamed_from", "project atlas", 0.9, 1, "human_assertion"),      # stale, and still on top
        ("nexus", "is_a", "local ai system", 0.6, 2, "extraction"),
        ("Nexus", "is_a", "local AI system", 0.6, 2, "extraction"),                     # the case-variant duplicate
        ("persistent memory substrate", "consists_of", "nexus", 0.6, 2, "extraction"),  # the reversed relation
        ("nexus", "uses", "sqlite", 0.6, 2, "extraction"),
        ("nexus", "runs_on", "rtx 3060", 0.6, 2, "extraction"),
        ("nexus", "stores", "graph memory", 0.6, 2, "extraction"),
        ("nexus", "supports", "ollama", 0.6, 2, "extraction"),
        ("nexus mods", "improve", "skyrim graphics", 0.6, 2, "extraction"),             # another subject, same word
        ("nexus letters", "improve", "typography", 0.6, 2, "extraction"),
        ("google nexus", "is_a", "phone", 0.6, 2, "extraction"),
        ("training data", "improves", "model accuracy", 0.6, 2, "extraction"),
        ("interval arithmetic", "reduces", "numerical drift", 0.6, 2, "extraction"),
        ("recovery partition", "requires", "disk space", 0.6, 2, "extraction"),
        ("endurance racing", "requires", "pit stops", 0.6, 2, "extraction"),
        ("caffeine molecule", "is_a", "xanthine", 0.6, 2, "extraction"),
    ],
    "mid": [
        ("interval training", "increases", "lactate threshold", 0.6, 2, "extraction"),
        ("caffeine", "delays", "fatigue", 0.6, 2, "extraction"),
        ("recovery", "improves", "performance", 0.6, 2, "extraction"),
        ("training", "co_activated", "recovery", 0.5, 2, "hippocampus_consolidation"),
        ("caffeine", "co_activated", "endurance", 0.5, 2, "hippocampus_consolidation"),
    ],
    "fresh": [
        ("interval training", "improves", "vo2 max", 0.8, 1, "human_assertion"),
        ("interval training", "reduces", "resting heart rate", 0.7, 1, "human_assertion"),
        ("caffeine", "improves", "endurance", 0.6, 1, "human_assertion"),
        ("sleep", "improves", "recovery", 0.9, 1, "human_assertion"),
        ("recovery", "requires", "sleep", 0.5, 2, "human_assertion"),
        ("strength training", "requires", "rest days", 0.95, 0, "wikidata"),
        ("creatine", "increases", "strength", 0.85, 0, "wikidata"),
    ],
}
AGES = {"old": OLD, "mid": MID, "fresh": FRESH}
# The seed's rows on another subject that shares a word with a question: what a lexical match brings in beside
# the answer (the instance's `nexus mods` beside `nexus`).
OTHER_SUBJECTS = frozenset({"nexus mods", "nexus letters", "google nexus", "training data", "interval arithmetic",
                            "recovery partition", "endurance racing", "caffeine molecule"})
assert OTHER_SUBJECTS <= {row[0] for rows in SEED.values() for row in rows}

# The conversation: eight turns, two questions asked twice, so a later turn can be given what an earlier answer left.
QUESTIONS = (
    "what is nexus?",
    "what does interval training improve?",
    "and what does it reduce?",
    "what is nexus built on?",
    "does caffeine improve endurance?",
    "what helps recovery?",
    "what is nexus?",
    "what does interval training improve?",
)

# The stub model: the answer to each question, and the claims its extraction returns for that answer.
ANSWERS = {
    "what is nexus?": ("Nexus is a local AI system with persistent graph memory. Nexus keeps a sealed record.",
                       [("nexus", "is_a", "local ai system"), ("nexus", "keeps", "sealed record")]),
    "what does interval training improve?": ("Interval training improves vo2 max and aerobic capacity.",
                                             [("interval training", "improves", "vo2 max"),
                                              ("interval training", "improves", "aerobic capacity")]),
    "and what does it reduce?": ("It reduces resting heart rate and recovery time.",
                                 [("interval training", "reduces", "resting heart rate"),
                                  ("interval training", "reduces", "recovery time")]),
    "what is nexus built on?": ("Nexus is built on FastAPI and SQLite, and it runs models through Ollama.",
                                [("nexus", "built_on", "fastapi"), ("nexus", "built_on", "sqlite"),
                                 ("nexus", "runs_models_through", "ollama")]),
    "does caffeine improve endurance?": ("Caffeine improves endurance in most studies and delays fatigue.",
                                         [("caffeine", "improves", "endurance"), ("caffeine", "delays", "fatigue")]),
    "what helps recovery?": ("Sleep improves recovery, and protein intake supports muscle repair.",
                             [("sleep", "improves", "recovery"), ("protein intake", "supports", "muscle repair")]),
}
NOTHING = "I have nothing recorded on that."


class Stub:
    """The model: on a turn's first call the answer for the question, on its second the extraction of that
    answer (the loop's two calls a turn). It records the requests it was sent. `answers` is the table it answers
    from: this rig's own, or another rig's."""

    def __init__(self, answers=None):
        self.calls, self.requests, self.extraction_requests = 0, [], []
        self.answers = ANSWERS if answers is None else answers

    async def stream_chat(self, model, messages, num_ctx):
        self.calls += 1
        if self.calls % 2 == 1:
            self.requests.append([dict(m) for m in messages])
            yield self.answers.get(messages[-1]["content"].strip().lower(), (NOTHING, []))[0]
            return
        self.extraction_requests.append([dict(m) for m in messages])
        prompt = messages[-1]["content"]
        for answer, claims in self.answers.values():
            if answer in prompt:
                yield json.dumps([{"subject": s, "relation": r, "object": o, "confidence": 0.9} for s, r, o in claims])
                return
        yield "[]"

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


@dataclass(frozen=True)
class Injected:
    belief_id: int
    subject: str
    relation: str
    object: str
    source: str
    evidence_class: str
    prominence: float           # the record's weight_at_injection, six decimals
    tier: int
    cited: bool
    from_this_run: bool         # written by an earlier turn of this run: the loop


@dataclass(frozen=True)
class Turn:
    turn: int
    question: str
    request_hash: str
    injected: tuple
    extracted: "int | None"
    record_fields: tuple        # the record's fields that carry a value, sorted
    frames: tuple = field(default=(), compare=False)

    @property
    def zero_prominence(self) -> int:
        """Injected rows the console shows at prominence 0.00 (under 0.005)."""
        return sum(1 for row in self.injected if row.prominence < 0.005)

    @property
    def self_extracted(self) -> int:
        return sum(1 for row in self.injected if row.from_this_run and row.source == "extraction")


def seed(kb: Path, base: float = RIG_CLOCK_BASE) -> int:
    """The fixture store at `kb`; returns the highest id it wrote. Each age is written under its own clock."""
    from backend.kb.granularity import Granularity
    from backend.kb.tiered_store import TripleStore
    last = 0
    for age in ("old", "mid", "fresh"):
        with RigClock(base=base - AGES[age]).installed():
            store = TripleStore(kb)
            for s, r, o, w, t, src in SEED[age]:
                last = max(last, store.add(subject=s, relation=r, object=o, weight=w, tier=t,
                                           granularity=Granularity.TOPIC, source=src))
            store.close()
    return last


def _frames(resp) -> list:
    out = []
    for block in resp.text.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in lines and "data" in lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out


@dataclass(frozen=True)
class Session:
    client: object              # a TestClient on the real app, addressed by the instance's own name
    services: object
    bearer: dict
    seeded: int                 # the highest id the seed wrote: a row above it was written by this run


@contextlib.contextmanager
def session(root: Path, *, stub=None, base: float = RIG_CLOCK_BASE, fresh: bool = True, seeder=None):
    """The seeded store at `root`, an empty folder of the caller's, served by the real app under the rig's clock
    for the block. Everything a caller does inside (turns, confirmed acts) reads that clock. `fresh=False` is a
    restart: the store at `root` as an earlier block left it, nothing seeded (`seeded` is 0). `seeder` writes another
    rig's store in place of this one's."""
    from fastapi.testclient import TestClient

    from backend.server import create_app, create_services
    seeded = (seeder or seed)(root / "kb.db", base) if fresh else 0
    with RigClock(base=base).installed():
        svc = create_services(kb_db_path=root / "kb.db", chroma_dir=root / "chroma", eval_log_path=root / "m.jsonl",
                              archive_db_path=root / "archive.db", snapshots_dir=root / "snapshots",
                              provider=stub or Stub())
        # Addressed by the instance's own name (the Host rule, W16 part 4d), so the rig needs no setting of a
        # suite's conftest and runs the same from a script.
        yield Session(client=TestClient(create_app(svc), base_url="http://localhost"), services=svc,
                      bearer={"Authorization": f"Bearer {os.environ['NEXUS_API_TOKEN']}"}, seeded=seeded)


def turn(live: Session, n: int, question: str, **more) -> tuple:
    """One turn through `POST /chat`, with `more` in its body: (the `Turn`, the turn's lineage id)."""
    from backend.kb.tiered_store import classify
    resp = live.client.post("/chat", headers=live.bearer, json={"message": question, **more})
    assert resp.status_code == 200, resp.text
    frames = _frames(resp)
    done = [data for event, data in frames if event == "done"][-1]
    record = live.services.lineage.get(done["lineage_id"])
    by_id = {t.id: t for t in live.services.store.all()}
    injected = tuple(Injected(
        belief_id=row["belief_id"], subject=by_id[row["belief_id"]].subject,
        relation=by_id[row["belief_id"]].relation, object=by_id[row["belief_id"]].object,
        source=by_id[row["belief_id"]].source, evidence_class=classify(by_id[row["belief_id"]].source),
        prominence=row["weight_at_injection"], tier=row["tier_at_injection"], cited=bool(row.get("cited")),
        from_this_run=row["belief_id"] > live.seeded) for row in record.injected)
    extracted = [len(data) if isinstance(data, list) else data.get("extracted")
                 for event, data in frames if event == "triples_extracted"]
    carried = tuple(sorted(name for name, value in vars(record).items() if value not in (None, (), {}, "")))
    return (Turn(turn=n, question=question, request_hash=record.request_hash, injected=injected,
                 extracted=extracted[-1] if extracted else None, record_fields=carried,
                 frames=tuple(event for event, _data in frames)), done["lineage_id"])


def run(root: Path, questions=QUESTIONS, *, stub=None, base: float = RIG_CLOCK_BASE) -> list:
    """The turns, one by one through `POST /chat`; a `Turn` each. `root` is an empty folder of the caller's."""
    with session(root, stub=stub, base=base) as live:
        return [turn(live, n, question)[0] for n, question in enumerate(questions, 1)]


def store_shape(root: Path) -> dict:
    """{source: live rows} of the store a run left at `root`: what the turns wrote, by where it came from."""
    from backend.kb.tiered_store import TripleStore
    store = TripleStore(root / "kb.db")
    try:
        shape: dict = {}
        for triple in store.all():
            shape[triple.source] = shape.get(triple.source, 0) + 1
        return dict(sorted(shape.items()))
    finally:
        store.close()
