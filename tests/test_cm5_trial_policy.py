"""CM-5 (run/specs/CM-5.md): a trial policy is named as one, told when it is left in force, and put back with a confirm.

WHAT IS HELD
    T1  `/cortex/stats.policy` and `/governance/envelope` name the policy in force and say that a trial's name is one; the
        compiled default and an ordinary policy are none.
    T2  The acceptance script, run against a served fixture store, installs its trial, moves a claim from outside, says at its
        end that the trial is in force, what it permits and what was there before, and puts that back when told `yes`: the
        earlier policy's content under a new name, and both acts sealed.
    T3  Told anything else, or with no terminal, it leaves the trial as it is and names the command; stopped half way, it says
        the same, and also where the instance answers nothing by then. A name given by hand is a trial's too. A policy that somebody
        installed while the question waited is not replaced.
    T4  `--put-back`, for a trial an earlier run left: the last policy that was no trial's, over several trials; where the policy
        in force is no trial's, nothing is done.
    T5  `scripts/unfreeze_decision.py` names the policy in force, what it permits and what it moved, up and down, from the store.
WHAT IS NOT HELD
    That an ordinary policy named `acceptance-…` by a person is none: the name is the rule.
"""
from __future__ import annotations

import re
import shutil
import sys
from contextlib import contextmanager

import pytest

from tests import _proc
from tests._tracked import REPO
from tests.fixtures import cl_rig

SCRIPT = REPO / "scripts" / "acceptance_governed_adaptation.py"
TOKEN = "cm5-trial-token"
BOARD = {"version": "board-2026-01", "max_delta": 0.02, "movable_classes": ["external"], "frozen_belief_ids": [3],
         "cumulative_max": 0.1, "reason": "what the board approved", "actor_id": "board", "confirmed": True}
QUESTION, ANSWER = "what does creatine increase?", "Creatine increases strength."


class Stub(cl_rig.Stub):
    """Answers every question with the outside claim's words, so that it is cited."""

    async def stream_chat(self, model, messages, num_ctx):
        self.calls += 1
        yield ANSWER if self.calls % 2 else "[]"


class Trial:
    """A fixture store served over HTTP, and the script run against it."""

    def __init__(self, tmp_path, monkeypatch, stub=None):
        from fastapi.testclient import TestClient

        from backend.server import create_app, create_services
        from tests.test_w16_s1_console_renders import Served
        monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
        monkeypatch.setenv("NEXUS_STARTUP_PROBE", "off")
        monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
        self.path = tmp_path / "kb.db"
        cl_rig.seed(self.path)
        self.services = create_services(kb_db_path=self.path, chroma_dir=tmp_path / "chroma", eval_log_path=tmp_path / "m.jsonl",
                                        archive_db_path=tmp_path / "archive.db", snapshots_dir=tmp_path / "snapshots", provider=stub or Stub())
        app = create_app(self.services)
        self.client, self.server = TestClient(app, base_url="http://localhost"), Served(app)

    def read(self, path: str) -> dict:
        got = self.client.get(path, headers={"Authorization": f"Bearer {TOKEN}"})
        assert got.status_code == 200, got.text
        return got.json()

    def install(self, **policy) -> None:
        got = self.client.post("/governance/envelope/confirm", headers={"Authorization": f"Bearer {TOKEN}"}, json=policy)
        assert got.status_code == 200, got.text

    def run(self, *argv, say: "str | None" = None, at: "str | None" = None):
        return _proc.run([sys.executable, str(SCRIPT), "--base", at or self.server.url, "--token", TOKEN, "--message", QUESTION, *argv], cwd=REPO,
                         input=say, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)

    @property
    def in_force(self) -> dict:
        return self.read("/governance/envelope")["active"]


@pytest.fixture()
def trial(tmp_path, monkeypatch):
    made = Trial(tmp_path, monkeypatch)
    yield made
    made.server.stop()


