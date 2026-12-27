#!/usr/bin/env python
"""ACCEPTANCE — install a policy, confirm an outcome, watch a weight move.

WHY THIS EXISTS AS A SCRIPT AND NOT AS PROSE
    The run-through's `POST /outcome/confirm` came back 422 naming three
    missing fields, because the script that called it guessed the shape. And
    `POST /governance/envelope` came back 405, because the write route lives
    at `/governance/envelope/confirm` and nothing said so.

    Both are the same defect: the operator had to guess. Prose describing the
    bodies would leave them guessing whether they had transcribed it right.
    This runs the whole flow and prints every request body it sends, so the
    output IS the documentation.

WHAT IT DOES, IN ORDER
    1  GET  /governance/envelope            — read the policy in force
    2  POST /governance/envelope/confirm    — install one (Law 3)
    3  POST /chat                           — a turn, to mint a lineage record
    4  GET  /lineage/recent                 — find it
    5  GET  /belief/{id}/provenance         — the weight BEFORE
    6  POST /outcome/confirm                — the outcome (Law 3)
    7  GET  /belief/{id}/provenance         — the weight AFTER, and why
    8  POST /kairos/cycle                   — seal it into the chain
    9  GET  /chain/status                   — the block that covers it

    Every step prints its request body and the part of the response that
    matters. A step that fails stops the run and says which one.

   10  POST /governance/envelope/confirm    — put back what was in force before,
                                              if you say so (Law 3)

    THE POLICY IT INSTALLS IS A TRIAL'S AND STAYS IN FORCE until another is
    installed: 0.05 an act and 0.20 in all, for claims from outside and claims
    read out of answers. So the script ends by saying that it is, on every way
    out, and offers to put back the policy that was there before: type `yes`.
    Anything else changes nothing, and neither does a yes where somebody else
    installed a policy while the question waited. Where the instance answers
    nothing by then, the script says what it installed and what was there before,
    by what it was told. `--put-back` does the same later, for a trial that an
    earlier run left. A name given with `--version` is a trial's too.

WHAT IT WRITES
    Governance rows in YOUR store: one envelope version (two, if you put the
    earlier policy back), one outcome event, one or more recalibration events,
    one lineage record from the turn, and a chain block or two. **Nothing is
    deleted or altered** (I-9) — the envelope is additive and a recalibration
    never touches stored weight. Use `--dry-run` to print the bodies and send
    nothing.

USAGE
    python scripts/acceptance_governed_adaptation.py
    # NEXUS_API_TOKEN comes from .env or the environment; --token overrides
    python scripts/acceptance_governed_adaptation.py --dry-run
    python scripts/acceptance_governed_adaptation.py --put-back
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx                                                       # noqa: E402

from backend.kb.recalibration import DEFAULT_ENVELOPE, TRIAL_PREFIX, is_trial, permits   # noqa: E402
from scripts._console import force_utf8_stdio                      # noqa: E402
from scripts._env import (                                         # noqa: E402
    auth_header, load_env, require_token_or_exit)

# The evidence classes the trial's policy permits: what is read out of answers,
# the least trusted, and what came from outside. Not the first alone (CM-5): a
# turn is given no unconfirmed claim of that class now, so nothing of it would
# be there to move.
MOVABLE_CLASSES = ("extraction", "external")
SOURCES_OF = {"extraction": "extraction", "wikidata": "external", "conceptnet": "external", "web_search": "external"}
ANSWER_ME = "Put it back now? Type yes: "


def envelope_body(version: str) -> dict:
    return {
        "version":           version,
        "max_delta":         0.05,
        "movable_classes":   list(MOVABLE_CLASSES),
        "frozen_belief_ids": [],
        "cumulative_max":    0.20,
        "reason":            "acceptance run — bounded trial policy",
        "actor_id":          "operator",
        "confirmed":         True,
    }


def outcome_body(lineage_id: str) -> dict:
    return {
        "event_type":   "review",          # review | qc | agency_response | …
        "decision":     "approved",        # free text; recorded verbatim
        "direction":    "confirming",      # confirming | contradicting | neutral
        "references":   {"lineage_id": lineage_id},
        "magnitude":    0.05,              # sign comes from `direction`
        "workflow_ref": "acceptance-run",
        "notes":        "",
        "actor_id":     "operator",
        "confirmed":    True,              # Law 3 — explicit, no default
    }


def before_the_trials(env: dict) -> dict:
    """The policy that was in force before the trial that is now: the last installed that is no trial's, or the compiled default."""
    earlier = [e["policy"] for e in env["history"] if not is_trial(e["version"])]
    return earlier[-1] if earlier else DEFAULT_ENVELOPE.to_dict()


