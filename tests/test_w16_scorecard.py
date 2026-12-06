"""W16 part 6e (run/specs/W16.md E26, E30; W16's answer to "not independently reviewed"): an OpenSSF Scorecard run
for the public repository; and every action that is not one of the four long-held first-party ones is named by
its commit.

Scorecard reads a repository's own practices (pinned dependencies, token permissions, branch protection, signed
releases and others) and publishes a score anyone can read. It publishes only for a public repository's default
branch, and only from a workflow of the shape its own page lists (`ossf/scorecard-action` v2.6.0, "Workflow
Restrictions", read 4 December): no environment or defaults on the workflow, no write permission on it, and in the
job no environment, no container, no service, a GitHub-hosted Ubuntu runner, and steps that are approved actions
and nothing else. Amendment 7 allows a workflow one trigger, a hand; Scorecard's page supports `push` and
`schedule` and calls `workflow_dispatch` experimental. So this workflow is started by hand, says so, and is skipped
anywhere its results could not be published.

WHAT IS HELD
    Q1  `scorecard.yml` is the shape Scorecard publishes from: started by hand alone (C18 holds that of every
        workflow); `permissions: {}` and no environment or defaults on the workflow; one job, on ubuntu-24.04,
        bounded, with no environment, defaults, container or service, the two permissions its page gives it
        (`security-events` and `id-token`, write) and the condition that it is a public repository's default
        branch; every step an action of Scorecard's approved list, no command; the analysis publishing its
        results as SARIF; the checkout keeping no credentials.
    Q2  Over every tracked workflow: a step's action is one of the four first-party ones this repository has
        used since W3 (`actions/checkout`, `setup-python`, `upload-artifact`, `download-artifact`), at a tag or
        a commit, or it is named by a full commit (40 hexadecimal characters). The population is printed.
    Witnesses. Q1: a command in the job; an action off the approved list; a write permission on the workflow; an
        environment on the workflow and on the job; a container; a self-hosted runner; a third permission; the
        condition dropped, and narrowed to the branch alone; results not published; credentials kept. Q2: an
        action at a tag, at a branch, at a short commit, a container image as a step, and a workflow called from
        elsewhere at a tag.
WHAT IS NOT HELD
    That Scorecard's API accepts a run started by hand (its page calls the trigger experimental), or what score it
    gives: neither can be seen from here. That a commit is the one its tag named when it was read (4 December,
    by `git ls-remote`): a commit does not move, and the tag beside it in a comment is a note. The four
    first-party actions by commit: recorded, not built (BACKLOG).
"""
from __future__ import annotations

import copy
import re

import pytest
import yaml

from tests._tracked import REPO, tracked

WORKFLOW = REPO / ".github" / "workflows" / "scorecard.yml"
APPROVED = {"actions/checkout", "actions/upload-artifact", "github/codeql-action/upload-sarif",
            "ossf/scorecard-action", "step-security/harden-runner"}             # Scorecard's own list (E26)
PUBLIC_DEFAULT_BRANCH = ("${{ github.event.repository.private == false && "
                         "github.event.repository.default_branch == github.ref_name }}")
BY_TAG_SINCE_W3 = ("actions/checkout@", "actions/setup-python@", "actions/upload-artifact@",
                   "actions/download-artifact@")
COMMIT = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")


