"""W16 sentinel S9 (Amendment 12): backup versions.

WHAT IS HELD
    S9   The hosted backup's version gate (`scripts/backup.py`'s `take_pg_backup`, the function that runs pg_dump) is
         driven in this process on a planted store: a database that answers as a NEXUS store of server major N, and
         a pg_dump that says major M; nothing connects and nothing runs. N is each server major the tracked tree
         deploys or tests against (every `image: postgres:N` line in a tracked YAML file: the compose files,
         cloud-init and the workflows), printed; zero fails. A pg_dump of the server's major passes the gate: the
         backup goes on to its first act past it (`copy_side_files`, planted to stop there). One a major older is
         refused by name (BackupRefused naming pg_dump's major, "older" and the server's major) before any folder is
         made. Both held on the base, unmarked. And a pg_dump a major newer than the server is refused by name
         ("newer", both majors) before any folder is made: marked `xfail(strict=True, raises=AssertionError)` on the
         base, by the operator's ruling of 27 November, until W11-B3's fix (W16 part 3a), whose commit removed it.
    Where pg_dump is asked for: every constant "pg_dump" in the tracked product sources (tests aside) must be the
         argument of a `pg_client` call in a function S9 drives (DRIVEN), but a dict key or a subscript, which name a
         field (the manifest's `pg_dump`, written and read), printed as such. The population is printed; zero fails.
    Witnesses, unmarked, each on a copy of the module changed by AST: the version check removed (the operator's),
         so an older pg_dump makes its folder; a gate that refuses a matching pg_dump; one that refuses both ways
         without naming either; refusals that leave out one major; one that calls every refusal older; one that
         refuses after the folder is made; one that crashes, which S9 raises and never reads as an outcome; and one
         that refuses both ways by name, which S9 passes, so the marked assertion is one W16 can meet. On planted
         sources: pg_dump asked for by a function S9 does not drive, and run by `subprocess` in one it does; a field
         named `pg_dump` passes. A population of zero, of servers and of the places pg_dump is asked for.
WHAT IS NOT HELD
    That a dump of a major restores into a server of that major (K1 and K2 against a live server,
    `tests/test_w3b_backup.py`). CI's client tools (W11-B3's other half: `tests/test_w3_ci.py` C19 holds `ci.yml`). A
    tool name built at run time, or resolved through a mapping keyed by its name (read as a field); pg_dump run
    outside Python (a shell script, a workflow step).
"""
from __future__ import annotations

import ast
import re
import types

import pytest

from tests._tracked import REPO, tracked

SERVER_IMAGE = re.compile(r"^\s*image:\s*[\"']?postgres:(\d+)(?:[.\-][^\s\"']*)?[\"']?\s*$", re.M)
# The functions S9 drives: (path, function). A "pg_dump" asked for anywhere else is a path S9 does not see.
DRIVEN = {("scripts/backup.py", "take_pg_backup")}
STEP = {"older": -1, "matching": 0, "newer": 1}


def server_majors(texts: dict) -> dict:
    """{path: the PostgreSQL server majors its `image: postgres:N` lines run}, for the files that have any."""
    found = {path: {int(m) for m in SERVER_IMAGE.findall(text)} for path, text in sorted(texts.items())}
    return {path: majors for path, majors in found.items() if majors}


def servers() -> list:
    """Every server major the tracked tree deploys or tests against, printed with the files that run it."""
    by_file = server_majors({p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8")
                             for p in tracked("*.yml", "*.yaml")})
    majors = sorted(set().union(*by_file.values())) if by_file else []
    print(f"\nS9 population: {len(majors)} server major(s) {majors}, run by {sorted(by_file)}")
    return majors


class _Answer:
    def __init__(self, value):
        self.value = value

    def fetchone(self):
        return (self.value,)


class _PlantedStore:
    """A database that answers as a NEXUS store of server major `major` and nothing else: any other statement is a
    KeyError, so a gate that asks the store for more crashes S9 rather than passing it."""
    schema = "planted"

    def __init__(self, major: int):
        self.answers = {"SHOW server_version_num": str(major * 10000 + 4), "SHOW server_version": f"{major}.4"}

    def execute(self, sql, *args):
        return _Answer(self.answers[sql])

    def close(self):
        pass