PUT_BACK = "    python scripts/acceptance_governed_adaptation.py --put-back"
LATER = "Nothing was changed. To put it back later:\n" + PUT_BACK


def on_the_way_out(r: "Runner") -> bool:
    """`put_back`, and where the instance stops answering on the way, what is in force in it, from what it last said. Whether
    all of it was done."""
    try:
        return put_back(r)
    except SystemExit as e:
        print(f"\n{e}\n" + "=" * 72)
    if r.again_in_force:
        print(f"{r.again} is in force, with what {r.earlier['version']} permits: the instance said so, and what failed came after it. The act is "
              "recorded, and the instance seals it with the next block of its chain.")
    elif r.again:
        print(f"It is not known here which policy is in force: either {r.again}, with what {r.earlier['version']} permits, or the trial's still, which "
              f"{permits(r.trials)}. Once the instance answers, this says which, and asks again:\n{PUT_BACK}")
    elif r.trial:
        print(f"THE TRIAL'S POLICY: {r.trial} was installed by this run, and the instance does not answer now. If the install went through, that "
              f"policy is in force there. It {permits(envelope_body(r.trial))}.")
        if r.earlier:
            print(f"What was in force before it: {r.earlier['version']}. It {permits(r.earlier)}.")
        print(LATER)
    return False


def put_back(r: "Runner") -> bool:
    """Say that the trial's policy is still in force, and offer to put back what was there before it. False where it was put back
    and an act is not in the chain."""
    env = r.get("/governance/envelope")
    if not env:
        return True
    active = env["active"]
    if not env["trial"]:
        print(f"\n{active['version']} is in force, and its name is no trial's: there is nothing to put back.")
        return True
    earlier = before_the_trials(env)
    print("\n" + "=" * 72)
    print(f"THE TRIAL'S POLICY: {active['version']} is still in force. It {permits(active)}.")
    print(f"What was in force before it: {earlier['version']}. It {permits(earlier)}.")
    try:
        said = input(ANSWER_ME) if sys.stdin is not None else ""
    except (EOFError, KeyboardInterrupt):
        said = ""
    if said.strip().lower() != "yes":
        print(LATER)
        return True
    now = r.get("/governance/envelope")["active"]
    if now["version"] != active["version"]:
        print(f"    -> {now['version']} was installed meanwhile and is in force: nothing was put back. It {permits(now)}.")
        return True
    # A policy's name is used once, so what is put back is its content under a name of its own.
    r.again, r.earlier, r.trials = f"{earlier['version']}-again-{time.strftime('%Y%m%dT%H%M%S')}", earlier, active
    r.post("/governance/envelope/confirm", {
        **{k: earlier[k] for k in ("max_delta", "movable_classes", "frozen_belief_ids", "cumulative_max")}, "version": r.again,
        "reason": f"puts back {earlier['version']}, which was in force before the trial {active['version']}", "actor_id": "operator",
        "confirmed": True})
    r.again_in_force = True
    r.post("/kairos/cycle", {})
    waits = [act["version"] for act in r.get("/governance/envelope")["history"] if act["sealed_block"] is None]       # what it says, not what was asked
    print(f"    -> {r.again} is in force now, with what {earlier['version']} permits; " + (
        "both acts are in the chain" if not waits else "it is recorded, and what waits is sealed by the instance at its next cycle.\n"
        f"       Not in the chain yet: {', '.join(waits)}"))
    return not waits


