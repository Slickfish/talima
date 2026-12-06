"""W16 part 5a (run/specs/W16.md E20, E21; Amendment 12's exit condition 4): the key file is its owner's alone.

WHAT IS HELD
    K1  POSIX. A key made is mode 0600 and the step says `owner_only`. A key widened (0644, 0640, 0604, 0666) is its
        owner's alone after its first load in a process and the step says `restricted`; its bytes, its time, its file
        number and its key_id are what they were; the next process's load says `owner_only`. A key its owner may only
        read (0400, 0440) keeps the owner's bits: the step removes access and grants none.
    K2  The step runs at creation on the scratch file while it is EMPTY, before the seed is written, and again on
        the key once it is read: held on every platform by watching the step. Where there are no hard links, on
        the file made in place, empty.
    K3  The step never raises and never stops a key being made or read. Its own failure (a planted error; a change
        the platform refuses) is declared `failed`, named by the error's class and number and never by a path, with
        one warning; the key is returned.
    K4  A file that cannot be read as a key is left as it was, its access too: the step is not run on it (W9).
    K5  `access_state` says `not_loaded` of a key this process has not read, and afterwards what the step said;
        `GET /cortex/stats` serves it as `instance_key` (gated), `not_loaded` before any route needed the key.
    K6  Windows' decisions, against a stand-in for its calls (run everywhere): a list already the account's alone is
        left, nothing set; a folder's list becomes a protected one of one entry for the token's user, read back,
        `restricted`; the system's own spelling of an account (an alias) is compared in the system's form; a list
        of one entry that is not protected is not the owner's alone; a set the file system does not keep is
        `unsupported`; errors 1 and 50 are `unsupported`; any other error is `failed`, by its number and its call;
        under Wine nothing is read or set (E21); a list that shuts the process out is put back, and said.
    K7  Windows itself (the operator's gate; skipped elsewhere, and under Wine, which keeps no list): a key made is
        its account's alone, read back from the file, and its scratch file was restricted while empty; a key with
        its folder's list is restricted at its first load, its bytes, time and file number unchanged.
WHAT IS NOT HELD
    That Windows keeps and enforces the list as documented beyond what K7 reads back; a file system that reports
    a mode or a list it does not enforce. The key's bytes on every path of the console and the MCP server: S6.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import stat
import sys

import pytest

from backend.memory import instance_key as ik
from backend.memory import key_access as ka

POSIX = os.name == "posix"
posix_only = pytest.mark.skipif(not POSIX, reason="POSIX modes; Windows' own list is K6 (a stand-in) and K7 (the gate)")


def _under_wine() -> bool:
    return sys.platform == "win32" and ka._windows_api().is_wine()


def fresh(path):
    """The key at `path` as a new process reads it: the module's kept copy and its last word dropped."""
    ik._cache.pop(str(path.resolve()), None)
    ik._access.pop(str(path.resolve()), None)
    return ik.load_or_create(path)


def fingerprint(path) -> dict:
    st = os.stat(path)
    return {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "mtime_ns": st.st_mtime_ns, "file": st.st_ino}


