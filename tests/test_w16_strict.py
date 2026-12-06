"""W16 part 5c (run/specs/W16.md E24; BACKLOG W11d-B3): `talima-verify --strict`.

The specification says a producer conforms when every document it emits satisfies every rule, and that the test
the project runs is the reference verifier's acceptance. The verifier also accepts two older forms no conforming
producer may write (Appendix A), so acceptance was wider than conformance. Under `--strict` it refuses both, by
the failure section 13 names for the rule each breaks, and acceptance in that mode is what conformance means.

WHAT IS HELD
    T1  Every vector of the specification with the verdict `verified` (version 1's and 1.1's, read from section
        14) verifies under `--strict` as it does without, as a stranger runs the verifier; the one `not verified`
        is refused in both modes by the name the table gives. No vector holds an older form.
    T2  Every document the second producer makes is accepted under `--strict`: it conforms.
    T3  THE WITNESS (the worklist's: an older form under `--strict`). A second producer made to seal a record as
        its bare hash (M-BLK-4's deviation) writes a chain document the default mode accepts with a note
        (`bare_hash_leaves`) and `--strict` refuses (`leaf_malformed`). The reference producer's own older store
        (the committed pre-run fixture, SQLite only) issues a credential whose block is layout 1 and whose leaf is
        a bare hash with its binding: the default mode verifies it, and `--strict` refuses it as `block_malformed`
        and `leaf_mismatch`, by name, nothing else wrong with it.
    T4  Each form alone: a layout-2 proof that carries a binding, or a 32-byte leaf, is `leaf_mismatch` under
        `--strict` and no `block_malformed`; a layout-1 block is `block_malformed`.
    T5  `--strict` changes nothing else. A document refused without it is refused with it, by the same failures;
        a receipt (which rests on layout 2 alone) is verified in both; the functions take `older_forms=True` and
        the helper `_strict`, of another meaning (a member typed as an integer that is not one), keeps its own.
    T6  The specification says which mode conformance means: section 1 names `talima-verify --strict`, and
        Appendix A the failure each older form is refused by.
WHAT IS NOT HELD
    That another verifier refuses the older forms: accepting them outside strict mode is each verifier's choice.
"""
from __future__ import annotations

import copy
import json

import pytest

from scripts import nexus_verify as nv
from tests.test_w11d_conformance import DEVIATIONS, GOLDEN, SPEC, VECTOR, arguments, made, stranger

STRICT = "--strict"


def names(verdict) -> list:
    return [f.split(":")[0] for f in verdict.get("failures", [])]


# ---------------------------------------------------------------- T1: the vectors, in both modes

def _vector_rows() -> list:
    rows = VECTOR.findall(SPEC.read_text(encoding="utf-8"))
    assert len(rows) >= 13, rows
    return rows


def test_t1_every_vector_gets_its_verdict_under_strict_too(tmp_path):
    import shutil
    folder = tmp_path / "stranger"
    folder.mkdir()
    rows = _vector_rows()
    for name, _digest, _how, _verdict in rows:
        shutil.copy2(GOLDEN / name, folder / (GOLDEN / name).name)
    given = 0
    for name, _digest, how, verdict in rows:
        if not verdict:
            continue
        args = how.strip().strip("`").split()
        plain, strict = stranger(folder, args), stranger(folder, args + [STRICT])
        given += 1
        if verdict == "verified":
            assert plain["verified"] and strict["verified"] and strict["exit"] == 0, (name, strict)
            assert strict["notes"] == plain["notes"], name
        else:
            failure = verdict.split("`")[1]
            assert not strict["verified"] and strict["exit"] == 1 and names(strict) == names(plain), (name, strict)
            assert failure in names(strict), (name, strict)
    assert given >= 9, given


# ---------------------------------------------------------------- T2: the second producer conforms

def test_t2_every_document_the_second_producer_makes_is_accepted_under_strict(tmp_path):
    made(tmp_path / "out")
    population = arguments(tmp_path / "out")
    assert len(population) >= 6
    for name, args in population.items():
        verdict = stranger(tmp_path / "out", args + [STRICT])
        assert verdict["exit"] == 0 and verdict["verified"] and verdict["failures"] == [], (name, verdict)


# ---------------------------------------------------------------- T3: the witness

def test_t3_witness_a_chain_that_seals_a_bare_hash_is_refused_under_strict(tmp_path):
    made(tmp_path / "out", DEVIATIONS["M-BLK-4"][1])        # the second producer, sealing each record's bare hash
    chain = arguments(tmp_path / "out")["chain"]
    plain = stranger(tmp_path / "out", chain)
    assert plain["verified"] and any(n.startswith("bare_hash_leaves:") for n in plain["notes"]), plain
    strict = stranger(tmp_path / "out", chain + [STRICT])
    assert strict["exit"] == 1 and not strict["verified"] and set(names(strict)) == {"leaf_malformed"}, strict
    assert all("--strict" in f for f in strict["failures"]), strict["failures"]
    assert not any(n.startswith("bare_hash_leaves:") for n in strict["notes"])


