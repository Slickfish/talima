"""W16 sentinel S7 (Amendment 12): old records still verify.

WHAT IS HELD
    S7   Every v1 vector of the Talima specification (its section 14 table, read from `docs/TALIMA_SPEC.md`: each
         file, its sha256, how it is given to the verifier and the verdict) verifies under `talima-verify` as a
         stranger runs it: `python -I`, from a folder holding only the two verifier scripts of the tree under test and
         the files its arguments name, written there from their committed bytes, with the verdict the table states.
         The v1.0.0-era chain (`tests/fixtures/w11d/chain.json`) is one of the table's rows. Every tracked file of
         `tests/fixtures/tb_golden/` and the chain are pinned here by the sha256 of their committed bytes (git's
         index, so a checkout's line ends do not move them); the table's digests must be those pins. Since W16
         part 5b the section holds a second table, version 1.1's vectors (`tests/fixtures/v1_1/`): they are read,
         pinned and given to the verifier with the rest, and one whose verdict is `not verified` is held by its
         bytes here and by its failure in `tests/test_w11d_conformance.py` (V1). The golden
         fixtures no verifier is given by itself keep the verdicts `verdicts_at_base.json` records, by the backend's
         own checks: the HTTP signature, the two proofs and the kept request; and the stores' chain and sealed records
         (SQLite only: they are SQLite files, as G2b). Each population is printed; zero fails.
    Witnesses: one altered vector byte (the pin names it, and the verifier refuses it); a verifier changed to reject a
         v1 form (a key entry holding no `revocations`, the member 1.1 adds and no v1 identity has): every vector
         given with an identity is named; a table digest that is not the pin; a fixture added without a pin, and a pin
         with no fixture; a table with no rows; a proof, a signed request and a kept request that no longer hold; a
         golden block whose hash is changed.
WHAT IS NOT HELD
    That the verdicts are right: G1 to G2b of `tests/test_tb_golden.py` hold them field for field against the base;
    S7 holds that they are still given. A chain made since v1.0.0 by a later producer. `nexus-verify`, which G1
    runs: the public verifier is `talima-verify`.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import sys
from dataclasses import asdict

import pytest

from tests import _proc
from tests._tracked import REPO, tracked

SPEC = REPO / "docs" / "TALIMA_SPEC.md"
GOLDEN = "tests/fixtures/tb_golden"
VERIFIERS = ("talima_verify.py", "nexus_verify.py")    # talima-verify runs nexus-verify's checks, beside it
# The committed bytes of every golden fixture and of W11d's chain, by sha256, recorded on W16's base.
PINNED = {
    "tests/fixtures/tb_golden/action_receipt.json":
        "74a89522dee577a88db7d6b1db9c5ebfeb54ece826e5591e28d22a427d176a82",
    "tests/fixtures/tb_golden/ce_rig_requests.json":
        "082bdc26994a228885bf7a50ec01ce800503dbbea56f3262d1f57b0c668f2457",
    "tests/fixtures/tb_golden/commitment_content.txt":
        "6c302905234f9a70aa4b6c6456395b7cd0c11fd6726de1647f984d0b2a89d6aa",
    "tests/fixtures/tb_golden/commitment_receipt.json":
        "2cbc6611da53459a80ebe68c79e367d0066d4644fa0ee81e27f9b0b765e0ad3b",
    "tests/fixtures/tb_golden/commitment_salt.txt":
        "8e6fa707964f201e000e94f6be73777116714c915744b12985a6e97593b797de",
    "tests/fixtures/tb_golden/credential.json":
        "24523b429b328e11f5a098eb5175f369e840f870edf53a95bac794e3325d6dc5",
    "tests/fixtures/tb_golden/credential_disclosed.json":
        "ff3028231abafe204b057643aed9a7339dfdde8660b2da1bdb120742881e559f",
    "tests/fixtures/tb_golden/credential_tombstoned.json":
        "50e7a8af519f34131301166d3b99ae412f96615cef287fcae2924d4d310d0212",
    "tests/fixtures/tb_golden/http_signed_request.json":
        "c94836f7a45c2f596ff004988341e0e231711f6cc325ffba06f5cd4b85d8fda1",
    "tests/fixtures/tb_golden/identity.json":
        "2f799e66194cb43edde0f7768c891597637b9f2c475323c1dcdec0df8005b005",
    "tests/fixtures/tb_golden/proof.json":
        "38eaa9856d06fb04d30662db51639591a16866e781afdc75182f6dbb092df97f",
    "tests/fixtures/tb_golden/proof_tombstoned.json":
        "f2f821a211b361faf41e7efb531a4600c276928462f6befb571f18f16479d262",
    "tests/fixtures/tb_golden/replay_capture.json":
        "61876e8647c2dcae84f149c3dc3a62335f9af99a9bdb06a61872846c2c55181b",
    "tests/fixtures/tb_golden/store/archive.db":
        "f2c9ce116e197fc4fb3edd082725cb9c3b4ff1ce06f5bee7456c27f4bc24b376",
    "tests/fixtures/tb_golden/store/kb.db":
        "d90ba69d98e45a4ca77a02fdc66d5a188e7062771418afdfbbf955e9df5e15af",
    "tests/fixtures/tb_golden/verdicts_at_base.json":
        "d85729f6e9c55a89ef12c32904752196b7acb6719610d7871f589a2ed04c0a68",
    "tests/fixtures/w11d/chain.json":
        "3e00b6e2a876310482795a2f545104ba4f94a4e5135324af966786b9c5a25258",
    # W16 part 5b: version 1.1's vectors (docs/TALIMA_SPEC.md, section 14's second table), pinned as they were made.
    "tests/fixtures/v1_1/chain_1_1.json":
        "be651bf4e0e242bed84e40ca1da7fbb586b1c16cc9d3aa1f819ad8f0a471e0a5",
    "tests/fixtures/v1_1/credential_before_revocation.json":
        "9373e5be79099c7720ae7e1ad844849d7a959bfbc7cbe9cc4a27852a80c9ed4c",
    "tests/fixtures/v1_1/credential_by_revoked_key.json":
        "23d55d598230903a351327dd33f072b68bf033f31754e737819291688efe96de",
    "tests/fixtures/v1_1/credential_signed_at_issue.json":
        "804f86577bcf3b02c02df9a5e5bc2c3bc6586cfb1ec0235b2432217737dc9a7d",
    "tests/fixtures/v1_1/identity_1_1.json":
        "75315c4d239e925ad74c5d932a7e3fc8bdb50640be21777c8a76a7815a8db26f",
}


def committed(path: str) -> bytes:
    done = _proc.run(["git", "cat-file", "blob", f":{path}"], cwd=REPO, capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


def spec_vectors(text: str) -> list:
    """[(file, sha256, arguments, verdict)] from section 14's table; the file is the path from tb_golden."""
    section = text.split("## 14. Conformance and test vectors", 1)[-1].split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("| `") else []
        if len(cells) == 4:
            name, digest, given, verdict = (c.strip("`") for c in cells)
            arguments = given.strip("`").split() if verdict == "verified" else None
            rows.append((name, digest, arguments, verdict))
    return rows


