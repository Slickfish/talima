"""W16 part 5b (run/specs/W16.md E22, E23; Amendment 12's exit condition 5): a key's word withdrawn from a block on.

WHAT IS HELD
    R1  The record is four members, `key_id`, `from_block`, `reason`, `revoked_at`, and its hash the SHA-256 of
        their canonical JSON: computed here apart from the module, moved by each member and by no fifth one.
    R2  The act is in the chain. `revoke` appends one `governance` block whose fingerprint carries the record and
        whose header seals a `revocation` root over its hash, signed by the key in force, which it announces when no
        block has; `revocations()` reads it back, from the store as from memory; the chain's own verifier holds; no
        earlier block gained a root or moved.
    R3  Refused by name, with nothing appended: the key the instance signs with (`current_key`), a key no block
        announced (`unknown_key`), a block that is negative, not an integer or past the end of the key's period
        (`outside_period`), a reason empty, too long or of more than one line (`bad_reason`), and a revocation that
        withdraws nothing more (`not_earlier`). An earlier block is taken: a revocation only ever moves back.
    R4  The identity document. With no revocation no entry has a `revocations` member; with one, every entry of
        that key lists it, `{from_block, in_block, record_hash, reason, revoked_at}`, in block order, and no other
        key's entry does.
    R5  Documents issued after it. A block the revocation did not reach keeps its own signature (`seal`); a block
        it withdrew is signed at issue by the key in force (`issue`): the credential, the commitment receipt and the
        chain document verify against the identity, and a chain document asked for with no key is refused by name.
    R6  THE WITNESS (the worklist's): the withdrawn block's own signature, by the revoked key, presented as a copy
        of that key would present it, is refused `signature_by_revoked_key`: at the revocation's block and after,
        `seal` or `issue`; one block before it the same key's signature is taken. The identity carries it: against
        the identity taken before the revocation the same document verifies.
    R7  A chain document is held to the identity's word: the reference producer's verifies; against an identity
        taken before the revocation it is `revocation_unstated`; a revocation stated in another block is
        `revocation_not_sealed`; one whose members do not hash to its `record_hash` is `revocation_mismatch`; a
        listed leaf of another length is `leaf_malformed`; a `revocations` member of another shape is `malformed`.
    R8  The route, `POST /governance/revocations/confirm`: gated; Law 3's refusal recorded and nothing appended; the
        refusals of R3 by status and name, `current_key` and `not_earlier` recorded, `unknown_key` and
        `outside_period` not (AT's line); the read-only token refused; a confirmed revocation answered with its
        record and block, and served by `/identity` at once. It is a confirmed act: it stands under the freeze.
        `GET /governance/revocations` is its read half (T.1): gated, the keys and which can be revoked, the
        revocations held, and a template naming the earliest such key at its period's end, with no reason, so
        that sent as it stands it is refused and with a reason it withdraws nothing.
    R9  A revoked key signs nothing more. Put back as the instance's key, it leaves the next block unsigned
        (counted, the error named `KeyRevoked`), and a document that would rest on its signature at issue is
        refused `key_revoked`.
WHAT IS NOT HELD
    A revoked key's use BEFORE its block: a copy of the key signs a block of any earlier index, and only a chain
    or an anchor shows otherwise (docs/TALIMA_SPEC.md section 15). An entry point in the MCP process or the
    interceptor: their chains and documents go through the functions held here; nothing there makes a revocation.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
from types import SimpleNamespace

import pytest

from backend.memory import credentials, proofs
from backend.memory import instance_key as ik
from scripts import nexus_verify as nv
from tests.fixtures.ce_rig import RigClock
from tests.test_w8_proofs import _sealed, _turn

ROUTE = "/governance/revocations/confirm"
READ = "/governance/revocations"
REASON = "the key file was copied from a backup of the data folder"


def _block_of(svc, lineage_id) -> int:
    return int(proofs.build_proof(svc.lineage, svc.archive_chain, lineage_id)["block"]["index"])


def _replace_key(svc):
    """The operator's part: the key file is taken away, and the instance's next use of its key makes another."""
    path = svc.instance_key_path
    held = path.read_bytes()
    path.unlink()
    ik._cache.pop(str(path.resolve()), None)
    return held, ik.load_or_create(path, chain=svc.archive_chain)


def rig(tmp_path, *, replaced=True):
    """A console whose first key sealed two blocks, a record in each (`early`, `late`), and was then replaced."""
    svc, client, bearer, ids = _sealed(tmp_path)
    with RigClock().installed():
        late = _turn(client, bearer, "does magnesium help with sleep?")
        asyncio.run(svc.kairos.maybe_seal_governance(force=True))
    first = client.get("/identity").json()
    r = SimpleNamespace(svc=svc, client=client, bearer=bearer, chain=svc.archive_chain, early=ids[0], late=late,
                        first=first["key_id"], before=first)
    r.a, r.b = _block_of(svc, r.early), _block_of(svc, r.late)
    assert r.a < r.b and svc.archive_chain.get_block(r.b).instance_key_id == r.first, "the rig: two blocks, one key"
    if replaced:
        r.held, r.key = _replace_key(svc)
        assert r.key.key_id != r.first
    return r


def keys_of(r) -> list:
    return ik.identity_document(ik.load_or_create(r.svc.instance_key_path, chain=r.chain), r.chain)["keys"]


def credential(r, lineage_id) -> dict:
    return json.loads(json.dumps(credentials.build_credential(
        r.svc.lineage, r.chain, lineage_id, key_path=r.svc.instance_key_path, disclose=["model_id"])))


def names(verdict) -> list:
    return [f.split(":")[0] for f in verdict["failures"]]


# ---------------------------------------------------------------- R1: the record

def test_r1_the_record_is_four_members_and_its_hash_their_canonical_json():
    record = {"key_id": "ab" * 32, "from_block": 7, "reason": "copié", "revoked_at": 1700000000.5}
    apart = hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()
    assert ik.REVOCATION_FIELDS == ("key_id", "from_block", "reason", "revoked_at")
    assert ik.revocation_hash(record) == apart
    for name, other in (("key_id", "cd" * 32), ("from_block", 8), ("reason", "copie"), ("revoked_at", 1700000000)):
        assert ik.revocation_hash({**record, name: other}) != apart, name
    assert ik.revocation_hash({**record, "in_block": 9, "note": "a fifth member"}) == apart
    assert nv._revocation_hash(record) == apart, "the verifier's own, with nothing of NEXUS"


# ---------------------------------------------------------------- R2: the act, in the chain

def test_r2_a_revocation_is_one_signed_block_with_its_own_root(tmp_path):
    r = rig(tmp_path)
    before = [(b.index, b.block_hash, sorted(b.roots or {})) for b in r.chain.all_blocks()]
    assert r.chain.revocations() == [] and not any("revocation" in roots for _i, _h, roots in before)
    made = ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON, now=1700000000.25)
    blocks = r.chain.all_blocks()
    assert [(b.index, b.block_hash, sorted(b.roots or {})) for b in blocks[:-1]] == before, "an earlier block moved"
    block = blocks[-1]
    assert len(blocks) == len(before) + 1 and block.kind == "governance" and block.layout == 2
    record = {"key_id": r.first, "from_block": r.b, "reason": REASON, "revoked_at": 1700000000.25}
    digest = ik.revocation_hash(record)
    assert block.fingerprint["revocation_seal"] == {"count": 1, "revocations": [record], "leaves": [digest]}
    assert block.header()["roots"]["revocation"] == {"root": nv.merkle_root([bytes.fromhex(digest)]).hex(), "size": 1}
    assert block.instance_key_id == r.key.key_id and block.instance_signature, "signed by the key in force"
    assert block.fingerprint["identity_seal"]["key_id"] == r.key.key_id, "and it announces that key: none had"
    assert made == {**record, "record_hash": digest, "in_block": block.index, "signing_key_id": r.key.key_id}
    assert r.chain.revocations() == [{**record, "record_hash": digest, "in_block": block.index}]
    assert r.chain.revoked_from(r.first) == r.b and r.chain.revoked_from(r.key.key_id) is None
    assert r.chain.verify_chain().valid
    from backend.memory.chain import NexusArchiveChain
    again = NexusArchiveChain(r.chain.target)                # another process: read from the store
    try:
        assert again.revocations() == r.chain.revocations() and again.revoked_from(r.first) == r.b
    finally:
        again.close()


# ---------------------------------------------------------------- R3: refused by name, nothing appended

def test_r3_each_refusal_is_named_and_appends_nothing(tmp_path):
    r = rig(tmp_path)
    end = next(k["until_block"] for k in keys_of(r) if k["key_id"] == r.first)
    n = r.chain.count()

    def refused(**given) -> str:
        with pytest.raises(ik.RevocationRefused) as e:
            ik.revoke(r.chain, r.key, **{"key_id": r.first, "from_block": r.b, "reason": REASON, **given})
        assert r.chain.count() == n and r.chain.revocations() == [], given
        assert str(e.value).startswith(e.value.refused + ": ") and e.value.detail
        return e.value.refused

    assert refused(key_id=r.key.key_id) == "current_key"
    assert refused(key_id="0" * 64) == "unknown_key" and refused(key_id="not a key id") == "unknown_key"
    for block in (-1, end + 1, True, 1.0, "1", None):
        assert refused(from_block=block) == "outside_period", block
    for reason in ("", "   ", "x" * 201, "two\nlines", "a\ttab", 7, None):
        assert refused(reason=reason) == "bad_reason", reason
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=end, reason=REASON)     # the period's end is inside it
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=0, reason=REASON)       # and block 0, before it opened
    assert [x["from_block"] for x in r.chain.revocations()] == [end, 0]


def test_r3_a_revocation_only_ever_moves_back(tmp_path):
    r = rig(tmp_path)
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    n = r.chain.count()
    for block in (r.b, r.b + 1):
        with pytest.raises(ik.RevocationRefused) as e:
            ik.revoke(r.chain, r.key, key_id=r.first, from_block=block, reason="again")
        assert e.value.refused == "not_earlier" and r.chain.count() == n
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.a, reason="it was copied earlier than we knew")
    assert [x["from_block"] for x in r.chain.revocations()] == [r.b, r.a] and r.chain.revoked_from(r.first) == r.a
    assert r.chain.verify_chain().valid


# ---------------------------------------------------------------- R4: the identity document

def test_r4_the_identity_lists_a_keys_revocations_and_says_nothing_where_there_are_none(tmp_path):
    r = rig(tmp_path)
    assert all("revocations" not in k for k in r.before["keys"] + keys_of(r))
    one = ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    two = ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.a, reason="earlier")
    keys = keys_of(r)
    stated = [{n: x[n] for n in ("from_block", "in_block", "record_hash", "reason", "revoked_at")} for x in (one, two)]
    assert [k.get("revocations") for k in keys if k["key_id"] == r.first] == [stated], keys
    assert all("revocations" not in k for k in keys if k["key_id"] != r.first)
    served = r.client.get("/identity").json()
    assert served["keys"] == json.loads(json.dumps(keys)) and "revocations" not in served


# ---------------------------------------------------------------- R5: documents issued after it

def test_r5_a_withdrawn_block_is_signed_at_issue_and_the_documents_verify(tmp_path):
    r = rig(tmp_path)
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    keys = keys_of(r)
    early, late = credential(r, r.early), credential(r, r.late)
    assert [(s["key_id"], s["signed"]) for s in early["signatures"]] == [(r.first, "seal")]
    assert [(s["key_id"], s["signed"]) for s in late["signatures"]] == [(r.key.key_id, "issue")]
    for document in (early, late):
        verdict = nv.verify_credential(document, keys)
        assert verdict["verified"], verdict
    assert any(n.startswith("signed_at_issue: block") for n in nv.verify_credential(late, keys)["notes"])
    chain = json.loads(json.dumps(credentials.chain_document(r.chain, key_path=r.svc.instance_key_path)))
    signed = {s["block_index"]: (s["key_id"], s["signed"]) for s in chain["signatures"]}
    assert signed[r.a] == (r.first, "seal") and signed[r.b] == (r.key.key_id, "issue"), signed
    assert signed[chain["blocks"][-1]["index"]] == (r.key.key_id, "seal")
    verdict = nv.verify_chain(chain, keys)
    assert verdict["verified"], verdict
    with pytest.raises(credentials.CredentialRefused) as e:
        credentials.chain_document(r.chain)                  # no key: nothing can sign the withdrawn block
    assert str(e.value).startswith("withdrawn: ") and f"block {r.b}" in str(e.value)


def test_r5_a_receipt_in_a_withdrawn_block_is_signed_at_issue(tmp_path):
    svc, client, bearer, _ids = _sealed(tmp_path)
    made = client.post("/commit", headers=bearer, json={"content": "a note to hold", "confirmed": True})
    assert made.status_code == 200, made.text
    asyncio.run(svc.kairos.maybe_seal_governance(force=True))
    first = client.get("/identity").json()["key_id"]
    _held, key = _replace_key(svc)
    held_in = int(svc.lineage.held_commitment(made.json()["commitment_id"])["sealed_block"])
    ik.revoke(svc.archive_chain, key, key_id=first, from_block=held_in, reason=REASON)
    receipt = client.get(f"/commitments/{made.json()['commitment_id']}/receipt", headers=bearer).json()
    assert [(s["key_id"], s["signed"]) for s in receipt["signatures"]] == [(key.key_id, "issue")]
    keys = ik.identity_document(key, svc.archive_chain)["keys"]
    verdict = nv.verify_reveal(receipt, "a note to hold", made.json()["salt"], keys)
    assert verdict["verified"], verdict


# ---------------------------------------------------------------- R6: the witness

def _own_signature(r, block_index: int, signed: str = "seal") -> dict:
    """The block's signature by the first key, as the block has kept it since it was appended."""
    block = r.chain.get_block(block_index)
    assert block.instance_key_id == r.first
    return {"block_index": block.index, "block_hash": block.block_hash, "key_id": block.instance_key_id,
            "value": block.instance_signature, "signed": signed}