def load() -> dict:
    assert WORKFLOW.is_file(), f"{WORKFLOW} is missing"
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def scorecard_problems(wf: dict) -> list:
    problems = []
    on = wf.get("on") or wf.get(True)
    events = [on] if isinstance(on, str) else sorted(on or [], key=str)
    if events != ["workflow_dispatch"]:
        problems.append(f"its triggers are {events}, not a hand alone (Amendment 7)")
    if wf.get("permissions") != {}:
        problems.append(f"the workflow's permissions are {wf.get('permissions')!r}, not none of its own")
    for key in ("env", "defaults"):
        if key in wf:
            problems.append(f"the workflow has {key} of its own, which Scorecard does not publish from")
    jobs = wf.get("jobs") or {}
    if len(jobs) != 1:
        return problems + [f"it has {len(jobs)} jobs, not one"]
    (job,) = jobs.values()
    for key in ("env", "defaults", "container", "services", "continue-on-error"):
        if key in job:
            problems.append(f"the job has {key}, which Scorecard does not publish from")
    if job.get("runs-on") != "ubuntu-24.04":
        problems.append(f"the job runs on {job.get('runs-on')!r}, not a GitHub-hosted Ubuntu runner by name")
    bound = job.get("timeout-minutes")
    if not isinstance(bound, int) or isinstance(bound, bool) or not 0 < bound <= 30:
        problems.append(f"the job's bound is {bound!r}")
    if job.get("permissions") != {"security-events": "write", "id-token": "write"}:
        problems.append(f"the job's permissions are {job.get('permissions')}, not the two Scorecard's page gives it")
    if job.get("if") != PUBLIC_DEFAULT_BRANCH:
        problems.append(f"the job runs when {job.get('if')!r}, not for a public repository's default branch alone")
    steps = job.get("steps") or []
    for step in steps:
        if "run" in step or "uses" not in step:
            problems.append(f"the step {step.get('name')!r} is a command: Scorecard publishes from approved actions only")
        elif str(step["uses"]).split("@")[0] not in APPROVED:
            problems.append(f"the step {step.get('name')!r} uses {step['uses']}, which is not on Scorecard's list")
        if "env" in step or "continue-on-error" in step:
            problems.append(f"the step {step.get('name')!r} carries an environment or may fail and go on")
    by_action = {str(s.get("uses", "")).split("@")[0]: s for s in steps}
    analysis = (by_action.get("ossf/scorecard-action") or {}).get("with") or {}
    if analysis.get("publish_results") is not True or analysis.get("results_format") != "sarif" \
            or not analysis.get("results_file"):
        problems.append(f"the analysis is given {analysis}: its results are not published as SARIF")
    if ((by_action.get("actions/checkout") or {}).get("with") or {}).get("persist-credentials") is not False:
        problems.append("the checkout keeps the token in the folder the analysis reads")
    sarif = ((by_action.get("github/codeql-action/upload-sarif") or {}).get("with") or {}).get("sarif_file")
    if sarif != analysis.get("results_file"):
        problems.append(f"what is uploaded to code scanning is {sarif!r}, not the analysis's own file")
    return problems


def test_q1_the_scorecard_workflow_is_the_shape_scorecard_publishes_from():
    assert scorecard_problems(load()) == []


def _job(wf: dict) -> dict:
    return next(iter(wf["jobs"].values()))


Q1_PLANTS = [
    ("a command in the job", lambda wf: _job(wf)["steps"].insert(1, {"name": "x", "run": "echo ok"}), "is a command"),
    ("an action off the approved list",
     lambda wf: _job(wf)["steps"].insert(1, {"name": "x", "uses": "actions/setup-python@" + "a" * 40}), "not on Scorecard's list"),
    ("a write permission on the workflow", lambda wf: wf.update(permissions={"contents": "write"}), "not none of its own"),
    ("every permission to read, on the workflow", lambda wf: wf.update(permissions="read-all"), "not none of its own"),
    ("an environment on the workflow", lambda wf: wf.update(env={"X": "1"}), "the workflow has env"),
    ("defaults on the workflow", lambda wf: wf.update(defaults={"run": {"shell": "bash"}}), "the workflow has defaults"),
    ("an environment on the job", lambda wf: _job(wf).update(env={"X": "1"}), "the job has env"),
    ("a container", lambda wf: _job(wf).update(container="ubuntu:24.04"), "the job has container"),
    ("a service", lambda wf: _job(wf).update(services={"db": {"image": "postgres:16"}}), "the job has services"),
    ("a self-hosted runner", lambda wf: _job(wf).update({"runs-on": "self-hosted"}), "runs on"),
    ("a third permission", lambda wf: _job(wf)["permissions"].update({"contents": "write"}), "the job's permissions are"),
    ("the condition dropped", lambda wf: _job(wf).pop("if"), "not for a public repository's default branch"),
    ("the condition narrowed to the branch alone", lambda wf: _job(wf).update(
        {"if": "${{ github.event.repository.default_branch == github.ref_name }}"}),
     "not for a public repository's default branch"),
    ("results kept and not published", lambda wf: _job(wf)["steps"][1]["with"].update(publish_results=False),
     "not published as SARIF"),
    ("credentials kept by the checkout", lambda wf: _job(wf)["steps"][0]["with"].pop("persist-credentials"),
     "keeps the token"),
    ("another file sent to code scanning", lambda wf: _job(wf)["steps"][-1]["with"].update(sarif_file="other.sarif"),
     "not the analysis's own file"),
    ("a clock", lambda wf: wf.update({True: {"workflow_dispatch": None, "schedule": [{"cron": "15 14 * * 0"}]}}),
     "not a hand alone"),
    ("no bound", lambda wf: _job(wf).pop("timeout-minutes"), "bound"),
]