def mode_of(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


# ---------------------------------------------------------------- K1: POSIX

@posix_only
def test_k1_a_key_made_is_its_owners_alone_and_the_step_says_so(tmp_path):
    path = tmp_path / ik.KEY_FILE
    ik.load_or_create(path)
    assert mode_of(path) == 0o600
    assert ik.access_state(path) == {"access": "owner_only", "detail": None}


@posix_only
@pytest.mark.parametrize("wide", [0o644, 0o640, 0o604, 0o666, 0o660])
def test_k1_a_widened_key_is_restricted_at_its_first_load_and_nothing_else_of_it_changes(tmp_path, wide):
    path = tmp_path / ik.KEY_FILE
    key_id = ik.load_or_create(path).key_id
    os.chmod(path, wide)
    before = fingerprint(path)
    again = fresh(path)
    assert mode_of(path) == 0o600, oct(mode_of(path))
    assert fingerprint(path) == before and again.key_id == key_id
    state = ik.access_state(path)
    assert state["access"] == "restricted" and str(path) not in (state["detail"] or ""), state
    fresh(path)                                             # the next process finds it so
    assert ik.access_state(path) == {"access": "owner_only", "detail": None}
    assert fingerprint(path) == before


@posix_only
@pytest.mark.parametrize("narrow,left", [(0o400, 0o400), (0o440, 0o400), (0o404, 0o400)])
def test_k1_the_step_removes_access_and_grants_none(tmp_path, narrow, left):
    path = tmp_path / ik.KEY_FILE
    ik.load_or_create(path)
    os.chmod(path, narrow)
    fresh(path)
    assert mode_of(path) == left, oct(mode_of(path))
    os.chmod(path, 0o600)                                   # so the folder can be cleared


# ---------------------------------------------------------------- K2: at creation, before the seed

def _watched(monkeypatch) -> list:
    """Every run of the step, with what its file held when it ran: (name, bytes)."""
    seen, real = [], ka.owner_only

    def watching(path, **kw):
        seen.append((os.path.basename(str(path)), os.stat(path).st_size))
        return real(path, **kw)
    monkeypatch.setattr(ka, "owner_only", watching)
    return seen


def test_k2_the_scratch_file_is_restricted_while_empty_and_the_key_once_read(tmp_path, monkeypatch):
    seen = _watched(monkeypatch)
    path = tmp_path / ik.KEY_FILE
    ik.load_or_create(path)
    assert len(seen) == 2, seen
    (scratch, held), (name, size) = seen
    assert scratch.startswith("." + ik.KEY_FILE + ".") and held == 0, "the seed was written before the step ran"
    assert name == ik.KEY_FILE and size == path.stat().st_size > 0
    seen.clear()
    ik.load_or_create(path)                                 # kept: read once in a process, restricted once
    assert seen == []
    fresh(path)                                             # a key that exists: the step, and no creation
    assert seen == [(ik.KEY_FILE, path.stat().st_size)]


def test_k2_where_there_are_no_hard_links_the_file_made_in_place_is_restricted_while_empty(tmp_path, monkeypatch):
    def no_links(src, dst, **kw):
        raise OSError(95, "Operation not supported")
    monkeypatch.setattr(os, "link", no_links)
    seen = _watched(monkeypatch)
    path = tmp_path / ik.KEY_FILE
    key = ik.load_or_create(path)
    assert len(key.public_key) == 32
    assert (ik.KEY_FILE, 0) in seen, seen                   # in place, before its seed
    assert seen[-1] == (ik.KEY_FILE, path.stat().st_size)


# ---------------------------------------------------------------- K3: declared, never raised

def test_k3_a_step_that_fails_is_declared_and_the_key_is_still_made_and_read(tmp_path, monkeypatch, caplog):
    secret_place = tmp_path / "a-private-place"
    secret_place.mkdir()
    path = secret_place / ik.KEY_FILE

    def broken(target, *a, **kw):
        raise PermissionError(13, "Permission denied", str(target))
    monkeypatch.setattr(ka, "_posix" if POSIX else "_windows", broken)
    with caplog.at_level(logging.WARNING, logger=ik.logger.name):
        key = ik.load_or_create(path)
        ik.load_or_create(path)
    assert len(key.public_key) == 32 and path.is_file()
    state = ik.access_state(path)
    assert state["access"] == "failed" and "PermissionError" in state["detail"] and "13" in state["detail"], state
    said = [r.getMessage() for r in caplog.records if "access" in r.getMessage()]
    assert len(said) == 1, said                             # once in a process, for the key
    for text in (state["detail"], said[0]):
        assert "a-private-place" not in text and str(tmp_path) not in text, text


@posix_only
def test_k3_a_change_the_platform_refuses_is_failed_not_raised(tmp_path, monkeypatch):
    path = tmp_path / ik.KEY_FILE
    ik.load_or_create(path)
    os.chmod(path, 0o644)
    real = os.chmod

    def refused(target, mode, **kw):
        if os.path.basename(str(target)) == ik.KEY_FILE:
            raise PermissionError(1, "Operation not permitted", str(target))
        return real(target, mode, **kw)
    monkeypatch.setattr(os, "chmod", refused)
    key = fresh(path)
    assert len(key.public_key) == 32
    assert ik.access_state(path)["access"] == "failed" and mode_of(path) == 0o644


@posix_only
def test_k3_a_file_system_that_keeps_no_modes_is_unsupported(tmp_path, monkeypatch):
    path = tmp_path / ik.KEY_FILE
    ik.load_or_create(path)
    os.chmod(path, 0o644)
    monkeypatch.setattr(os, "chmod", lambda target, mode, **kw: None)       # accepted and not kept (a FAT mount)
    fresh(path)
    state = ik.access_state(path)
    assert state["access"] == "unsupported" and "644" in state["detail"], state


def test_k3_the_step_itself_never_raises(tmp_path):
    state, detail = ka.owner_only(tmp_path / "no-such-file")
    assert state == ("unsupported" if _under_wine() else "failed"), (state, detail)    # Wine: nothing is looked at
    assert str(tmp_path) not in detail, detail


# ---------------------------------------------------------------- K4: an unreadable key is left as it was

def test_k4_a_file_that_is_not_a_key_is_left_as_it_was(tmp_path, monkeypatch):
    seen = _watched(monkeypatch)
    path = tmp_path / ik.KEY_FILE
    path.write_text(json.dumps({"algorithm": "ed25519", "seed": "00" * 32, "public_key": "11" * 32,
                                "created_at": 1.0}), encoding="utf-8")
    if POSIX:
        os.chmod(path, 0o644)
    before = fingerprint(path)
    with pytest.raises(ik.KeyMismatch):
        ik.load_or_create(path)
    assert seen == [] and fingerprint(path) == before
    assert ik.access_state(path)["access"] == "not_loaded"
    if POSIX:
        assert mode_of(path) == 0o644


# ---------------------------------------------------------------- K5: declared

def test_k5_access_state_says_not_loaded_until_the_key_is_read(tmp_path):
    path = tmp_path / ik.KEY_FILE
    assert ik.access_state(path) == {"access": "not_loaded", "detail": None}
    ik.load_or_create(path)
    assert ik.access_state(path)["access"] in ka.STATES
    assert ik.access_state(tmp_path / "another" / ik.KEY_FILE)["access"] == "not_loaded"
    ik.access_state(path)["access"] = "planted"             # a copy: the caller cannot change the module's word
    assert ik.access_state(path)["access"] in ka.STATES


def test_k5_cortex_stats_serves_the_keys_access(tmp_path):
    from fastapi.testclient import TestClient
    from backend.server import active_token, create_app, create_services

    class Stub:
        async def stream_chat(self, model, messages, num_ctx=8192, **kw):
            yield "ok"

        async def get_embedding(self, text):
            return [0.0] * 768

        async def list_models(self):
            return []

        async def health(self):
            return True

    svc = create_services(kb_db_path=tmp_path / "kb.db", chroma_dir=tmp_path / "chroma",
                          eval_log_path=tmp_path / "m.jsonl", archive_db_path=tmp_path / "archive.db",
                          snapshots_dir=tmp_path / "snap", provider=Stub())
    ik._cache.pop(str(svc.instance_key_path.resolve()), None)
    ik._access.pop(str(svc.instance_key_path.resolve()), None)
    with TestClient(create_app(svc)) as client:
        client.headers.pop("Authorization", None)           # the suite's clients carry the bearer; this one asks
        bearer = {"Authorization": f"Bearer {active_token()}"}
        assert client.get("/cortex/stats").status_code == 401                  # gated: it is not the open kind
        before = client.get("/cortex/stats", headers=bearer).json()["instance_key"]
        assert before == {"access": "not_loaded", "detail": None}, before
        assert not svc.instance_key_path.exists(), "the stats made a key: they read the step's word, not the key"
        assert client.get("/identity").status_code == 200
        after = client.get("/cortex/stats", headers=bearer).json()["instance_key"]
        assert after["access"] in ("owner_only", "restricted") and set(after) == {"access", "detail"}, after


# ---------------------------------------------------------------- K6: Windows' decisions, against a stand-in

USER = "S-1-5-21-1111-2222-3333-1001"
FOLDERS = "D:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;0x1200a9;;;BU)(A;ID;FA;;;" + USER + ")"
WANTED = "D:P(A;;FA;;;" + USER + ")"


class StandIn:
    """Windows' calls as the step makes them: one file's list, kept or not, and every call made."""

    def __init__(self, sddl, *, wine=False, keeps=True, fails=None, shuts_out=False, alias=None):
        self.sddl, self.first, self.wine, self.keeps = sddl, sddl, wine, keeps
        self.fails, self.shuts_out, self.alias, self.calls = fails or {}, shuts_out, alias, []

    def _call(self, name):
        self.calls.append(name)
        if name in self.fails:
            raise OSError(self.fails[name], name)

    def is_wine(self):
        self._call("is_wine")
        return self.wine

    def user_sid(self):
        self._call("user_sid")
        return USER

    def _system_form(self, sddl):
        """How the system spells an account: by its alias, where it has one."""
        return sddl.replace(USER, self.alias) if self.alias else sddl

    def normal(self, sddl):
        self._call("normal")
        return self._system_form(sddl)

    def dacl(self, path):
        self._call("dacl")
        return self.sddl

    def set_dacl(self, path, sddl, protected=True):
        self._call("set_dacl")
        self.last_set = (sddl, protected)
        if not self.keeps:
            return
        entries = self._system_form(sddl)[sddl.index("("):] if "(" in sddl else ""
        self.sddl = "D:PAI" + entries if protected else sddl       # put back unprotected: as it was read

    def readable(self, path):
        self._call("readable")
        return not (self.shuts_out and self.sddl != self.first)


def decide(tmp_path, stand_in):
    path = tmp_path / "k.json"
    path.write_bytes(b"{}")
    return ka.owner_only(path, windows=stand_in)


def test_k6_a_list_already_the_accounts_alone_is_left(tmp_path):
    for found in (WANTED, "D:PAI(A;;FA;;;" + USER + ")"):
        api = StandIn(found)
        assert decide(tmp_path, api) == ("owner_only", None)
        assert "set_dacl" not in api.calls, api.calls


def test_k6_a_folders_list_becomes_a_protected_one_of_one_entry_for_the_tokens_user(tmp_path):
    api = StandIn(FOLDERS)
    state, detail = decide(tmp_path, api)
    assert state == "restricted", (state, detail)
    assert api.last_set == (WANTED, True), api.last_set
    assert api.calls.count("set_dacl") == 1 and api.calls.index("set_dacl") < len(api.calls) - 1, api.calls
    assert api.calls[api.calls.index("set_dacl") + 1:].count("dacl") == 1, "the list is read back after it is set"
    assert api.sddl == "D:PAI(A;;FA;;;" + USER + ")"


def test_k6_an_account_the_system_spells_by_an_alias_is_compared_in_the_systems_form(tmp_path):
    api = StandIn("D:PAI(A;;FA;;;LA)", alias="LA")           # the built-in administrator: SDDL prints `LA`
    assert decide(tmp_path, api) == ("owner_only", None)
    assert "set_dacl" not in api.calls and "normal" in api.calls, api.calls


@pytest.mark.parametrize("found", [
    "D:(A;;FA;;;" + USER + ")",                             # one entry, the right one, and inheritance still on
    "D:AI(A;;FA;;;" + USER + ")",
    "D:P(A;;FA;;;" + USER + ")(A;;FR;;;BU)",                # protected, and a second entry
    "D:P(A;;FR;;;" + USER + ")",                            # protected, one entry, not full control
    "D:P(A;;FA;;;S-1-5-21-1111-2222-3333-1002)",            # another account's alone
    "D:NO_ACCESS_CONTROL",                                  # no list at all: everyone
    "D:P",                                                  # an empty list: no one
])
def test_k6_a_list_that_is_not_the_accounts_alone_is_replaced(tmp_path, found):
    api = StandIn(found)
    assert decide(tmp_path, api)[0] == "restricted", found
    assert api.last_set == (WANTED, True)


def test_k6_a_set_the_file_system_does_not_keep_is_unsupported(tmp_path):
    api = StandIn(FOLDERS, keeps=False)
    state, detail = decide(tmp_path, api)
    assert state == "unsupported" and "keep" in detail, (state, detail)


@pytest.mark.parametrize("number,state", [(1, "unsupported"), (50, "unsupported"), (5, "failed"), (1307, "failed")])
@pytest.mark.parametrize("call", ["dacl", "set_dacl"])
def test_k6_an_error_from_a_call_is_named_by_its_number_and_its_call(tmp_path, number, state, call):
    api = StandIn(FOLDERS, fails={call: number})
    got, detail = decide(tmp_path, api)
    assert got == state, (got, detail)
    assert str(number) in detail and call in detail and str(tmp_path) not in detail, detail


def test_k6_under_wine_nothing_is_read_or_set(tmp_path):
    api = StandIn(FOLDERS, wine=True)
    state, detail = decide(tmp_path, api)
    assert state == "unsupported" and "Wine" in detail, (state, detail)
    assert api.calls == ["is_wine"], api.calls


def test_k6_a_list_that_shuts_the_process_out_is_put_back_and_said(tmp_path):
    api = StandIn(FOLDERS, shuts_out=True)
    state, detail = decide(tmp_path, api)
    assert state == "failed" and "put back" in detail, (state, detail)
    assert api.sddl == FOLDERS and api.last_set == (FOLDERS, False), (api.sddl, api.last_set)


def test_k6_a_list_that_cannot_be_put_back_says_so(tmp_path):
    api = StandIn(FOLDERS, shuts_out=True)
    real = api.set_dacl

    def once(path, sddl, protected=True):
        if api.calls.count("set_dacl") >= 1:
            api.calls.append("set_dacl")
            raise OSError(5, "set_dacl")
        return real(path, sddl, protected)
    api.set_dacl = once
    state, detail = decide(tmp_path, api)
    assert state == "failed" and "not put back" in detail and "icacls" in detail, (state, detail)


# ---------------------------------------------------------------- K7: Windows itself (the operator's gate)

def _windows_itself() -> bool:
    return sys.platform == "win32" and not _under_wine()


windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows' own access lists: the operator's gate")


def _accounts_alone(path) -> bool:
    api = ka._windows_api()
    return ka._same_list(api.dacl(str(path)), api.normal(ka.OWNER_ONLY.format(sid=api.user_sid())))


@windows_only
def test_k7_on_windows_a_key_made_is_its_accounts_alone_and_its_scratch_was_restricted_while_empty(tmp_path, monkeypatch):
    if not _windows_itself():
        pytest.skip("Wine keeps no access list (run/specs/W16.md E21)")
    seen, real = [], ka.owner_only

    def watching(path, **kw):
        out = real(path, **kw)
        seen.append((os.path.basename(str(path)), os.stat(path).st_size, out[0], _accounts_alone(path)))
        return out
    monkeypatch.setattr(ka, "owner_only", watching)
    path = tmp_path / ik.KEY_FILE
    key = ik.load_or_create(path)
    assert len(key.public_key) == 32
    scratch, made = seen[0], seen[-1]
    assert scratch[0].startswith("." + ik.KEY_FILE + ".") and scratch[1:] == (0, "restricted", True), seen
    assert made == (ik.KEY_FILE, path.stat().st_size, "owner_only", True), seen
    assert ik.access_state(path) == {"access": "owner_only", "detail": None}
    assert json.loads(path.read_text(encoding="utf-8"))["public_key"] == key.public_key.hex()   # still readable


@windows_only
def test_k7_on_windows_a_key_with_its_folders_list_is_restricted_at_its_first_load(tmp_path):
    if not _windows_itself():
        pytest.skip("Wine keeps no access list (run/specs/W16.md E21)")
    made = tmp_path / "made" / ik.KEY_FILE
    key_id = ik.load_or_create(made).key_id
    path = tmp_path / "older" / ik.KEY_FILE                  # a key from before part 5a: its folder's list
    path.parent.mkdir()
    path.write_bytes(made.read_bytes())
    assert not _accounts_alone(path), "non-vacuity: a file made in a folder has the folder's list"
    before = fingerprint(path)
    assert fresh(path).key_id == key_id
    assert _accounts_alone(path)
    assert ik.access_state(path) == {"access": "restricted", "detail": None}
    assert fingerprint(path) == before
    fresh(path)
    assert ik.access_state(path) == {"access": "owner_only", "detail": None}
    assert fingerprint(path) == before
