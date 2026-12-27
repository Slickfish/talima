"""What an earlier release did by default, where a later one does otherwise.

A default that changes moves every test that leaned on it without saying so. Each such test says so now, one by one:

    @pytest.mark.memory_as_of("1.4.0")

on a test that holds an earlier release's bytes, or whose store is all answers of the model's own and whose subject is another
(`pytestmark` where the module's own fixtures need it). conftest sets the rollbacks for it, and takes them away after. Every test
that carries no such mark runs at the defaults that ship, and what they do is tests/test_cm2_default.py's.
"""
from __future__ import annotations

import os
from contextlib import contextmanager

import pytest

MARK = "memory_as_of"
AS_OF = {
    # CM-2: a claim of the model's own answer was shown as any other, an association worth 0.00 was given a place, and the
    # words of questions asked before stood outside the share that associations have. CM-6: a search's results went to the
    # model as they came, no line said where it was from, and a source that no policy names could be stored.
    "1.4.0": {"NEXUS_SELF_EXTRACTION_RENDER": "claim", "NEXUS_ASSOCIATIONS_AT_ZERO": "show", "NEXUS_ASKED_WORDS": "uncapped",
              "NEXUS_REFERENCE_GATEWAY": "off"},
}


def rollbacks(release: str) -> dict:
    if release not in AS_OF:
        raise ValueError(f"{MARK}({release!r}): no such release is told of here; there is {', '.join(AS_OF)}")
    return dict(AS_OF[release])


@contextmanager
def held(release: str):
    """The settings that give that release's memory back, for as long as the block lasts."""
    settings = rollbacks(release)
    before = {name: os.environ.get(name) for name in settings}
    os.environ.update(settings)
    try:
        yield settings
    finally:
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def made_before_it(request) -> list:
    """The fixtures of a wider scope that a test's own file, or one it takes them from, gives a test whose module carries no mark."""
    if named_by(request.node.getparent(pytest.Module)) is not None:
        return []
    known = request.node._fixtureinfo.name2fixturedefs
    return sorted(name for name in request.fixturenames if name in known and known[name][-1].scope in ("module", "package", "class")
                  and not known[name][-1].func.__module__.endswith("conftest"))


def named_by(node) -> "str | None":
    """The release a test, or a module, says it is as of."""
    mark = node.get_closest_marker(MARK)
    if mark is None:
        return None
    if len(mark.args) != 1 or mark.kwargs:
        raise ValueError(f"{MARK} takes one release, as in {MARK}(\"1.4.0\")")
    return mark.args[0]