@pytest.mark.parametrize("what, plant, named", Q1_PLANTS, ids=[p[0].replace(" ", "-") for p in Q1_PLANTS])
def test_q1_witness_a_workflow_scorecard_would_not_publish_from_is_named(what, plant, named):
    wf = copy.deepcopy(load())
    assert scorecard_problems(wf) == [], "non-vacuity: the tracked workflow holds"
    plant(wf)
    problems = scorecard_problems(wf)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert named in str(refused.value), (what, problems)


# ---------------------------------------------------------------- Q2: actions named by their commit

def action_problems(name: str, wf: dict) -> tuple:
    """(problems, how many actions were read) for one workflow: every `uses`, of a step or of a job."""
    problems, read = [], 0
    for job_name, job in (wf.get("jobs") or {}).items():
        used = [("the job itself", job["uses"])] if "uses" in job else []
        used += [(f"the step {s.get('name') or n!r}", s["uses"]) for n, s in enumerate(job.get("steps") or [], 1)
                 if "uses" in s]
        for where, action in used:
            read += 1
            action = str(action)
            if action.startswith(BY_TAG_SINCE_W3) or COMMIT.match(action):
                continue
            problems.append(f"{name}: {job_name}: {where} uses {action}, which is not named by a full commit")
    return problems, read


def test_q2_every_action_but_the_four_first_party_ones_is_named_by_its_commit():
    problems, read, by_commit = [], 0, []
    files = tracked(".github/workflows/*.yml", ".github/workflows/*.yaml")
    for path in files:
        wf = yaml.safe_load(path.read_text(encoding="utf-8"))
        found, n = action_problems(path.name, wf)
        problems += found
        read += n
        by_commit += [str(s["uses"]) for job in (wf.get("jobs") or {}).values() for s in job.get("steps") or []
                      if "uses" in s and COMMIT.match(str(s["uses"]))]
    print(f"\nQ2 population: {read} action(s) in {len(files)} workflow(s); {len(by_commit)} named by a commit: "
          f"{sorted(set(by_commit))}")
    assert read >= 20 and len(set(by_commit)) >= 4, "a population of zero fails"
    assert problems == [], "\n".join(problems)


Q2_PLANTS = [
    ("an action at a tag", {"uses": "docker/login-action@v3"}, "docker/login-action@v3"),
    ("an action at a branch", {"uses": "someone/tool@main"}, "someone/tool@main"),
    ("an action at a short commit", {"uses": "sigstore/cosign-installer@881c63b"}, "cosign-installer@881c63b"),
    ("a first-party action that is not one of the four, at a tag", {"uses": "actions/attest@v4"}, "actions/attest@v4"),
    ("a container image as a step", {"uses": "docker://alpine:3.22"}, "docker://alpine:3.22"),
    ("an action in this repository's own folder", {"uses": "./.github/actions/local"}, "./.github/actions/local"),
    ("a commit with a letter that is not hexadecimal", {"uses": "someone/tool@" + "g" * 40}, "someone/tool@"),
]


@pytest.mark.parametrize("what, step, named", Q2_PLANTS, ids=[p[0].replace(" ", "-") for p in Q2_PLANTS])
def test_q2_witness_an_action_not_named_by_its_commit_is_named(what, step, named):
    wf = {"jobs": {"a": {"steps": [{"uses": "actions/checkout@v4"}, {"name": "planted", **step}]}}}
    problems, read = action_problems("planted.yml", wf)
    assert read == 2
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert named in str(refused.value), (what, problems)


def test_q2_witness_a_workflow_called_from_elsewhere_at_a_tag_is_named_and_the_held_forms_pass():
    called = {"jobs": {"mirror": {"uses": "someone/workflows/.github/workflows/push.yml@v1"}}}
    problems, read = action_problems("planted.yml", called)
    assert read == 1 and len(problems) == 1 and "the job itself" in problems[0], problems
    good = {"jobs": {"a": {"steps": [{"uses": "actions/checkout@v4"}, {"uses": "actions/setup-python@v5"},
                                     {"uses": "actions/upload-artifact@" + "c" * 40},
                                     {"uses": "ossf/scorecard-action@" + "2" * 40}]}}}
    assert action_problems("planted.yml", good) == ([], 4)