def test_r6_witness_a_signature_by_a_revoked_key_after_its_revocation_is_refused(tmp_path):
    r = rig(tmp_path)
    old_identity = keys_of(r)                                # taken before the revocation, the first key replaced
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    keys = keys_of(r)
    for signed in ("seal", "issue"):
        forged = credential(r, r.late)
        forged["signatures"] = [_own_signature(r, r.b, signed)]     # what a copy of the revoked key presents
        verdict = nv.verify_credential(forged, keys)
        assert not verdict["verified"] and names(verdict) == ["signature_by_revoked_key", "unsigned"], verdict
        assert f"block {r.b}" in verdict["failures"][0], verdict["failures"][0]
        assert nv.verify_credential(forged, old_identity)["verified"], "the identity is what carries a revocation"
    one_before = credential(r, r.early)
    assert one_before["signatures"] == [_own_signature(r, r.a)]
    assert nv.verify_credential(one_before, keys)["verified"], "before its block the key's word stands"


def test_r6_the_boundary_is_the_revocations_own_block(tmp_path):
    r = rig(tmp_path)
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    keys = keys_of(r)
    forged = credential(r, r.late)
    forged["signatures"] = [_own_signature(r, r.b)]

    def moved(to) -> list:
        k = copy.deepcopy(keys)
        for entry in k:
            for revocation in entry.get("revocations", []):
                revocation["from_block"] = to
                revocation["record_hash"] = nv._revocation_hash({**revocation, "key_id": entry["key_id"]})
        return names(nv.verify_credential(forged, k))
    assert moved(r.b) == ["signature_by_revoked_key", "unsigned"]
    assert moved(r.b - 1) == ["signature_by_revoked_key", "unsigned"]
    assert moved(r.b + 1) == [], "a block before the revocation's is not withdrawn"