def repository_path(name: str) -> str:
    return os.path.normpath(f"{GOLDEN}/{name}").replace(os.sep, "/")


def verify_as_a_stranger(tmp_path, arguments: list, files: dict, verifier_dir=None):
    """talima-verify on `arguments`, from a new folder holding the verifier scripts and `files` ({name: bytes})."""
    where = tmp_path / f"stranger-{len(list(tmp_path.iterdir()))}"
    where.mkdir()
    for script in VERIFIERS:
        shutil.copy2((verifier_dir or REPO / "scripts") / script, where / script)
    for name, data in files.items():
        (where / name).write_bytes(data)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    return _proc.run([sys.executable, "-I", "talima_verify.py", *arguments, "--json"], cwd=where, env=env,
                     timeout=120, capture_output=True, text=True, encoding="utf-8", errors="replace")


def vector_failures(tmp_path, rows: list, read=committed, verifier_dir=None) -> list:
    """Every vector of `rows` that is not given its verdict, or whose bytes are not its digest and its pin."""
    print(f"\nS7 population: {len(rows)} vector(s) in the specification's table, "
          f"{sum(r[2] is not None for r in rows)} given to the verifier")
    if not rows:
        return ["a population of zero fails"]
    by_name = {os.path.basename(name): repository_path(name) for name, _d, _a, _v in rows}
    failures = []
    for name, digest, arguments, verdict in rows:
        path = repository_path(name)
        data = read(path)
        if hashlib.sha256(data).hexdigest() != digest:
            failures.append(f"{name}: its bytes are not the table's digest")
        if PINNED.get(path) != digest:
            failures.append(f"{name}: the table's digest is not the pin")
        if arguments is None:
            continue
        files = {arg: read(by_name[arg]) for arg in arguments if arg in by_name}
        proc = verify_as_a_stranger(tmp_path, arguments, files, verifier_dir)
        try:
            verified = proc.returncode == 0 and json.loads(proc.stdout).get("verified") is True
        except ValueError:
            verified = False
        if not verified:
            failures.append(f"{name}: not {verdict} (exit {proc.returncode}: {(proc.stderr or proc.stdout)[-160:]})")
    return failures


