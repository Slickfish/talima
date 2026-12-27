"""CM-6 — scripts/outside_check.py, which the operator runs once: run here against a stand-in, by the product's own code.

WHAT IS HELD
    K1  Asked for all three with yes, it says what each answered and keeps the answers, whole, in one file, and returns 0.
    K2  Without a yes nothing leaves, for each service by itself; with no terminal nothing leaves at all.
    K3  A service that fails is said, the others are asked all the same, and it returns 1.
    K4  The operator's own store is not opened, and the scratch store is gone when it ends.
WHAT IS NOT HELD
    That the real services answer: that is what the script is for, and it has not been run against them (run/specs/CM-6.md).
"""
from __future__ import annotations

import dataclasses
import json
import tempfile

import pytest

from scripts import outside_check
from tests.fixtures.cm6_outside import Outside, stand_in


@pytest.fixture()
def out(monkeypatch, tmp_path):
    from backend.kb import seeder
    with Outside() as made:
        stand_in(monkeypatch, made)
        real = seeder.default_registry.get
        monkeypatch.setattr(seeder.default_registry, "get", lambda name: dataclasses.replace(real(name), endpoint=made.url) if name == "conceptnet" else real(name))
        monkeypatch.setattr(outside_check, "load_env", lambda: None)
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "scratch"))
        (tmp_path / "scratch").mkdir()
        (tmp_path / "here").mkdir()
        monkeypatch.chdir(tmp_path / "here")
        yield made


def run(monkeypatch, tmp_path, *said) -> "tuple[int, dict]":
    answers = iter(said)

    def typed(_question):
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None
    monkeypatch.setattr("builtins.input", typed)
    code = outside_check.main([])
    (made,) = (tmp_path / "here").glob("outside-check-*.json")
    return code, json.loads(made.read_text(encoding="utf-8"))


def test_k1_all_three_are_asked_and_their_answers_kept(monkeypatch, tmp_path, out, capsys):
    code, made = run(monkeypatch, tmp_path, "yes", "yes", "yes", "Yes")
    said = capsys.readouterr().out
    assert code == 0 and [s for s, _a in out.asked] == ["search", "search", "words", "statements", "edges"]
    assert [(a["kind"], a["status"]) for a in made["answers"]] == [("engine_check", 400), ("web_search", 200), ("seed_wikidata", 200), ("seed_wikidata", 200), ("seed_conceptnet", 200)]
    assert json.loads(made["answers"][2]["body"])["search"][0]["id"] == "Q308" and made["answers"][2]["asked"]["search"] == "mercury"
    assert "Q308  Mercury: first planet from the Sun" in said and "refused: imperative_shape" in said and "Every service that was asked answered" in said


@pytest.mark.parametrize("said, asked", [(("no", "no", "no"), []), ((), []), (("yes", "no", "", "yes"), ["search", "edges"])])
def test_k2_without_a_yes_nothing_leaves(monkeypatch, tmp_path, out, said, asked):
    _code, made = run(monkeypatch, tmp_path, *said)
    assert [s for s, _a in out.asked] == asked and len(made["answers"]) == len(asked)
    assert all("q" not in a for s, a in out.asked if s == "search"), "looking whether it is there takes no word"


def test_k3_a_service_that_fails_is_said_and_the_others_are_asked(monkeypatch, tmp_path, out, capsys):
    out.engine = "as_shipped"
    out.say["words"] = (503, "text/html", "<h1>busy</h1>")
    code, made = run(monkeypatch, tmp_path, "yes", "yes", "yes")
    said = capsys.readouterr().out
    assert code == 1 and "refused_json" in said and "it failed: it answered HTTP 503" in said and "1 edge(s)" in said
    assert [a["status"] for a in made["answers"]] == [403, 503, 200] and "One or more gave nothing" in said


def test_k4_no_store_of_the_operators_is_opened_and_none_is_left(monkeypatch, tmp_path, out):
    run(monkeypatch, tmp_path, "yes", "yes", "yes", "yes")
    assert list((tmp_path / "scratch").iterdir()) == [] and [p.suffix for p in (tmp_path / "here").iterdir()] == [".json"]