@contextmanager
def between(trial, each):
    """The instance's address with a hand between it and the script: `each(method, path, n)`, n counting the path's requests from 1,
    says "500", "gone", "lost", which hands the request on and loses the answer, or None, which hands both on."""
    import threading
    import urllib.error
    import urllib.request
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    seen: dict = {}

    class Hand(BaseHTTPRequestHandler):
        def log_message(self, *_a):
            pass

        def do_GET(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or None
            seen[self.path] = seen.get(self.path, 0) + 1
            then = each(self.command, self.path, seen[self.path])
            if then == "gone":
                return self.connection.close()
            status, sent = (500, b"") if then == "500" else (0, b"")
            if not status:
                asked = urllib.request.Request(trial.server.url + self.path, data=body, method=self.command,
                                               headers={k: v for k, v in self.headers.items() if k.lower() in ("authorization", "content-type")})
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(asked, timeout=60) as got:
                    status, sent = got.status, got.read()
            if then == "lost":
                return self.connection.close()
            self.send_response(status)
            self.send_header("Content-Length", str(len(sent)))
            self.end_headers()
            self.wfile.write(sent)
        do_POST = do_GET
    server = ThreadingHTTPServer(("127.0.0.1", 0), Hand)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


def content(policy: dict) -> dict:
    return {k: v for k, v in policy.items() if k != "version"}


# ---------------------------------------------------------------- T1

@pytest.mark.parametrize("version, trial_name", [(None, False), ("board-2026-01", False), ("acceptance-20260102T030405", True)])
def test_t1_the_policy_in_force_is_named_and_a_trials_name_is_told(tmp_path, monkeypatch, version, trial_name):
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    with cl_rig.session(tmp_path) as live:
        if version:
            got = live.client.post("/governance/envelope/confirm", headers=live.bearer, json={**BOARD, "version": version})
            assert got.status_code == 200, got.text
        policy = live.client.get("/cortex/stats", headers=live.bearer).json()["policy"]
        shown = live.client.get("/governance/envelope", headers=live.bearer).json()
    assert (policy["in_force"], policy["is_default"], policy["trial"]) == (version or "v0-immovable", version is None, trial_name)
    assert shown["trial"] is trial_name and shown["is_default"] is (version is None)
    permits = {"max_delta": 0.02, "cumulative_max": 0.1, "movable_classes": ["external"]} if version else {
        "max_delta": 0.0, "cumulative_max": None, "movable_classes": []}
    assert policy["permits"] == permits
    assert ("trial" in policy["note"]) is trial_name


# ---------------------------------------------------------------- T2, T3

@pytest.mark.parametrize("before", ["the compiled default", "a board's"])
def test_t2_the_trial_is_told_and_put_back_and_both_acts_are_sealed(trial, before):
    if before == "a board's":
        trial.install(**BOARD)
    earlier = trial.in_force
    done = trial.run(say="yes\n")
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-500:]
    history = trial.read("/governance/envelope")["history"]
    installed, back = history[-2], history[-1]
    assert installed["version"].startswith("acceptance-") and trial.in_force["version"] == back["version"]
    assert content(back["policy"]) == content(earlier) and back["version"] != earlier["version"]
    assert not back["version"].startswith("acceptance-") and earlier["version"] in back["version"] and earlier["version"] in back["reason"]
    assert installed["sealed_block"] is not None and back["sealed_block"] is not None, "both acts are in the chain"
    said = done.stdout
    assert f"{installed['version']} is still in force" in said and "0.05 an act" in said and "0.2 in all" in said
    assert f"before it: {earlier['version']}" in said and "applied 1" in said, said[-1500:]
    assert f"{back['version']} is in force now" in said
    assert trial.read("/governance/verify")["verdict"] == "intact"


@pytest.mark.parametrize("say", ["no\n", "\n", None])
def test_t3_nothing_is_put_back_without_a_yes(trial, say):
    done = trial.run(say=say)
    version = trial.in_force["version"]
    assert version.startswith("acceptance-") and len(trial.read("/governance/envelope")["history"]) == 1
    assert f"{version} is still in force" in done.stdout and "--put-back" in done.stdout


def test_t3_stopped_half_way_it_still_says_what_it_left(tmp_path, monkeypatch):
    class Silent(cl_rig.Stub):
        async def stream_chat(self, model, messages, num_ctx):
            self.calls += 1
            yield "Nothing is recorded on that." if self.calls % 2 else "[]"
    trial = Trial(tmp_path, monkeypatch, stub=Silent())
    try:
        done = trial.run(say=None)
        version = trial.in_force["version"]
        assert done.returncode != 0 and version.startswith("acceptance-"), done.stdout[-800:]
        assert f"{version} is still in force" in done.stdout and "--put-back" in done.stdout
    finally:
        trial.server.stop()