def test_r6_the_least_block_of_several_revocations_holds(tmp_path):
    r = rig(tmp_path)
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    forged = credential(r, r.early)
    forged["signatures"] = [_own_signature(r, r.a)]
    assert nv.verify_credential(forged, keys_of(r))["verified"]
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.a, reason="earlier")
    assert names(nv.verify_credential(forged, keys_of(r))) == ["signature_by_revoked_key", "unsigned"]


# ---------------------------------------------------------------- R7: a chain document held to the identity

def test_r7_a_chain_document_is_held_to_the_identitys_revocations(tmp_path):
    r = rig(tmp_path)
    old_identity = keys_of(r)
    made = ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    keys = keys_of(r)
    chain = json.loads(json.dumps(credentials.chain_document(r.chain, key_path=r.svc.instance_key_path)))
    last = chain["blocks"][-1]
    assert last["index"] == made["in_block"] and last["leaves"]["revocation"] == [made["record_hash"]]
    assert nv.verify_chain(chain, keys)["verified"]

    def with_keys(change) -> list:
        k = copy.deepcopy(keys)
        change(next(e for e in k if e["key_id"] == r.first))
        return names(nv.verify_chain(chain, k))

    def with_chain(change) -> list:
        c = copy.deepcopy(chain)
        change(c)
        return names(nv.verify_chain(c, keys))

    assert names(nv.verify_chain(chain, old_identity)) == ["revocation_unstated"]
    assert with_keys(lambda e: e.pop("revocations")) == ["revocation_unstated"]
    assert with_keys(lambda e: e["revocations"][0].__setitem__("in_block", r.b)) == ["revocation_not_sealed",
                                                                                      "revocation_unstated"]
    assert with_keys(lambda e: e["revocations"][0].__setitem__("in_block", last["index"] + 1)) == [
        "revocation_unstated"], "a block the document does not show is not held; the leaf it does show is"
    for member, other in (("record_hash", "0" * 64), ("reason", "another reason"), ("revoked_at", 1.0)):
        assert "revocation_mismatch" in with_keys(lambda e: e["revocations"][0].__setitem__(member, other)), member
    assert "leaf_malformed" in with_chain(lambda c: c["blocks"][-1]["leaves"]["revocation"].__setitem__(
        0, made["record_hash"][:62]))
    for shape in ("a text", {"from_block": r.b}, [7], [{"from_block": 1.0, "in_block": 3, "record_hash": "0" * 64,
                                                       "reason": "x", "revoked_at": 1}],
                  [{"from_block": True, "in_block": 3, "record_hash": "0" * 64, "reason": "x", "revoked_at": 1}],
                  [{"in_block": 3, "record_hash": "0" * 64, "reason": "x", "revoked_at": 1}]):
        got = with_keys(lambda e: e.__setitem__("revocations", shape))
        assert got[0] == "malformed" and not set(got) & {"revocation_unstated", "revocation_not_sealed"}, (shape, got)