class _PastTheGate(Exception):
    """Raised by the planted `copy_side_files`, the backup's first act past the version gate."""


def _past_the_gate(*args, **kwargs):
    raise _PastTheGate()


def attempt(module, tmp, server: int, dump: int) -> tuple:
    """("refused", message, folder made) or ("past the gate", None, folder made): `take_pg_backup` on the planted
    store of server major `server` with a pg_dump of major `dump`. Any other exception is the gate's crash and is
    raised, never read as an outcome."""
    out = tmp / f"backups-{server}-{dump}"
    planted = {
        "url_without_password": lambda url: (url, None),
        "open_read_only": lambda url, url_ok=False: _PlantedStore(server),
        "table_exists": lambda db, table: table in ("triples", "lineage_records"),
        "pg_client": lambda tool: (f"planted-{tool}", dump, f"{tool} (PostgreSQL) {dump}.0"),
        "copy_side_files": _past_the_gate,
    }
    with pytest.MonkeyPatch.context() as mp:
        for name, value in planted.items():
            mp.setattr(module, name, value)
        try:
            module.take_pg_backup(tmp / "root", "postgresql://planted@127.0.0.1:1/planted", out, now=0.0)
        except module.BackupRefused as e:
            return "refused", str(e), out.exists()
        except _PastTheGate:
            return "past the gate", None, out.exists()
    raise RuntimeError("take_pg_backup returned without reaching its planted copy_side_files")


def named(message: str, dump: int, server: int, word: str) -> bool:
    """The refusal names pg_dump's major, which way it differs, and the server's major, in that order."""
    return re.search(rf"\bpg_dump {dump}\b.*\b{word}\b.*\b{server}\b", message, re.S) is not None


def case_failures(module, tmp, majors: list, case: str) -> list:
    """Every way the gate does not hold for `case` (older, matching or newer) at each server major."""
    if not majors:
        return ["a population of zero fails"]
    failures = []
    for server in majors:
        dump = server + STEP[case]
        verdict, message, made = attempt(module, tmp, server, dump)
        label = f"pg_dump {dump} against a server of {server}"
        if case == "matching":
            if verdict != "past the gate":
                failures.append(f"{label}: refused ({message}); a matching pg_dump must pass")
        elif verdict != "refused":
            failures.append(f"{label}: went past the gate{' and made its folder' if made else ''}; it must be "
                            f"refused by name")
        elif made:
            failures.append(f"{label}: refused after its folder was made")
        elif not named(message, dump, server, case):
            failures.append(f"{label}: refused without naming it ({message!r})")
    return failures


def dump_sites(sources: dict) -> list:
    """[(path, enclosing function, how)] for every constant "pg_dump" in the sources: how is "pg_client" when the
    constant is a pg_client call's argument, "field" when it is a dict key or a subscript, "other" otherwise."""
    sites = []
    for path, source in sorted(sources.items()):
        tree = ast.parse(source)
        parent = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and node.value == "pg_dump"):
                continue
            holder, how = parent.get(node), "other"
            if isinstance(holder, ast.Call) and node in holder.args and getattr(
                    holder.func, "id", getattr(holder.func, "attr", None)) == "pg_client":
                how = "pg_client"
            elif (isinstance(holder, ast.Dict) and node in holder.keys) or (
                    isinstance(holder, ast.Subscript) and holder.slice is node):
                how = "field"
            up = parent.get(node)
            while up is not None and not isinstance(up, (ast.FunctionDef, ast.AsyncFunctionDef)):
                up = parent.get(up)
            sites.append((path, up.name if up is not None else "<module>", how))
    return sites


def site_failures(sources: dict) -> list:
    sites = dump_sites(sources)
    asked = [site for site in sites if site[2] != "field"]
    print(f"\nS9 population: {len(asked)} place(s) the product sources ask for pg_dump {asked}; "
          f"{len(sites) - len(asked)} name a field so {[site[:2] for site in sites if site[2] == 'field']}")
    if not asked:
        return ["a population of zero fails: the product sources ask for pg_dump nowhere, so S9 drives nothing"]
    return [f"{path}: {fn} asks for pg_dump by {how}; only a pg_client call in {sorted(DRIVEN)} is driven by S9"
            for path, fn, how in asked if (path, fn) not in DRIVEN or how != "pg_client"]