class Runner:
    def __init__(self, base: str, token: str, dry: bool):
        self.base, self.dry = base.rstrip("/"), dry
        # U.3 — `auth_header` refuses an empty token rather than letting httpx
        # raise `LocalProtocolError: Illegal header value b'Bearer '`. A
        # script documenting the auth flow must fail on the auth, by name.
        self.h = {**auth_header(token), "Content-Type": "application/json"}
        self.c = httpx.Client(timeout=180.0)
        self.step = 0
        self.trial = ""                 # the trial's policy that this run installs, from before it is sent
        self.earlier: dict = {}         # what was in force before it
        self.trials: dict = {}          # the trial's policy that was found in force when the person said yes
        self.again = ""                 # the earlier policy's new name, from before it is sent
        self.again_in_force = False     # and whether the instance said that it was installed

    def _say(self, method: str, path: str, body=None) -> None:
        self.step += 1
        print(f"\n[{self.step}] {method} {path}")
        if body is not None:
            print(json.dumps(body, indent=2))

    def get(self, path: str):
        self._say("GET", path)
        if self.dry:
            return {}
        return self._sent("GET", path).json()

    def _sent(self, method: str, path: str, body=None):
        try:
            r = self.c.request(method, self.base + path, headers=self.h, json=body)
        except httpx.HTTPError as e:
            raise SystemExit(f"    -> no answer from the instance ({type(e).__name__})") from None
        if r.status_code != 200:
            raise SystemExit(f"    -> {r.status_code} {r.text[:400]}")
        return r

    def post(self, path: str, body: dict, *, stream: bool = False):
        self._say("POST", path, body)
        if self.dry:
            return {}
        r = self._sent("POST", path, body)
        return r.text if stream else r.json()


def main() -> int:
    force_utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--token", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--version", default="", help=f"a name for the trial's policy; {TRIAL_PREFIX} is put before it where it is not there")
    ap.add_argument("--put-back", action="store_true", help="only say which policy is in force and offer to put back the one before a trial")
    ap.add_argument("--message",
                    default="What is the QT interval and why is it monitored?")
    args = ap.parse_args()

    print(__doc__.split("USAGE")[0].strip())
    print("=" * 72)
    # U.2 — `.env` first, with the same loader the server uses, so a token
    # already in the file needs no --token. U.3 — and if there is none
    # anywhere, stop with a message naming where we looked.
    for path in load_env():
        print(f"  loaded {path}")
    token = args.token if args.dry_run else require_token_or_exit(args.token)
    r = Runner(args.base, token or "dry-run", args.dry_run)
    if args.put_back:
        return 0 if on_the_way_out(r) else 1
    code = 1
    try:
        code = the_run(r, args)
    finally:                        # on every way out: a trial that is left in force is said to be
        if r.trial and not r.dry and not on_the_way_out(r):
            code = 1
    return code


