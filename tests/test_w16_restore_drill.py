"""W16 part 7c (run/specs/W16.md E34; the mapping's row Regular backups): the restore drill, as the runbook writes
it, run.

A backup that nobody has restored is a hope. `scripts/restore_verify.py` restores into scratch and checks the copy;
what it did not do is leave a data root NEXUS can be started on, and nothing ran the documented restore and then
started NEXUS there. The drill is three commands in `docs/OPERATOR_RUNBOOK.md`; this file reads them from the
document and runs them.

WHAT IS HELD
    D1  `restore_verify.py --restore-into DIR`: when all five checks pass, the backup's files, every one the
        manifest names and nothing else (no manifest), are copied into DIR, each hashing as the manifest says; a
        carried key is copied by the identity module, its owner's alone. Nothing is restored when a check fails,
        and DIR is not made. A DIR that holds anything is refused by name before anything is verified: a restore
        never writes over a data root. A hosted store's backup is refused by name (its store is restored with
        `pg_restore`, the runbook's own steps).
    D2  The drill, read from the runbook: the three commands of its "The restore drill" block, with DATA, BACKUPS
        and DRILL put in. On a used store (one answered turn, one signed block, made through the app): the backup
        is taken, verified and restored; NEXUS starts on the restored folder by the document's third command;
        `/lineage/verify` is intact at the manifest's record count; `/identity` shows a new key in force and the
        key that sealed the restored block with its range closed (a default backup carries no key); a turn is
        answered and recorded there, and the record count rises by one; the store the backup was taken from is
        byte for byte what it was.
    D3  The same with `--with-key`, which the drill's text names: `/identity` shows the one key the instance had.
    Witnesses: a backup altered after it was taken (one byte of its kb.db): the second command fails and no
        folder is made, so the third has nothing to start on; a runbook whose second command lost
        `--restore-into`: the drill as read no longer makes DRILL, and the reading says so; a DIR that holds a
        file; a hosted backup's manifest.
WHAT IS NOT HELD
    A real model server (the drill's third command is run here with the stub backend, the first two exactly as
    written); the hosted store's restore (the runbook's `pg_restore` steps; `restore_verify.py` restores it into
    scratch databases and checks them there); a restore onto the live data root, which the drill never does.
"""
from __future__ import annotations

import hashlib
import json
import errno
import os
import shutil
import sqlite3
import re
import shlex
import shutil
import sys
from pathlib import Path

import pytest

from tests import _proc
from tests._tracked import REPO
from tests.test_w3_serve_stub import _Child, _env, _free_port

RUNBOOK = REPO / "docs" / "OPERATOR_RUNBOOK.md"
SCRIPTS = REPO / "scripts"
HEADING = "**The restore drill.**"
TOKEN = "w16-restore-drill-token"
PLACEHOLDERS = ("DATA", "BACKUPS", "DRILL")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def drill_commands(text: str) -> list:
    """The commands of the runbook's drill: the indented lines of the first code block after its heading, each split
    as a shell splits it."""
    assert text.count(HEADING) == 1, f"the runbook holds {text.count(HEADING)} paragraph(s) headed {HEADING}"
    block, started = [], False
    for line in text.split(HEADING, 1)[1].splitlines():
        if line.startswith("    ") and line.strip():
            started = True
            block.append(shlex.split(line.strip()))
        elif started and line.strip():
            break
    return block


def drill_problems(commands: list) -> list:
    """Every way the commands read from the document are not the drill: three, in order, each a python command
    of the script it should be, the second restoring into DRILL and the third started on DRILL."""
    problems = []
    wanted = ["scripts/backup.py", "scripts/restore_verify.py", "start.py"]
    if [c[1] if len(c) > 1 else None for c in commands] != wanted or any(c[0] != "python" for c in commands):
        return [f"the drill's commands are {[' '.join(c[:2]) for c in commands]}, not python {wanted}"]
    backup, verify, start = commands
    if backup[2:] != ["--data-root", "DATA", "--out", "BACKUPS"]:
        problems.append(f"the first command does not back DATA up into BACKUPS: {backup[2:]}")
    if verify[2:] != ["--latest-under", "BACKUPS", "--restore-into", "DRILL"]:
        problems.append(f"the second command does not verify the newest backup and restore it into DRILL: {verify[2:]}")
    served = start[start.index("--data-root") + 1] if "--data-root" in start[:-1] else None
    if "--serve" not in start or served != "DRILL":
        problems.append(f"the third command does not start NEXUS on DRILL: {start[2:]}")
    return problems


def filled(command: list, where: dict, port: int) -> list:
    out = [sys.executable if word == "python" else where.get(word, word) for word in command]
    out[1] = str(REPO / out[1])
    if "--port" in out:
        out[out.index("--port") + 1] = str(port)
    return out


def run(argv: list) -> "_proc.subprocess.CompletedProcess":
    return _proc.run(argv, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                     env={**os.environ, "NEXUS_ENV_ROOT": str(REPO / "tests" / "fixtures")})


