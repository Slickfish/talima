#!/usr/bin/env python3
"""The release's audit: what the image ships, read against the advisory database, and what that means for the
release (W16 part 6c; run/specs/W16.md E28; docs/DEPLOY.md).

    python scripts/release_audit.py --frozen image-freeze.txt --audit-out pip-audit.json [--sbom sbom.cdx.json]
    python scripts/release_audit.py --frozen image-freeze.txt --audit pip-audit.json      (a report already made)

`requirements.txt` floats but for four pins, so an image is whatever resolved on the day it was built, and the
audit is of the image: `--frozen` is `pip freeze --all` taken inside it. With `--audit-out` this runs
`pip-audit -r <the list> --no-deps --disable-pip --strict` (no resolution: the versions are the image's) and keeps
its JSON report; pip-audit's own exit code says only whether it reported an advisory, and is not the decision.

THE DECISION
    accepted (exit 0)   every distribution of the list was audited, at the version listed, and every advisory
                        reported has an answer in deploy/advisories_answered.json and no fixed version published
    refused  (exit 1)   an advisory with no answer; an answered advisory once a fixed version is published (the
                        answer was that no upgrade existed: now one does); a distribution the audit skipped, did
                        not list, or read at another version; one it lists that the image does not ship; a line of
                        the list that is not `name==version`; an empty list or report; an SBOM (`--sbom`) that is
                        not CycloneDX or does not list exactly the image's distributions
    not made (exit 2)   pip-audit could not be run, ended any other way than 0 or 1, or left no report that
                        reads; or the answers could not be read. Never accepted

An answer names a package, the advisory's ids, why NEXUS is not exposed, and the test that holds the reason
(tests/test_w16_release_audit.py holds the file's shape and that each named test exists). An answer nothing
reports any more is said and refuses nothing: an advisory can be withdrawn on any day.

The standard library only, and nothing of NEXUS but the two helpers every script calls.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                    # noqa: E402
from scripts._env import load_env                                # noqa: E402

ANSWERS = ROOT / "deploy" / "advisories_answered.json"
PINNED = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)==(?P<version>[A-Za-z0-9][A-Za-z0-9.!+_-]*)$")
ACCEPTED, REFUSED, NOT_MADE = 0, 1, 2


@dataclass
class Frozen:
    """What the image ships: {normalised name: version}, and every line that was not a pinned distribution."""
    distributions: dict = field(default_factory=dict)
    problems: list = field(default_factory=list)


@dataclass
class Decision:
    code: int
    lines: list


class NotMade(Exception):
    """The audit could not be made or read; the message says why."""


def normalised(name: str) -> str:
    """PEP 503: lower case, runs of `-`, `_` and `.` as one `-`."""
    return re.sub(r"[-_.]+", "-", name).lower()


def frozen(text: str) -> Frozen:
    out = Frozen()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = PINNED.match(line)
        if not match:
            out.problems.append(f"the list holds a line that is not name==version: {line[:80]!r}")
            continue
        name = normalised(match["name"])
        if name in out.distributions:
            out.problems.append(f"{name}: listed twice")
        out.distributions[name] = match["version"]
    return out


def sbom_problems(sbom, distributions: dict) -> list:
    """Every way the SBOM is not a CycloneDX list of exactly the image's distributions."""
    if not isinstance(sbom, dict) or sbom.get("bomFormat") != "CycloneDX":
        return ["the SBOM is not a CycloneDX document"]
    components = sbom.get("components")
    if not isinstance(components, list) or not components:
        return ["the SBOM lists no component"]
    listed, problems = {}, []
    for component in components:
        if not isinstance(component, dict) or not isinstance(component.get("name"), str) or "version" not in component:
            problems.append("the SBOM holds a component with no name or no version")
            continue
        listed[normalised(component["name"])] = str(component["version"])
    for name, version in sorted(distributions.items()):
        if name not in listed:
            problems.append(f"the SBOM does not list {name} {version}, which the image ships")
        elif listed[name] != version:
            problems.append(f"the SBOM lists {name} at {listed[name]}, and the image ships {version}")
    problems += [f"the SBOM lists {name} {listed[name]}, which the image does not ship"
                 for name in sorted(set(listed) - set(distributions))]
    return problems