def pin_failures(files: dict) -> list:
    print(f"\nS7 population: {len(files)} golden file(s), {len(PINNED)} pin(s)")
    if not files:
        return ["a population of zero fails"]
    found = [f"unpinned: {p}" for p in sorted(set(files) - set(PINNED))]
    found += [f"a pin with no file: {p}" for p in sorted(set(PINNED) - set(files))]
    found += [f"changed: {p}" for p in sorted(set(files) & set(PINNED))
              if hashlib.sha256(files[p]).hexdigest() != PINNED[p]]
    return found


def golden_files() -> dict:
    names = [p.relative_to(REPO).as_posix() for p in tracked(f"{GOLDEN}/", "tests/fixtures/w11d/",
                                                             "tests/fixtures/v1_1/")]
    return {name: committed(name) for name in names}


def test_s7_every_v1_vector_verifies_under_the_verifier(tmp_path):
    assert vector_failures(tmp_path, spec_vectors(SPEC.read_text(encoding="utf-8"))) == []


def test_s7_every_golden_file_is_pinned():
    assert pin_failures(golden_files()) == []


def base_verdicts() -> dict:
    return json.loads(committed(f"{GOLDEN}/verdicts_at_base.json"))


def backend_failures(read=committed) -> list:
    """The golden fixtures no verifier is given by itself, each whose backend verdict is not the base's."""
    from backend.memory import http_signatures, proofs
    base = base_verdicts()
    identity = json.loads(read(f"{GOLDEN}/identity.json"))
    signed = json.loads(read(f"{GOLDEN}/http_signed_request.json"))
    held = {"http_signed_request.json": http_signatures.verify_request(
        bytes.fromhex(identity["public_key"]), method=signed["method"], url=signed["url"],
        headers=signed["headers"]) is base["http_signed_request.json"]["verified"]}
    for name in ("proof.json", "proof_tombstoned.json"):
        held[name] = proofs.verify_proof(json.loads(read(f"{GOLDEN}/{name}"))) == base[name]["refusal"]
    capture = json.loads(read(f"{GOLDEN}/replay_capture.json"))
    held["replay_capture.json"] = (hashlib.sha256(base64.b64decode(capture["request"]["bytes_b64"])).hexdigest() ==
                                   capture["record"]["request_hash"]) is base["replay_capture.json"][
                                       "request_matches_its_hash"]
    print(f"\nS7 population: {len(held)} golden file(s) held by the backend's own checks")
    return ["a population of zero fails"] if not held else [f"{n}: not its base verdict" for n, ok in held.items()
                                                            if not ok]


def store_failures(tmp_path, alter=None) -> list:
    """The golden stores' chain and sealed records, on copies (`alter(archive_path)` may change the copy first)."""
    from backend.memory.chain import NexusArchiveChain
    from backend.memory.lineage import LineageStore, verify_sealed_lineage
    base = base_verdicts()
    for name in ("kb.db", "archive.db"):                  # opening a store writes its derived rows: copies only
        (tmp_path / name).write_bytes(committed(f"{GOLDEN}/store/{name}"))
    if alter is not None:
        alter(tmp_path / "archive.db")
    chain, lineage = NexusArchiveChain(tmp_path / "archive.db"), LineageStore(tmp_path / "kb.db")
    try:
        sealed = verify_sealed_lineage(lineage, chain)
        found = [] if json.loads(json.dumps(asdict(chain.verify_chain()))) == base["store"]["chain"] else [
            "the golden chain: not its base verdict"]
        if {k: v for k, v in sealed.items() if not isinstance(v, (list, dict))} != base["store"]["sealed_lineage"]:
            found.append("the golden sealed records: not their base verdict")
        return found
    finally:
        lineage.close()
        chain.close()


def test_s7_the_fixtures_no_verifier_is_given_alone_keep_their_verdicts():
    assert backend_failures() == []


@pytest.mark.sqlite_only("it opens copies of the golden SQLite stores; under Postgres the store classes open the "
                         "test database instead (as G2b)")
def test_s7_the_golden_stores_keep_their_chain_and_sealed_records(tmp_path):
    assert store_failures(tmp_path) == []


# --- witnesses ----------------------------------------------------------------------------------------------------

def _rows():
    return spec_vectors(SPEC.read_text(encoding="utf-8"))


