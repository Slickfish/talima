#!/usr/bin/env python3
"""Is the image's base still what its tag names? (W16 part 6a; run/specs/W16.md E27; docs/DEPLOY.md)

    python scripts/check_base_image.py                  every Dockerfile this repository tracks
    python scripts/check_base_image.py --report-only    say the same, and exit 0 (the release's own use)
    python scripts/check_base_image.py --dockerfile PATH [--dockerfile PATH ...] [--timeout SECONDS]

`deploy/Dockerfile` names its base by tag and digest (`python:3.11-slim@sha256:...`), so a build takes one base
until a commit changes the digest. The tag moves on without it: each time the base is rebuilt for a security fix,
the tag names a newer image and the pin an older one. This asks the registry what each pinned tag is now and says,
for each base:

    current      the pinned digest is the tag's
    behind       the tag names another image: both digests, and the file and lines to change. Then build and
                 release: a rebuild of the image is a release
    unreadable   the registry did not say. That is never `current`

and a last line, `base image: current` or `base image: NOT current`. Exit 0 when every base is current, 1 when one
is behind, 2 when the registry could not be read and none is known to be behind, 3 when there is nothing to check
or a base is not pinned at all (the check stops: tests/test_w16_base_image.py holds every base pinned).
`--report-only` exits 0 for 1 and 2: the release says what its base was, and is not stopped by it.

The registry is asked through docker (`docker buildx imagetools inspect <name:tag> --format '{{json .Manifest}}'`),
which a GitHub runner and a Docker host both have; nothing is pulled. A digest is an index's where the tag names
one, so one pin serves every platform the base is built for.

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

DEFAULT_DOCKERFILES = ["deploy/Dockerfile"]
REFERENCE = re.compile(r"^(?P<name>[^@\s]+?):(?P<tag>[A-Za-z0-9_][A-Za-z0-9_.\-]{0,127})@(?P<digest>sha256:[0-9a-f]{64})$")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
CURRENT, BEHIND, UNREADABLE = "current", "behind", "unreadable"
EXIT_CURRENT, EXIT_BEHIND, EXIT_UNREADABLE, EXIT_NOTHING = 0, 1, 2, 3


@dataclass
class Pin:
    """One base, as a Dockerfile names it: `name:tag@digest`, and every line that does."""
    name: str
    tag: str
    digest: str
    lines: list = field(default_factory=list)


class Unreadable(Exception):
    """The registry did not say what a tag is now; the message says why and holds no path."""


def _images(text: str) -> list:
    """(line, image) for every image the Dockerfile builds on: each FROM's, each `--from=` of a COPY or ADD and
    each `from=` of a RUN mount, less the file's own stages (by name or number) and `scratch`."""
    lines = text.splitlines()
    escape = "\\"
    first = re.match(r"^#\s*escape\s*=\s*(\S)\s*$", lines[0], re.IGNORECASE) if lines else None
    if first:
        escape = first.group(1)
    joined, buffer, begun = [], [], 0
    for number, raw in enumerate(lines, 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not buffer:
            begun = number
        if stripped.endswith(escape):
            buffer.append(stripped[:-1])
            continue
        buffer.append(stripped)
        joined.append((begun, " ".join(buffer).split()))
        buffer = []
    if buffer:
        joined.append((begun, " ".join(buffer).split()))
    found, stages = [], []
    for number, words in joined:
        if not words:
            continue
        keyword, rest = words[0].upper(), words[1:]
        named = []
        if keyword == "FROM":
            plain = [w for w in rest if not w.startswith("--")]
            named.append(plain[0] if plain else "")
        elif keyword in ("COPY", "ADD"):
            named += [w.split("=", 1)[1] for w in rest if w.lower().startswith("--from=")]
        elif keyword == "RUN":
            for w in rest:
                if w.lower().startswith("--mount="):
                    named += [option.split("=", 1)[1] for option in w.split("=", 1)[1].split(",")
                              if option.lower().startswith("from=")]
        known = {s.lower() for s in stages} | {str(n) for n in range(len(stages))}
        for image in named:
            image = image.strip("\"'")
            if image.lower() != "scratch" and image.lower() not in known:
                found.append((number, image))
        if keyword == "FROM":
            plain = [w for w in rest if not w.startswith("--")]
            stages.append(plain[2] if len(plain) >= 3 and plain[1].upper() == "AS" else f"\x00{len(stages)}")
    return found


def pins(text: str) -> list:
    """Every base the Dockerfile names by tag and digest, each once, with its lines."""
    out: dict = {}
    for number, image in _images(text):
        match = REFERENCE.match(image)
        if match:
            key = (match["name"], match["tag"], match["digest"])
            out.setdefault(key, Pin(*key)).lines.append(number)
    return list(out.values())


def unpinned(text: str) -> list:
    """(line, image) for every base the Dockerfile does not name by tag and digest."""
    return [(number, image) for number, image in _images(text) if not REFERENCE.match(image)]


def docker_resolver(timeout: float):
    """`resolve(name, tag)`: the digest the registry gives for `name:tag` now, asked through docker."""
    def resolve(name: str, tag: str) -> str:
        command = ["docker", "buildx", "imagetools", "inspect", f"{name}:{tag}", "--format", "{{json .Manifest}}"]
        try:
            done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  stdin=subprocess.DEVNULL, timeout=timeout)
        except FileNotFoundError:
            raise Unreadable("docker is not on PATH") from None
        except subprocess.TimeoutExpired:
            raise Unreadable(f"docker did not answer in {timeout:g} s") from None
        if done.returncode != 0:
            last = (done.stderr.strip().splitlines() or ["no message"])[-1]
            raise Unreadable(f"docker's exit {done.returncode}: {last[:200]}")
        try:
            return json.loads(done.stdout)["digest"]
        except (ValueError, KeyError, TypeError):
            raise Unreadable("docker's answer was not a manifest") from None
    return resolve


