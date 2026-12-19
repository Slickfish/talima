"""CL-3: the worlds the ranking rig runs on (run/specs/CL-3.md, Q8), and the served store CL-3's tests fit on.

A WORLD is a store whose every claim has a vector, a stored weight and a truth the rig knows and the store does
not. The truth turns on a hidden direction of the vectors and on a quality the stored weight partly carries:

    vector      16 coordinates from a standard normal, the other 752 zero
    quality q   a standard normal; the stored weight is clip(0.5 + 0.15 q, 0.05, 0.95)
    truth       true with probability sigmoid(1.5 (h . v) + 0.8 q - 0.2), h a unit direction of the world

So the prominence null carries the part of the truth the stored weight carries, as an instance's might, and none
of the vector's. Records rest on three distinct claims drawn uniformly. Some records are reviewed by an outcome
that names the record (`confirming` when its three claims are true), then some claims by one that names the
claim, truthfully; all through the real route. The figures are the spec's and are constants here; a world is a
function of its seed.

DETERMINISM is CL-2's (tests/fixtures/cl_worlds.py): every draw from `random.Random(seed).random()` alone, the
rig's clock, act ids drawn from the seed, no lifespan. One difference from CL-2's worlds: a normal is Box and
Muller's transform of two uniforms, through the platform's `log` and `cos`, so its last digit may differ between
platforms. Under the Windows Python in Wine it does (one or two units in the last place, in about 3% of the
vector coordinates and a few weights); the truth, the records and the reviews do not; and worlds 1 and 2 run with
those floats give the recorded figures to every digit (checked on 7 December).

THE SEEDS. The rig's are 1 to 60, pre-registered, and are not drawn before its one run: the tests that came before
it use seeds from 1000 up and smaller shapes.

WHAT IT DOES NOT SHOW. An instance. A world is a few hundred rows whose truth was drawn from a seed, and its
vectors carry the truth by construction; whether an instance's do is what its own held-out labels say.
"""
from __future__ import annotations

import contextlib
import math
import random
from dataclasses import dataclass, field
from pathlib import Path

from tests.fixtures import cl_worlds
from tests.fixtures.cl_worlds import Live, seeded_ids, served

DIM, USED = 768, 16
N_CLAIMS, N_RECORDS, PER_RECORD = 400, 1200, 3
BY_RECORD, BY_CLAIM = 240, 160
VECTOR_SIGNAL, QUALITY_SIGNAL, OFFSET = 1.5, 0.8, -0.2
WEIGHT_BASE, WEIGHT_SLOPE, WEIGHT_MIN, WEIGHT_MAX = 0.5, 0.15, 0.05, 0.95
PLACES = ("north", "south", "east", "west")
MODEL = "cl-rank-rig"


def claim_text(index: int) -> tuple:
    """(subject, relation, object) of the index-th claim: distinct for 480 indexes, of a shape the gate admits."""
    subject, relation, obj = cl_worlds.claim_text(index % 120)
    return f"{PLACES[index // 120 % len(PLACES)]} {subject}", relation, obj


def normal(rng) -> float:
    """One standard normal from two uniform draws (Box and Muller), so that a world needs `rng.random()` only."""
    u, v = rng.random(), rng.random()
    return math.sqrt(-2.0 * math.log(1.0 - u)) * math.cos(2.0 * math.pi * v)


@dataclass(frozen=True)
class Drawn:
    """What a seed says, before any store."""
    hidden: tuple                  # the world's direction, a unit vector of USED coordinates
    vectors: tuple                 # each claim's USED coordinates
    quality: tuple
    weights: tuple                 # each claim's stored weight
    truth: tuple
    records: tuple                 # each record's claims, by index
    reviewed_records: tuple        # by index, in review order
    reviewed_claims: tuple         # by index, in review order


