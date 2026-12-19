"""CL-5: the worlds the plausibility rig runs on (run/specs/CL-5.md, Q7 and its addendum), and the served store CL-5's
tests fit on.

A WORLD is a store whose every claim has a truth the rig knows and the store does not, and whose truth is a
structure: 60 entities in 6 types of 10; 4 relations, each with a domain type and a range type (an earlier and a
later type in an order drawn from the seed); 600 claims of the `extraction` class, each with a relation drawn
uniformly and a subject drawn from its domain, true with probability 0.7 (its object then drawn from the range,
otherwise from another type). The stored weight is 0.6 for every claim, so the prominence null knows nothing.

PLANTED, before any review: two spellings of one entity (the entity's name in capitals on half its claims, drawn
by coin, and a copy in capitals of five of its true claims: five duplicate pairs); and the reverse (o, r, s) of
five true claims. Then 360 of the 600 drawn claims, drawn without replacement, are reviewed truthfully by an
outcome that names the claim, through the real route. The planted rows are never reviewed.

DETERMINISM is CL-2's: every draw from `random.Random(seed).random()` alone and no transcendental function, the
rig's clock, act ids drawn from the seed, no lifespan.

THE SEEDS. The rig's are 1 to 40, pre-registered, and are not drawn before its one run: the tests use seeds from
1000 up and smaller shapes.

WHAT IT DOES NOT SHOW. An instance: a world's truth is a type structure by construction.
"""
from __future__ import annotations

import contextlib
import random
from dataclasses import dataclass, field
from pathlib import Path

from tests.fixtures.cl_worlds import Live, seeded_ids, served

ENTITIES, TYPES, RELATIONS, CLAIMS, TRUE_P = 60, 6, 4, 600, 0.7
REVIEWED, PLANTED = 360, 5
WEIGHT = 0.6
ADJECTIVES = ("amber", "brisk", "calm", "dusty", "eager", "faint", "glossy", "hollow", "ivory", "jagged", "keen",
              "lunar")
NOUNS = ("anchor", "bridge", "candle", "delta", "engine", "feather", "garden", "harbor", "island", "jacket")
RELATION_NAMES = ("requires", "supports", "contains", "produces")


def entity_name(n: int) -> str:
    """A distinct name of a shape the gate admits, for 120 indexes."""
    return f"{ADJECTIVES[n % len(ADJECTIVES)]} {NOUNS[n // len(ADJECTIVES) % len(NOUNS)]}"


@dataclass(frozen=True)
class Drawn:
    typed: tuple                    # each relation's (domain type, range type)
    claims: tuple                   # (subject index, relation index, object index, true)
    reviewed: tuple                 # indexes into claims, in review order
    variant: int                    # the entity whose name is also written in capitals
    variant_claims: tuple           # indexes of the claims written with the capitals
    duplicates: tuple               # indexes of the true claims copied in capitals
    reversed: tuple                 # indexes of the true claims whose reverse is planted