def test_s9_a_matching_pg_dump_passes_and_an_older_one_is_refused_by_name(tmp_path):
    from scripts import backup
    majors = servers()
    assert case_failures(backup, tmp_path, majors, "matching") + case_failures(backup, tmp_path, majors, "older") == []


def test_s9_a_pg_dump_newer_than_the_server_is_refused_by_name(tmp_path):
    from scripts import backup
    assert case_failures(backup, tmp_path, servers(), "newer") == []


def test_s9_pg_dump_is_asked_for_only_where_s9_drives_it():
    from tests.test_w16_s6_key_never_rewritten import product_sources
    sources = {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in product_sources()}
    assert site_failures(sources) == []


# --- witnesses: copies of the module, the gate changed by AST ------------------------------------------------------

def _reads_both_majors(node) -> bool:
    return isinstance(node, ast.If) and {"dump_major", "server_major"} <= {
        n.id for n in ast.walk(node.test) if isinstance(n, ast.Name)}


def _backup_function(tree):
    return next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "take_pg_backup")


def module_copy(change) -> types.ModuleType:
    """`scripts/backup.py` compiled from its source with `change(take_pg_backup's tree)` applied: a copy, never the
    module. `change` returns how many places it changed, and a copy it changed nowhere is refused."""
    path = REPO / "scripts" / "backup.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert change(_backup_function(tree)) == 1, "the version gate S9 plants against was not found once"
    module = types.ModuleType("planted_backup")
    module.__file__ = str(path)
    exec(compile(ast.fix_missing_locations(tree), str(path), "exec"), module.__dict__)
    return module


def gate_replaced(snippet: "str | None"):
    """A change that puts `snippet` (an if statement; None: a pass) where the version check is."""
    def change(fn) -> int:
        count = 0
        for block in (getattr(n, "body", None) for n in ast.walk(fn)):
            for i, statement in enumerate(block if isinstance(block, list) else []):
                if _reads_both_majors(statement):
                    block[i] = ast.parse(snippet).body[0] if snippet else ast.Pass()
                    count += 1
        return count
    return change


def gate_after_the_folder(fn) -> int:
    """The version check moved to just after `folder.mkdir(...)`, in the block that holds both."""
    for block in (getattr(n, "body", None) for n in ast.walk(fn)):
        if not isinstance(block, list):
            continue
        gates = [i for i, s in enumerate(block) if _reads_both_majors(s)]
        made = [i for i, s in enumerate(block) if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
                and getattr(s.value.func, "attr", None) == "mkdir"]
        if gates and made and gates[0] < made[0]:
            block.insert(made[0], block.pop(gates[0]))
            return 1
    return 0


BOTH_WAYS_NAMED = ("if dump_major != server_major:\n"
                   "    raise BackupRefused(f\"pg_dump {dump_major} is {'older' if dump_major < server_major else "
                   "'newer'} than the server ({server_major})\")")


def test_s9_witness_the_version_check_removed(tmp_path):
    """The operator's witness: with the check gone, an older pg_dump goes past the gate and makes its folder."""
    module = module_copy(gate_replaced(None))
    assert case_failures(module, tmp_path, [16], "older") == [
        "pg_dump 15 against a server of 16: went past the gate and made its folder; it must be refused by name"]


def test_s9_witness_a_gate_that_refuses_a_matching_pg_dump(tmp_path):
    module = module_copy(gate_replaced("if dump_major <= server_major:\n    raise BackupRefused('planted')"))
    assert case_failures(module, tmp_path, [16], "matching") == [
        "pg_dump 16 against a server of 16: refused (planted); a matching pg_dump must pass"]


def test_s9_witness_a_gate_that_refuses_both_ways_without_naming_either(tmp_path):
    module = module_copy(gate_replaced("if dump_major != server_major:\n    raise BackupRefused('refused')"))
    assert case_failures(module, tmp_path, [16], "older") + case_failures(module, tmp_path, [16], "newer") == [
        "pg_dump 15 against a server of 16: refused without naming it ('refused')",
        "pg_dump 17 against a server of 16: refused without naming it ('refused')"]