class _Stub:
    async def stream_chat(self, model, messages, num_ctx=8192, **kw):
        yield "The drill's store holds one answer."

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


#: The drill is the SQLite store's: `backup.py --data-root` copies `kb.db` and `archive.db`, and under the Postgres
#: run the fixture's store is a schema, so the data root holds neither. The hosted store's backup and its restore
#: verification are tests/test_w3b_backup.py's, against a live server.
SQLITE_REASON = ("the drill backs up and restores the SQLite store's files; under the Postgres run the fixture's "
                 "store is a schema and the data root holds no kb.db")


@pytest.fixture(scope="module")
def used_store(tmp_path_factory):
    """A data root as `start.py --data-root` lays one out, used through the app: one answered turn, one cycle that
    seals a signed block. (the folder, the key's id, the record count)."""
    from fastapi.testclient import TestClient
    from backend.server import create_app, create_services
    root = tmp_path_factory.mktemp("w16_drill") / "data"
    root.mkdir()
    env = pytest.MonkeyPatch()
    try:
        env.setenv("NEXUS_API_TOKEN", TOKEN)
        env.setenv("NEXUS_CALIBRATION_LOG", str(root / "calibration_log.jsonl"))
        services = create_services(kb_db_path=root / "kb.db", chroma_dir=root / "chroma",
                                   eval_log_path=root / "turn_metrics.jsonl", archive_db_path=root / "archive.db",
                                   snapshots_dir=root / "snapshots", provider=_Stub())
        auth = {"Authorization": f"Bearer {TOKEN}"}
        with TestClient(create_app(services)) as client:
            assert client.post("/chat", json={"message": "What does the drill's store hold?"}, headers=auth).status_code == 200
            assert client.post("/kairos/cycle?force_snapshot=true", headers=auth).status_code == 200
            identity = client.get("/identity").json()
            verified = client.get("/lineage/verify", headers=auth).json()
        del services
    finally:
        env.undo()
    keys = identity["keys"]
    assert len(keys) == 1 and (root / "instance_key.json").is_file(), identity
    return root, keys[0]["key_id"], verified


def the_backup(out: Path) -> "tuple[Path, dict]":
    (folder,) = [p for p in out.iterdir() if p.is_dir()]
    return folder, json.loads((folder / "MANIFEST.json").read_text(encoding="utf-8"))


