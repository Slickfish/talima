"""W16 sentinel S8 (Amendment 12): dependencies change only for a reason.

WHAT IS HELD
    S8   `requirements.txt` is read against W16's base, held as `tests/fixtures/w16/requirements_base.txt` (the base's
         file, its committed bytes pinned here by sha256). Each requirement is keyed by its normalised name (PEP 503:
         lower case, runs of `-`, `_` and `.` as one `-`, so a respelt name is no change) and compared by the rest
         of its line (extras, versions and markers; comments and blank lines aside). Every pin added, removed or changed since the base needs an entry
         in ADVISORIES naming its advisory (a CVE id, `CVE-YYYY-NNNN`, or a GHSA id, `GHSA-xxxx-xxxx-xxxx`) and the
         change it was made for (the line before and after); an entry for a pin that did not change is stale and
         fails. The populations are printed; zero fails.
    Witnesses: a pin bumped with no entry (the operator's), a package added and one removed with none, an entry
         whose id is no advisory's (seven spellings), an entry for a change it does not describe, a stale entry, the base
         edited, a population of zero; and two that must pass, a respelt name and a changed comment.
WHAT IS NOT HELD
    That the advisory is real or that the new version fixes it: the entry names them, and the release's
    `pip-audit` reads them. One upgrade per commit, and the full suite after each (exit condition 6): the run's
    records hold those, not this file. A dependency that enters by another file (a workflow's own install).
"""
from __future__ import annotations

import hashlib
import re

import pytest

from tests import _proc
from tests._tracked import REPO

REQUIREMENTS = "requirements.txt"
BASE = "tests/fixtures/w16/requirements_base.txt"
BASE_SHA256 = "a7436b44363eba202644173648791f2a87b0fa6969feb6bbe8c93fa7ce536ae6"   # W16's base, 031137c
ADVISORY = re.compile(r"CVE-\d{4}-\d{4,}|GHSA(?:-[23456789cfghjmpqrvwx]{4}){3}")
# One entry per pin changed since the base: {normalised name: {"advisory": id, "from": the rest of its line at the
# base or None, "to": the rest of it now or None}}.
ADVISORIES: dict = {
    # It alone brought Pillow, whose advisory has no fixed version, and nothing of NEXUS's called it but a wrapper that
    # had no caller itself (the operator's ruling of 24 December, UF-0; CM-0 deleted the wrapper).
    "llama-index-core": {"advisory": "CVE-2026-137940", "from": ">=0.10.0", "to": None},
    # An earlier langgraph-sdk or langsmith requires orjson, and orjson's four advisories are answered by its being called
    # nowhere and bound in chromadb and FastAPI alone (deploy/advisories_answered.json); an earlier langgraph holds the sdk
    # under its first release without it. The three move together (CM-0; BACKLOG OJ-B17).
    "langgraph": {"advisory": "CVE-2026-111186", "from": ">=0.2.0", "to": "==1.3.6"},
    "langgraph-sdk": {"advisory": "CVE-2026-111186", "from": None, "to": "==0.4.17"},
    "langsmith": {"advisory": "CVE-2026-111186", "from": None, "to": "==0.18.3"},
}