def draw(seed: int, *, claims: int = N_CLAIMS, records: int = N_RECORDS, per_record: int = PER_RECORD,
         by_record: int = BY_RECORD, by_claim: int = BY_CLAIM) -> Drawn:
    rng = random.Random(f"cl-rank-world-{seed}")
    hidden = [normal(rng) for _ in range(USED)]
    norm = math.sqrt(sum(h * h for h in hidden))
    hidden = tuple(h / norm for h in hidden)
    vectors, quality, weights, truth = [], [], [], []
    for _ in range(claims):
        v = tuple(normal(rng) for _ in range(USED))
        q = normal(rng)
        logit = VECTOR_SIGNAL * sum(a * b for a, b in zip(hidden, v)) + QUALITY_SIGNAL * q + OFFSET
        vectors.append(v)
        quality.append(q)
        weights.append(min(WEIGHT_MAX, max(WEIGHT_MIN, WEIGHT_BASE + WEIGHT_SLOPE * q)))
        truth.append(rng.random() < 1.0 / (1.0 + math.exp(-logit)))
    sets = []
    for _ in range(records):
        chosen: list = []
        while len(chosen) < per_record:
            index = min(int(rng.random() * claims), claims - 1)
            if index not in chosen:
                chosen.append(index)
        sets.append(tuple(chosen))
    record_keys = [rng.random() for _ in range(records)]
    claim_keys = [rng.random() for _ in range(claims)]
    by_r = sorted(range(records), key=lambda i: (record_keys[i], i))[:by_record]
    by_c = sorted(range(claims), key=lambda i: (claim_keys[i], i))[:by_claim]
    return Drawn(hidden=hidden, vectors=tuple(vectors), quality=tuple(quality), weights=tuple(weights),
                 truth=tuple(truth), records=tuple(sets), reviewed_records=tuple(by_r), reviewed_claims=tuple(by_c))


def full_vector(used) -> list:
    return [float(x) for x in used] + [0.0] * (DIM - len(used))


@dataclass
class World:
    live: Live
    drawn: Drawn
    claim_ids: list = field(default_factory=list)       # by index
    lineage_ids: list = field(default_factory=list)     # by record index

    @property
    def db(self):
        return self.live.services.store.conn

    def truth_of(self) -> dict:
        return {claim: self.drawn.truth[i] for i, claim in enumerate(self.claim_ids)}


def build(live: Live, drawn: Drawn, *, vectors: bool = True) -> World:
    """The seed's world written into a served store: claims, their vectors, records, reviews, in that order."""
    from backend.kb.semantic_index import SemanticIndex
    out = World(live=live, drawn=drawn)
    index = SemanticIndex(live.services.store)
    for i in range(len(drawn.truth)):
        subject, relation, obj = claim_text(i)
        claim = live.claim(subject, relation, obj, weight=drawn.weights[i])
        out.claim_ids.append(claim)
        if vectors:
            index.upsert(claim, f"{subject} {relation} {obj}", full_vector(drawn.vectors[i]), model=MODEL)
    out.lineage_ids = [live.record([out.claim_ids[i] for i in chosen]) for chosen in drawn.records]
    for record in drawn.reviewed_records:
        good = all(drawn.truth[i] for i in drawn.records[record])
        resp = live.outcome("confirming" if good else "contradicting", lineage_id=out.lineage_ids[record])
        assert resp.status_code == 200, resp.text
    for i in drawn.reviewed_claims:
        resp = live.outcome("confirming" if drawn.truth[i] else "contradicting", belief_ids=[out.claim_ids[i]])
        assert resp.status_code == 200, resp.text
    return out


@contextlib.contextmanager
def world(root: Path, seed: int, *, vectors: bool = True, **shape):
    """The seed's world at `root` (an empty folder of the caller's), served."""
    drawn = draw(seed, **shape)
    with served(root) as live, seeded_ids(f"rank-{seed}"):     # the ids of the world's own acts; none of the app's start
        yield build(live, drawn, vectors=vectors)