def decide(shipped: Frozen, audit, answers: list, sbom=None) -> Decision:
    """What the audit's report means for the release. `audit` is pip-audit's JSON; `answers` the answers' list."""
    lines, refusals = [], list(shipped.problems)
    if not shipped.distributions:
        refusals.append("the list of what the image ships names nothing")
    dependencies = audit.get("dependencies") if isinstance(audit, dict) else None
    if not isinstance(dependencies, list) or not dependencies:
        refusals.append("the audit's report lists nothing")
        dependencies = []
    audited = {}
    for entry in dependencies:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            refusals.append("the audit's report holds an entry that is not a distribution")
            continue
        name = normalised(entry["name"])
        if "skip_reason" in entry or "version" not in entry:
            refusals.append(f"{name}: not audited ({entry.get('skip_reason') or 'the report gives no version'})")
            continue
        audited[name] = entry
    for name, version in sorted(shipped.distributions.items()):
        if name not in audited:
            refusals.append(f"{name} {version}: the image ships it, and the audit did not read it")
        elif str(audited[name]["version"]) != version:
            refusals.append(f"{name}: the image ships {version}, and the audit read {audited[name]['version']}")
    refusals += [f"{name} {audited[name]['version']}: audited, and the image does not ship it"
                 for name in sorted(set(audited) - set(shipped.distributions))]
    used, advisories = set(), 0
    for name in sorted(audited):
        entry, seen = audited[name], []
        for reported in entry.get("vulns") or []:
            ids = {str(reported.get("id"))} | {str(alias) for alias in reported.get("aliases") or []}
            if any(ids & earlier for earlier in seen):       # the same advisory, listed twice under its aliases
                continue
            seen.append(ids)
            advisories += 1
            fixes = [str(version) for version in reported.get("fix_versions") or []]
            label = f"{name} {entry['version']}: {', '.join(sorted(ids))}"
            at = next((n for n, answer in enumerate(answers) if isinstance(answer, dict)
                       and normalised(str(answer.get("package") or "")) == name
                       and ids & {str(i) for i in answer.get("ids") or []}), None)
            if at is None:
                refusals.append(f"{label}: no answer"
                                + (f" (fixed in {', '.join(fixes)}: upgrade)" if fixes
                                   else ", and no fixed version is published"))
                continue
            used.add(at)
            if fixes:
                refusals.append(f"{label}: answered while no fix existed, and {', '.join(fixes)} is published now: "
                                "upgrade (one commit, the suite after it) and take the answer out")
            else:
                lines.append(f"answered  {label}: {answers[at].get('why')} (held by {answers[at].get('held_by')})")
    for n, answer in enumerate(answers):
        if n not in used and isinstance(answer, dict):
            lines.append(f"no longer reported  {answer.get('package')} {', '.join(map(str, answer.get('ids') or []))}: "
                         "the answer can be taken out")
    if sbom is not None:
        found = sbom_problems(sbom, shipped.distributions)
        refusals += found
        if not found:
            lines.append(f"the SBOM (CycloneDX) lists the same {len(shipped.distributions)} distribution(s)")
    if refusals:
        lines += [f"refused  {reason}" for reason in refusals]
        lines.append(f"release audit: refused ({len(refusals)} reason(s))")
        return Decision(REFUSED, lines)
    lines.append(f"release audit: accepted ({len(shipped.distributions)} distribution(s) audited, {advisories} "
                 f"advisor(y/ies) reported, each answered and none with a fix published)")
    return Decision(ACCEPTED, lines)


def run_pip_audit(listed: Path, out: Path, program: str, timeout: float) -> dict:
    """pip-audit over the list as it stands, its JSON report kept at `out` and returned."""
    try:
        out.unlink()
    except FileNotFoundError:
        pass
    command = [program, "-r", str(listed), "--no-deps", "--disable-pip", "--strict", "--format", "json",
               "--output", str(out), "--progress-spinner", "off"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL, timeout=timeout)
    except FileNotFoundError:
        raise NotMade(f"{program} is not on PATH") from None
    except subprocess.TimeoutExpired:
        raise NotMade(f"{program} did not finish in {timeout:g} s") from None
    if done.returncode not in (0, 1):
        last = (done.stderr.strip().splitlines() or ["no message"])[-1]
        raise NotMade(f"{program}'s exit {done.returncode}: {last[:200]}")
    return read_json(out, "the audit's report")


def read_json(path: Path, what: str):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise NotMade(f"{what} was not written") from None
    except (OSError, ValueError) as e:
        raise NotMade(f"{what} could not be read ({type(e).__name__})") from None


def main(argv=None) -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--frozen", required=True, help="`pip freeze --all` of the built image")
    made = ap.add_mutually_exclusive_group(required=True)
    made.add_argument("--audit", help="pip-audit's JSON report, already made")
    made.add_argument("--audit-out", help="run pip-audit on the list and keep its JSON report here")
    ap.add_argument("--answers", default=str(ANSWERS), help="the answered advisories (JSON)")
    ap.add_argument("--sbom", help="the CycloneDX SBOM written from the same list, to hold to it")
    ap.add_argument("--pip-audit", default="pip-audit", help="the pip-audit to run")
    ap.add_argument("--timeout", type=float, default=600.0, help="seconds to wait for pip-audit")
    args = ap.parse_args(argv)
    try:
        try:
            shipped = frozen(Path(args.frozen).read_text(encoding="utf-8"))
        except OSError as e:
            raise NotMade(f"the list of what the image ships could not be read ({type(e).__name__})") from None
        answered = read_json(Path(args.answers), "the answers")
        if not isinstance(answered, dict) or not isinstance(answered.get("answers"), list):
            raise NotMade("the answers are not an object with a list of answers")
        sbom = read_json(Path(args.sbom), "the SBOM") if args.sbom else None
        audit = (read_json(Path(args.audit), "the audit's report") if args.audit
                 else run_pip_audit(Path(args.frozen), Path(args.audit_out), args.pip_audit, args.timeout))
    except NotMade as e:
        print(f"release audit: NOT made ({e})")
        return NOT_MADE
    decision = decide(shipped, audit, answered["answers"], sbom)
    print("\n".join(decision.lines))
    return decision.code


if __name__ == "__main__":
    sys.exit(main())