def committed(path: str) -> bytes:
    done = _proc.run(["git", "cat-file", "blob", f":{path}"], cwd=REPO, capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


def normalised(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def requirements(text: str) -> dict:
    """{normalised name: the rest of its line (extras, versions, markers), comments and spaces aside}."""
    out = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        name = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", line)
        assert name, f"not a requirement line: {raw!r}"
        out[normalised(name.group(0))] = line[name.end():].replace(" ", "")
    return out


def changes(base: dict, now: dict) -> dict:
    return {name: (base.get(name), now.get(name)) for name in sorted(set(base) | set(now))
            if base.get(name) != now.get(name)}


def s8_failures(base_bytes: bytes, now_text: str, advisories: dict) -> list:
    if hashlib.sha256(base_bytes).hexdigest() != BASE_SHA256:
        return ["the base moved: it is W16's base, never re-recorded"]
    base, now = requirements(base_bytes.decode("utf-8")), requirements(now_text)
    found = changes(base, now)
    print(f"\nS8 population: {len(base)} requirement(s) at the base, {len(now)} now, {len(found)} changed, "
          f"{len(advisories)} advisory entr(y/ies)")
    if not base or not now:
        return ["a population of zero fails"]
    failures = []
    for name, (before, after) in found.items():
        entry = advisories.get(name)
        if entry is None:
            failures.append(f"{name}: {before} -> {after} with no advisory named")
            continue
        if not ADVISORY.fullmatch(str(entry.get("advisory", ""))):
            failures.append(f"{name}: {entry.get('advisory')!r} is no CVE or GHSA id")
        if (entry.get("from"), entry.get("to")) != (before, after):
            failures.append(f"{name}: its entry describes {entry.get('from')} -> {entry.get('to')}, not {before} -> "
                            f"{after}")
    failures += [f"{name}: an entry for a pin that did not change" for name in sorted(set(advisories) - set(found))]
    return failures


def test_s8_every_dependency_change_names_its_advisory():
    now = (REPO / REQUIREMENTS).read_text(encoding="utf-8")
    assert s8_failures(committed(BASE), now, ADVISORIES) == []


# --- witnesses ----------------------------------------------------------------------------------------------------

def _base_text() -> str:
    return committed(BASE).decode("utf-8")


def test_s8_witness_a_pin_bumped_with_no_entry():
    now = _base_text().replace("cryptography==50.0.2", "cryptography==50.0.3")
    assert s8_failures(committed(BASE), now, {}) == ["cryptography: ==50.0.2 -> ==50.0.3 with no advisory named"]


def test_s8_witness_a_package_added_and_one_removed_with_none():
    now = _base_text().replace("networkx>=3.2\n", "") + "\nplanted-package==1.0\n"
    assert s8_failures(committed(BASE), now, {}) == ["networkx: >=3.2 -> None with no advisory named",
                                                     "planted-package: None -> ==1.0 with no advisory named"]


def test_s8_witness_an_entry_that_names_no_advisory_or_another_change():
    now = _base_text().replace("psycopg[binary]==3.3.8", "psycopg[binary]==3.3.9")
    entry = {"advisory": "a security fix", "from": "[binary]==3.3.8", "to": "[binary]==3.4.0"}
    assert s8_failures(committed(BASE), now, {"psycopg": entry}) == [
        "psycopg: 'a security fix' is no CVE or GHSA id",
        "psycopg: its entry describes [binary]==3.3.8 -> [binary]==3.4.0, not [binary]==3.3.8 -> [binary]==3.3.9"]


@pytest.mark.parametrize("advisory", ["CVE-2026-12345", "GHSA-4c3v-xq9h-wp2m"])
def test_s8_witness_a_well_formed_entry_passes(advisory):
    now = _base_text().replace("cryptography==50.0.2", "cryptography==50.0.3")
    entry = {"advisory": advisory, "from": "==50.0.2", "to": "==50.0.3"}
    assert s8_failures(committed(BASE), now, {"cryptography": entry}) == []


def test_s8_witness_a_stale_entry_the_base_edited_and_a_population_of_zero():
    stale = {"advisory": "CVE-2026-12345", "from": "x==1", "to": "x==2"}
    assert s8_failures(committed(BASE), _base_text(), {"planted": stale}) == [
        "planted: an entry for a pin that did not change"]
    edited = committed(BASE).replace(b"networkx>=3.2", b"networkx>=3.3")
    assert s8_failures(edited, _base_text(), {}) == ["the base moved: it is W16's base, never re-recorded"]
    assert s8_failures(committed(BASE), "# nothing here\n", {}) == ["a population of zero fails"]


def test_s8_witness_names_are_compared_normalised():
    """PEP 503: `Pyinstaller_Hooks.Contrib` is the base's `pyinstaller-hooks-contrib`, so a respelling is no change,
    and a version moved under the new spelling is one."""
    respelt = _base_text().replace("pyinstaller-hooks-contrib==2026.9", "Pyinstaller_Hooks.Contrib==2026.9")
    assert s8_failures(committed(BASE), respelt, {}) == []
    moved = _base_text().replace("pyinstaller-hooks-contrib==2026.9", "Pyinstaller_Hooks.Contrib==2026.10")
    assert s8_failures(committed(BASE), moved, {}) == [
        "pyinstaller-hooks-contrib: ==2026.9 -> ==2026.10 with no advisory named"]


@pytest.mark.parametrize("advisory", ["GHSA-1111-0000-aaaa", "CVE-26-1", "cve-2026-12345", "GHSA-4c3v-xq9h", "",
                                      "see CVE-2026-12345", "CVE-2026-12345, upstream"])
def test_s8_witness_ids_that_are_no_advisorys(advisory):
    """GHSA ids are three groups of four from GitHub's own alphabet (no 0, 1, a, b, ...); a CVE has a four-digit year and
    at least four digits after it; an entry names the id alone, so the release's notes can read it."""
    now = _base_text().replace("cryptography==50.0.2", "cryptography==50.0.3")
    entry = {"advisory": advisory, "from": "==50.0.2", "to": "==50.0.3"}
    assert s8_failures(committed(BASE), now, {"cryptography": entry}) == [
        f"cryptography: {advisory!r} is no CVE or GHSA id"]


def test_s8_witness_a_comment_changed_is_no_change():
    now = _base_text().replace("cryptography==50.0.2", "cryptography==50.0.2   # a planted note")
    assert s8_failures(committed(BASE), now.replace("# Phase 3", "# Phase three"), {}) == []
