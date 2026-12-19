"""CL-2: the worlds the question rig runs on (run/specs/CL-2.md, Q6), and the served store CL-2's tests ask of.

A WORLD is a store whose every claim has a truth the rig knows and the store does not: claims, records that
injected a few of them each (a few claims carry most answers), and some of the records reviewed by an outcome
through the real route (`POST /outcome/confirm`), `confirming` when every claim the record injected is true and
`contradicting` otherwise. The figures are the spec's and are constants here; a world is a function of its seed.

DETERMINISM, so that a world is the same on every machine and a figure can be re-run to the digit:
  - every draw is made from `random.Random(seed).random()` alone (a claim's truth, a record's claims by a
    cumulative weight, the reviewed records by sorting on drawn keys): no `sample`, `shuffle` or `choices`, whose
    methods have changed between versions of Python;
  - the clock is the rig's (`RigClock`, read-counted), so no two acts share an instant and no host tick decides
    an order; a day passes when the rig says so (`World.next_day`);
  - act ids are drawn from the seed (`seeded_ids`: `uuid.uuid4` for the block), because the held-out split is a
    function of the act id and a random id would make every run its own split;
  - the client is used without a context manager: no lifespan, no idle cycle and no probe races a request.

WHAT IT DOES NOT SHOW. An instance. A world is a few hundred rows whose truth was drawn from a seed.
"""
from __future__ import annotations

import bisect
import contextlib
import os
import random
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from tests.fixtures.ce_rig import RIG_CLOCK_BASE, RigClock

DAY = 86400.0
N_CLAIMS, TRUE_P = 120, 0.8
N_RECORDS, PER_RECORD, POPULARITY_OFFSET = 300, 3, 5
N_REVIEWED = 40
BUDGET, PER_DAY = 20, 5
SOURCE = "extraction"                 # the class an unchecked claim of an instance has: the model's own answer
ADJECTIVES = ("amber", "brisk", "calm", "dusty", "eager", "faint", "glossy", "hollow", "ivory", "jagged", "keen",
              "lunar")
NOUNS = ("anchor", "bridge", "candle", "delta", "engine", "feather", "garden", "harbor", "island", "jacket")


