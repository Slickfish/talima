"""W16 part 7b (run/specs/W16.md E33; the mapping's row Regular backups): a backup leaves the instance key out
unless it is asked for it, and says which.

Whoever holds the key file can sign as the instance, so a backup that carried it silently would turn every copy of
a backup into a copy of the key. `scripts/backup.py` copies a fixed list of files and the key is not on it; before
this part nothing said so, and nothing could be asked to carry it.

WHAT IS HELD
    K1  By default the backup holds no key: no file of the folder carries the key's seed, as hex or as bytes; the
        manifest says `instance_key: {in_data_root: true, in_backup: false}`; the output says the key was left out
        and what a restore then does. A data root with no key says so (`in_data_root: false`).
    K2  `--with-key` copies it: the folder's `instance_key.json` is byte for byte the source's and listed in the
        manifest with its sha256; the manifest names the key's id; the output says whoever holds the folder can
        sign as the instance. The copy is its owner's alone whatever the source's mode was (POSIX: 0600; a source
        widened to 0644 for the test stays 0644, and its bytes and time are unchanged: a backup is read-only on
        its source). It is made by the identity module (`instance_key.copy_for_backup`), exclusively, so S6's rule
        that nothing else writes a key file holds with this script in the tree.
    K3  `--with-key` on a file that is not a key is refused by name before anything is written: no folder.
    K4  `scripts/restore_verify.py` says what the backup holds, checks a carried key against the manifest where it
        lies, and never copies it into its scratch folders.
    K5  The option is the operator's alone: no tracked compose file, shell script, unit or workflow passes it.
    Witnesses: a backup that carries the key unasked (the default put to "with"): K1's scan finds the seed; a copy
        made as an ordinary file copy, with the source's mode: K2 names it; a restore verification that copies the
        whole folder: K4's scan finds the seed in the scratch folder; a planted compose service that passes the
        option.
WHAT IS NOT HELD
    Windows' access list on the copy: the step is the one part 5a built and the operator's gate read back
    (`tests/test_w16_key_access.py` K7); here the POSIX mode is read, and elsewhere the module's own word.
    The hosted store's backup takes the same path for the key (the one helper, held by K2's guard on both
    callers); it is run where a Postgres server is (tests/test_w3b_backup.py's population).
    What an operator does with a folder that holds a key.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

from tests import _proc
from tests._tracked import REPO, tracked

FIXTURE = REPO / "tests" / "fixtures" / "pre_run_data"
SCRIPTS = REPO / "scripts"
OPTION = "--with-key"
POSIX = os.name == "posix"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data_root(tmp_path: Path, *, key: bool = True, widened: bool = False) -> Path:
    """A copy of the pre-run store, with a key the identity module made beside it."""
    from backend.memory import instance_key
    root = tmp_path / "root"
    shutil.copytree(FIXTURE, root)
    (root / "MANIFEST.json").unlink()
    assert not (root / instance_key.KEY_FILE).exists(), "the fixture is a store from before the key"
    if key:
        instance_key.load_or_create(root / instance_key.KEY_FILE)
        if widened and POSIX:
            os.chmod(root / instance_key.KEY_FILE, 0o644)
    return root


def seed_of(root: Path) -> str:
    return json.loads((root / "instance_key.json").read_text(encoding="utf-8"))["seed"]


def holders_of(seed: str, folder: Path) -> list:
    """Every file under the folder that carries the seed, as hex or as its bytes."""
    raw = bytes.fromhex(seed)
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*")
                  if p.is_file() and (seed.encode("ascii") in p.read_bytes() or raw in p.read_bytes()))


def run(script: str, *args: str) -> "_proc.subprocess.CompletedProcess":
    return _proc.run([sys.executable, str(SCRIPTS / script), *args], cwd=REPO, capture_output=True, text=True,
                     encoding="utf-8", errors="replace", timeout=300,
                     env={**os.environ, "NEXUS_ENV_ROOT": str(REPO / "tests" / "fixtures")})


def the_backup(out: Path) -> "tuple[Path, dict]":
    (folder,) = [p for p in out.iterdir() if p.is_dir()]
    return folder, json.loads((folder / "MANIFEST.json").read_text(encoding="utf-8"))


def source_state(root: Path) -> tuple:
    key = root / "instance_key.json"
    st = key.stat()
    return _sha(key), st.st_mtime_ns, stat.S_IMODE(st.st_mode)


# ---------------------------------------------------------------- K1: left out, and said

def test_k1_by_default_a_backup_holds_no_key_and_says_so(tmp_path):
    root = data_root(tmp_path)
    before = source_state(root)
    done = run("backup.py", "--data-root", str(root), "--out", str(tmp_path / "backups"))
    assert done.returncode == 0, done.stdout + done.stderr
    folder, manifest = the_backup(tmp_path / "backups")
    assert holders_of(seed_of(root), folder) == [], "a default backup carries the key's seed"
    assert not (folder / "instance_key.json").exists()
    assert manifest["instance_key"] == {"in_data_root": True, "in_backup": False}, manifest.get("instance_key")
    said = [line for line in done.stdout.splitlines() if line.startswith("instance key:")]
    assert len(said) == 1 and "left out" in said[0] and OPTION in said[0] and "new key" in said[0], done.stdout
    assert source_state(root) == before, "the backup changed the source's key file"


def test_k1_a_data_root_with_no_key_says_so(tmp_path):
    root = data_root(tmp_path, key=False)
    for extra in ((), (OPTION,)):
        out = tmp_path / ("backups" + "-with" * bool(extra))
        done = run("backup.py", "--data-root", str(root), "--out", str(out), *extra)
        assert done.returncode == 0, done.stdout + done.stderr
        _folder, manifest = the_backup(out)
        assert manifest["instance_key"] == {"in_data_root": False, "in_backup": False}, manifest.get("instance_key")
        said = [line for line in done.stdout.splitlines() if line.startswith("instance key:")]
        assert len(said) == 1 and "none in the data root" in said[0], done.stdout


def test_k1_witness_a_backup_that_carries_the_key_unasked_is_named(tmp_path, monkeypatch):
    """The default put to "with": the scan finds the seed where K1 says there is none."""
    from scripts import backup
    root = data_root(tmp_path)
    real = backup.backup_key
    monkeypatch.setattr(backup, "backup_key", lambda data_root, folder, with_key: real(data_root, folder, True))
    folder, _manifest, _failures = backup.take_backup(root, tmp_path / "backups")
    found = holders_of(seed_of(root), folder)
    with pytest.raises(AssertionError):
        assert found == [], found
    assert found == ["instance_key.json"], found


# ---------------------------------------------------------------- K2: asked for

def test_k2_with_key_copies_it_owner_only_lists_it_and_says_what_that_means(tmp_path):
    from backend.memory import instance_key
    root = data_root(tmp_path, widened=True)
    before = source_state(root)
    key_id = instance_key.load_or_create(root / instance_key.KEY_FILE).key_id
    if POSIX:
        os.chmod(root / instance_key.KEY_FILE, 0o644)             # the load above restricted it: widened again
        before = source_state(root)
    done = run("backup.py", "--data-root", str(root), "--out", str(tmp_path / "backups"), OPTION)
    assert done.returncode == 0, done.stdout + done.stderr
    folder, manifest = the_backup(tmp_path / "backups")
    copy = folder / "instance_key.json"
    assert copy.read_bytes() == (root / "instance_key.json").read_bytes()
    assert {k: v for k, v in manifest["instance_key"].items() if k != "access"} == {
        "in_data_root": True, "in_backup": True, "key_id": key_id}, manifest["instance_key"]
    assert manifest["files"]["instance_key.json"] == _sha(copy)
    assert holders_of(seed_of(root), folder) == ["instance_key.json"], "the seed is in another file of the backup too"
    said = [line for line in done.stdout.splitlines() if line.startswith("instance key:")]
    assert len(said) == 1 and "COPIED" in said[0] and key_id[:16] in said[0] and "can sign as the instance" in said[0], \
        done.stdout
    if POSIX:
        assert stat.S_IMODE(copy.stat().st_mode) == 0o600, oct(copy.stat().st_mode)
        assert before[2] == 0o644, "non-vacuity: the source was wider than the copy must be"
    assert source_state(root) == before, "the backup changed the source's key file: its bytes, its time or its mode"


def test_k2_the_copy_is_the_identity_modules_and_never_overwrites(tmp_path):
    from backend.memory import instance_key
    root = data_root(tmp_path)
    target = tmp_path / "copy" / instance_key.KEY_FILE
    target.parent.mkdir()
    copy = instance_key.copy_for_backup(root / instance_key.KEY_FILE, target)
    assert copy.key_id == instance_key.key_id_at(root / instance_key.KEY_FILE) == instance_key.key_id_at(target)
    assert copy.access in ("owner_only", "restricted"), copy
    assert instance_key.access_state(root / instance_key.KEY_FILE)["access"] in ("owner_only", "restricted")
    with pytest.raises(FileExistsError):
        instance_key.copy_for_backup(root / instance_key.KEY_FILE, target)
    assert target.read_bytes() == (root / instance_key.KEY_FILE).read_bytes(), "a refused copy changed the file there"


@pytest.mark.skipif(not POSIX, reason="the copy's mode is POSIX's; on Windows the access list is the step part 5a "
                                      "built, read back at the operator's gate")
def test_k2_witness_a_copy_made_as_an_ordinary_file_copy_keeps_the_sources_mode(tmp_path, monkeypatch):
    from backend.memory import instance_key
    from scripts import backup
    root = data_root(tmp_path, widened=True)
    assert stat.S_IMODE((root / instance_key.KEY_FILE).stat().st_mode) == 0o644

    def as_a_file(src, dst):
        shutil.copy2(src, dst)
        return instance_key.KeyCopy(instance_key.key_id_at(dst), "owner_only", None)
    monkeypatch.setattr(instance_key, "copy_for_backup", as_a_file)
    folder, _manifest, _failures = backup.take_backup(root, tmp_path / "backups", with_key=True)
    mode = stat.S_IMODE((folder / instance_key.KEY_FILE).stat().st_mode)
    with pytest.raises(AssertionError):
        assert mode == 0o600, oct(mode)
    assert mode == 0o644, oct(mode)


# ---------------------------------------------------------------- K6: what the copy's access is, said (S3)

def test_k6_the_copys_access_is_recorded_in_the_manifest_and_said(tmp_path):
    from scripts import backup
    root = data_root(tmp_path)
    _folder, manifest, _failures = backup.take_backup(root, tmp_path / "backups", with_key=True)
    state = manifest["instance_key"]
    assert state["access"] in ("owner_only", "restricted"), state
    line = backup.key_line(state)
    assert "its owner's alone" in line and "NOT its owner's alone" not in line, line


def test_k6_witness_a_destination_that_keeps_no_access_list_is_said_and_recorded(tmp_path, monkeypatch):
    """The copy lands where the file system keeps no access list (exFAT, a share): the copy is still made, as a
    key is (part 5a: the step stops nothing), and the manifest and the line say what was found."""
    from backend.memory import key_access
    from scripts import backup
    root = data_root(tmp_path)
    monkeypatch.setattr(key_access, "owner_only", lambda path, **kw: ("unsupported", "the file system kept mode 777"))
    folder, manifest, _failures = backup.take_backup(root, tmp_path / "backups", with_key=True)
    state = manifest["instance_key"]
    assert (folder / "instance_key.json").is_file(), "the copy was not made"
    assert (state["access"], state.get("access_detail")) == ("unsupported", "the file system kept mode 777"), state
    line = backup.key_line(state)
    assert "NOT its owner's alone" in line and "unsupported" in line and "mode 777" in line, line


def callers_of(tree: ast.AST, name: str) -> list:
    """The functions of a module that call `name`."""
    return sorted(fn.name for fn in ast.walk(tree) if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                  and any(isinstance(c, ast.Call) and ast.unparse(c.func) == name for c in ast.walk(fn)))


def test_k2_both_stores_backups_take_the_one_path_for_the_key():
    """The SQLite store's backup and the hosted store's both say what they did with the key through the one helper,
    and the script's name for the key file is the identity module's."""
    from backend.memory import instance_key
    from scripts import backup
    tree = ast.parse((SCRIPTS / "backup.py").read_text(encoding="utf-8"))
    assert callers_of(tree, "backup_key") == ["take_backup", "take_pg_backup"], callers_of(tree, "backup_key")
    assert backup.KEY_FILE == instance_key.KEY_FILE
    writers = [ast.unparse(c)[:80] for c in ast.walk(tree) if isinstance(c, ast.Call)
               and ast.unparse(c.func) in ("shutil.copy", "shutil.copy2", "shutil.copyfile", "shutil.move")
               and "KEY_FILE" in ast.unparse(c)]
    assert writers == [], f"backup.py writes a key file itself: {writers}"


# ---------------------------------------------------------------- K3: not a key

def test_k3_with_key_on_a_file_that_is_not_a_key_is_refused_before_anything_is_written(tmp_path):
    root = data_root(tmp_path, key=False)
    (root / "instance_key.json").write_text('{"algorithm": "ed25519", "seed": "00", "public_key": "00", '
                                            '"created_at": 0}', encoding="utf-8")
    out = tmp_path / "backups"
    done = run("backup.py", "--data-root", str(root), "--out", str(out), OPTION)
    assert done.returncode == 2 and "REFUSED" in done.stdout and "instance_key.json" in done.stdout, done.stdout
    assert "Nothing was written" in done.stdout
    assert not out.exists() or not any(out.iterdir()), f"a folder was left: {list(out.iterdir())}"
    plain = run("backup.py", "--data-root", str(root), "--out", str(out))
    assert plain.returncode == 0, "without the option the same data root is backed up: the file is only left out"


# ---------------------------------------------------------------- K4: the restore verification

def verify(folder: Path, scratch: Path) -> "_proc.subprocess.CompletedProcess":
    return run("restore_verify.py", str(folder), "--into", str(scratch), "--keep-scratch")


def test_k4_restore_verification_says_what_the_backup_holds_and_never_copies_the_key(tmp_path):
    root = data_root(tmp_path)
    seed = seed_of(root)
    for extra, said_of in (((), "left out"), ((OPTION,), "in this backup")):
        out, scratch = tmp_path / ("b" + "k" * bool(extra)), tmp_path / ("s" + "k" * bool(extra))
        assert run("backup.py", "--data-root", str(root), "--out", str(out), *extra).returncode == 0
        folder, manifest = the_backup(out)
        done = verify(folder, scratch)
        assert done.returncode == 0, done.stdout + done.stderr
        said = [line for line in done.stdout.splitlines() if line.startswith("instance key:")]
        assert len(said) == 1 and said_of in said[0], done.stdout
        assert holders_of(seed, scratch) == [], "the restore verification copied the key into its scratch folder"
        assert ("instance_key.json" in manifest["files"]) == bool(extra)


def test_k4_a_carried_key_that_is_not_the_manifests_fails_the_verification(tmp_path):
    root = data_root(tmp_path)
    out = tmp_path / "backups"
    assert run("backup.py", "--data-root", str(root), "--out", str(out), OPTION).returncode == 0
    folder, _manifest = the_backup(out)
    os.chmod(folder / "instance_key.json", 0o600)
    (folder / "instance_key.json").write_text((folder / "instance_key.json").read_text(encoding="utf-8") + " ",
                                              encoding="utf-8")
    done = verify(folder, tmp_path / "scratch")
    assert done.returncode == 1 and "instance_key.json" in done.stdout, done.stdout
    (folder / "instance_key.json").unlink()
    done = verify(folder, tmp_path / "scratch2")
    assert done.returncode == 1 and "instance_key.json" in done.stdout, done.stdout


def test_k4_a_manifest_from_before_the_field_is_read_as_holding_no_key(tmp_path):
    root = data_root(tmp_path)
    out = tmp_path / "backups"
    assert run("backup.py", "--data-root", str(root), "--out", str(out)).returncode == 0
    folder, manifest = the_backup(out)
    del manifest["instance_key"]
    (folder / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    done = verify(folder, tmp_path / "scratch")
    assert done.returncode == 0, done.stdout + done.stderr
    said = [line for line in done.stdout.splitlines() if line.startswith("instance key:")]
    assert len(said) == 1 and "before" in said[0] and "no key" in said[0], done.stdout


def test_k4_witness_a_verification_that_copies_the_whole_folder_puts_the_key_in_scratch(tmp_path, monkeypatch):
    from scripts import restore_verify
    root = data_root(tmp_path)
    out = tmp_path / "backups"
    assert run("backup.py", "--data-root", str(root), "--out", str(out), OPTION).returncode == 0
    folder, _manifest = the_backup(out)
    assert holders_of(seed_of(root), restore_verify.restore(folder, tmp_path / "held").parent) == [], \
        "non-vacuity: the tracked restore copies no key"
    monkeypatch.setattr(restore_verify, "NOT_RESTORED_INTO_SCRATCH", ())
    found = holders_of(seed_of(root), restore_verify.restore(folder, tmp_path / "planted").parent)
    with pytest.raises(AssertionError):
        assert found == [], found
    assert any(name.endswith("instance_key.json") for name in found), found


# ---------------------------------------------------------------- K5: nobody passes it but a person

def passers(sources: dict) -> list:
    return sorted(rel for rel, text in sources.items() if OPTION in text)


def shipped_callers() -> dict:
    """Everything tracked that could start a backup for someone: compose files, shell scripts, units and timers,
    the cloud-init file, the workflows."""
    paths = tracked("docker-compose.yml", "deploy/*", "deploy/**/*", "scripts/*.sh", "scripts/*.ps1",
                    ".github/workflows/*.yml")
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8", errors="replace") for p in paths
            if p.is_file()}


def test_k5_nothing_shipped_passes_the_option():
    sources = shipped_callers()
    print(f"\nK5 population: {len(sources)} tracked compose, deploy, shell and workflow file(s); "
          f"{sum('backup' in text for text in sources.values())} name a backup")
    assert "docker-compose.yml" in sources and "scripts/backup.sh" in sources, sorted(sources)[:8]
    assert passers(sources) == []


def test_k5_witness_a_service_that_passes_the_option_is_named():
    sources = shipped_callers()
    assert passers(sources) == [], "non-vacuity: the tracked files hold"
    sources["deploy/compose.planted.yml"] = ("services:\n  backup-all:\n    entrypoint: [\"python\", "
                                             "\"scripts/backup.py\", \"--with-key\"]\n")
    found = passers(sources)
    with pytest.raises(AssertionError):
        assert found == [], found
    assert found == ["deploy/compose.planted.yml"], found