@pytest.mark.parametrize("message", ["f'pg_dump {dump_major} is older than the server'",
                                     "f'pg_dump is older than the server ({server_major})'"],
                         ids=["no-server-major", "no-pg_dump-major"])
def test_s9_witness_a_refusal_that_leaves_out_a_major(tmp_path, message):
    module = module_copy(gate_replaced(f"if dump_major < server_major:\n    raise BackupRefused({message})"))
    failures = case_failures(module, tmp_path, [16], "older")
    assert len(failures) == 1 and failures[0].startswith(
        "pg_dump 15 against a server of 16: refused without naming it"), failures


def test_s9_witness_a_gate_that_crashes_is_raised_never_read_as_an_outcome(tmp_path):
    """The ruling's condition: a crash is not the assertion W16 has not built. A gate that asks the planted store for
    more than it answers raises its KeyError through S9, which a marked test reports as a failure."""
    module = module_copy(gate_replaced("if dump_major < server_major or db.execute('SHOW planted'):\n"
                                       "    raise BackupRefused('x')"))
    with pytest.raises(KeyError):
        attempt(module, tmp_path, 16, 16)


def test_s9_witness_a_gate_that_calls_every_refusal_older(tmp_path):
    module = module_copy(gate_replaced("if dump_major != server_major:\n    raise BackupRefused("
                                       "f'pg_dump {dump_major} is older than the server ({server_major})')"))
    assert case_failures(module, tmp_path, [16], "older") == []
    assert case_failures(module, tmp_path, [16], "newer") == [
        "pg_dump 17 against a server of 16: refused without naming it "
        "('pg_dump 17 is older than the server (16)')"]


def test_s9_witness_a_gate_that_refuses_after_the_folder_is_made(tmp_path):
    module = module_copy(gate_after_the_folder)
    assert case_failures(module, tmp_path, [16], "older") == [
        "pg_dump 15 against a server of 16: refused after its folder was made"]


def test_s9_witness_a_gate_that_refuses_both_ways_by_name_passes(tmp_path):
    """The marked assertion is one W16 can meet: the gate W11-B3 asks for passes all three cases, at two majors."""
    module = module_copy(gate_replaced(BOTH_WAYS_NAMED))
    assert [f for case in STEP for f in case_failures(module, tmp_path, [16, 17], case)] == []


def test_s9_witness_pg_dump_asked_for_where_s9_does_not_drive_it():
    planted = {
        "scripts/backup.py": "def take_pg_backup():\n    return pg_client('pg_dump')\n"
                             "def main(s):\n    return {'pg_dump': 1}, s['pg_dump']\n",
        "scripts/planted_elsewhere.py": "def elsewhere():\n    return pg_client(\"pg_dump\")\n",
        "scripts/planted_direct.py": "import subprocess\ndef take_pg_backup():\n"
                                     "    subprocess.run(['pg_dump', '--version'])\n",
    }
    assert site_failures(planted) == [
        f"scripts/planted_direct.py: take_pg_backup asks for pg_dump by other; only a pg_client call in "
        f"{sorted(DRIVEN)} is driven by S9",
        f"scripts/planted_elsewhere.py: elsewhere asks for pg_dump by pg_client; only a pg_client call in "
        f"{sorted(DRIVEN)} is driven by S9"]
    assert site_failures({"scripts/backup.py": "import subprocess\ndef take_pg_backup():\n"
                                               "    subprocess.run(['pg_dump'])\n"}) == [
        f"scripts/backup.py: take_pg_backup asks for pg_dump by other; only a pg_client call in {sorted(DRIVEN)} "
        f"is driven by S9"]


def test_s9_witness_populations_of_zero(tmp_path):
    from scripts import backup
    assert case_failures(backup, tmp_path, [], "matching") == ["a population of zero fails"]
    assert site_failures({"scripts/backup.py": "def take_pg_backup():\n    return None\n"}) == [
        "a population of zero fails: the product sources ask for pg_dump nowhere, so S9 drives nothing"]
    assert server_majors({"a.yml": "services:\n  db:\n    image: postgres:16.15\n",
                          "b.yaml": "      image: \"postgres:17\"\n", "c.yml": "    image: mysql:8\n"}) == {
        "a.yml": {16}, "b.yaml": {17}}