def test_s7_witness_one_altered_vector_byte(tmp_path):
    victim = repository_path("credential.json")
    original = committed(victim)
    at = re.search(rb'"[0-9a-f]{64}"', original).start() + 5          # one hex digit of the first digest it holds
    altered = original[:at] + (b"0" if original[at:at + 1] != b"0" else b"1") + original[at + 1:]
    failures = vector_failures(tmp_path, _rows(), read=lambda p: altered if p == victim else committed(p))
    assert "credential.json: its bytes are not the table's digest" in failures, failures
    assert any(f.startswith("credential.json: not verified") for f in failures), failures
    assert pin_failures({**golden_files(), victim: altered}) == [f"changed: {victim}"]


def test_s7_witness_a_verifier_that_rejects_a_v1_form(tmp_path):
    planted = tmp_path / "planted-verifier"
    planted.mkdir()
    shutil.copy2(REPO / "scripts" / "talima_verify.py", planted / "talima_verify.py")
    source = (REPO / "scripts" / "nexus_verify.py").read_text(encoding="utf-8")
    old = '            keys = read_document(args.identity)["keys"]\n'
    assert source.count(old) == 1
    (planted / "nexus_verify.py").write_text(source.replace(old, (
        '            keys = read_document(args.identity)["keys"]\n'
        '            if any("revocations" not in key for key in keys):\n'
        '                raise ValueError("a key of the identity holds no revocation list")\n')), encoding="utf-8")
    rows = _rows()
    (tmp_path / "runs").mkdir()
    failures = vector_failures(tmp_path / "runs", rows, verifier_dir=planted)
    with_identity = sorted(name for name, _d, arguments, _v in rows if arguments and "--identity" in arguments)
    assert with_identity and sorted(f.split(":", 1)[0] for f in failures) == with_identity, failures


def test_s7_witness_a_table_digest_that_is_not_the_pin(tmp_path):
    rows = [(n, ("0" * 64 if n == "identity.json" else d), a, v) for n, d, a, v in _rows()]
    failures = vector_failures(tmp_path, rows)
    assert failures == ["identity.json: its bytes are not the table's digest",
                        "identity.json: the table's digest is not the pin"], failures


def test_s7_witness_the_pins_and_a_table_with_no_rows(tmp_path):
    files = golden_files()
    files["tests/fixtures/tb_golden/planted.json"] = b"{}"
    gone = "tests/fixtures/tb_golden/proof.json"
    del files[gone]
    assert pin_failures(files) == ["unpinned: tests/fixtures/tb_golden/planted.json", f"a pin with no file: {gone}"]
    assert pin_failures({}) == ["a population of zero fails"]
    assert vector_failures(tmp_path, spec_vectors("## 14. Conformance and test vectors\n\nno table\n")) == [
        "a population of zero fails"]


def test_s7_witness_a_proof_that_no_longer_holds():
    victim = f"{GOLDEN}/proof.json"
    proof = json.loads(committed(victim))
    proof["path"] = list(reversed(proof["path"])) if len(proof["path"]) > 1 else ["00" * 32]
    altered = json.dumps(proof).encode("utf-8")
    assert backend_failures(read=lambda p: altered if p == victim else committed(p)) == [
        "proof.json: not its base verdict"]


@pytest.mark.sqlite_only("it alters a copy of the golden SQLite archive")
def test_s7_witness_a_golden_block_that_no_longer_holds(tmp_path):
    import sqlite3

    def alter(path):
        conn = sqlite3.connect(path)
        table = next(name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
                     if "block_hash" in {row[1] for row in conn.execute(f"PRAGMA table_info({name})")})
        conn.execute(f"UPDATE {table} SET block_hash = ? WHERE rowid = (SELECT MIN(rowid) FROM {table})", ("0" * 64,))
        conn.commit()
        conn.close()
    assert "the golden chain: not its base verdict" in store_failures(tmp_path, alter)


def test_s7_witness_a_signed_request_and_a_kept_request_that_no_longer_hold():
    signed_path, capture_path = f"{GOLDEN}/http_signed_request.json", f"{GOLDEN}/replay_capture.json"
    signed = json.loads(committed(signed_path))
    signed["method"] = "DELETE" if signed["method"] != "DELETE" else "PATCH"
    capture = json.loads(committed(capture_path))
    capture["request"]["bytes_b64"] = base64.b64encode(b"a request that was never kept").decode("ascii")
    altered = {signed_path: json.dumps(signed).encode("utf-8"), capture_path: json.dumps(capture).encode("utf-8")}
    assert backend_failures(read=lambda p: altered.get(p) or committed(p)) == [
        "http_signed_request.json: not its base verdict", "replay_capture.json: not its base verdict"]