@pytest.mark.parametrize("how", ["500", "gone"])
def test_t3_an_instance_that_answers_nothing_by_then_costs_no_word(trial, how):
    dead = []

    def each(_method, path, _n):
        dead.extend(["dead"] if path == "/chat" else [])
        return how if dead else None
    trial.install(**BOARD)
    with between(trial, each) as at:
        done = trial.run(say="yes\n", at=at)
    version = trial.in_force["version"]
    said = " ".join((done.stdout + done.stderr).split())
    assert done.returncode != 0 and version.startswith("acceptance-") and "Traceback" not in done.stderr, done.stderr[-800:]
    assert f"{version} was installed by this run" in said and "0.05 an act" in said and "before it: board-2026-01" in said and "--put-back" in said, said[-900:]


def test_t3_a_name_given_by_hand_is_a_trials_too(trial):
    done = trial.run("--version", "monday", say="yes\n")
    history = trial.read("/governance/envelope")["history"]
    assert [e["version"] for e in history][0] == "acceptance-monday" and len(history) == 2 and not trial.read("/governance/envelope")["trial"]
    assert "acceptance-monday is still in force" in done.stdout


def test_t3_a_policy_that_somebody_installed_meanwhile_is_not_replaced(trial):
    """The question waits as long as the person does. What is in force is looked at again once they have said yes: that look is the
    fourth, and it finds another's."""
    each = lambda _method, path, n: trial.install(**BOARD) if (path, n) == ("/governance/envelope", 4) else None                # noqa: E731
    with between(trial, each) as at:
        done = trial.run(say="yes\n", at=at)
    assert trial.in_force["version"] == "board-2026-01" and done.returncode == 0, done.stdout[-800:]
    assert "board-2026-01 was installed meanwhile and is in force: nothing was put back" in done.stdout


@pytest.mark.parametrize("put_back_by", ["the run", "--put-back"])
@pytest.mark.parametrize("how, path, back", [("500", "/kairos/cycle", True), ("gone", "/kairos/cycle", True), ("lost", "/governance/envelope/confirm", True),
                                             ("500", "/governance/envelope/confirm", False), ("gone", "/governance/envelope/confirm", False)])
def test_t3_what_is_said_after_a_yes_is_so(trial, how, path, back, put_back_by):
    """The instance fails once the person said yes: before the earlier policy is put back, while its answer is on its way, or after."""
    trial.install(**BOARD)
    nth = 2                                                   # the run posts to each of the two once before the question
    if put_back_by == "--put-back":
        trial.install(**{**BOARD, "version": "acceptance-20260102T030405", "max_delta": 0.05, "movable_classes": ["extraction"]})
        nth = 1
    with between(trial, lambda _method, asked, n: how if (asked, n) == (path, nth) else None) as at:
        done = trial.run(*([put_back_by] if put_back_by == "--put-back" else []), say="yes\n", at=at)
    said, active = " ".join((done.stdout + done.stderr).split()), trial.in_force["version"]
    after = said.split(" is still in force", 1)[1]
    assert active.startswith("board-2026-01-again-") is back and done.returncode == 1 and "Traceback" not in done.stderr, said[-900:]
    assert "Nothing was changed" not in after and "was installed by this run" not in after, after[-900:]
    sent = re.search(r'"version": "(board-2026-01-again-[^"]+)"', after).group(1)
    if path == "/kairos/cycle":
        assert f"{sent} is in force" in after and "not known" not in after and "--put-back" not in after, after[-900:]
    else:
        assert "It is not known here which policy is in force" in after and f"either {sent}" in after and "--put-back" in after, after[-900:]