def draw(seed: int, *, entities: int = ENTITIES, types: int = TYPES, relations: int = RELATIONS,
         claims: int = CLAIMS, reviewed: int = REVIEWED, true_p: float = TRUE_P, planted: int = PLANTED) -> Drawn:
    rng = random.Random(f"cl-plaus-world-{seed}")
    kind = [n % types for n in range(entities)]
    order_keys = [rng.random() for _ in range(types)]
    order = sorted(range(types), key=lambda t: (order_keys[t], t))
    pairs = [(a, b) for a in range(types) for b in range(a + 1, types)]
    pair_keys = [rng.random() for _ in pairs]
    chosen = sorted(range(len(pairs)), key=lambda i: (pair_keys[i], i))[:relations]
    typed = tuple((order[pairs[i][0]], order[pairs[i][1]]) for i in chosen)
    members = [[e for e in range(entities) if kind[e] == t] for t in range(types)]
    seen, out = set(), []
    while len(out) < claims:
        r = min(int(rng.random() * relations), relations - 1)
        domain, range_type = typed[r]
        s = members[domain][min(int(rng.random() * len(members[domain])), len(members[domain]) - 1)]
        true = rng.random() < true_p
        pool = (members[range_type] if true
                else [e for e in range(entities) if kind[e] != range_type and e != s])
        o = pool[min(int(rng.random() * len(pool)), len(pool) - 1)]
        if (s, r, o) in seen:
            continue
        seen.add((s, r, o))
        out.append((s, r, o, true))
    keys = [rng.random() for _ in out]
    review = tuple(sorted(range(len(out)), key=lambda i: (keys[i], i))[:reviewed])
    variant = out[0][0]
    touching = [i for i, (s, _r, o, _t) in enumerate(out) if variant in (s, o)]
    variant_claims = tuple(i for i in touching if rng.random() < 0.5)
    true_touching = [i for i in touching if out[i][3] and i not in variant_claims]
    duplicates = tuple(true_touching[:planted])
    true_others = [i for i, c in enumerate(out) if c[3] and variant not in (c[0], c[2])]
    reverse_keys = [rng.random() for _ in true_others]
    reversed_ = tuple(true_others[i] for i in sorted(range(len(true_others)),
                                                     key=lambda i: (reverse_keys[i], i))[:planted])
    return Drawn(typed=typed, claims=tuple(out), reviewed=review, variant=variant, variant_claims=variant_claims,
                 duplicates=duplicates, reversed=reversed_)


@dataclass
class World:
    live: Live
    drawn: Drawn
    claim_ids: list = field(default_factory=list)        # by index of drawn.claims
    duplicate_ids: list = field(default_factory=list)    # (original id, copy id) for each planted duplicate pair
    reversed_ids: list = field(default_factory=list)     # (original id, reverse id) for each planted reverse

    @property
    def db(self):
        return self.live.services.store.conn

    def truth_of(self) -> dict:
        return {claim: self.drawn.claims[i][3] for i, claim in enumerate(self.claim_ids)}


def name_of(drawn: Drawn, index: int, entity: int) -> str:
    """The name entity `entity` has in claim `index`: in capitals where the world wrote it so."""
    name = entity_name(entity)
    return name.upper() if entity == drawn.variant and index in drawn.variant_claims else name


def build(live: Live, drawn: Drawn) -> World:
    out = World(live=live, drawn=drawn)
    for i, (s, r, o, _true) in enumerate(drawn.claims):
        out.claim_ids.append(live.claim(name_of(drawn, i, s), RELATION_NAMES[r], name_of(drawn, i, o),
                                        weight=WEIGHT))
    for i in drawn.duplicates:
        s, r, o, _true = drawn.claims[i]
        copy = live.claim(name_of(drawn, i, s).upper() if s == drawn.variant else name_of(drawn, i, s),
                          RELATION_NAMES[r],
                          name_of(drawn, i, o).upper() if o == drawn.variant else name_of(drawn, i, o),
                          weight=WEIGHT)
        out.duplicate_ids.append((out.claim_ids[i], copy))
    for i in drawn.reversed:
        s, r, o, _true = drawn.claims[i]
        back = live.claim(name_of(drawn, i, o), RELATION_NAMES[r], name_of(drawn, i, s), weight=WEIGHT)
        out.reversed_ids.append((out.claim_ids[i], back))
    for i in drawn.reviewed:
        resp = live.outcome("confirming" if drawn.claims[i][3] else "contradicting", belief_ids=[out.claim_ids[i]])
        assert resp.status_code == 200, resp.text
    return out


@contextlib.contextmanager
def world(root: Path, seed: int, **shape):
    """The seed's world at `root` (an empty folder of the caller's), served."""
    drawn = draw(seed, **shape)
    with served(root) as live, seeded_ids(f"plaus-{seed}"):
        yield build(live, drawn)