def test_r7_where_the_leaves_are_not_listed_the_roots_size_is_held(tmp_path):
    """A holder may list no leaves for a root (section 11). The header still seals how many revocations the block
    holds, under the block's hash: an identity that states fewer is refused all the same."""
    r = rig(tmp_path)
    old_identity = keys_of(r)
    made = ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    keys = keys_of(r)
    chain = json.loads(json.dumps(credentials.chain_document(r.chain, key_path=r.svc.instance_key_path)))
    assert chain["blocks"][-1]["header"]["roots"]["revocation"]["size"] == 1
    del chain["blocks"][-1]["leaves"]["revocation"]
    verdict = nv.verify_chain(chain, keys)
    assert verdict["verified"] and any(n.startswith("leaves_not_listed") for n in verdict["notes"]), verdict
    assert names(nv.verify_chain(chain, old_identity)) == ["revocation_unstated"]
    twice = copy.deepcopy(keys)
    entry = next(e for e in twice if e["key_id"] == r.first)
    second = {**entry["revocations"][0], "from_block": 0}
    second["record_hash"] = nv._revocation_hash({**second, "key_id": r.first})
    entry["revocations"].append(second)                      # the identity states two there; the root is over one
    assert "revocation_not_sealed" in names(nv.verify_chain(chain, twice))
    assert made["in_block"] == chain["blocks"][-1]["index"]


