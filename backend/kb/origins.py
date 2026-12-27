"""CM-6 — where a claim came from, when a person brought it in: an item of Wikidata, or a page that a search found.

A claim's `source` says of what kind it is (`wikidata`, `human_assertion`). Which item or which page it was taken from, and when it
was last brought in, stood nowhere (run/specs/CM-6.md, 6 and 7). `claim_origins` holds it: one row each time, written by
`TripleStore.add()` in the claim's own transaction, never changed and never deleted. It is a note and no proof: the recorded
request that the claim came by is the sealed thing (W10b), and `action_id` names it. No person is named here.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urlsplit

WIKIDATA, WEB = "wikidata", "web"
MAX_ADDRESS, MAX_NAME = 2000, 300


class OriginRefused(ValueError):
    """`origin_…: <why>` — what was said of where a claim came from is not kept, and neither is the claim."""


@dataclass(frozen=True)      # Law 1
class Origin:
    kind: str                           # WIKIDATA | WEB
    ref: str                            # the item's id, or the page's address
    name: str                           # what the person was shown: the item's name and description, or the page's title
    action_id: "str | None" = None      # the recorded request it came by


def of_page(address: str, name: str) -> Origin:
    """The origin of a fact kept from a page: its address as the search gave it. An address that carries a name and a
    password, or is no web address, is refused."""
    address, name = (address or "").strip(), " ".join((name or "").split())[:MAX_NAME]
    if len(address) > MAX_ADDRESS:
        raise OriginRefused(f"origin_too_long: a page's address is at most {MAX_ADDRESS} characters")
    try:
        parts = urlsplit(address)
        whole = parts.scheme in ("http", "https") and bool(parts.hostname) and address.isprintable() and " " not in address
    except ValueError:
        parts, whole = None, False
    if not whole:
        raise OriginRefused("origin_no_address: a page's address begins with http:// or https:// and names a site")
    if parts.username is not None or parts.password is not None:
        raise OriginRefused("origin_with_credentials: the address carries a name or a password, which would be kept")
    return Origin(WEB, address, name)


def insert(conn, triple_id: int, now: float, origin: Origin) -> None:
    """The one writer. No commit: the claim's transaction holds it."""
    conn.execute("INSERT INTO claim_origins (triple_id, ts, kind, ref, name, action_id) VALUES (?, ?, ?, ?, ?, ?)",
                 (int(triple_id), float(now), origin.kind, origin.ref, origin.name, origin.action_id))


def latest(conn, triple_ids: Iterable[int]) -> "dict[int, dict]":
    """`{claim id: where it was last brought in from, when, and how often}` for the claims that were; others are absent."""
    ids, out = sorted({int(i) for i in triple_ids if i is not None}), {}
    if not ids or not conn.has_table("claim_origins"):
        return out
    for at in range(0, len(ids), 500):
        part = ids[at:at + 500]
        for r in conn.execute(f"SELECT triple_id, ts, kind, ref, name, action_id FROM claim_origins "
                              f"WHERE triple_id IN ({','.join('?' * len(part))}) ORDER BY id", part).fetchall():
            claim = int(r["triple_id"])
            out[claim] = {"kind": r["kind"], "ref": r["ref"], "name": r["name"], "action_id": r["action_id"],
                          "at": r["ts"], "times": out.get(claim, {}).get("times", 0) + 1}
    return out
