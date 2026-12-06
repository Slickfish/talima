"""W16 part 6f (BACKLOG W16-B2; run/specs/W16.md E31): Playwright and its Chromium in every job of `ci.yml` that
runs the suite.

S1 (tests/test_w16_s1_console_renders.py) drives a real Chromium through the console and fails where there is
none: a sentinel never skips. `ci.yml`'s suite jobs installed `requirements.txt` alone, so a dispatched run would
have failed S1 on every system. Playwright is no dependency of NEXUS and `requirements.txt` does not name it (S8
holds that file to its base), so the workflow installs it itself, at one exact version.

WHAT IS HELD
    F1  Every job of `ci.yml` that runs pytest (the population is derived: the unsharded suite, the windows shards,
        the windows venv shards and the Postgres suite today) has one step that installs `playwright==<PIN>` and
        then that version's Chromium (`-m playwright install --with-deps chromium`), both by the interpreter the
        job runs pytest with, before its first pytest command; and no job installs Playwright any other way.
        PIN is the version this repository's S1 has been run against here (1.63.0: run/specs/W16.md E8, E31).
        No test compares it with the machine's own Playwright: a guard's population is the repository's, and
        the operator's environment holds the version the operator installed.
    Witnesses: a job that runs no suite and installs one of its own; a suite job with no such step; the step
        after the suite; Playwright with no version, and at a lower
        bound; Chromium not installed; another version in one job; the install made by another interpreter than
        the suite's (the venv job's `python` in place of the venv's own); every browser installed in place of
        Chromium alone.
WHAT IS NOT HELD
    That the step works on a runner: no workflow has run since Amendment 7, and the first dispatch is where it is
    seen. Playwright's own dependencies, which float under its pin. The operator's own virtual environment, which
    the gate uses and which already holds a Playwright (the gate of 4 December passed S1).
"""
from __future__ import annotations

import copy
import shlex

import pytest

from tests.test_w3_ci import INTERPRETER_WORD, PYTEST_WORD, runs_pytest, step_text, steps, workflow

PIN = "1.63.0"
BROWSER = ["-m", "playwright", "install", "--with-deps", "chromium"]


def words_of(step: dict) -> list:
    """The shell words of each line of a step's commands; a line that is no shell command line is left out."""
    lines = []
    for line in step_text(step).splitlines():
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            continue
        if words:
            lines.append(words)
    return lines


def pytest_calls(job: dict) -> list:
    """(step position, the interpreter word) for every line of the job that starts pytest through `-m`."""
    found = []
    for position, step in enumerate(steps(job)):
        for words in words_of(step):
            if INTERPRETER_WORD.match(words[0]) and words[1:3] == ["-m", "pytest"]:
                found.append((position, words[0]))
            elif PYTEST_WORD.match(words[0]):
                found.append((position, words[0]))
    return found


def playwright_problems(name: str, job: dict) -> list:
    problems = []
    calls = pytest_calls(job)
    if not calls:
        return [f"{name}: runs no pytest that is read here"]
    interpreters = {interpreter for _position, interpreter in calls}
    if len(interpreters) != 1:
        return [f"{name}: runs pytest by {sorted(interpreters)}: not one interpreter"]
    (python,) = interpreters
    first = min(position for position, _ in calls)
    installs = []                                        # (step position, the words after the interpreter)
    for position, step in enumerate(steps(job)):
        for words in words_of(step):
            mentions = any("playwright" in word.lower() for word in words)
            if mentions and (words[1:4] == ["-m", "pip", "install"] or words[1:3] == ["-m", "playwright"]
                             or words[0].lower().rsplit("/", 1)[-1].startswith(("pip", "playwright"))):
                installs.append((position, words))
    wanted = [[python, "-m", "pip", "install", f"playwright=={PIN}"], [python, *BROWSER]]
    if [words for _position, words in installs] != wanted:
        problems.append(f"{name}: Playwright is installed by {[' '.join(w) for _p, w in installs]}, not by "
                        f"{[' '.join(w) for w in wanted]}")
    elif len({position for position, _ in installs}) != 1:
        problems.append(f"{name}: Playwright and its Chromium are installed in two steps, not one")
    elif installs[0][0] >= first:
        problems.append(f"{name}: Playwright is installed in step {installs[0][0] + 1}, and pytest first runs in "
                        f"step {first + 1}")
    return problems


def suite_jobs(ci: dict) -> dict:
    return {name: job for name, job in (ci.get("jobs") or {}).items() if runs_pytest(job)}