def test_r7_a_document_begun_after_the_revocations_block_says_it_was_not_shown(tmp_path):
    r = rig(tmp_path)
    made = ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    with RigClock().installed():
        _turn(r.client, r.bearer, "and does zinc help?")
        asyncio.run(r.svc.kairos.maybe_seal_governance(force=True))
    chain = json.loads(json.dumps(credentials.chain_document(r.chain, key_path=r.svc.instance_key_path)))
    tail = {**chain, "blocks": [b for b in chain["blocks"] if b["index"] > made["in_block"]],
            "signatures": [s for s in chain["signatures"] if s["block_index"] > made["in_block"]]}
    verdict = nv.verify_chain(tail, keys_of(r))
    assert verdict["verified"] and any(n.startswith("partial_chain") for n in verdict["notes"]), verdict


# ---------------------------------------------------------------- R8: the route

def _recorded(svc) -> dict:
    """{event_id: rule} for every refusal the ledger holds of this route."""
    return {x["event_id"]: x["rule"] for x in svc.recalibration.refusals(limit=500) if x["route"] == ROUTE}


def test_r8_the_route_is_gated_confirmed_and_recorded_by_ats_line(tmp_path):
    r = rig(tmp_path)
    end = next(k["until_block"] for k in keys_of(r) if k["key_id"] == r.first)
    body = {"key_id": r.first, "from_block": r.b, "reason": REASON}
    n = r.chain.count()
    r.client.headers.pop("Authorization", None)              # the suite's clients carry the bearer; this one asks
    assert r.client.post(ROUTE, json={**body, "confirmed": True}).status_code == 401 and r.chain.count() == n

    unconfirmed = r.client.post(ROUTE, headers=r.bearer, json={**body, "confirmed": False})
    assert unconfirmed.status_code == 422 and unconfirmed.json()["recorded"] is True, unconfirmed.text
    assert _recorded(r.svc) == {unconfirmed.json()["event_id"]: "law3_unconfirmed"}
    missing = r.client.post(ROUTE, headers=r.bearer, json=body)
    assert missing.status_code == 422 and r.chain.count() == n, "confirmed has no default"
    recorded = len(_recorded(r.svc))
    assert recorded == 1, "a request that was never valid is declared and not recorded"

    def asked(**given):
        return r.client.post(ROUTE, headers=r.bearer, json={**body, "confirmed": True, **given})

    for given, status, name, is_recorded in (
            ({"key_id": r.key.key_id}, 409, "current_key", True),
            ({"key_id": "0" * 64}, 404, "unknown_key", False),
            ({"from_block": end + 1}, 422, "outside_period", False),
            ({"reason": "two\nlines"}, 422, "bad_reason", False)):
        resp = asked(**given)
        assert resp.status_code == status and resp.json()["refused"] == name, (given, resp.text)
        assert r.chain.count() == n
        assert bool(resp.json().get("recorded")) is is_recorded, (given, resp.text)
        if is_recorded:
            recorded += 1
            assert _recorded(r.svc)[resp.json()["event_id"]] == name
        assert len(_recorded(r.svc)) == recorded, given
    for not_a_block in (-1, "soon", "1", True, 1.0, None):   # an integer as written: `"1"` and `true` are not one
        assert asked(from_block=not_a_block).status_code == 422, not_a_block
    assert r.chain.count() == n and len(_recorded(r.svc)) == recorded

    done = asked()
    assert done.status_code == 200, done.text
    made = done.json()
    assert made["revoked"] is True and made["in_block"] == n and r.chain.count() == n + 1
    assert {k: made[k] for k in ("key_id", "from_block", "reason")} == body and made["signing_key_id"] == r.key.key_id
    assert made["record_hash"] == ik.revocation_hash(made)
    served = next(k for k in r.client.get("/identity").json()["keys"] if k["key_id"] == r.first)
    assert served["revocations"] == [{n_: made[n_] for n_ in ("from_block", "in_block", "record_hash", "reason",
                                                             "revoked_at")}]
    again = asked()
    assert again.status_code == 409 and again.json()["refused"] == "not_earlier" and again.json()["recorded"] is True
    assert _recorded(r.svc)[again.json()["event_id"]] == "not_earlier" and r.chain.count() == n + 1


