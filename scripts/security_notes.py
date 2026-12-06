#!/usr/bin/env python3
"""The "Security hardening" section of a release's notes, written from docs/SECURITY_MAPPING.md (W16 part 7g).

    python scripts/security_notes.py                  print the section
    python scripts/security_notes.py --check NOTES    exit 1 unless NOTES holds exactly this section (a diff is printed)
    python scripts/security_notes.py --write NOTES    put the section into NOTES, in place of the one it holds

One line a control, by strategy: the strategy, the control's name, its status and the lead sentence of its row.
Nothing of the section is written by hand. The release workflow runs this for the release's notes, so a release
carries the section its own mapping gives, and `tests/test_w16_security_mapping.py` holds the notes kept in this
repository to it.

A page this cannot read as the mapping (a strategy missing or out of order, a row with a status it does not know)
is exit 2, each fault by name, with nothing printed to standard output: a release does not go out with a section
made from a page that is not the mapping.

Standard library only, with the two helpers every script of this folder calls (`scripts/_console.py`,
`scripts/_env.py`: both standard library only): the release job runs it on a bare runner.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts._console import force_utf8_stdio                    # noqa: E402
from scripts._env import load_env                                # noqa: E402

MAPPING = REPO / "docs" / "SECURITY_MAPPING.md"

#: The eight strategies, by the short names the page gives them, in the page's order.
STRATEGIES = ("Application control", "Patch applications", "Office macros", "User application hardening",
              "Restrict administrative privileges", "Patch operating systems", "Multi-factor authentication",
              "Regular backups")
#: What the threat model lists beside them: one more section, read the same way.
OTHER = "The other declared limitations, each answered"
STATUSES = ("built", "declared")
#: The model the page maps to. The section names it, and the page must.
MODEL = "November 2023"
HEADING = "**Security hardening.**"
EXIT_DIFFERS, EXIT_UNREADABLE = 1, 2

_SENTENCE_END = re.compile(r"[.!?][\"')\]]*(?=\s+[A-Z`*(\[]|\s*$)")
#: A full stop that ends an abbreviation ends no sentence ("e.g. Caddy", "i.e. the proxy").
_ABBREVIATION = re.compile(r"(?:(?<![A-Za-z])[a-z](?:\.[a-z])+|\b(?:cf|vs|viz|approx|incl|etc|al))\.$", re.I)
#: A line of the section: a list item that opens with a bold `strategy: control`, as `render` writes each one (a line
#: edited by hand in it is still one); a hand-written list after the section is not.
_SECTION_LINE = re.compile(r"^- \*\*[^*]+: [^*]+\*\*")


class MappingError(ValueError):
    """The page is not the mapping: `problems` names each fault."""

    def __init__(self, problems: list):
        super().__init__("; ".join(problems))
        self.problems = problems


def _cells(line: str) -> list:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def tables(text: str) -> dict:
    """{heading: [rows of the section's first table, each its cells]} for every `## ` section, in the page's order;
    a section with no table maps to None. A heading given twice keeps a list of its tables under `heading` + NUL."""
    out, lines, n = {}, text.splitlines(), 0
    while n < len(lines):
        if not lines[n].startswith("## "):
            n += 1
            continue
        heading, end = lines[n][3:].strip(), n + 1
        while end < len(lines) and not lines[end].startswith("## "):
            end += 1
        body = lines[n + 1:end]
        at = next((i for i, line in enumerate(body) if line.lstrip().startswith("|")), None)
        if at is not None:
            after = next((i for i in range(at, len(body)) if not body[i].lstrip().startswith("|")), len(body))
            if any(line.lstrip().startswith("|") for line in body[after:]):
                out.setdefault("\0tables", []).append(heading)
        rows = None
        if at is not None and at + 1 < len(body) and set(body[at + 1].replace("|", "").strip()) <= set("-: "):
            rows = [_cells(body[at])]
            for line in body[at + 2:]:
                if not line.lstrip().startswith("|"):
                    break
                rows.append(_cells(line))
        key = heading if heading not in out else heading + "\0" + str(n)
        out[key] = rows
        n = end
    return out


def read(text: str) -> "tuple[list, list]":
    """([(section, [(control, status, what, tests)])], problems): the strategies in order, then OTHER."""
    found, problems, wanted = tables(text), [], STRATEGIES + (OTHER,)
    for heading in found.pop("\0tables", []):
        problems.append(f"the section {heading!r} holds a second table: one table a section, or its rows go unread")
    for key in found:
        if "\0" in key:
            problems.append(f"the section {key.split(chr(0))[0]!r} is given twice")
    present = [name for name in found if name in wanted]
    for name in wanted:
        if name not in found:
            problems.append(f"the page has no section {name!r}")
    if present != [name for name in wanted if name in found]:
        first = next(a for a, b in zip(present, [n for n in wanted if n in found]) if a != b)
        problems.append(f"the sections are out of order at {first!r}")
    out = []
    for name in wanted:
        rows = found.get(name)
        if name not in found:
            continue
        if not rows or len(rows) < 2:
            problems.append(f"the section {name!r} has no table with a row")
            continue
        header, body = rows[0], rows[1:]
        if len(header) != 4 or header[1] != "Status":
            problems.append(f"the table of {name!r} is not four columns with Status second: {header}")
            continue
        kept = []
        for cells in body:
            if len(cells) != 4:
                problems.append(f"{name}: the row {cells[0][:50]!r} has {len(cells)} cells, not 4")
                continue
            control, status, what, tests = cells
            if status not in STATUSES:
                problems.append(f"{name}: the row {control[:50]!r} has the status {status!r}, not one of {STATUSES}")
            if not control or not what or not tests:
                problems.append(f"{name}: the row {control[:50]!r} has an empty cell")
            kept.append((control, status, what, tests))
        out.append((name, kept))
    if MODEL not in text:
        problems.append(f"the page does not name the model it maps to ({MODEL})")
    return out, problems


def lead(cell: str) -> str:
    """The cell's first sentence, ending in a full stop: up to the first sentence end that a capital, a code mark or
    emphasis follows, or the whole cell when it is one sentence."""
    m = next((m for m in _SENTENCE_END.finditer(cell) if not _ABBREVIATION.search(cell[:m.end()])), None)
    text = (cell[:m.end()] if m else cell).strip()
    return text if re.search(r"[.!?][\"')\]]*$", text) else text + "."


def render(text: str) -> str:
    """The section, from the mapping's text. Raises MappingError when the page is not the mapping."""
    sections, problems = read(text)
    if problems:
        raise MappingError(problems)
    lines = [f"{HEADING} Written from `docs/SECURITY_MAPPING.md` by `scripts/security_notes.py`: one line a control, "
             f"by strategy of the Essential Eight (the ASD's maturity model of {MODEL}), then the limitations the "
             f"threat model lists beside them. NEXUS supports an adopter's controls. Software cannot be compliant "
             f"with the Essential Eight, and nothing here says NEXUS is.", ""]
    for name, rows in sections:
        label = "Other limitations" if name == OTHER else name
        for control, status, what, _tests in rows:
            lines.append(f"- **{label}: {control}** ({status}). {lead(what)}")
    return "\n".join(lines) + "\n"


def _span(lines: list) -> "tuple | None":
    """(first, past the last) line of the section: the line that opens with HEADING, its paragraph, and the list
    after it. None when no line opens with HEADING, or two do."""
    at = [n for n, line in enumerate(lines) if line.startswith(HEADING)]
    if len(at) != 1:
        return None
    end = at[0] + 1
    while end < len(lines) and lines[end].strip():                       # the opening paragraph
        end += 1
    while end < len(lines) and (not lines[end].strip() or _SECTION_LINE.match(lines[end])):
        end += 1                                                         # blank lines and the section's own lines
    while end > at[0] + 1 and not lines[end - 1].strip():
        end -= 1
    return at[0], end


def held_section(notes: str) -> "str | None":
    """The section a notes file holds, or None when it holds none or two."""
    lines = notes.splitlines()
    span = _span(lines)
    return None if span is None else "\n".join(lines[span[0]:span[1]]) + "\n"


def with_section(notes: str, section: str) -> "str | None":
    """The notes with their section replaced by `section`; None when they hold none."""
    lines = notes.splitlines()
    span = _span(lines)
    if span is None:
        return None
    return "\n".join(lines[:span[0]] + section.rstrip("\n").splitlines() + lines[span[1]:]) + "\n"


def _write(text: str) -> None:
    """Standard output as UTF-8 with LF ends, whatever the console's encoding: what is printed is a file's content
    (the release's notes), and a page may hold a character a console's code page does not."""
    sys.stdout.flush()
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.flush()


def main(argv: "list | None" = None) -> int:
    force_utf8_stdio()
    load_env()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mapping", type=Path, default=MAPPING, help="the mapping's page (default: docs/SECURITY_MAPPING.md)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", type=Path, metavar="NOTES", help="exit 1 unless NOTES holds exactly this section")
    group.add_argument("--write", type=Path, metavar="NOTES", help="put the section into NOTES")
    args = parser.parse_args(argv)
    try:
        section = render(args.mapping.read_text(encoding="utf-8"))
    except OSError as e:
        print(f"security_notes: {args.mapping} cannot be read ({type(e).__name__})", file=sys.stderr)
        return EXIT_UNREADABLE
    except MappingError as e:
        for problem in e.problems:
            print(f"security_notes: {problem}", file=sys.stderr)
        print(f"security_notes: {args.mapping} is not the mapping; nothing was written", file=sys.stderr)
        return EXIT_UNREADABLE
    target = args.check or args.write
    if target is None:
        _write(section)
        return 0
    try:
        notes = target.read_text(encoding="utf-8")
    except OSError as e:
        print(f"security_notes: {target} cannot be read ({type(e).__name__})", file=sys.stderr)
        return EXIT_UNREADABLE
    held = held_section(notes)
    if held is None:
        print(f"security_notes: {target} holds no one section that opens with {HEADING}", file=sys.stderr)
        return EXIT_UNREADABLE
    if args.check:
        if held == section:
            print(f"security_notes: {target} holds the mapping's section ({section.count(chr(10) + '- ')} lines)")
            return 0
        _write("".join(difflib.unified_diff(held.splitlines(keepends=True), section.splitlines(keepends=True),
                                            str(target), "the mapping's section")))
        print(f"security_notes: {target} does not hold the mapping's section; run --write", file=sys.stderr)
        return EXIT_DIFFERS
    target.write_text(with_section(notes, section), encoding="utf-8", newline="\n")
    print(f"security_notes: wrote the section into {target} ({section.count(chr(10) + '- ')} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
