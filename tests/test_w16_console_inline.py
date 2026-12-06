"""W16 part 3c: the console's pages hold nothing the policy refuses, in their markup or in markup their scripts write.

WHAT IS HELD
    C1   Every page of `tracked_frontends()`, read whole as text: no `on<event>=` attribute and no `style=` attribute,
         in its markup or in the strings and template literals its scripts build markup from; no
         `setAttribute('style' | 'on…')`; no `javascript:` URL; no `eval(`, `new Function(` or a string handed to
         `setTimeout` or `setInterval`. The page policy (`backend/security_headers.py`) refuses each, and S1 sees
         only what a page does at load: a style attribute a script writes when an event comes (a search card, a
         list rendered later) is refused only then, which S1 never triggers. The population is printed; zero fails.
    Witnesses: each form planted into the console's own page, which is named; the page as it is passes.
WHAT IS NOT HELD
    Markup assembled from pieces no single string holds (`'sty' + 'le='`). A handler bound by property
    (`el.onclick = f`) or a style set through CSSOM (`el.style.width = …`): the policy allows both, and the console
    uses both.
"""
from __future__ import annotations

import re

import pytest

from tests._tracked import REPO, tracked_frontends

REFUSED = {
    "an inline event handler": re.compile(r"\son[a-z]+\s*=\s*[\"'\\]"),
    "a style attribute": re.compile(r"\sstyle\s*=\s*[\"'\\]"),
    "an attribute set by setAttribute": re.compile(r"setAttribute\(\s*[\"'](?:style|on[a-z]+)[\"']"),
    "a javascript: URL": re.compile(r"javascript:", re.I),
    "eval": re.compile(r"(?<!\w)eval\s*\("),
    "new Function": re.compile(r"\bnew\s+Function\s*\("),
    "a string timer": re.compile(r"\bset(?:Timeout|Interval)\s*\(\s*[\"'`]"),
}


def refused_in(text: str) -> list:
    """[(what, line number, the line)] for every form the policy refuses."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        for what, pattern in REFUSED.items():
            if pattern.search(line):
                found.append((what, n, line.strip()[:100]))
    return found


def pages() -> dict:
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked_frontends()}


def page_failures(read: dict) -> dict:
    """{path: what it holds that the policy refuses}; a population of zero fails."""
    print(f"\nC1 population: {len(read)} page(s): {sorted(read)}")
    if not read:
        return {"(the population)": ["a population of zero fails"]}
    return {path: refused_in(text) for path, text in read.items() if refused_in(text)}


def test_c1_no_page_holds_what_the_policy_refuses():
    assert page_failures(pages()) == {}


def test_c1_witness_a_population_of_zero_and_two_forms_on_one_line():
    assert page_failures({}) == {"(the population)": ["a population of zero fails"]}
    found = refused_in('<div style="color:red" onclick="go()">x</div>')
    assert [what for what, _n, _line in found] == ["an inline event handler", "a style attribute"], found


CONSOLE = "frontend/nexus_ui.html"
PLANTS = [
    ("an inline event handler", '<button onclick="go()">x</button>'),
    ("an inline event handler", "card.innerHTML = `<b onmouseover='x()'>${n}</b>`;"),
    ("a style attribute", '<div style="color:red">x</div>'),
    ("a style attribute", "list.innerHTML = `<span style=\"width:${w}%\"></span>`;"),
    ("an attribute set by setAttribute", "node.setAttribute('style', 'color:red');"),
    ("an attribute set by setAttribute", 'node.setAttribute("onclick", "go()");'),
    ("a javascript: URL", '<a href="JavaScript:void(0)">x</a>'),
    ("eval", "const v = eval(text);"),
    ("eval", "const w = window.eval(text);"),
    ("new Function", "const f = new Function('return 1');"),
    ("a string timer", 'setTimeout("go()", 10);'),
    ("a string timer", "setInterval(`tick()`, 100);"),
]


@pytest.mark.parametrize("what, plant", PLANTS, ids=[f"{w}-{i}" for i, (w, _p) in enumerate(PLANTS)])
def test_c1_witness_each_form_planted_into_the_console_is_named(what, plant):
    text = pages()[CONSOLE]
    planted = text.replace("</body>", f"\n{plant}\n</body>", 1)
    assert planted != text
    found = refused_in(planted)
    assert [f for f, _n, _line in found] == [what], found


def test_c1_witness_what_the_policy_allows_is_not_named():
    allowed = ["btn.addEventListener('click', () => go());", "node.style.width = pct + '%';",
               "host.style.cssText = 'position:fixed';", "el.onclick = handler;", "setTimeout(() => go(), 10);",
               "const evaluation = evaluate(text);", '<div class="tone-warn" data-width="40"></div>']
    assert refused_in("\n".join(allowed)) == []
    assert refused_in(pages()[CONSOLE]) == []