def tree_of(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): _sha(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def get(port: int, path: str) -> dict:
    import urllib.request
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Authorization": f"Bearer {TOKEN}"})
    with urllib.request.urlopen(request, timeout=60) as r:
        return json.loads(r.read())


def ask(port: int, message: str) -> str:
    import urllib.request
    request = urllib.request.Request(f"http://127.0.0.1:{port}/chat", method="POST",
                                     data=json.dumps({"message": message}).encode("utf-8"),
                                     headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as r:
        return r.read().decode("utf-8", "replace")


def records_of(verified: dict) -> int:
    return verified["records_checked"]


def failures_of(verified: dict) -> dict:
    """What `/lineage/verify` reports as failed, layer by layer (its three layers are never one boolean): empty
    when the record is intact. An unsealed record is a state, not a failure."""
    layers = verified["layers"]
    found = {"row": layers["row"]["failed"], "seal": layers["seal"]["failed"],
             "missing_block": len(layers["seal"]["missing_block"]), "proofs": verified["proofs"]["failed"],
             "sealed_without_row": verified["sealed_without_row"] or 0,
             "chain": 0 if layers["chain"]["ok"] in (True, None) and not layers["chain"].get("broken_at") else 1}
    return {name: n for name, n in found.items() if n}


# ---------------------------------------------------------------- D2, D3: the drill as the runbook writes it

def test_d2_the_runbook_writes_the_drill_as_three_commands():
    commands = drill_commands(RUNBOOK.read_text(encoding="utf-8"))
    print(f"\nD2: the drill, as read: {[' '.join(c) for c in commands]}")
    assert drill_problems(commands) == []
    text = RUNBOOK.read_text(encoding="utf-8").split(HEADING, 1)[1][:4000]
    for said in ("--with-key", "/lineage/verify", "/identity", "never"):
        assert said in text, f"the drill's text does not name {said}"


@pytest.mark.sqlite_only(SQLITE_REASON)
@pytest.mark.parametrize("with_key", [False, True], ids=["a-default-backup", "a-backup-with-the-key"])
def test_d2_the_drill_restores_a_store_nexus_starts_on_and_answers_from(tmp_path, used_store, with_key):
    data, key_id, live = used_store
    before = tree_of(data)
    where = {"DATA": str(data), "BACKUPS": str(tmp_path / "backups"), "DRILL": str(tmp_path / "drill")}
    port = _free_port()
    backup, verify, start = (filled(c, where, port) for c in drill_commands(RUNBOOK.read_text(encoding="utf-8")))
    if with_key:
        backup.append("--with-key")                     # the option the drill's text names
    taken = run(backup)
    assert taken.returncode == 0, taken.stdout + taken.stderr
    folder, manifest = the_backup(tmp_path / "backups")
    restored = run(verify)
    assert restored.returncode == 0, restored.stdout + restored.stderr
    drill = Path(where["DRILL"])
    held = tree_of(drill)
    assert held == manifest["files"], "the restored folder is not the manifest's files, each at its hash"
    assert ("instance_key.json" in held) == with_key
    child = _Child(start, cwd=REPO, env=_env(tmp_path, LLM_BACKEND="stub", NEXUS_API_TOKEN=TOKEN))
    state = child.wait_until(port)
    try:
        assert state == "serving", f"NEXUS did not start on the restored folder: {state}\n{child.output()[-2500:]}"
        verified = get(port, "/lineage/verify")
        identity = get(port, "/identity")
        stream = ask(port, "What does the drill's store hold?")
        after = get(port, "/lineage/verify")
    finally:
        child.stop()
    print(f"D2 (with the key: {with_key}): {len(held)} files restored; /lineage/verify {records_of(verified)} "
          f"record(s) then {records_of(after)}; /identity {len(identity['keys'])} key(s)")
    assert failures_of(verified) == {} and failures_of(after) == {}, (failures_of(verified), failures_of(after))
    assert verified["layers"]["chain"]["ok"] is True, verified["layers"]["chain"]
    assert records_of(verified) == manifest["lineage"]["count"] == records_of(live)
    assert records_of(after) == records_of(verified) + 1, "the turn asked of the restored store was not recorded there"
    assert '"lineage_id"' in stream or "lineage_id" in stream, stream[-400:]
    ids = [k["key_id"] for k in identity["keys"]]
    if with_key:
        assert ids == [key_id], f"the restored instance does not sign with the key the backup carried: {ids}"
    else:
        assert key_id in ids and len(ids) == 2, f"the key that sealed the restored block is not listed beside a new one: {ids}"
        old = next(k for k in identity["keys"] if k["key_id"] == key_id)
        new = next(k for k in identity["keys"] if k["key_id"] != key_id)
        assert old["until_block"] is not None, f"the old key's period is open on the restored instance: {old}"
        assert new.get("pending") is True and new["previous_key_id"] == key_id and identity["key_id"] == new["key_id"], new
    assert tree_of(data) == before, "the drill changed the store the backup was taken from"


# ---------------------------------------------------------------- D1: --restore-into

def taken(tmp_path: Path, data: Path, *extra: str) -> "tuple[Path, dict]":
    out = tmp_path / "backups"
    done = run([sys.executable, str(SCRIPTS / "backup.py"), "--data-root", str(data), "--out", str(out), *extra])
    assert done.returncode == 0, done.stdout + done.stderr
    return the_backup(out)


def restore_into(folder: Path, target: Path) -> "_proc.subprocess.CompletedProcess":
    return run([sys.executable, str(SCRIPTS / "restore_verify.py"), str(folder), "--restore-into", str(target)])


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d1_a_verified_backup_is_restored_into_an_empty_folder_file_for_file(tmp_path, used_store):
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data, "--with-key")
    target = tmp_path / "restored"
    done = restore_into(folder, target)
    assert done.returncode == 0, done.stdout + done.stderr
    assert tree_of(target) == manifest["files"]
    assert not (target / "MANIFEST.json").exists(), "the manifest is the backup's, not the data root's"
    said = [line for line in done.stdout.splitlines() if line.startswith("restored into")]
    assert len(said) == 1 and str(len(manifest["files"])) in said[0], done.stdout
    if os.name == "posix":
        assert (target / "instance_key.json").stat().st_mode & 0o777 == 0o600


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d1_a_carried_key_is_restored_by_the_identity_module_and_nothing_else_is(tmp_path, used_store, monkeypatch):
    """The key reaches the restored folder through `instance_key.copy_for_backup` (exclusive, its owner's alone
    before its bytes), and every other file as a plain copy: S6's rule, that nothing else writes a key file, holds
    for a restore too."""
    from backend.memory import instance_key
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data, "--with-key")
    real, made = instance_key.copy_for_backup, []

    def recorded(src, dst):
        made.append((Path(src).name, Path(dst).name))
        return real(src, dst)
    monkeypatch.setattr(instance_key, "copy_for_backup", recorded)
    restored = restore_verify.restore_into(folder, manifest, tmp_path / "restored")
    assert made == [("instance_key.json", "instance_key.json")], made
    assert restored.files == len(manifest["files"]) and tree_of(tmp_path / "restored") == manifest["files"]
    assert restored.key is not None and restored.key.access in ("owner_only", "restricted"), restored


