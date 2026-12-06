"""W9 (run/specs/W9.md, D1 to D3) — the instance's Ed25519 key.

The key says WHO sealed, never WHEN: a priority claim needs a time a stranger
trusts, which is anchoring's (D7). One key per instance, made at its first use
into the data root beside kb.db as `instance_key.json`: the 32-byte seed, the
public key and when it was made. The file is its owner's alone (W16 part 5a,
`backend/memory/key_access.py`): mode 0600 on POSIX; on Windows an access list
of one entry, the account the process runs as. That is so at creation, before
the seed is written, and a key that exists is made so at its first read in a
process: only its access list changes, never its bytes (`access_state` says
what was found). It is never written to `.env`, a log, a record or a prompt,
and nothing but this module reads the seed.

Signing uses `cryptography` (pinned in requirements.txt, D2). Verifying never
needs it: `scripts/nexus_verify.py` carries its own RFC 8032 check.

A key file whose public half is not its seed's, or that cannot be read, is
refused by name (`KeyMismatch`) and never repaired or replaced: a silent new
key would sign as someone else. This is not `backend/identity.py`, which is
W4's boundary for who a REQUEST is from.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from backend.memory import key_access

logger = logging.getLogger(__name__)

KEY_FILE = "instance_key.json"
# Where the key lands beside the default store (`backend/kb/schema.py`'s DEFAULT_DB, `data/kb.db`): named so
# the writer ratchet (tests/_writers.py), the ignore rules and the data/ sentinel see it. Never in git.
DEFAULT_KEY_PATH = "data/instance_key.json"
ALGORITHM = "ed25519"


class KeyMismatch(RuntimeError):
    """The key file cannot be the instance's key; nothing was signed and the file is left as it was."""


@dataclass(frozen=True)
class InstanceKey:
    public_key: bytes
    created_at: float
    path: Path
    _private: Ed25519PrivateKey = field(repr=False, compare=False)
    # W9's delta check 3 — the archive's next block index when the key was made, beside the store it was made
    # for: where the instance moved to it. None for a key made with no archive at hand.
    made_at_block: "int | None" = None

    @property
    def key_id(self) -> str:
        return hashlib.sha256(self.public_key).hexdigest()

    def sign(self, message: bytes) -> bytes:
        return self._private.sign(bytes(message))

    def identity(self) -> dict:
        """What `GET /identity` serves: the public half, nothing else."""
        return {"algorithm": ALGORITHM, "public_key": self.public_key.hex(), "key_id": self.key_id,
                "created_at": self.created_at}


_cache: dict[str, InstanceKey] = {}
_lock = threading.Lock()
# W16 part 5a — what the access step last said of each key this process read, by resolved path.
_access: "dict[str, dict]" = {}
NOT_LOADED = "not_loaded"


def access_state(path) -> dict:
    """`{"access", "detail"}` for the key at `path`: what the step that makes a key file its owner's alone found
    when this process read the key (`key_access.STATES`), or `not_loaded` when it has not. It reads no file and
    makes no key."""
    return dict(_access.get(str(Path(path).resolve()), {"access": NOT_LOADED, "detail": None}))


def _restrict(path: Path) -> None:
    """The key at `path`, just read, made its owner's alone (its access list only), and the outcome kept and
    said: once in a process for each key, since a key is read once. Nothing here stops the key being used."""
    state, detail = key_access.owner_only(path)
    _access[str(path.resolve())] = {"access": state, "detail": detail}
    if state == "restricted":
        logger.info("the key file's access list was restricted to its owner (%s); nothing else of the file "
                    "changed", detail or "it had its folder's")
    elif state != "owner_only":
        logger.warning("the key file's access list is not its owner's alone and was not made so (%s: %s); the key "
                       "is used as it is, and whoever can read its folder can read it", state, detail)


def _public(private: Ed25519PrivateKey) -> bytes:
    return private.public_key().public_bytes(encoding=serialization.Encoding.Raw,
                                             format=serialization.PublicFormat.Raw)


def _read(path: Path) -> InstanceKey:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        private = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(data["seed"]))
        stored, created = bytes.fromhex(data["public_key"]), float(data["created_at"])
        made = data.get("made_at_block")
        if made is not None and (isinstance(made, bool) or not isinstance(made, int) or made < 0):
            raise ValueError("made_at_block is not a block index")
    except OSError:
        raise                                       # a file the process cannot read is `key_unreadable`, not a mismatch
    except (ValueError, KeyError, TypeError) as e:
        raise KeyMismatch(f"{path.name} cannot be read as an Ed25519 key ({type(e).__name__}); nothing was "
                          "signed, and the file is not replaced") from None
    if data.get("algorithm") != ALGORITHM or _public(private) != stored:
        raise KeyMismatch(f"{path.name}'s public key is not its seed's; nothing was signed, and the file is "
                          "not replaced")
    return InstanceKey(public_key=stored, created_at=created, path=path, _private=private, made_at_block=made)


