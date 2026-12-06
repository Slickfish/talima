#!/usr/bin/env python3
"""Every file a release is about to carry is attested, or nothing is released (W16 part 6d; run/specs/W16.md, part
6 in detail; docs/DEPLOY.md gives the same command for whoever downloads a file).

    python3 scripts/release_assets.py verify --dir assets --repository OWNER/NAME \\
        --workflow .github/workflows/release.yml --tag v1.2.3 [--sums sha256sums.txt]

The release workflow's last job runs this before `gh release create`. For every file under `--dir` it runs

    gh attestation verify FILE --repo OWNER/NAME --signer-workflow OWNER/NAME/.github/workflows/release.yml \\
        --source-ref refs/tags/v1.2.3

which holds that an attestation exists for the file's sha256, signed for that repository's release workflow run
at that tag. It prints one line a file (`attested` or `NOT attested`, the file's name and its sha256) and a last
line that says which. Exit 0 only when every file verified; 1 when one did not, when two files share a name (a
release takes one file a name, and an attestation names its subjects by file name), or when there is no file at
all; 2 when nothing could be verified (no `gh`, or arguments that are not a repository, a workflow and a release
tag). The workflow creates the release in the step after this one, so a failure here releases nothing.

`--sums` names a file for the sha256 of every file, one line a file as `sha256sum` writes them (`<sha256>  <name>`).
It is written only when every file verified; a file of that name left by an earlier run is removed before anything
is checked, so what the creating step publishes under the release's notes is this run's list or nothing; and a list
that cannot be written is exit 2 (the operator's ruling of 26 November: the published sha256 is one of the three
legs of the verification route, for every file).

The standard library only, and nothing of NEXUS but the two helpers every script calls.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._console import force_utf8_stdio                    # noqa: E402
from scripts._env import load_env                                # noqa: E402

REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
WORKFLOW = re.compile(r"^\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml$")
RELEASE_TAG = re.compile(r"^v[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9]+)?$")
ALL_ATTESTED, REFUSED, NOT_VERIFIED = 0, 1, 2


class NotVerified(Exception):
    """Nothing could be verified; the message says why."""


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def files_under(folder: Path) -> list:
    """Every regular file under the folder, by its path from it."""
    return sorted((p for p in folder.rglob("*") if p.is_file()), key=lambda p: p.relative_to(folder).as_posix())


def gh_check(repository: str, workflow: str, tag: str, program: str = "gh", timeout: float = 120.0):
    """`check(path) -> (attested, why not)`: GitHub's own verification of one file."""
    def check(path: Path) -> tuple:
        command = [program, "attestation", "verify", str(path), "--repo", repository,
                   "--signer-workflow", f"{repository}/{workflow}", "--source-ref", f"refs/tags/{tag}"]
        try:
            done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  stdin=subprocess.DEVNULL, timeout=timeout)
        except FileNotFoundError:
            raise NotVerified(f"{program} is not on PATH") from None
        except subprocess.TimeoutExpired:
            return False, f"{program} did not answer in {timeout:g} s"
        if done.returncode == 0:
            return True, ""
        last = ((done.stderr.strip() or done.stdout.strip()).splitlines() or ["no message"])[-1]
        return False, f"{program}'s exit {done.returncode}: {last[:200]}"
    return check


def verify(folder: Path, *, check, out=print, said_of: str = "", sums: Path = None) -> int:
    """Check every file under the folder; say each one's state through `out`; return the exit code. With `sums`,
    the sha256 of every file is written there when, and only when, every file verified."""
    if sums is not None:
        try:
            sums.unlink()                            # an earlier run's list is never read as this one's
        except FileNotFoundError:
            pass
        except OSError as e:
            raise NotVerified(f"the list of sha256 could not be written ({type(e).__name__})") from None
    files = files_under(folder) if folder.is_dir() else []
    if not files:
        out(f"release assets: REFUSED: there is no file under {folder.name or folder} to release")
        return REFUSED
    by_name: dict = {}
    for path in files:
        by_name.setdefault(path.name, []).append(path.relative_to(folder).as_posix())
    twice = {name: where for name, where in by_name.items() if len(where) > 1}
    missing, listed = [], []
    for path in files:
        try:
            attested, why = check(path)
        except NotVerified:
            raise
        except Exception as e:                       # a check of another kind: named by its class, never taken as yes
            attested, why = False, f"the check itself failed ({type(e).__name__})"
        digest = sha256_of(path)
        listed.append(f"{digest}  {path.name}\n")
        if attested is True:
            out(f"attested      {path.name}  sha256:{digest}")
        else:
            missing.append(path.name)
            out(f"NOT attested  {path.name}  sha256:{digest}  ({why or 'no reason given'})")
    for name, where in sorted(twice.items()):
        out(f"one name, {len(where)} files  {name}: {', '.join(where)}")
    if missing or twice:
        reasons = []
        if missing:
            reasons.append(f"{len(missing)} of {len(files)} not attested: {', '.join(missing)}")
        if twice:
            reasons.append(f"{len(twice)} name(s) carried by more than one file: {', '.join(sorted(twice))}")
        out("release assets: REFUSED: " + "; ".join(reasons) + ". Nothing is released")
        return REFUSED
    if sums is not None:
        try:
            sums.write_text("".join(sorted(listed, key=lambda line: line.split("  ", 1)[1])), encoding="utf-8",
                            newline="\n")
        except OSError as e:
            raise NotVerified(f"the list of sha256 could not be written ({type(e).__name__})") from None
    out(f"release assets: all {len(files)} attested{said_of}")
    return ALL_ATTESTED


def main(argv=None) -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    v = sub.add_parser("verify", help="verify every file under a folder; exit 0 only when each is attested")
    v.add_argument("--dir", required=True, help="the folder of files the release will carry")
    v.add_argument("--repository", required=True, help="OWNER/NAME, the repository whose workflow attested them")
    v.add_argument("--workflow", required=True, help="the workflow's path in it (.github/workflows/release.yml)")
    v.add_argument("--tag", required=True, help="the release's tag (v1.2.3)")
    v.add_argument("--gh", default="gh", help="the gh to run")
    v.add_argument("--timeout", type=float, default=120.0, help="seconds to wait for gh, per file")
    v.add_argument("--sums", help="write every file's sha256 here (`<sha256>  <name>`), only when all are attested")
    args = ap.parse_args(argv)
    for value, shape, what in ((args.repository, REPOSITORY, "a repository (OWNER/NAME)"),
                               (args.workflow, WORKFLOW, "a workflow's path (.github/workflows/NAME.yml)"),
                               (args.tag, RELEASE_TAG, "a release tag (v1.2.3)")):
        if not shape.match(value):
            print(f"release assets: NOT verified: {value[:80]!r} is not {what}")
            return NOT_VERIFIED
    said_of = f" by {args.repository}/{args.workflow} at refs/tags/{args.tag}"
    try:
        return verify(Path(args.dir), check=gh_check(args.repository, args.workflow, args.tag, args.gh, args.timeout),
                      said_of=said_of, sums=Path(args.sums) if args.sums else None)
    except NotVerified as e:
        print(f"release assets: NOT verified ({e}). Nothing is released")
        return NOT_VERIFIED


if __name__ == "__main__":
    sys.exit(main())