@pytest.mark.sqlite_only(SQLITE_REASON)
@pytest.mark.parametrize("held", ["a-file", "a-folder-with-a-file"])
def test_d1_witness_a_folder_that_holds_anything_is_refused_before_anything_is_verified(tmp_path, used_store, held):
    data, _key, _live = used_store
    folder, _manifest = taken(tmp_path, data)
    target = tmp_path / "live"
    (target / "sub").mkdir(parents=True)
    (target / ("kb.db" if held == "a-file" else "sub/notes.txt")).write_text("the live store", encoding="utf-8")
    before = tree_of(target)
    done = restore_into(folder, target)
    assert done.returncode == 2 and "REFUSED" in done.stdout and "never writes over" in done.stdout, done.stdout
    assert "PASS" not in done.stdout, "the backup was verified for a restore that was refused"
    assert tree_of(target) == before, "a refused restore wrote into the folder"


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d1_witness_a_backup_altered_after_it_was_taken_restores_nothing(tmp_path, used_store):
    data, _key, _live = used_store
    folder, _manifest = taken(tmp_path, data)
    body = bytearray((folder / "kb.db").read_bytes())
    body[len(body) // 2] ^= 0xFF
    (folder / "kb.db").write_bytes(bytes(body))
    target = tmp_path / "drill"
    done = restore_into(folder, target)
    assert done.returncode == 1 and "FAIL R1" in done.stdout and "NOT restored" in done.stdout, done.stdout
    assert not target.exists(), "a backup that failed verification was restored"


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d1_witness_a_hosted_stores_backup_is_refused_by_name(tmp_path, used_store):
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    manifest["store"] = {"backend": "postgres", "database": "nexus_t1", "schema": "public"}
    (folder / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    target = tmp_path / "drill"
    done = run([sys.executable, str(SCRIPTS / "restore_verify.py"), str(folder), "--restore-into", str(target),
                "--database-url", "postgresql://nobody@127.0.0.1:1/none"])
    assert done.returncode == 2 and "REFUSED" in done.stdout and "pg_restore" in done.stdout, done.stdout
    assert not target.exists()


# ---------------------------------------------------------------- D3: the backup's own verdict (W16's verifier, M3)

def unsound_chroma(root: Path) -> None:
    """Put into the data root a `chroma/chroma.sqlite3` whose index does not match its rows: a file the backup
    checks with integrity_check and that no other check of the restore reads."""
    path = root / "chroma" / "chroma.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript("CREATE TABLE t(x INTEGER); CREATE INDEX i ON t(x);")
        conn.executemany("INSERT INTO t VALUES (?)", [(n,) for n in range(50)])
        conn.commit()
        conn.execute("PRAGMA writable_schema=ON")
        conn.execute("UPDATE sqlite_master SET sql='CREATE INDEX i ON t(x+1)' WHERE name='i'")
        conn.commit()
    finally:
        conn.close()


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d3_a_backup_that_failed_its_own_integrity_check_is_not_restored(tmp_path, used_store):
    """`backup.py` writes the manifest, then exits 5 and says the folder is NOT a backup to restore from when a
    copied database fails integrity_check. The restore verification reads that verdict (R1) and restores nothing,
    though every file hashes as the manifest says and the other four checks pass."""
    data, _key, _live = used_store
    root = tmp_path / "data"
    shutil.copytree(data, root)
    unsound_chroma(root)
    out = tmp_path / "backups"
    took = run([sys.executable, str(SCRIPTS / "backup.py"), "--data-root", str(root), "--out", str(out)])
    assert took.returncode == 5 and "NOT a backup to restore from" in took.stdout, took.stdout + took.stderr
    folder, manifest = the_backup(out)
    assert manifest["integrity_check"]["chroma/chroma.sqlite3"] != "ok", manifest["integrity_check"]
    target = tmp_path / "drill"
    done = restore_into(folder, target)
    print(f"\nD3: {[line for line in done.stdout.splitlines() if line[:4] in ('PASS', 'FAIL')]}")
    assert done.returncode == 1, done.stdout
    assert any(line.startswith("FAIL R1") and "chroma/chroma.sqlite3" in line for line in done.stdout.splitlines()), \
        done.stdout
    assert "4 of 5 checks passed" in done.stdout, "non-vacuity: the other four checks pass on this backup"
    assert "NOT restored" in done.stdout and not target.exists(), done.stdout


def test_d3_a_manifest_that_records_no_verdict_is_read_as_such():
    """A manifest with no `integrity_check` (none is written without one; a hand-made one) fails nothing by its
    absence, and R1 says that none was recorded."""
    from scripts import restore_verify
    assert restore_verify.verdict_problems({}) == ([], "none recorded")
    assert restore_verify.verdict_problems({"integrity_check": {"kb.db": "ok"}}) == ([], "ok")
    unsound = restore_verify.verdict_problems({"integrity_check": {"kb.db": "ok", "chroma/chroma.sqlite3": "row 1 x"}})
    assert unsound[0] == ["chroma/chroma.sqlite3: row 1 x"], unsound


# ---------------------------------------------------------------- D4: where and how a restore is made (S2)

def staged(parent: Path, target: Path) -> list:
    """What a restore left beside its target or inside it: a staging folder that was not put in place."""
    beside = [p.name for p in parent.iterdir() if p.name.startswith(f".{target.name}.restoring-")]
    inside = [p.name for p in target.iterdir() if p.name.startswith(".restoring-")] if target.is_dir() else []
    return sorted(beside + inside)


@pytest.mark.sqlite_only(SQLITE_REASON)
@pytest.mark.parametrize("overlap", ["the-same-folder", "the-scratch-inside-it", "it-inside-the-scratch"])
def test_d4_a_restore_into_the_scratch_folder_is_refused_before_anything_is_verified(tmp_path, used_store, overlap):
    data, _key, _live = used_store
    folder, _manifest = taken(tmp_path, data)
    target, scratch = {"the-same-folder": (tmp_path / "x", tmp_path / "x"),
                       "the-scratch-inside-it": (tmp_path / "x", tmp_path / "x" / "scratch"),
                       "it-inside-the-scratch": (tmp_path / "x" / "restored", tmp_path / "x")}[overlap]
    done = run([sys.executable, str(SCRIPTS / "restore_verify.py"), str(folder), "--into", str(scratch),
                "--restore-into", str(target)])
    assert done.returncode == 2 and "REFUSED" in done.stdout and "scratch" in done.stdout, done.stdout
    assert "PASS" not in done.stdout, "the backup was verified for a restore that was refused"
    assert not (tmp_path / "x").exists(), sorted(p.name for p in (tmp_path / "x").rglob("*"))


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d4_a_folder_that_fills_after_the_first_check_is_left_as_it_is(tmp_path, used_store):
    """The emptiness is asked again where the files are put in place: a file written into the folder since the
    first check is not written over, and nothing of the backup is left beside it."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "drill"
    target.mkdir()
    (target / "kb.db").write_text("written after the first check", encoding="utf-8")
    with pytest.raises(restore_verify.RestoreRefused):
        restore_verify.restore_into(folder, manifest, target)
    assert (target / "kb.db").read_text(encoding="utf-8") == "written after the first check"
    assert sorted(p.name for p in target.iterdir()) == ["kb.db"] and staged(tmp_path, target) == []


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d4_a_file_that_does_not_hash_to_the_manifest_once_copied_restores_nothing(tmp_path, used_store):
    """The backup altered after it was verified and before it was copied: each copy is hashed against the
    manifest, and the restore is put in place only when every one matches."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    body = bytearray((folder / "archive.db").read_bytes())
    body[len(body) // 2] ^= 0xFF
    (folder / "archive.db").write_bytes(bytes(body))
    target = tmp_path / "drill"
    with pytest.raises(restore_verify.RestoreRefused) as refused:
        restore_verify.restore_into(folder, manifest, target)
    assert "archive.db" in str(refused.value), str(refused.value)
    assert not target.exists() and staged(tmp_path, target) == []


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d4_a_copy_that_fails_midway_leaves_nothing_at_the_target(tmp_path, used_store, monkeypatch):
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    real, copied = shutil.copy2, []

    def failing(src, dst, *args, **kwargs):
        copied.append(Path(src).name)
        if len(copied) == 3:
            raise OSError(28, "No space left on device")
        return real(src, dst, *args, **kwargs)
    monkeypatch.setattr(shutil, "copy2", failing)
    target = tmp_path / "drill"
    with pytest.raises(OSError):
        restore_verify.restore_into(folder, manifest, target)
    assert len(copied) == 3, "non-vacuity: the copy failed midway"
    assert not target.exists() and staged(tmp_path, target) == []


# ---------------------------------------------------------------- the reading's own witnesses

READING_PLANTS = [
    ("the second command without the restore", "--latest-under BACKUPS --restore-into DRILL", "--latest-under BACKUPS",
     "the second command does not verify the newest backup and restore it into DRILL"),
    ("the restore into the live data root", "--restore-into DRILL", "--restore-into DATA",
     "the second command does not verify the newest backup and restore it into DRILL"),
    ("NEXUS started on the live data root", "--serve --data-root DRILL", "--serve --data-root DATA",
     "the third command does not start NEXUS on DRILL"),
    ("the backup taken of another folder", "--data-root DATA --out BACKUPS", "--data-root DRILL --out BACKUPS",
     "the first command does not back DATA up into BACKUPS"),
    ("a command left out", "    python scripts/restore_verify.py --latest-under BACKUPS --restore-into DRILL\n", "",
     "the drill's commands are"),
]


@pytest.mark.parametrize("what, old, new, named", READING_PLANTS, ids=[p[0].replace(" ", "-") for p in READING_PLANTS])
def test_d2_witness_a_runbook_whose_drill_is_another_is_named(what, old, new, named):
    text = RUNBOOK.read_text(encoding="utf-8")
    assert drill_problems(drill_commands(text)) == [], "non-vacuity: the tracked runbook holds"
    section = text.split(HEADING, 1)[1]
    assert section.count(old) >= 1, (what, old)
    planted = text.split(HEADING, 1)[0] + HEADING + section.replace(old, new, 1)
    problems = drill_problems(drill_commands(planted))
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert named in str(refused.value), (what, problems)


# ---------------------------------------------------------------- D5: where a restore can be made (W16's delta check)

@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d5_a_folder_that_is_a_mount_point_in_a_closed_parent_is_restored_into(tmp_path, used_store, monkeypatch):
    """An empty folder that cannot be removed or renamed onto (a mount point, EBUSY: every compose data root), in a
    parent where nothing can be made (a root-owned /var/lib, EACCES): the restore is made in it. Planted by refusing
    those calls for that folder and its parent, since a test cannot mount."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "mount"
    target.mkdir()
    real_rmdir, real_rename, real_mkdir = Path.rmdir, os.rename, Path.mkdir

    def rmdir(self, *a, **k):
        if self == target:
            raise OSError(errno.EBUSY, "Device or resource busy", str(self))
        return real_rmdir(self, *a, **k)

    def rename(src, dst, *a, **k):
        if Path(dst) == target:
            raise OSError(errno.EBUSY, "Device or resource busy", str(dst))
        return real_rename(src, dst, *a, **k)

    def mkdir(self, *a, **k):
        if self.parent == target.parent and self != target:
            raise PermissionError(errno.EACCES, "Permission denied", str(self))
        return real_mkdir(self, *a, **k)
    monkeypatch.setattr(Path, "rmdir", rmdir)
    monkeypatch.setattr(os, "rename", rename)
    monkeypatch.setattr(Path, "mkdir", mkdir)
    restored = restore_verify.restore_into(folder, manifest, target)
    assert restored.files == len(manifest["files"]) and tree_of(target) == manifest["files"]


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d5_a_placing_that_fails_midway_takes_back_what_it_moved(tmp_path, used_store, monkeypatch):
    """The second entry's placing fails, by a link (a file) or a rename (a folder, or on Windows)."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "drill"
    target.mkdir()
    moved = []

    def failing(real):
        def place(src, dst, *a, **k):
            if Path(dst).parent == target:
                moved.append(Path(dst).name)
                if len(moved) == 2:
                    raise OSError(errno.EIO, "Input/output error", str(dst))
            return real(src, dst, *a, **k)
        return place
    monkeypatch.setattr(os, "rename", failing(os.rename))
    monkeypatch.setattr(os, "link", failing(os.link))
    with pytest.raises(OSError):
        restore_verify.restore_into(folder, manifest, target)
    assert len(moved) == 2, "non-vacuity: the second placing failed"
    assert sorted(p.name for p in target.iterdir()) == [], "a half-made restore was left in the folder"


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d5_a_staging_folder_that_cannot_be_removed_is_named(tmp_path, used_store, monkeypatch):
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data, "--with-key")
    body = bytearray((folder / "archive.db").read_bytes())
    body[len(body) // 2] ^= 0xFF
    (folder / "archive.db").write_bytes(bytes(body))
    monkeypatch.setattr(shutil, "rmtree", lambda *a, **k: None)          # a file held open: nothing comes away
    with pytest.raises(restore_verify.RestoreRefused) as refused:
        restore_verify.restore_into(folder, manifest, tmp_path / "drill")
    left = refused.value.left
    assert left is not None and left.exists(), "the folder left behind is not named"
    assert left.as_posix() in str(refused.value) and "remove it by hand" in str(refused.value), str(refused.value)


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d5_the_command_names_a_folder_left_behind_and_never_says_nothing_was_left(tmp_path, used_store, monkeypatch,
                                                                                   capsys):
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, _manifest = taken(tmp_path, data)
    left = tmp_path / ".drill.restoring-planted"

    def refusing(backup, manifest, target):
        raise restore_verify.RestoreRefused(f"planted; and {left.as_posix()} could not be removed", left=left)
    monkeypatch.setattr(restore_verify, "restore_into", refusing)
    code = restore_verify.main([str(folder), "--restore-into", str(tmp_path / "drill")])
    said = capsys.readouterr().out
    assert code == 1 and left.as_posix() in said and "Nothing of the backup was left there" not in said, said


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d5_a_file_of_another_name_that_comes_in_is_left_as_it_is(tmp_path, used_store):
    """A name the backup does not carry, written into the folder since the first check: the second ask refuses it
    (a rename would not have met it), and the folder keeps it alone."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "drill"
    target.mkdir()
    (target / "notes.txt").write_text("written after the first check", encoding="utf-8")
    with pytest.raises(restore_verify.RestoreRefused):
        restore_verify.restore_into(folder, manifest, target)
    assert sorted(p.name for p in target.iterdir()) == ["notes.txt"] and staged(tmp_path, target) == []


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d5_a_file_that_comes_in_after_the_second_ask_is_not_written_over(tmp_path, used_store, monkeypatch):
    """Each entry is asked for again as it is put in place: a file that came in after the second ask is not written
    over by a rename, and what the restore had moved is taken back."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "drill"
    target.mkdir()
    real = Path.iterdir

    def iterdir(self):
        items = list(real(self))
        if self == target and not (target / "kb.db").exists():
            (target / "kb.db").write_text("came in after the second ask", encoding="utf-8")
        return iter(items)
    monkeypatch.setattr(Path, "iterdir", iterdir)
    with pytest.raises(restore_verify.RestoreRefused):
        restore_verify.restore_into(folder, manifest, target)
    monkeypatch.undo()
    assert (target / "kb.db").read_text(encoding="utf-8") == "came in after the second ask"
    assert sorted(p.name for p in target.iterdir()) == ["kb.db"], sorted(p.name for p in target.iterdir())


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d5_a_restore_into_the_backup_folder_is_refused_before_anything_is_verified(tmp_path, used_store):
    data, _key, _live = used_store
    folder, _manifest = taken(tmp_path, data)
    before = tree_of(folder)
    done = restore_into(folder, folder / "drill")
    refused = [line for line in done.stdout.splitlines() if line.startswith("REFUSED")]
    assert done.returncode == 2 and len(refused) == 1 and "and the backup" in refused[0], done.stdout
    assert "PASS" not in done.stdout and tree_of(folder) == before, "the backup was written"


# ---------------------------------------------------------------- D6: the second delta check's restore findings

@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d6_a_file_that_lands_between_the_ask_and_its_placing_is_not_written_over(tmp_path, used_store, monkeypatch):
    """A name asked for and free, then taken before the entry is put there. A file is put in place by a hard link,
    which refuses a name that is there in one step (on Windows a rename refuses it itself): the file that landed is
    kept, and what the restore had moved is taken back."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "drill"
    target.mkdir()
    landed = target / "kb.db"
    real = os.path.lexists

    def lexists(path):
        free = not real(path)
        if Path(path) == landed and free:
            landed.write_text("landed after the ask", encoding="utf-8")
        return not free
    monkeypatch.setattr(os.path, "lexists", lexists)
    with pytest.raises(restore_verify.RestoreRefused):
        restore_verify.restore_into(folder, manifest, target)
    monkeypatch.undo()
    assert landed.read_text(encoding="utf-8") == "landed after the ask"
    assert sorted(p.name for p in target.iterdir()) == ["kb.db"], sorted(p.name for p in target.iterdir())


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d6_a_restore_whose_emptied_folder_is_held_stands_and_names_it(tmp_path, used_store, monkeypatch, capsys):
    """Every entry in place and the emptied staging folder held (on Windows, a scanner's handle): the restore stands
    and the folder is named; it is never taken back for that."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "drill"
    real = Path.rmdir

    def rmdir(self, *a, **k):
        if self.parent == target and self.name.startswith(".restoring-"):
            raise PermissionError(errno.EACCES, "The process cannot access the file", str(self))
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "rmdir", rmdir)
    code = restore_verify.main([str(folder), "--restore-into", str(target)])
    said = capsys.readouterr().out
    held = [p for p in target.iterdir() if p.name.startswith(".restoring-")]
    assert code == 0 and len(held) == 1 and not any(held[0].iterdir()), (code, said[-500:])
    assert tree_of(target) == manifest["files"]
    assert held[0].as_posix() in said and "remove it by hand" in said, said[-500:]


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d6_folders_made_for_an_absent_target_go_with_a_restore_that_failed(tmp_path, used_store):
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    body = bytearray((folder / "archive.db").read_bytes())
    body[len(body) // 2] ^= 0xFF
    (folder / "archive.db").write_bytes(bytes(body))
    target = tmp_path / "a" / "b" / "drill"
    with pytest.raises(restore_verify.RestoreRefused):
        restore_verify.restore_into(folder, manifest, target)
    assert not (tmp_path / "a").exists(), sorted(p.as_posix() for p in (tmp_path / "a").rglob("*"))


@pytest.mark.sqlite_only(SQLITE_REASON)
@pytest.mark.parametrize("error, made", [(errno.EPERM, True), (errno.EIO, False)], ids=["no-hard-links", "an-io-error"])
def test_d6_a_link_refused_for_want_of_hard_links_is_a_copy_and_any_other_stops_the_restore(tmp_path, used_store,
                                                                                          monkeypatch, error, made):
    """EPERM is how a file system says it makes no hard link: the file is copied into place exclusively (D3). Any other
    error of the link is the restore's own failure, taken back, and never retried another way."""
    from scripts import restore_verify
    if os.name == "nt" and not made:
        pytest.skip("on Windows every entry is renamed: no link is made, so none can fail")
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "drill"

    def link(src, dst, *a, **k):
        raise OSError(error, os.strerror(error), str(dst))
    monkeypatch.setattr(os, "link", link)
    if made:
        restored = restore_verify.restore_into(folder, manifest, target)
        assert restored.files == len(manifest["files"]) and tree_of(target) == manifest["files"]
    else:
        with pytest.raises(OSError):
            restore_verify.restore_into(folder, manifest, target)
        assert not target.exists(), sorted(q.name for q in target.iterdir())


# ---------------------------------------------------------------- D7: the third delta check's restore findings

def _landing(monkeypatch, landed: Path):
    """Plant a file at `landed` right after the restore asks whether the name is free (and is told it is)."""
    real = os.path.lexists

    def lexists(path):
        free = not real(path)
        if Path(path) == landed and free:
            landed.write_text("landed after the ask", encoding="utf-8")
        return not free
    monkeypatch.setattr(os.path, "lexists", lexists)


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d7_where_no_hard_link_is_made_a_file_that_lands_after_the_ask_is_still_not_written_over(tmp_path, used_store,
                                                                                                 monkeypatch):
    """A file system that makes no hard link (EPERM: vfat, exFAT): the file is put in place by an exclusive copy,
    which refuses a name that came since as the link does (on Windows a rename refuses it)."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "drill"
    target.mkdir()

    def link(src, dst, *a, **k):
        raise OSError(errno.EPERM, "Operation not permitted", str(dst))
    monkeypatch.setattr(os, "link", link)
    _landing(monkeypatch, target / "kb.db")
    with pytest.raises(restore_verify.RestoreRefused):
        restore_verify.restore_into(folder, manifest, target)
    monkeypatch.undo()
    assert (target / "kb.db").read_text(encoding="utf-8") == "landed after the ask"
    assert sorted(p.name for p in target.iterdir()) == ["kb.db"], sorted(p.name for p in target.iterdir())


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d7_where_no_hard_link_is_made_the_copy_keeps_each_files_bytes_and_the_keys_access(tmp_path, used_store,
                                                                                           monkeypatch):
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data, "--with-key")
    target = tmp_path / "drill"

    def link(src, dst, *a, **k):
        raise OSError(errno.EPERM, "Operation not permitted", str(dst))
    monkeypatch.setattr(os, "link", link)
    restored = restore_verify.restore_into(folder, manifest, target)
    assert restored.left is None and tree_of(target) == manifest["files"]
    if os.name != "nt":
        key = next(p for p in target.iterdir() if p.name == restore_verify.KEY_FILE)
        assert key.stat().st_mode & 0o077 == 0, oct(key.stat().st_mode)


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d7_an_exclusive_copy_that_does_not_hash_to_the_manifest_is_taken_back(tmp_path, used_store, monkeypatch):
    """The copy is hashed against the manifest as the staged file was: one that differs is refused and taken back."""
    from scripts import restore_verify
    if os.name == "nt":
        pytest.skip("on Windows every entry is renamed: no copy is made")
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target = tmp_path / "drill"

    def link(src, dst, *a, **k):
        raise OSError(errno.EPERM, "Operation not permitted", str(dst))

    def copyfileobj(source, out, *a, **k):
        out.write(b"not the staged bytes")
    monkeypatch.setattr(os, "link", link)
    monkeypatch.setattr(shutil, "copyfileobj", copyfileobj)
    with pytest.raises(restore_verify.RestoreRefused) as refused:
        restore_verify.restore_into(folder, manifest, target)
    monkeypatch.undo()
    assert "does not hash" in str(refused.value) and not target.exists(), str(refused.value)


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d7_a_parent_another_process_made_meanwhile_is_not_removed(tmp_path, used_store, monkeypatch):
    """`a` is absent when the restore looks and made by another process before the restore makes it: it is not the
    restore's, and a restore that fails leaves it, removing only what it made itself."""
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    body = bytearray((folder / "archive.db").read_bytes())
    body[len(body) // 2] ^= 0xFF
    (folder / "archive.db").write_bytes(bytes(body))
    other, real = tmp_path / "a", Path.mkdir

    def mkdir(self, *args, **kwargs):
        if self == other and not other.exists():
            real(other)                                       # the other process wins the race
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, "mkdir", mkdir)
    with pytest.raises(restore_verify.RestoreRefused):
        restore_verify.restore_into(folder, manifest, other / "b" / "drill")
    monkeypatch.undo()
    assert other.is_dir() and not (other / "b").exists(), sorted(q.as_posix() for q in other.rglob("*"))


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d7_a_staging_folder_that_cannot_be_made_leaves_no_folder_the_restore_made(tmp_path, used_store, monkeypatch):
    from scripts import restore_verify
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    real = Path.mkdir

    def mkdir(self, *args, **kwargs):
        if self.name.startswith(".restoring-"):
            raise OSError(errno.ENOSPC, "No space left on device", str(self))
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, "mkdir", mkdir)
    with pytest.raises(OSError):
        restore_verify.restore_into(folder, manifest, tmp_path / "a" / "drill")
    monkeypatch.undo()
    assert not (tmp_path / "a").exists(), sorted(q.as_posix() for q in (tmp_path / "a").rglob("*"))


@pytest.mark.sqlite_only(SQLITE_REASON)
def test_d7_a_link_made_and_reported_as_an_existing_name_is_the_restores_own(tmp_path, used_store, monkeypatch):
    """An NFS client that retries a link whose reply was lost is told the name exists: the name is the restore's own
    link (the same file), and the restore goes on."""
    from scripts import restore_verify
    if os.name == "nt":
        pytest.skip("on Windows every entry is renamed: no link is made")
    data, _key, _live = used_store
    folder, manifest = taken(tmp_path, data)
    target, real = tmp_path / "drill", os.link

    def link(src, dst, *a, **k):
        real(src, dst, *a, **k)
        raise FileExistsError(errno.EEXIST, "File exists", str(dst))
    monkeypatch.setattr(os, "link", link)
    restored = restore_verify.restore_into(folder, manifest, target)
    assert restored.left is None and tree_of(target) == manifest["files"]