def claim_text(index: int) -> tuple:
    """(subject, relation, object) of the index-th claim: distinct, and of a shape the gate admits."""
    adjective, noun = ADJECTIVES[index % len(ADJECTIVES)], NOUNS[index // len(ADJECTIVES) % len(NOUNS)]
    return f"{adjective} {noun}", "requires", f"{noun} calibration {adjective}"


class Stub:
    """A provider no turn is asked of: a world's records are written straight to the record store."""

    async def stream_chat(self, model, messages, num_ctx):
        yield "[]"

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


@contextlib.contextmanager
def seeded_ids(seed):
    """`uuid.uuid4` drawn from `seed` for the block, restored after it: the same acts get the same ids."""
    rng, real = random.Random(f"cl-ids-{seed}"), uuid.uuid4
    uuid.uuid4 = lambda: uuid.UUID(int=rng.getrandbits(128), version=4)
    try:
        yield
    finally:
        uuid.uuid4 = real


@dataclass
class Live:
    client: object                  # a TestClient on the real app
    services: object
    bearer: dict
    clock: RigClock

    def post(self, path: str, body: dict):
        return self.client.post(path, headers=self.bearer, json=body)

    def get(self, path: str):
        return self.client.get(path, headers=self.bearer)

    def next_day(self, days: float = 1.0) -> None:
        self.clock.base += days * DAY

    def claim(self, subject: str, relation: str, obj: str, *, source: str = SOURCE, weight: float = 0.6,
              tier: int = 2) -> int:
        from backend.kb.granularity import Granularity
        return self.services.store.add(subject=subject, relation=relation, object=obj, weight=weight, tier=tier,
                                       granularity=Granularity.TOPIC, source=source)

    def record(self, claim_ids, *, query: str = "what is known?") -> str:
        """One record that injected `claim_ids`, written by the record store's own method; its lineage id."""
        rec = self.services.lineage.record_turn(
            query=query, contradictions=[], model_id="rig", response_text="an answer", prompt_prefix="p",
            injected=[{"belief_id": int(c), "weight_at_injection": 0.6, "tier_at_injection": 2, "cited": True}
                      for c in claim_ids])
        return rec.lineage_id

    def outcome(self, direction: str, *, belief_ids=None, lineage_id=None, **more):
        """An outcome through the real route; the response. Names claims or a record, as the caller says."""
        references = {"belief_ids": [int(c) for c in belief_ids]} if belief_ids is not None \
            else {"lineage_id": lineage_id}
        return self.post("/outcome/confirm", {"event_type": "review", "decision": "reviewed", "direction": direction,
                                              "references": references, "confirmed": True, **more})


@contextlib.contextmanager
def served(root: Path, *, base: float = RIG_CLOCK_BASE):
    """An empty store at `root` (an empty folder of the caller's), served by the real app under the rig's clock."""
    from fastapi.testclient import TestClient

    from backend.server import create_app, create_services
    os.environ.setdefault("NEXUS_API_TOKEN", "cl-worlds")
    clock = RigClock(base=base)
    with clock.installed():
        svc = create_services(kb_db_path=root / "kb.db", chroma_dir=root / "chroma", eval_log_path=root / "m.jsonl",
                              archive_db_path=root / "archive.db", snapshots_dir=root / "snapshots", provider=Stub())
        client = TestClient(create_app(svc), base_url="http://localhost")
        try:
            yield Live(client=client, services=svc,
                       bearer={"Authorization": f"Bearer {os.environ['NEXUS_API_TOKEN']}"}, clock=clock)
        finally:
            close(svc, client)


class Answering(Stub):
    """A provider that answers every turn with one text (CL-4's rig: the answer that cites its three claims). Its
    model server reads as down, as the rig's own stub did, so the rig's recorded figures re-run unchanged."""

    def __init__(self, answer: str):
        self.answer = answer

    async def stream_chat(self, model, messages, num_ctx):
        yield self.answer

    async def health(self):
        return False


@contextlib.contextmanager
def app_world(root: Path, provider):
    """The real app over an empty store at `root`, with `provider`: (services, client). For a rig that drives turns
    and confirmed acts through the routes. A script takes the app from here and never imports `backend.server` itself
    (H.2: a script that did once migrated the operator's own store)."""
    from fastapi.testclient import TestClient

    from backend.server import create_app, create_services
    svc = create_services(kb_db_path=root / "kb.db", chroma_dir=root / "chroma", eval_log_path=root / "m.jsonl",
                          archive_db_path=root / "a.db", snapshots_dir=root / "snap", provider=provider)
    client = TestClient(create_app(svc))
    try:
        yield svc, client
    finally:
        close(svc, client)


def close(svc, client=None) -> None:
    """Everything a served store opened, closed: its stores, its vector store's client, its lock, the client.
    A rig that opens eighty stores in one process keeps none of them (a process may hold about a thousand files),
    and a folder with nothing open in it can be removed on every platform."""
    for name in sorted(vars(svc)):
        item = getattr(svc, name)
        for way in ("close", "release"):
            method = getattr(item, way, None)
            if callable(method) and not isinstance(item, type):
                try:
                    method()
                except Exception:               # a store closed through another that shares its connection
                    pass
    system = getattr(getattr(getattr(svc, "vector", None), "client", None), "_system", None)
    if system is not None:
        try:
            system.stop()
        except Exception:
            pass
    if client is not None:
        client.close()


# ---- the drawn world -------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Drawn:
    """What a seed says, before any store: each claim's truth, each record's claims (by index), the records
    reviewed (by index, in review order)."""
    truth: tuple
    records: tuple
    reviewed: tuple


def draw(seed: int, *, claims: int = N_CLAIMS, records: int = N_RECORDS, per_record: int = PER_RECORD,
         reviewed: int = N_REVIEWED, true_p: float = TRUE_P) -> Drawn:
    rng = random.Random(f"cl-world-{seed}")
    truth = tuple(rng.random() < true_p for _ in range(claims))
    cumulative, total = [], 0.0
    for rank in range(claims):
        total += 1.0 / (rank + POPULARITY_OFFSET)
        cumulative.append(total)
    sets = []
    for _ in range(records):
        chosen: list = []
        while len(chosen) < per_record:
            index = min(bisect.bisect_right(cumulative, rng.random() * total), claims - 1)
            if index not in chosen:
                chosen.append(index)
        sets.append(tuple(chosen))
    keys = [rng.random() for _ in range(records)]
    order = sorted(range(records), key=lambda i: (keys[i], i))
    return Drawn(truth=truth, records=tuple(sets), reviewed=tuple(order[:reviewed]))


@dataclass
class World:
    live: Live
    drawn: Drawn
    claim_ids: list = field(default_factory=list)       # by index
    lineage_ids: list = field(default_factory=list)     # by record index
    started: float = 0.0                                # the instant the starting store was complete

    def true(self, claim_id: int) -> bool:
        return self.drawn.truth[self.claim_ids.index(claim_id)]


@contextlib.contextmanager
def world(root: Path, seed: int, **shape):
    """The starting store of the seed's world at `root`, served: claims, records, reviews, in that order."""
    drawn = draw(seed, **shape)
    with served(root) as live, seeded_ids(seed):        # the ids of the world's own acts; none of the app's start
        out = World(live=live, drawn=drawn)
        out.claim_ids = [live.claim(*claim_text(i)) for i in range(len(drawn.truth))]
        out.lineage_ids = [live.record([out.claim_ids[i] for i in chosen]) for chosen in drawn.records]
        for index in drawn.reviewed:
            good = all(drawn.truth[i] for i in drawn.records[index])
            resp = live.outcome("confirming" if good else "contradicting", lineage_id=out.lineage_ids[index])
            assert resp.status_code == 200, resp.text
        import time
        out.started = time.time()
        yield out