def the_run(r: "Runner", args) -> int:
    version = args.version or time.strftime("%Y%m%dT%H%M%S")
    version = version if version.startswith(TRIAL_PREFIX) else TRIAL_PREFIX + version       # its name says that it is a trial's

    # 1 --------------------------------------------------------------------
    env = r.get("/governance/envelope")
    if env:
        print(f"    active   : {env['active']['version']} "
              f"(max_delta {env['active']['max_delta']})")
        print(f"    default? : {env['is_default']}   history: {len(env['history'])}")
        print(f"    install  : {env['confirm']['method']} "
              f"{env['confirm']['endpoint']}")

    # 2 --------------------------------------------------------------------
    r.trial, r.earlier = version, env["active"] if env else {}
    got = r.post("/governance/envelope/confirm", envelope_body(version))
    if got:
        print(f"    -> installed {got['version']}  hash {got['record_hash'][:12]}…")

    after = r.get("/governance/envelope")
    if after:
        print(f"    active   : {after['active']['version']}   "
              f"history: {len(after['history'])}")
        if after["is_default"]:
            raise SystemExit("    the default is still in force — install failed")

    # 3 --------------------------------------------------------------------
    r.post("/chat", {"message": args.message}, stream=True)
    print("    -> turn complete")

    # 4 --------------------------------------------------------------------
    recent = r.get("/lineage/recent?limit=1")
    lineage_id = None
    if recent:
        records = recent.get("records") or []
        if not records:
            raise SystemExit("    no lineage record — did the turn inject "
                             "any beliefs? An answer that cited nothing has "
                             "nothing for an outcome to attach to.")
        lineage_id = records[0]["lineage_id"]
        print(f"    -> lineage {lineage_id}")

    # 5 --------------------------------------------------------------------
    detail = r.get(f"/lineage/{lineage_id}") if lineage_id else {}
    belief_id = None
    if detail:
        movable = [i for i in detail["injected"]
                   if i.get("resolved") and SOURCES_OF.get(i.get("source")) in MOVABLE_CLASSES
                   and i.get("cited") is not False]
        print(f"    injected {len(detail['injected'])}, "
              f"{len(movable)} movable under this policy")
        print(f"    coverage : {detail['provenance_coverage']['note'][:90]}…")
        if not movable:
            raise SystemExit(
                f"    no cited belief of the classes {', '.join(MOVABLE_CLASSES)} was injected. "
                f"The outcome would be recorded and refused, which is correct "
                f"but proves nothing. Ask (--message) something your store answers "
                f"from an outside source: what an answer left is not given to a "
                f"turn until a person has confirmed it.")
        belief_id = movable[0]["belief_id"]
        before = r.get(f"/belief/{belief_id}/provenance")
        print(f"    belief {belief_id}: stored {before['stored_weight']} "
              f"effective {before['effective_weight']} "
              f"steps {len(before['steps'])}")

    # 6 --------------------------------------------------------------------
    out = r.post("/outcome/confirm", outcome_body(lineage_id or "<lineage_id>"))
    if out:
        print(f"    -> applied {len(out['applied'])}, refused {len(out['refused'])}")
        for a in out["applied"]:
            print(f"       belief {a['belief_id']}: {a['prominence_before']:.4f} "
                  f"-> {a['prominence_after']:.4f}  (envelope "
                  f"{a['envelope_version']})")
        for d in out["refused"]:
            print(f"       belief {d['belief_id']}: REFUSED {d['rule']} — "
                  f"{d['detail']}")

    # 7 --------------------------------------------------------------------
    if belief_id is not None:
        after_p = r.get(f"/belief/{belief_id}/provenance")
        print(f"    stored {after_p['stored_weight']} (unchanged — I-8), "
              f"effective {after_p['effective_weight']}")
        for s in after_p["steps"]:
            print(f"       {s['delta']:+.4f} by {s['actor']['id']} under "
                  f"{s['envelope_version']} <- outcome {s['outcome_ref']} "
                  f"(sealed: {s['sealed']})")

    # 8, 9 -----------------------------------------------------------------
    cyc = r.post("/kairos/cycle", {})
    if cyc.get("skipped"):
        print(f"    -> the cycle did not finish ({cyc.get('cycle_error') or cyc.get('skipped_reason')}): what it had to seal waits for the next one")
    elif cyc:
        # U.1 — `sealed_records`, not `governance_sealed_records`. This call
        # forces a snapshot by default, the snapshot path seals whatever is
        # pending, and the governance pass then correctly finds nothing left.
        # Reading the cadence field made the script report "0 record(s)" for a
        # cycle that had just sealed three.
        print(f"    -> sealed {cyc.get('sealed_records')} record(s) into "
              f"{cyc.get('sealed_block_kind') or 'no'} block "
              f"{cyc.get('sealed_block_index')}")
        if not cyc.get("sealed_records"):
            print(f"       (nothing was pending: "
                  f"{cyc.get('governance_skipped_reason') or 'already sealed'})")
    chain = r.get("/chain/status")
    if chain:
        print(f"    chain: {chain}")

    if belief_id is not None and not args.dry_run:
        final = r.get(f"/belief/{belief_id}/provenance")
        sealed = [s for s in final["steps"] if s["sealed"]]
        print(f"\n{len(sealed)}/{len(final['steps'])} recalibration(s) sealed "
              f"into the chain.")

    print("\nDone. Every body above is the exact shape the endpoint accepts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