def _create(path: Path, now: float, made_at_block: "int | None" = None) -> None:
    """Write a new key file if there is none, atomically: the body goes to a
    file of its own first and is linked into place only if `path` is absent,
    so a second process never reads half a key, and an existing key is never
    overwritten."""
    private = Ed25519PrivateKey.generate()
    seed = private.private_bytes(encoding=serialization.Encoding.Raw, format=serialization.PrivateFormat.Raw,
                                 encryption_algorithm=serialization.NoEncryption())
    fields = {"algorithm": ALGORITHM, "seed": seed.hex(), "public_key": _public(private).hex(), "created_at": now}
    if made_at_block is not None:
        fields["made_at_block"] = made_at_block
    body = json.dumps(fields, sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_name(f".{path.name}.{uuid.uuid4().hex}")
    fd = os.open(scratch, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        # W16 part 5a — the file is made its owner's alone while it is empty: no byte of the seed is on disk
        # under its folder's access list (Windows; on POSIX the mode above has done it). A hard link shares it.
        key_access.owner_only(scratch)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(scratch, path)
        except FileExistsError:
            pass                                    # another process made it first: theirs is the key
        except OSError:
            # A filesystem without hard links (FAT, some network shares):
            # create the file itself exclusively, so a key is still never
            # overwritten; the single-writer lock (W2) keeps two NEXUS
            # processes off one store, so a half-written read cannot race it.
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                pass
            else:
                key_access.owner_only(path)             # in place, and empty still
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(body)
                    f.flush()
                    os.fsync(f.fileno())
    finally:
        try:
            scratch.unlink(missing_ok=True)
        except OSError as e:                        # held by another process (an antivirus, on Windows): the key
            logger.warning("the key's scratch file %s could not be removed now (%s): it holds a copy of the private "
                           "key; remove it by hand once nothing holds it", scratch.name, type(e).__name__)


def key_id_at(path) -> str:
    """The id of the key in the file at `path`, read and checked as a key is, and nothing else: the file's access
    list is not touched and the key is not kept (W16 part 7b: `scripts/backup.py` reads its source, never more).
    A file that is not a key raises `KeyMismatch`."""
    return _read(Path(path)).key_id


class KeyCopy(NamedTuple):
    """What `copy_for_backup` made: the key's id, and what the step that makes a file its owner's alone found on
    the copy (`access`, one of `key_access.STATES`; `detail` what it saw). A file system that keeps no access list
    reads `unsupported`: the copy is made all the same, as a key is (part 5a), and the caller says so."""
    key_id: str
    access: str
    detail: "str | None"


def copy_for_backup(src, dst) -> KeyCopy:
    """W16 part 7b — a copy of the key file for a backup that was asked to hold it (`scripts/backup.py
    --with-key`), made here so that this module stays the only one that writes a key file (S6). Returns the key's
    id and the copy's access state (W16's verifier, S3: the state used to be dropped, so a copy made on a file
    system that keeps no access list was said to be its owner's alone).

    The source is read and nothing of it changes: not its bytes, and not its access list, because a backup is
    read-only on its source. The copy is created exclusively (an existing file is never written over:
    `FileExistsError`) and made its owner's alone while it is empty, as a new key is; then it takes the source's
    bytes. A source that is not a key is not copied (`KeyMismatch`), and a copy that could not be finished is
    removed: half a key file is still part of a seed."""
    src, dst = Path(src), Path(dst)
    key_id = key_id_at(src)
    body = src.read_bytes()
    fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        access, detail = key_access.owner_only(dst)     # while it is empty, as `_create` does
        with os.fdopen(fd, "wb") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        try:
            dst.unlink(missing_ok=True)
        except OSError:
            logger.warning("the key's copy %s could not be finished or removed: it may hold part of the private "
                           "key; remove it by hand", dst.name)
        raise
    return KeyCopy(key_id, access, detail)


def _next_block(chain) -> "int | None":
    if chain is None:
        return None
    latest = chain.latest()
    return latest.index + 1 if latest is not None else 0


def load_or_create(path, *, now: float | None = None, chain=None) -> InstanceKey:
    """The instance's key at `path`: read it, or make it at the first use.
    Made beside `chain` (the archive it signs for), the file records the
    archive's next block index (`made_at_block`): where the instance moved to
    this key, which closes the previous key's range (W9's delta check 3)."""
    path = Path(path)
    with _lock:
        cached = _cache.get(str(path.resolve()))
        if cached is not None:
            return cached
        if not path.exists():
            _create(path, time.time() if now is None else now, _next_block(chain))
        key = _read(path)
        _restrict(path)                                 # W16 part 5a: a key that exists, at its first read here
        _cache[str(path.resolve())] = key
        return key


# ---------- W9 part 2: what is signed, and the instance's keys over time ----------

STATEMENT_PREFIX = b"NEXUS-BLOCK-V1\x00"


def block_statement(index: int, block_hash: str) -> bytes:
    """The bytes an instance signs for a block: a fixed prefix (so a block
    signature is never a signature over anything else), the block's index as
    eight big-endian bytes, and its 32-byte hash. `scripts/nexus_verify.py`
    builds the same bytes from a credential."""
    if not (isinstance(index, int) and 0 <= index < 2 ** 63):
        raise ValueError(f"a block index is a non-negative integer, not {index!r}")
    raw = bytes.fromhex(block_hash)
    if len(raw) != 32:
        raise ValueError("a block hash is 32 bytes")
    return STATEMENT_PREFIX + index.to_bytes(8, "big") + raw


def signer_for(path, chain):
    """`(index, block_hash) -> (key_id, signature_hex)` with the key at `path`,
    read at the first signature, not before: a services object that never
    appends a block never makes a key."""
    def sign(index: int, block_hash: str) -> tuple[str, str]:
        key = load_or_create(path, chain=chain)
        cut = _revoked_from(chain, key.key_id)
        if cut is not None and index >= cut:        # W16 part 5b: the block is appended unsigned, and counted
            raise KeyRevoked(f"the instance's key is revoked from block {cut} and signs no block from there on; "
                             "replace it (docs/OPERATOR_RUNBOOK.md)")
        return key.key_id, key.sign(block_statement(index, block_hash)).hex()
    return sign


def identity_source_for(path, chain):
    """The current key's public identity, with where it was made (`made_at_block`), for its announcement."""
    def source() -> dict:
        key = load_or_create(path, chain=chain)
        return {**key.identity(), "made_at_block": key.made_at_block}
    return source


def _took_over(made_at, otherwise: int, previous_start: int) -> int:
    """Where a key took over from the one before it: the block index the archive had reached when it was
    made, when that is known and falls inside the previous key's period, else `otherwise` (its announcement,
    or for a key still pending, the next block). A key file put back after another was made carries the
    point where it was first made, which falls before the previous period, so it falls back."""
    if isinstance(made_at, int) and not isinstance(made_at, bool) and previous_start <= made_at <= otherwise:
        return made_at
    return otherwise


def identity_document(key: InstanceKey, chain=None) -> dict:
    """What `GET /identity` serves (the operator's decision 1): the current
    key, and every key the chain has announced with its period, oldest first.
    A period is a range of blocks from the block that announced the key
    (`announced_in`) up to, not including, `until_block`. The current key's
    own period is open (`until_block: null`); any other ends where the next
    key took over: the archive's next block when that key was made, recorded
    in its key file and its announcement (`_took_over`), so a block appended
    unsigned afterwards (the new key unreadable, a rotation not yet announced)
    never widens it, and every block the period's archive held when the key
    was replaced stays inside it, a restore's included (W9's delta checks 1
    to 3). A key file put back after another was made reopens its own range
    (BACKLOG W9-B12). Blocks, not times, because a block's index only grows
    while a clock can be set back (a restore onto another machine);
    `active_from` is the announcing block's time and `active_to` the time of
    the block at `until_block`, null while no block is there yet, for a
    reader. A current key the chain has not announced yet (a first start, or
    a new key after a restore or a lost key file) is `pending`, with
    `announced_in: null` and `from_block` the next block: the next block
    appended announces it."""
    history = chain.announced_keys() if chain is not None else []
    revoked: dict = {}                              # W16 part 5b: each key's revocations, as the chain holds them
    for r in (chain.revocations() if chain is not None and hasattr(chain, "revocations") else []):
        revoked.setdefault(r.get("key_id"), []).append({name: r.get(name) for name in REVOCATION_STATED})
    latest = chain.latest() if chain is not None else None
    next_block = latest.index + 1 if latest is not None else 0
    pending = not history or history[-1]["key_id"] != key.key_id
    keys = []
    for n, a in enumerate(history):
        nxt = history[n + 1] if n + 1 < len(history) else None
        if nxt is not None:
            until = _took_over(nxt.get("made_at_block"), nxt["announced_in"], a["announced_in"])
        elif pending:
            until = _took_over(key.made_at_block, next_block, a["announced_in"])
        else:
            until = None                            # the current key's own period
        keys.append({"key_id": a["key_id"], "public_key": a["public_key"], "algorithm": a["algorithm"],
                     "reason": a["reason"], "previous_key_id": a["previous_key_id"],
                     "announced_in": a["announced_in"], "until_block": until,
                     "active_from": a["active_from"],
                     "active_to": chain.block_time(until) if until is not None else None})
    if pending:
        keys.append({"key_id": key.key_id, "public_key": key.public_key.hex(), "algorithm": ALGORITHM,
                     "reason": "rotation" if keys else "first",
                     "previous_key_id": keys[-1]["key_id"] if keys else None,
                     "announced_in": None, "until_block": None, "active_from": None, "active_to": None,
                     "pending": True, "from_block": next_block})
    for entry in keys:                              # said only of a key that has one: a default is said by absence
        if entry["key_id"] in revoked:
            entry["revocations"] = [dict(r) for r in revoked[entry["key_id"]]]
    return {**key.identity(), "keys": keys}


# ---------- W16 part 5b: a key's word withdrawn from a block on (docs/TALIMA_SPEC.md, section 8) ----------

REVOCATION_FIELDS = ("key_id", "from_block", "reason", "revoked_at")           # the record: these, and no other
REVOCATION_STATED = ("from_block", "in_block", "record_hash", "reason", "revoked_at")   # in a key's identity entry
REASON_MAX = 200


class RevocationRefused(ValueError):
    """`<name>: <why>`; nothing was appended."""

    def __init__(self, refused: str, detail: str):
        super().__init__(f"{refused}: {detail}")
        self.refused, self.detail = refused, detail


class KeyRevoked(RuntimeError):
    """The key is revoked from this block or an earlier one: it signs nothing there."""


def revocation_hash(record: dict) -> str:
    """A revocation's hash: the SHA-256 of the canonical JSON of its four members (M-REV-1), whatever else the
    record is carried with. `scripts/nexus_verify.py` makes the same bytes from an identity's entry."""
    body = {name: record[name] for name in REVOCATION_FIELDS}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode("ascii")).hexdigest()


def _revoked_from(chain, key_id) -> "int | None":
    return chain.revoked_from(key_id) if chain is not None and hasattr(chain, "revoked_from") else None


def revoke(chain, key: InstanceKey, *, key_id, from_block, reason, now: "float | None" = None) -> dict:
    """Withdraw the word of the key `key_id` from block `from_block` on, in the chain: one `governance` block,
    appended now and signed by `key` (the key in force, which it announces if no block has), whose fingerprint
    carries the record and whose header seals its hash under the `revocation` root. From then on the identity
    document states it, a verifier takes no signature by that key for a block at or after `from_block`, and a
    document that rested on one is signed at issue by the key in force (`credentials._signature`).

    The caller confirms (Law 3: the route). Refused by name, nothing appended (`RevocationRefused`): a reason that
    is not one line of 1 to 200 characters (`bad_reason`); the key in force (`current_key`: the block that records
    a revocation is signed by the key that follows, so the key is replaced first); a key no block of this chain
    announced (`unknown_key`); a `from_block` that is not a block index from 0 to where the key's period ended
    (`outside_period`: the period's end itself withdraws no signature, and says the key is not to be trusted);
    and a revocation that would withdraw nothing more (`not_earlier`). A revocation is never withdrawn: another
    one only moves the block earlier."""
    if not isinstance(reason, str) or not reason.strip() or len(reason) > REASON_MAX \
            or any(ord(c) < 32 or ord(c) == 127 for c in reason):
        raise RevocationRefused("bad_reason", f"a reason is one line of 1 to {REASON_MAX} characters")
    if key_id == key.key_id:
        raise RevocationRefused("current_key", "this is the key the instance signs with. Replace it first "
                                "(docs/OPERATOR_RUNBOOK.md): the block that records a revocation is signed by the "
                                "key that follows")
    periods = [k for k in identity_document(key, chain)["keys"]
               if k["key_id"] == key_id and k.get("announced_in") is not None]
    if not periods:
        raise RevocationRefused("unknown_key", "no block of this chain announced a key of this id")
    latest = chain.latest()
    next_block = latest.index + 1 if latest is not None else 0
    end = max(k["until_block"] if k.get("until_block") is not None else next_block for k in periods)
    if isinstance(from_block, bool) or not isinstance(from_block, int) or not 0 <= from_block <= end:
        raise RevocationRefused("outside_period", f"from_block is a block index from 0 to {end}, where the key's "
                                "period ended")
    cut = _revoked_from(chain, key_id)
    if cut is not None and from_block >= cut:
        raise RevocationRefused("not_earlier", f"the key is revoked from block {cut} already. A revocation is "
                                "never withdrawn, and another one only moves that block earlier")
    record = {"key_id": key_id, "from_block": from_block, "reason": reason,
              "revoked_at": time.time() if now is None else now}
    digest = revocation_hash(record)
    block = chain.append({"kind": "governance",
                          "revocation_seal": {"count": 1, "revocations": [record], "leaves": [digest]}},
                         "", kind="governance")
    return {**record, "record_hash": digest, "in_block": block.index, "signing_key_id": block.instance_key_id}