def _shown(path) -> str:
    """A file as it is named in what is printed: from the repository's root where it lies under it."""
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def run(dockerfiles: list, *, resolve, out=print, report_only: bool = False) -> int:
    """Check every base of every file; say each one's state through `out`; return the exit code."""
    found, stopped = [], False
    for given in dockerfiles:
        path = _shown(given)
        try:
            text = Path(given).read_text(encoding="utf-8")
        except OSError as e:
            out(f"unreadable  {path}: the file could not be read ({type(e).__name__})")
            stopped = True
            continue
        for number, image in unpinned(text):
            out(f"not pinned  {image or '(nothing)'}  {path} line {number}: not named by tag and digest "
                "(name:tag@sha256:<64 hex>)")
            stopped = True
        found += [(path, pin) for pin in pins(text)]
    if stopped or not found:
        out("base image: NOT current (nothing was checked: "
            + ("a base is not pinned, or a file could not be read" if stopped else "no pinned base was found") + ")")
        return EXIT_NOTHING
    states = {CURRENT: 0, BEHIND: 0, UNREADABLE: 0}
    for path, pin in found:
        where = f"{path} lines {', '.join(str(n) for n in pin.lines)}"
        try:
            now = resolve(pin.name, pin.tag)
            if not isinstance(now, str) or not DIGEST.match(now):
                raise Unreadable("the registry's answer was not a sha256 digest")
        except Unreadable as e:
            states[UNREADABLE] += 1
            out(f"{UNREADABLE}  {pin.name}:{pin.tag}  the registry did not say what the tag is now ({e})")
            continue
        except Exception as e:                       # a resolver of another kind: named by its class, never a path
            states[UNREADABLE] += 1
            number = getattr(e, "errno", None)
            out(f"{UNREADABLE}  {pin.name}:{pin.tag}  the registry did not say what the tag is now "
                f"({type(e).__name__}{'' if number is None else f' {number}'})")
            continue
        if now == pin.digest:
            states[CURRENT] += 1
            out(f"{CURRENT}  {pin.name}:{pin.tag}  {pin.digest}  ({where})")
        else:
            states[BEHIND] += 1
            out(f"{BEHIND}  {pin.name}:{pin.tag}  pinned {pin.digest}, the tag is now {now}: change the digest in "
                f"{where}, then build and release")
    if states[BEHIND] or states[UNREADABLE]:
        out(f"base image: NOT current ({states[BEHIND]} behind, {states[UNREADABLE]} unreadable, "
            f"{states[CURRENT]} current)")
        if report_only:
            return EXIT_CURRENT
        return EXIT_BEHIND if states[BEHIND] else EXIT_UNREADABLE
    out(f"base image: current ({states[CURRENT]} pinned base(s), each the digest its tag names now)")
    return EXIT_CURRENT


def main(argv=None) -> int:
    force_utf8_stdio()
    load_env()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dockerfile", action="append", help="a Dockerfile to check (default: every tracked one)")
    ap.add_argument("--report-only", action="store_true",
                    help="say what was found and exit 0 unless there was nothing to check")
    ap.add_argument("--timeout", type=float, default=60.0, help="seconds to wait for the registry, per base")
    args = ap.parse_args(argv)
    files = args.dockerfile or [str(ROOT / name) for name in DEFAULT_DOCKERFILES]
    return run(files, resolve=docker_resolver(args.timeout), report_only=args.report_only)


if __name__ == "__main__":
    sys.exit(main())