def test_r8_the_read_only_token_is_refused_and_the_act_stands_under_the_freeze(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_READ_TOKEN", "w16-p5b-read-only")
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    r = rig(tmp_path)
    body = {"key_id": r.first, "from_block": r.b, "reason": REASON, "confirmed": True}
    n = r.chain.count()
    reader = r.client.post(ROUTE, headers={"Authorization": "Bearer w16-p5b-read-only"}, json=body)
    assert reader.status_code == 403 and r.chain.count() == n, reader.text
    assert r.client.post(ROUTE, headers=r.bearer, json=body).status_code == 200 and r.chain.count() == n + 1


def test_r8_the_read_surface_names_the_route_and_offers_nothing_that_revokes_by_default(tmp_path):
    r = rig(tmp_path)
    end = next(k["until_block"] for k in keys_of(r) if k["key_id"] == r.first)
    r.client.headers.pop("Authorization", None)
    assert r.client.get(READ).status_code == 401, "under /governance every read needs the token"
    seen = r.client.get(READ, headers=r.bearer).json()
    assert seen["current_key_id"] == r.key.key_id and seen["revocations"] == []
    by_key = {k["key_id"]: k for k in seen["keys"]}
    assert by_key[r.first]["revocable"] is True and by_key[r.first]["revoked_from"] is None
    assert by_key[r.key.key_id]["revocable"] is False and "replace it first" in by_key[r.key.key_id]["why_not"]
    confirm = seen["confirm"]
    assert confirm["endpoint"] == ROUTE and confirm["method"] == "POST" and confirm["auth"]
    assert confirm["body"] == {"key_id": r.first, "from_block": end, "reason": "", "confirmed": True}
    n = r.chain.count()
    as_it_stands = r.client.post(ROUTE, headers=r.bearer, json=confirm["body"])
    assert as_it_stands.status_code == 422 and as_it_stands.json()["refused"] == "bad_reason" and r.chain.count() == n
    signed = [credential(r, r.early)["signatures"], credential(r, r.late)["signatures"]]
    assert [s[0]["signed"] for s in signed] == ["seal", "seal"]
    done = r.client.post(ROUTE, headers=r.bearer, json={**confirm["body"], "reason": REASON})
    assert done.status_code == 200 and r.chain.count() == n + 1, done.text
    assert [credential(r, r.early)["signatures"], credential(r, r.late)["signatures"]] == signed, \
        "its period's end withdraws nothing"
    after = r.client.get(READ, headers=r.bearer).json()
    assert {k["key_id"]: k["revoked_from"] for k in after["keys"]}[r.first] == end
    assert after["revocations"] == r.chain.revocations() and after["confirm"]["body"]["key_id"] == ""


# ---------------------------------------------------------------- R9: a revoked key signs nothing more

def test_r9_a_revoked_key_put_back_signs_no_block_and_no_document(tmp_path):
    r = rig(tmp_path)
    ik.revoke(r.chain, r.key, key_id=r.first, from_block=r.b, reason=REASON)
    path = r.svc.instance_key_path
    path.unlink()
    path.write_bytes(r.held)                                 # the revoked key, put back as the instance's
    ik._cache.pop(str(path.resolve()), None)
    assert ik.load_or_create(path, chain=r.chain).key_id == r.first
    unsigned = r.chain.unsigned_appends
    block = r.chain.append({"note": "after the revoked key came back"}, path.parent / "no-snapshot")
    assert block.instance_signature is None and r.chain.unsigned_appends == unsigned + 1
    assert (r.chain.last_signing_error or "").startswith("KeyRevoked"), r.chain.last_signing_error
    assert r.client.get("/identity").json()["signing"]["last_error"] == "KeyRevoked"
    with pytest.raises(credentials.CredentialRefused) as e:
        credential(r, r.late)                                # its block is withdrawn, and the key in force is revoked
    assert str(e.value).startswith("key_revoked: "), e.value
    assert nv.verify_credential(credential(r, r.early), keys_of(r))["verified"], "before its block nothing changed"