def f1_problems(ci: dict) -> list:
    """Every suite job's problems, and every job that runs no suite and names Playwright all the same."""
    jobs = suite_jobs(ci)
    problems = [p for name, job in sorted(jobs.items()) for p in playwright_problems(name, job)]
    problems += [f"{name}: runs no suite, and a step of it names Playwright" for name, job in sorted(ci["jobs"].items())
                 if name not in jobs and any("playwright" in step_text(step).lower() for step in steps(job))]
    return problems


def test_f1_every_job_that_runs_the_suite_installs_the_pinned_playwright_and_its_chromium_first():
    ci = workflow("ci.yml")
    jobs = suite_jobs(ci)
    print(f"\nF1 population: {len(jobs)} job(s) of ci.yml run pytest: {sorted(jobs)}; the pin is playwright=={PIN}")
    assert set(jobs) >= {"suite", "suite-windows", "suite-windows-venv", "suite-postgres"}, sorted(jobs)
    problems = f1_problems(ci)
    assert problems == [], "\n".join(problems)


def test_f1_witness_a_job_that_runs_no_suite_and_installs_a_browser_of_its_own_is_named():
    ci = copy.deepcopy(workflow("ci.yml"))
    assert f1_problems(ci) == [], "non-vacuity: the tracked workflow holds"
    stray = next(name for name, job in ci["jobs"].items() if not runs_pytest(job) and steps(job))
    ci["jobs"][stray]["steps"].append({"name": "planted", "run": "python -m pip install playwright\n"})
    problems = f1_problems(ci)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert f"{stray}: runs no suite" in str(refused.value), problems


def _install_step(job: dict) -> dict:
    return next(step for step in steps(job) if "playwright==" in step_text(step))


def _replace(job: dict, old: str, new: str) -> None:
    step = _install_step(job)
    assert old in step["run"], (old, step["run"])
    step["run"] = step["run"].replace(old, new)


def _after_the_suite(job: dict) -> None:
    step = _install_step(job)
    job["steps"].remove(step)
    job["steps"].append(step)


def _in_two_steps(job: dict) -> None:
    step = _install_step(job)
    first, second = step["run"].splitlines()[:2]
    step["run"] = first + "\n"
    job["steps"].insert(job["steps"].index(step) + 1, {"name": "Chromium", "run": second + "\n"})


F1_PLANTS = [
    ("no such step", "suite-postgres", lambda job: job["steps"].remove(_install_step(job)), "is installed by []"),
    ("the step after the suite", "suite", _after_the_suite, "pytest first runs in step"),
    ("Playwright with no version", "suite", lambda job: _replace(job, f"playwright=={PIN}", "playwright"),
     "is installed by"),
    ("Playwright at a lower bound", "suite-windows", lambda job: _replace(job, f"playwright=={PIN}", f"'playwright>={PIN}'"),
     "is installed by"),
    ("another version in one job", "suite-postgres", lambda job: _replace(job, f"playwright=={PIN}", "playwright==1.65.3"),
     "playwright==1.65.3"),
    ("Chromium not installed", "suite", lambda job: _replace(job, "python -m playwright install --with-deps chromium\n", ""),
     "is installed by"),
    ("every browser in place of Chromium alone", "suite",
     lambda job: _replace(job, "install --with-deps chromium", "install --with-deps"), "is installed by"),
    ("installed by another interpreter than the suite's", "suite-windows-venv",
     lambda job: _replace(job, f".venv/Scripts/python.exe -m pip install playwright=={PIN}",
                          f"python -m pip install playwright=={PIN}"), "is installed by"),
    ("the browser fetched by the command and not the suite's interpreter", "suite",
     lambda job: _replace(job, "python -m playwright install", "playwright install"), "is installed by"),
    ("installed in two steps", "suite", _in_two_steps, "in two steps"),
]


@pytest.mark.parametrize("what, job_name, plant, named", F1_PLANTS, ids=[p[0].replace(" ", "-") for p in F1_PLANTS])
def test_f1_witness_a_suite_job_that_would_not_have_the_pinned_browser_is_named(what, job_name, plant, named):
    ci = copy.deepcopy(workflow("ci.yml"))
    job = ci["jobs"][job_name]
    assert playwright_problems(job_name, job) == [], "non-vacuity: the tracked job holds"
    plant(job)
    problems = playwright_problems(job_name, job)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert named in str(refused.value), (what, problems)