@pytest.mark.sqlite_only("it copies the committed pre-run SQLite fixture, as W8's and W11d's tests of an older store do")
def test_t3_witness_the_older_stores_credential_is_refused_under_strict_by_both_names(tmp_path):
    from backend.memory import credentials
    from backend.memory import instance_key as ik
    from tests.test_w8_bindings import _layout_1_sealed, _pre_run_services, _seal
    svc = _pre_run_services(tmp_path)
    lid = sorted(_layout_1_sealed(svc))[0]
    _seal(svc)                                              # binds it, in a layout-2 block
    key = ik.load_or_create(svc.instance_key_path, chain=svc.archive_chain)
    identity = ik.identity_document(key, svc.archive_chain)
    credential = json.loads(json.dumps(credentials.build_credential(
        svc.lineage, svc.archive_chain, lid, key_path=svc.instance_key_path, disclose=["lineage_id"])))
    assert credential["proof"]["block"]["layout"] == 1 and "binding" in credential["proof"]
    assert len(credential["proof"]["leaf"]) == 64, "the population: a bare hash, 32 bytes"
    folder = tmp_path / "stranger"
    folder.mkdir()
    (folder / "credential.json").write_text(json.dumps(credential), encoding="utf-8")
    (folder / "identity.json").write_text(json.dumps(identity), encoding="utf-8")
    args = ["credential.json", "--identity", "identity.json"]
    plain = stranger(folder, args)
    assert plain["exit"] == 0 and plain["verified"], plain
    strict = stranger(folder, args + [STRICT])
    assert strict["exit"] == 1 and not strict["verified"], strict
    assert names(strict) == ["leaf_mismatch", "block_malformed"], strict
    assert all("--strict" in f and "Appendix A" in f for f in strict["failures"]), strict["failures"]
    keys = identity["keys"]
    assert nv.verify_credential(credential, keys)["verified"]
    assert names(nv.verify_credential(credential, keys, older_forms=False)) == ["leaf_mismatch", "block_malformed"]


# ---------------------------------------------------------------- T4: each form alone

def _conforming(tmp_path) -> tuple:
    made(tmp_path / "out")
    credential = json.loads((tmp_path / "out" / "credential.json").read_text(encoding="utf-8"))
    keys = json.loads((tmp_path / "out" / "identity.json").read_text(encoding="utf-8"))["keys"]
    assert nv.verify_credential(credential, keys, older_forms=False)["verified"]
    return credential, keys


def test_t4_each_older_form_alone_is_refused_by_its_own_name(tmp_path):
    credential, keys = _conforming(tmp_path)

    def strictly(change) -> list:
        c = copy.deepcopy(credential)
        change(c)
        return names(nv.verify_credential(c, keys, older_forms=False))

    def plainly(change) -> list:
        c = copy.deepcopy(credential)
        change(c)
        return names(nv.verify_credential(c, keys))

    def bound(c):
        c["proof"]["binding"] = {"state": "bound"}

    def bare_leaf(c):                                        # as an older store holds it: the hash alone, no root
        c["proof"]["leaf"] = c["proof"]["record_hash"]
        del c["proof"]["commitment_root"]

    def layout_1(c):
        c["proof"]["block"]["layout"] = 1

    assert strictly(bound)[0] == "leaf_mismatch" and "leaf_mismatch" not in plainly(bound)
    assert "leaf_mismatch" in strictly(bare_leaf) and "block_malformed" not in strictly(bare_leaf)
    assert "leaf_mismatch" not in plainly(bare_leaf), "without --strict the form is not what is named"
    assert "block_malformed" in strictly(layout_1) and "block_malformed" not in plainly(layout_1)


# ---------------------------------------------------------------- T5: nothing else changes

def test_t5_strict_changes_no_other_verdict(tmp_path):
    made(tmp_path / "out")
    folder = tmp_path / "out"
    population = arguments(folder)
    for name in ("reveal", "action"):                       # a receipt rests on layout 2 alone: no older form
        assert stranger(folder, population[name] + [STRICT])["verified"], name
    tampered = json.loads((folder / "credential.json").read_text(encoding="utf-8"))
    tampered["disclosed"]["model_id"]["value"] = "another-model"
    (folder / "tampered.json").write_text(json.dumps(tampered), encoding="utf-8")
    args = ["tampered.json", "--identity", "identity.json"]
    plain, strict = stranger(folder, args), stranger(folder, args + [STRICT])
    assert plain["exit"] == strict["exit"] == 1 and plain["failures"] == strict["failures"] != [], (plain, strict)
    unpinned = stranger(folder, ["credential.json", STRICT])
    assert names(unpinned) == ["key_unpinned"], unpinned


def test_t5_the_functions_take_older_forms_and_the_other_strict_keeps_its_meaning():
    import inspect
    for function in (nv.verify_credential, nv.verify_chain):
        assert inspect.signature(function).parameters["older_forms"].default is True, function.__name__
    for function in (nv.verify_reveal, nv.verify_action):
        assert "older_forms" not in inspect.signature(function).parameters, function.__name__
    with pytest.raises(ValueError):                         # `_strict`: a member typed as an integer that is not one
        nv._strict({"version": True}, "credential")
    assert nv._strict({"version": 1}, "credential") is None


# ---------------------------------------------------------------- T6: the specification says which mode

def test_t6_the_specification_says_which_mode_conformance_means():
    text = SPEC.read_text(encoding="utf-8")
    one = text.split("## 1. Roles and conformance", 1)[1].split("\n## ", 1)[0]
    assert "`talima-verify --strict`" in one and "A producer conforms" in one
    appendix = text.split("## Appendix A.", 1)[1].split("\n## ", 1)[0]
    for said in ("`--strict`", "`block_malformed`", "`leaf_mismatch`", "`leaf_malformed`"):
        assert said in appendix, said
    page = nv.__doc__
    assert "--strict" in page.split("Checked, and the name each failure carries:")[0], "the verifier's own usage"