@pytest.mark.parametrize("nth", [1, 2])
def test_t3_a_cycle_that_did_not_finish_put_nothing_in_the_chain(trial, monkeypatch, nth):
    """It answers 200, and says so inside. `nth`: the run's own cycle, or the one after the policy was put back."""
    trial.install(**BOARD)
    real, seen = trial.services.kairos._run_cycle_body, []

    async def one_fails(*args, **more):
        seen.append(1)
        if len(seen) == nth:
            raise RuntimeError("database is locked")
        return await real(*args, **more)
    monkeypatch.setattr(trial.services.kairos, "_run_cycle_body", one_fails)
    done = trial.run(say="yes\n")
    said = " ".join(done.stdout.split())
    history = {e["version"]: e["sealed_block"] for e in trial.read("/governance/envelope")["history"]}
    assert trial.in_force["version"].startswith("board-2026-01-again-") and len(seen) == 2
    if nth == 1:                                               # the second seals what the first left
        assert all(block is not None for block in history.values()) and done.returncode == 0
        assert "the cycle did not finish" in said and "nothing was pending" not in said and "both acts are in the chain" in said, said[-1500:]
    else:
        assert history[trial.in_force["version"]] is None and done.returncode == 1
        assert "is in force now" in said and "both acts are in the chain" not in said, said[-700:]
        assert "Not in the chain yet: " + trial.in_force["version"] in said and "at its next cycle" in said, said[-700:]


# ---------------------------------------------------------------- T4

def test_t4_a_trial_that_an_earlier_run_left_is_put_back_later(trial):
    trial.install(**BOARD)
    for name in ("acceptance-20260102T030405", "acceptance-20260203T040506"):
        trial.install(**{**BOARD, "version": name, "max_delta": 0.05, "movable_classes": ["extraction"]})
    done = trial.run("--put-back", say="yes\n")
    assert done.returncode == 0, done.stdout + done.stderr
    assert content(trial.in_force) == content({**{k: BOARD[k] for k in ("max_delta", "movable_classes", "frozen_belief_ids", "cumulative_max")},
                                               "version": "", "floor": 0.0, "ceiling": 1.0})
    assert "acceptance-20260203T040506 is still in force" in done.stdout and "before it: board-2026-01" in done.stdout
    assert all(e["sealed_block"] is not None for e in trial.read("/governance/envelope")["history"])
    again = trial.run("--put-back", say="yes\n")
    assert again.returncode == 0 and "is no trial's" in again.stdout and len(trial.read("/governance/envelope")["history"]) == 4


# ---------------------------------------------------------------- T5

@pytest.mark.sqlite_only("the script opens the SQLite file that the acts were written to")
def test_t5_the_decision_script_says_what_the_policy_permits_and_what_it_moved(tmp_path, monkeypatch, capsys):
    from scripts import unfreeze_decision
    monkeypatch.setenv("NEXUS_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEXUS_CALIBRATION_LOG", str(tmp_path / "cal.jsonl"))
    monkeypatch.setenv("NEXUS_LEARNING", "frozen")
    with cl_rig.session(tmp_path) as live:
        outside = [t.id for t in live.services.store.all() if t.source == "wikidata"]
        name = "acceptance-20260102T030405"
        for version in ("board-2026-01", name):
            live.client.post("/governance/envelope/confirm", headers=live.bearer, json={**BOARD, "version": version, "max_delta": 0.05})
        for claim, direction in ((outside[0], "confirming"), (outside[0], "confirming"), (outside[1], "contradicting")):
            got = live.client.post("/outcome/confirm", headers=live.bearer, json={
                "event_type": "review", "decision": "x", "direction": direction, "references": {"belief_ids": [claim]}, "magnitude": 0.05, "confirmed": True})
            assert got.status_code == 200 and got.json()["applied"], got.text
    (tmp_path / "stopped").mkdir()                           # a copy: this process still holds the store it served
    shutil.copyfile(tmp_path / "kb.db", tmp_path / "stopped" / "kb.db")
    unfreeze_decision.main(["--db", str(tmp_path / "stopped" / "kb.db")])
    said = " ".join(capsys.readouterr().out.split())
    said = said.split("6. THE POLICY IN FORCE", 1)[1]
    assert f"{name}, which is a trial's name" in said and "--put-back" in said, said[:800]
    assert "0.05 an act, 0.1 in all for one claim, of the class external" in said
    assert "it has moved 2 claim(s) in 3 act(s): 1 up by 0.1, 1 down by 0.05" in said
