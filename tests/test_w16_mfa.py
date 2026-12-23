"""W16 part 7d (run/specs/W16.md E35; the mapping's row Multi-factor authentication): an owner declared in token
mode is refused at start, so the hosted profile does not start without proxy mode.

NEXUS has no logins of its own, so it has no second factor to offer: MFA is the identity provider's, in front of
proxy mode, and that row is declared. What NEXUS can refuse is the configuration that names an owner and checks
none. `NEXUS_OWNER_IDENTITY` is read in proxy mode only; in token mode a process answers whoever holds the token,
or the console's session, whatever owner its settings name. Every service of the hosted profile declares its
tester as its owner, so each one put into token mode is a process that names an owner and admits anyone its
proxy lets through.

WHAT IS HELD
    M1  The rule. `NEXUS_OWNER_IDENTITY` set to anything but spaces and tabs, with `NEXUS_AUTH_MODE` token or
        unset: `auth_config_reason` gives the reason, `identity_config` raises `OwnerWithoutProxy`, and the text
        names both settings and never the owner's value. In proxy mode the same owner is no refusal; in token mode
        no owner, or an owner of spaces alone, is none.
    M2  The row's sentence. For each NEXUS service of the shipped hosted profile (derived from the compose file
        as S5 derives them; the population is printed and zero fails), its own environment with a tester's owner
        filled in and its mode put to token is refused three ways: by the reason, by the console's factory, and
        by the launch (`start.py --serve`: exit 2, nothing served, nothing opened in the data root). The same
        environment as shipped, in proxy mode, starts.
    M3  The shipped token-mode servers declare no owner, so the rule refuses none of them.
    M4  The interceptor reads the same rule, and the marker's (M10).
    M10 The hosted services' marker (W16-B33, option (a); run/specs/W16-B33.md). `NEXUS_AUTH_MODE_REQUIRED` unset or
        empty requires nothing; set to a mode NEXUS knows, any other mode in force is refused at start
        (`auth_config_reason`, `identity_config` raising `AuthModeNotAllowed`), the text naming both settings and no
        owner; a value that names no mode is refused by name. It is read before the owner rule. Each shipped hosted
        service carries `proxy` (derived, zero fails), and with its tester unset and its mode put to token is
        refused three ways: the reason, the console's factory, the launch (exit 2, nothing opened). Every shipped
        server's own environment is accepted as shipped.
    M11 No page says a hosted service edited into token mode starts: a sentence of such an edit says it does not
        start, or is refused, or names the marker.
    Witnesses: a planted token-mode compose service that declares an owner is named by M3's reading; M2's
        non-vacuity is the proxy-mode start in the same test; the refusal's text is searched for the owner's
        value. M10's: a planted proxy-mode service with no marker, and a planted token-mode service that carries
        `proxy`, are each named; the launch with the marker taken out serves (what the pages declare). M11's: the
        sentence THREAT_MODEL.md held until W16-B33, and the same in other words.
WHAT IS NOT HELD
    A second factor: that is the identity provider's, and `docs/DEPLOY.md` says an exposed deployment needs one.
    A hosted service edited into token mode with its tester unset AND its marker taken out: it starts, in token
    mode, bound to loopback inside its pod. That is another deployment, and its editor's; the pages say so.
    `tests/test_w4_hosted.py` holds the shipped file to proxy mode with an owner each.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

from tests import _proc
from tests._tracked import REPO, tracked
from tests.test_w16_s5_containers_still_bind import compose_files, environment, resolved, servers
from tests.test_w3_serve_stub import _Child, _env, _free_port

START = REPO / "start.py"
OWNER = "tester-one@example.test"
MODE, OWNER_SETTING = "NEXUS_AUTH_MODE", "NEXUS_OWNER_IDENTITY"
REQUIRED = "NEXUS_AUTH_MODE_REQUIRED"


def hosted() -> list:
    """(file, service, environment) for each shipped server in proxy mode: the hosted profile's."""
    return [(f, n, e) for f, n, e in servers(compose_files()) if (e.get(MODE) or "").strip().lower() == "proxy"]


def token_mode() -> list:
    return [(f, n, e) for f, n, e in servers(compose_files()) if (e.get(MODE) or "token").strip().lower() == "token"]


# ---------------------------------------------------------------- M1: the rule

@pytest.mark.parametrize("settings, refused", [
    ({MODE: "token", OWNER_SETTING: OWNER}, True),
    ({OWNER_SETTING: OWNER}, True),
    ({MODE: " Token ", OWNER_SETTING: f"  {OWNER}\t"}, True),
    ({MODE: "proxy", OWNER_SETTING: OWNER}, False),
    ({MODE: "token"}, False),
    ({MODE: "token", OWNER_SETTING: ""}, False),
    ({MODE: "token", OWNER_SETTING: " \t "}, False),
    ({}, False),
], ids=["token-and-an-owner", "unset-and-an-owner", "spelt-loosely", "proxy-and-an-owner", "token-alone",
        "token-and-an-empty-owner", "token-and-spaces", "nothing-set"])
def test_m1_an_owner_is_refused_in_token_mode_and_only_there(settings, refused):
    from backend.identity import OwnerWithoutProxy, auth_config_reason, identity_config
    reason = auth_config_reason(settings)
    if not refused:
        assert reason is None, reason
        assert identity_config(settings).mode in ("token", "proxy")
        return
    assert reason is not None, "an owner in token mode was accepted"
    assert MODE in reason and OWNER_SETTING in reason and "proxy" in reason, reason
    assert OWNER not in reason and OWNER.split("@")[0] not in reason, "the refusal echoes the owner's value"
    with pytest.raises(OwnerWithoutProxy) as raised:
        identity_config(settings)
    assert str(raised.value) == reason


# ---------------------------------------------------------------- M2: the hosted profile, its mode put to token

def test_m2_each_hosted_service_put_into_token_mode_is_refused_by_the_reason_and_by_the_factory(tmp_path, capsys):
    from backend.identity import EXIT_AUTH_CONFIG, auth_config_reason
    from backend.server import create_app
    found = hosted()
    print(f"\nM2 population: {len(found)} shipped server(s) in proxy mode: {[f'{f}:{n}' for f, n, _e in found]}")
    assert found, "a population of zero: the hosted profile's servers were not found"
    for path, name, env in found:
        as_deployed = {**env, OWNER_SETTING: OWNER}
        assert auth_config_reason(as_deployed) is None, f"{path}:{name} is refused as shipped: non-vacuity"
        assert auth_config_reason({**as_deployed, MODE: "token"}) is not None, f"{path}:{name} starts in token mode"
        # The owner rule by itself, the marker aside (M10 holds the marker, which is read first): with the marker
        # taken out, a tester's service put into token mode is still refused, by the owner rule.
        in_token_mode = {k: v for k, v in {**as_deployed, MODE: "token"}.items() if k != REQUIRED}
        reason = auth_config_reason(in_token_mode)
        assert reason is not None and OWNER_SETTING in reason, f"{path}:{name} starts in token mode with its owner set"
        with environment({**in_token_mode, "NEXUS_API_TOKEN": "w16-mfa-token", "PATH": os.environ.get("PATH", "")}):
            with pytest.raises(SystemExit) as left:                  # the factory, called as uvicorn calls it
                create_app()
        said = capsys.readouterr().err
        assert left.value.code == EXIT_AUTH_CONFIG and reason in said and "Nothing was opened" in said, said


def test_m2_the_launch_refuses_a_hosted_service_in_token_mode_and_serves_it_in_proxy_mode(tmp_path):
    """The launch, on a real socket, with the first hosted service's own settings (its store aside: the launch is
    judged before a store is opened, and the stub provider stands for the model)."""
    path, name, env = hosted()[0]
    settings = {k: v for k, v in env.items() if k in (MODE, "NEXUS_IDENTITY_HEADER", "NEXUS_HOST", "NEXUS_ALLOWED_HOSTS")}
    settings.update({OWNER_SETTING: OWNER, "LLM_BACKEND": "stub"})
    outcomes = {}
    for mode in ("token", "proxy"):
        root, port = tmp_path / mode / "root", _free_port()
        (tmp_path / mode).mkdir()
        child = _Child([sys.executable, str(START), "--serve", "--port", str(port), "--data-root", str(root)], cwd=REPO,
                       env=_env(tmp_path / mode, **{**settings, MODE: mode}))
        state = child.wait_until(port, timeout=120)
        code = child.stop()
        outcomes[mode] = (state, code, child.output(), root)
    state, code, out, root = outcomes["token"]
    print(f"\nM2 ({path}:{name}) token mode: {state}, exit {code}; proxy mode: {outcomes['proxy'][0]}")
    assert state == "exited" and code == 2, f"the launch served a hosted service in token mode: {state}, exit {code}\n{out[-1500:]}"
    assert OWNER_SETTING in out and "nothing was launched" in out and OWNER not in out, out[-1500:]
    assert not root.exists(), f"a refused launch made the data root: {sorted(p.name for p in root.iterdir())}"
    assert outcomes["proxy"][0] == "serving", f"non-vacuity: the same settings in proxy mode did not serve\n{outcomes['proxy'][2][-1500:]}"


# ---------------------------------------------------------------- M3: the token-mode profiles declare no owner

def owner_problems(found: list) -> list:
    return [f"{path}:{name} is in token mode and declares an owner: it would not start"
            for path, name, env in found if (env.get(OWNER_SETTING) or "").strip(" \t")]


def test_m3_no_shipped_token_mode_server_declares_an_owner():
    from backend.identity import owner_reason
    found = token_mode()
    print(f"\nM3 population: {len(found)} shipped server(s) in token mode: {[f'{f}:{n}' for f, n, _e in found]}")
    assert found, "a population of zero: the token-mode profiles' servers were not found"
    assert owner_problems(found) == []
    for path, name, env in found:
        assert owner_reason(env) is None, f"{path}:{name} is refused as shipped: {owner_reason(env)}"


def test_m3_witness_a_token_mode_service_that_declares_an_owner_is_named(tmp_path):
    planted = tmp_path / "compose.planted.yml"
    planted.write_text("services:\n  nexus-shared:\n    image: ghcr.io/slickfish/talima:latest\n    environment:\n"
                       "      NEXUS_HOST: 0.0.0.0\n      NEXUS_OWNER_IDENTITY: someone@example.test\n", encoding="utf-8")
    found = [(f, n, e) for f, n, e in servers([planted])]
    assert len(found) == 1, found
    problems = owner_problems(found)
    with pytest.raises(AssertionError):
        assert problems == [], problems
    assert "nexus-shared is in token mode and declares an owner" in problems[0], problems


# ---------------------------------------------------------------- M5: the launcher's advice (W16's verifier, S8)

SETTING = re.compile(r"\bNEXUS_[A-Z_]+\b")
REFUSED_BY_THE_LAUNCHER = {
    "an owner in token mode": {MODE: "token", OWNER_SETTING: OWNER},
    "a host list with a wildcard": {"NEXUS_ALLOWED_HOSTS": "*.example.test"},
    "a mode that names none": {MODE: "tokn"},
    "a mode the marker does not allow": {MODE: "token", REQUIRED: "proxy"},
    "a marker that names no mode": {MODE: "proxy", REQUIRED: "prxy"},
}


def advice_problems(reason: str, printed: str) -> list:
    """The settings the launcher's advice names beyond the ones its refusal names."""
    advice = printed.replace(reason, "")
    return sorted(set(SETTING.findall(advice)) - set(SETTING.findall(reason)))


@pytest.mark.parametrize("what", sorted(REFUSED_BY_THE_LAUNCHER))
def test_m5_the_default_launch_advises_on_the_setting_it_refused_and_no_other(what, monkeypatch, capsys):
    import start
    from backend.identity import auth_config_reason
    settings = REFUSED_BY_THE_LAUNCHER[what]
    for key in (MODE, OWNER_SETTING, REQUIRED, "NEXUS_IDENTITY_HEADER", "NEXUS_ALLOWED_HOSTS"):
        monkeypatch.delenv(key, raising=False)
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    reason = auth_config_reason()
    assert reason, f"non-vacuity: {what} is no refusal"
    with pytest.raises(SystemExit) as left:
        start.step_auth()
    printed = capsys.readouterr().out
    assert left.value.code == 2 and reason in printed, printed
    assert advice_problems(reason, printed) == [], printed


def test_m5_the_check_advises_on_the_setting_it_refused_and_no_other(tmp_path):
    from backend.identity import auth_config_reason
    settings = {MODE: "token", OWNER_SETTING: OWNER, "LLM_BACKEND": "stub"}
    reason = auth_config_reason(settings)
    done = _proc.run([sys.executable, str(START), "--check", "--data-root", str(tmp_path / "root")], cwd=REPO,
                     env=_env(tmp_path, **settings), stdin=_proc.subprocess.DEVNULL, capture_output=True, text=True,
                     encoding="utf-8", errors="replace", timeout=180)
    assert done.returncode == 2 and reason in done.stdout, done.stdout[-1500:]
    assert advice_problems(reason, done.stdout[done.stdout.index(reason):]) == [], done.stdout[-1500:]


def test_m5_witness_advice_that_names_another_setting_is_named():
    reason = "NEXUS_ALLOWED_HOSTS holds a wildcard"
    printed = f"  x  {reason}\n  ->  fix NEXUS_AUTH_MODE (token or proxy) or NEXUS_IDENTITY_HEADER\n"
    assert advice_problems(reason, printed) == ["NEXUS_AUTH_MODE", "NEXUS_IDENTITY_HEADER"]
    assert advice_problems(reason, f"  x  {reason}\n  ->  change the setting named above\n") == []


# ---------------------------------------------------------------- M4: the interceptor

def test_m4_the_interceptor_reads_the_same_rule(tmp_path):
    from backend import identity
    from backend.intercept import config as iconfig
    settings = {"NEXUS_INTERCEPT_UPSTREAM": "http://127.0.0.1:9", "NEXUS_INTERCEPT_DATA_ROOT": str(tmp_path / "r"),
                MODE: "token", OWNER_SETTING: OWNER}
    with pytest.raises(iconfig.ConfigRefused) as refused:         # its own class: the command prints it and exits 2
        iconfig.load(settings)
    said = str(refused.value)
    assert said == f"owner_without_proxy: {identity.auth_config_reason(settings)}", said
    assert OWNER not in said
    assert iconfig.load({**settings, MODE: "proxy"}).identity.mode == "proxy", "non-vacuity: proxy mode loads"
    marked = {**settings, OWNER_SETTING: "", REQUIRED: "proxy"}                  # the marker's rule (M10), by its name
    with pytest.raises(iconfig.ConfigRefused) as refused:
        iconfig.load(marked)
    assert str(refused.value) == f"auth_mode_not_allowed: {identity.auth_config_reason(marked)}", str(refused.value)
    assert REQUIRED in str(refused.value)


# ---------------------------------------------------------------- M6: what the pages say of the hosted profile

#: The verifier's unconfirmed point: a hosted service edited into token mode with its tester unset starts, so no page
#: may say the hosted profile cannot start without proxy mode unless it says which services.
HOSTED_CLAIM = re.compile(r"hosted\s+profile[^.]{0,120}does\s+not\s+start\s+without\s+proxy\s+mode", re.I)


def hosted_claim_problems(pages: dict) -> list:
    out = []
    for rel, text in sorted(pages.items()):
        for s in re.split(r"(?<=[.!?])\s+", " ".join(text.replace("`", "").split())):
            if HOSTED_CLAIM.search(s) and not re.search(r"\b(?:is set|unset|set\b)", s):
                out.append(f"{rel}: {s[:120]!r}")
    return out


M6_PAGES = ("THREAT_MODEL.md", "SECURITY.md", "CLAUDE.md", "CHANGELOG.md", "docs/SECURITY_MAPPING.md", "docs/DEPLOY.md")


def held(rel: str) -> bool:
    """Whether this tree holds a page. M6 and M7 read the pages their tree holds: the public snapshot holds no
    CLAUDE.md and nothing under run/ (run/public/build_public.py), and `public/v5`'s own suite, built from `e9bee32`,
    failed both on CLAUDE.md."""
    return bool(tracked(rel))


def read_page(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def m6_failures(present=held, read=read_page) -> list:
    pages = {rel: read(rel) for rel in M6_PAGES if present(rel)}
    if not {"THREAT_MODEL.md", "SECURITY.md", "docs/DEPLOY.md"} <= set(pages):
        return [f"non-vacuity: M6 reads {sorted(pages)}"]
    return hosted_claim_problems(pages)


def test_m6_no_page_says_the_hosted_profile_cannot_start_without_proxy_mode_of_every_service():
    assert m6_failures() == []


def test_m6_witness_the_unqualified_sentence_is_named():
    found = hosted_claim_problems({"a page": "An owner in token mode is refused, so the hosted profile, each of whose "
                                             "services declares its tester, does not start without proxy mode."})
    assert len(found) == 1, found


# ---------------------------------------------------------------- M7: the hosted profile as shipped (W16's delta check)

#: As shipped every hosted service runs in proxy mode (`tests/test_w4_hosted.py` holds the file to it), so one whose
#: tester is not set starts and answers 403, owner not set. Token mode is an edited file's: a page that says an unset
#: tester starts a service in token mode says it of the shipped file unless it says the file was edited.
# The not-set word governs the tester or the owner, never the mode's setting (W16's third delta check: "NEXUS_AUTH_MODE
# unset or empty runs token mode, and an owner set there is refused at start" is true and was named).
_UNSET = r"(?:unset|empty|taken\s+out|not\s+set|left\s+blank)"
NOT_SET = re.compile(rf"\b(?:tester|owner)(?:'s|s)?\b(?:\s+\S+){{0,6}}?\s+{_UNSET}\b"
                     rf"|\b{_UNSET}\s+(?:tester|owner)|\b(?:no|without\s+(?:a|an|its))\s+(?:tester|owner)\b", re.I)
# W16's second delta check: "falls back to token mode", "token-mode", and a sentence of the owner, not the tester.
STARTS_IN_TOKEN_MODE = re.compile(r"\b(?:starts?|runs?|comes?\s+up|launch(?:es)?|falls?\s+back|defaults?|switch(?:es)?|"
                                  r"reverts?)\b[^.;]{0,40}\btoken[\s-]+mode\b", re.I)
#: The edit must be the claim's own: in its clause, and an edit into token mode. "...starts in token mode; an edited file is yours"
#: says the shipped file starts so (the mutant that survived D1's first run).
EDITED_INTO = re.compile(r"\bedit(?:ed|s|ing)?\s+(?:\w+\s+){0,3}?(?:into|to)\s+token\b", re.I)
SHIPPED_PAGES = ("THREAT_MODEL.md", "SECURITY.md", "CLAUDE.md", "CHANGELOG.md", "docs/SECURITY_MAPPING.md",
                 "docs/DEPLOY.md", "run/releases/v1.3.0.md")


def unedited_token_mode_problems(pages: dict) -> list:
    out = []
    for rel, text in sorted(pages.items()):
        for s in re.split(r"(?<=[.!?])\s+", " ".join(text.replace("`", "").split())):
            if not NOT_SET.search(s):
                continue
            if any(STARTS_IN_TOKEN_MODE.search(c) and not EDITED_INTO.search(c) for c in re.split(r"[;:]", s)):
                out.append(f"{rel}: {s[:140]!r}")
    return out


def m7_failures(present=held, read=read_page) -> list:
    pages = {rel: read(rel) for rel in SHIPPED_PAGES if present(rel)}
    speaking = [rel for rel, text in pages.items() if "tester" in text and "token mode" in " ".join(text.split())]
    print(f"\nM7 population: {len(pages)} pages; speaking of testers and token mode: {sorted(speaking)}")
    must = {"THREAT_MODEL.md", "docs/SECURITY_MAPPING.md", "CLAUDE.md"} & set(pages)    # each the tree holds
    if not {"THREAT_MODEL.md", "docs/SECURITY_MAPPING.md"} <= must or not must <= set(speaking):
        return [f"non-vacuity: of {sorted(must)}, these speak of testers and token mode: {sorted(speaking)}"]
    return unedited_token_mode_problems(pages)


def test_m7_no_page_says_a_shipped_hosted_service_starts_in_token_mode():
    assert m7_failures() == []


def published(names) -> set:
    """Of `names`, the pages the public snapshot holds, by the builder's own lists (run/public/build_public.py)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_public_for_m6_m7", REPO.joinpath("run", "public", "build_public.py"))
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    return {n for n in names if n in builder.ROOT_FILES or n in builder.DOCS or n in builder.OVERLAID
            or n in builder.DATA or (n.startswith(builder.FOLDERS) and n not in builder.PRIVATE_INSIDE)}


@pytest.mark.skipif(not REPO.joinpath("run", "public", "build_public.py").exists(),
                    reason="the public snapshot holds no builder: there M6 and M7 run on the pages it holds")
def test_m6_and_m7_hold_on_the_pages_the_public_snapshot_holds():
    """Both, run on exactly the pages the public snapshot holds (the builder's own lists), which leave some out."""
    pages = set(M6_PAGES) | set(SHIPPED_PAGES)
    public = published(pages)
    assert public < pages and {"THREAT_MODEL.md", "SECURITY.md", "docs/SECURITY_MAPPING.md"} <= public, sorted(public)

    def as_the_snapshot_reads(rel: str) -> str:     # a page the snapshot does not hold is not there to read
        if rel not in public:
            raise FileNotFoundError(rel)
        return read_page(rel)
    assert m6_failures(lambda rel: rel in public, as_the_snapshot_reads) == []
    assert m7_failures(lambda rel: rel in public, as_the_snapshot_reads) == []


def test_m6_and_m7_witness_a_tree_that_holds_none_of_their_pages_is_named():
    """Reading what the tree holds must not let either pass on nothing."""
    for failures in (m6_failures(lambda rel: False), m7_failures(lambda rel: False)):
        assert len(failures) == 1 and failures[0].startswith("non-vacuity"), failures


def test_m7_witness_the_sentence_in_other_words_is_named_and_an_edited_file_is_not():
    said = {"a page": "A hosted service left without a tester comes up in token mode, bound to loopback in its pod."}
    assert len(unedited_token_mode_problems(said)) == 1, unedited_token_mode_problems(said)
    edited = {"a page": "A hosted service edited into token mode with its tester unset starts in token mode."}
    assert unedited_token_mode_problems(edited) == []
    elsewhere = {"a page": "With its tester unset, one starts in token mode; a file edited into token mode is yours."}
    assert len(unedited_token_mode_problems(elsewhere)) == 1, "an edit in another clause excused the claim"
    unless = {"a page": "Unless you edit the tester's line, a hosted service left unset starts in token mode."}
    assert len(unedited_token_mode_problems(unless)) == 1, "an edit that is not into token mode excused the claim"


#: The second delta check's paraphrases, written against D1's rule, which passed each (its finding 5).
M7_PARAPHRASES = ("A hosted service whose tester is unset falls back to token mode.",
                  "A hosted service whose tester is unset starts in token-mode.",
                  "A hosted service with no owner set starts in token mode.")


@pytest.mark.parametrize("sentence", M7_PARAPHRASES)
def test_m7_witness_the_second_checks_paraphrases_are_named(sentence):
    assert len(unedited_token_mode_problems({"a page": sentence})) == 1, sentence


def test_m7_witness_the_modes_setting_unset_is_not_a_tester_unset():
    said = {"a page": "NEXUS_AUTH_MODE unset or empty runs token mode, and an owner set there is refused at start."}
    assert unedited_token_mode_problems(said) == []


# ---------------------------------------------------------------- M8, M9: what a shipped service answers (W16's second delta check)

def tester_env_unset() -> dict:
    """nexus-t1's environment as the shipped compose file gives it with nothing set: no owner, no declared name."""
    from tests.test_w4_hosted import compose_file, resolved
    return {k: resolved(v) for k, v in compose_file()["services"]["nexus-t1"]["environment"].items()}


def test_m8_as_shipped_a_service_whose_tester_is_unset_accepts_no_request_through_its_proxy(tmp_path, monkeypatch):
    """The Host rule stands outside the identity gate and spares no path: the proxy's name is refused until the
    tester's hosts declare it, and then every request but the health checks is refused for want of an owner."""
    from fastapi.testclient import TestClient
    from backend import identity
    from tests.test_w16_host_rule import _app
    env = tester_env_unset()
    assert (env["NEXUS_AUTH_MODE"], env["NEXUS_OWNER_IDENTITY"], env["NEXUS_ALLOWED_HOSTS"]) == ("proxy", "", ""), env
    header, name = env["NEXUS_IDENTITY_HEADER"], "nexus-t1.example.ts.net"
    monkeypatch.setenv("NEXUS_IDENTITY_HEADER", header)
    proxied = {"host": name, header: "t1@example.org"}
    for folder, declared in (("shipped", ""), ("declared", name)):
        (tmp_path / folder).mkdir()
        client = TestClient(_app(tmp_path / folder, monkeypatch, mode="proxy", owner=None, declared=declared),
                            client=("127.0.0.1", 50000))
        for path in ("/healthz", "/cortex/stats", "/"):
            r = client.get(path, headers=proxied)
            if not declared:
                assert r.status_code == 403 and r.json().get("refused") == identity.HOST_REFUSAL, (path, r.text[:160])
            elif path == "/healthz":
                assert r.status_code == 200, (path, r.status_code, r.text[:160])        # the health checks answer
            else:
                assert r.status_code == 403 and "owner not set" in r.text, (path, r.status_code, r.text[:160])


#: A page that says a tester's service refuses every request with "owner not set" names the Host rule's refusal
#: too: the proxy's name is refused first, until the tester's hosts declare it (the second delta check's finding 1).
#: The tester may be named anywhere in the paragraph (a bullet's first sentence, a comment block), and the YAML files
#: say it in comments (the third check's; D3's mutants: a bullet that names the tester three sentences up).
OWNER_NOT_SET_SAID = re.compile(r"\bowner\s+not\s+set\b", re.I)
# The claim itself: every request answered with "owner not set", near together. A description of the identity gate's
# rules in order ("holds every request but /health and /healthz, in this order: ... else 403 owner not set") is the
# gate's, and true.
EVERY_REQUEST_OWNER_NOT_SET = re.compile(r"\b(?:every|each|all|any)\s+(?:\w+\s+){0,2}?requests?\b[^.]{0,60}?"
                                         r"\bowner\s+not\s+set\b", re.I)
HOST_REFUSAL_SAID = re.compile(r"host_not_allowed|NEXUS_T\w*_HOSTS|proxy's\s+name|its\s+name\s+refused", re.I)
TESTER_SAID = re.compile(r"\btesters?\b|\bnexus-t\w+|NEXUS_T\w*_OWNER", re.I)
ANSWER_PAGES = SHIPPED_PAGES + ("docker-compose.yml", "deploy/cloud-init.yaml", "deploy/tailscale.md",
                                "deploy/cloudflare-access.md")


def _sentences(text: str) -> list:
    flat = " ".join(re.sub(r"^\s*#\s?", "", line) for line in text.replace("`", "").splitlines())
    return [s for s in re.split(r"(?<=[.!?])\s+", " ".join(flat.split())) if s]


def answer_problems(pages: dict) -> list:
    out = []
    for rel, text in sorted(pages.items()):
        for paragraph in re.split(r"\n\s*(?:#\s*)?\n", text):
            said = _sentences(paragraph)
            if not TESTER_SAID.search(" ".join(said)):
                continue
            out += [f"{rel}: {s[:140]!r}" for s in said if EVERY_REQUEST_OWNER_NOT_SET.search(s)
                    and not HOST_REFUSAL_SAID.search(s)]
    return out


def test_m9_a_page_that_says_what_an_unset_testers_service_answers_names_the_host_rule():
    pages = {rel: (REPO / rel).read_text(encoding="utf-8") for rel in ANSWER_PAGES if (REPO / rel).exists()}
    speaking = sorted(rel for rel, text in pages.items() if OWNER_NOT_SET_SAID.search(" ".join(_sentences(text))))
    print(f"\nM9 population: {len(pages)} pages; saying owner not set: {speaking}")
    assert {"THREAT_MODEL.md", "docs/SECURITY_MAPPING.md", "docs/DEPLOY.md", "docker-compose.yml"} <= set(speaking), \
        "non-vacuity"
    assert answer_problems(pages) == []


def test_m9_witness_the_answer_without_the_host_rule_is_named():
    said = {"a page": "An unset tester's NEXUS answers every proxied request with 403, owner not set."}
    assert len(answer_problems(said)) == 1, answer_problems(said)
    # The third check's shape: the tester named in the sentence before, and a YAML comment.
    before = {"a page": "nexus-t2 is the second tester's NEXUS. With no owner set it refuses every request (403 owner not set)."}
    assert len(answer_problems(before)) == 1, answer_problems(before)
    comment = {"a.yml": "x:\n  # nexus-t3: unset, every request is refused with 403 owner not\n  # set.\n  y: 1\n"}
    assert len(answer_problems(comment)) == 1, answer_problems(comment)
    bullet = {"a page": "- One NEXUS per tester. Each answers one login. A request with another gets 403. With no owner set,\n"
                        "  every request gets 403 owner not set.\n"}
    assert len(answer_problems(bullet)) == 1, answer_problems(bullet)


# ---------------------------------------------------------------- M10: the hosted services' marker (W16-B33, option a)

@pytest.mark.parametrize("settings, refused", [
    ({MODE: "token", REQUIRED: "proxy"}, True),
    ({REQUIRED: "proxy"}, True),                                     # the mode unset is token
    ({MODE: " Token ", REQUIRED: " Proxy\t"}, True),
    ({MODE: "proxy", REQUIRED: "token"}, True),                      # the marker names the one mode, either way
    ({MODE: "token", REQUIRED: "proxy", OWNER_SETTING: OWNER}, True),
    ({MODE: "proxy", REQUIRED: "proxy"}, False),
    ({MODE: "proxy", REQUIRED: "PROXY", OWNER_SETTING: OWNER}, False),
    ({MODE: "token", REQUIRED: "token"}, False),
    ({MODE: "token", REQUIRED: ""}, False),
    ({MODE: "token", REQUIRED: " \t "}, False),
    ({MODE: "token"}, False),
], ids=["token-under-proxy", "unset-under-proxy", "spelt-loosely", "proxy-under-token", "token-and-an-owner",
        "proxy-under-proxy", "proxy-and-an-owner", "token-under-token", "an-empty-marker", "a-marker-of-spaces",
        "no-marker"])
def test_m10_a_required_mode_refuses_every_other_mode_at_start(settings, refused):
    from backend.identity import AuthModeNotAllowed, auth_config_reason, identity_config
    reason = auth_config_reason(settings)
    if not refused:
        assert reason is None, reason
        assert identity_config(settings).mode in ("token", "proxy")
        return
    assert reason is not None, "a mode the marker does not allow was accepted"
    assert MODE in reason and REQUIRED in reason, reason
    assert OWNER not in reason and OWNER.split("@")[0] not in reason, "the refusal echoes the owner's value"
    with pytest.raises(AuthModeNotAllowed) as raised:                # read before the owner rule: its own name
        identity_config(settings)
    assert str(raised.value) == reason


@pytest.mark.parametrize("value", ["prxy", "proxy,token", "hosted", "1", "none"])
def test_m10_a_marker_that_names_no_mode_is_refused_by_name(value):
    from backend.identity import AuthModeNotAllowed, auth_config_reason, identity_config
    for mode in ("proxy", "token"):
        settings = {MODE: mode, REQUIRED: value}
        reason = auth_config_reason(settings)
        assert reason is not None and REQUIRED in reason and "proxy" in reason and "token" in reason, (mode, reason)
        with pytest.raises(AuthModeNotAllowed):
            identity_config(settings)


def marker_problems(found: list) -> list:
    """Every shipped server the marker's rule reads wrongly: one in proxy mode that carries no `proxy` marker (the
    hosted profile's, each one tester's), and one whose own environment, as shipped, is refused."""
    from backend.identity import auth_config_reason
    out = []
    for path, name, env in found:
        if (env.get(MODE) or "").strip().lower() == "proxy" and (env.get(REQUIRED) or "").strip().lower() != "proxy":
            out.append(f"{path}:{name} is in proxy mode and carries no marker: edited into token mode it would start")
        reason = auth_config_reason({k: resolved(v) for k, v in env.items()})     # compose's defaults, as it gives them
        if reason is not None:
            out.append(f"{path}:{name} would not start as shipped: {reason[:80]}")
    return out


def test_m10_each_hosted_service_carries_the_marker_and_every_shipped_server_starts_as_shipped():
    found = servers(compose_files())
    marked = [f"{f}:{n}" for f, n, e in found if (e.get(REQUIRED) or "").strip()]
    print(f"\nM10 population: {len(found)} shipped server(s); carrying the marker: {marked}")
    assert len(hosted()) >= 1 and len(token_mode()) >= 1, "a population of zero"
    assert marker_problems(found) == []
    assert sorted(marked) == sorted(f"{f}:{n}" for f, n, _e in hosted()), "the marker is the hosted services' alone"


@pytest.mark.parametrize("plant, said", [
    ("      NEXUS_AUTH_MODE: proxy\n", "is in proxy mode and carries no marker"),
    ("      NEXUS_HOST: 0.0.0.0\n      NEXUS_AUTH_MODE_REQUIRED: proxy\n", "would not start as shipped"),
], ids=["a-proxy-mode-service-with-no-marker", "a-token-mode-service-that-carries-proxy"])
def test_m10_witness_a_service_the_marker_reads_wrongly_is_named(tmp_path, plant, said):
    planted = tmp_path / "docker-compose.planted.yml"
    planted.write_text("services:\n  nexus-planted:\n    image: ghcr.io/slickfish/talima:latest\n    environment:\n"
                       + plant, encoding="utf-8")
    found = servers([planted])
    assert len(found) == 1, found
    problems = marker_problems(found)
    with pytest.raises(AssertionError):
        assert problems == [], problems
    assert any(said in p for p in problems), problems


def test_m10_each_hosted_service_in_token_mode_with_its_tester_unset_is_refused_by_the_reason_and_the_factory(capsys):
    """W16-B33: the case the owner rule does not reach. The tester is unset, so no owner is declared, and the mode
    is put to token: before the marker this started, bound to loopback inside its pod."""
    from backend.identity import EXIT_AUTH_CONFIG, auth_config_reason
    from backend.server import create_app
    found = hosted()
    assert found, "a population of zero: the hosted profile's servers were not found"
    for path, name, env in found:
        unset = {**env, OWNER_SETTING: ""}
        assert auth_config_reason(unset) is None, f"{path}:{name} is refused as shipped: non-vacuity"
        in_token_mode = {**unset, MODE: "token"}
        reason = auth_config_reason(in_token_mode)
        assert reason is not None and REQUIRED in reason and MODE in reason, f"{path}:{name} starts in token mode"
        with environment({**in_token_mode, "NEXUS_API_TOKEN": "w16-mfa-token", "PATH": os.environ.get("PATH", "")}):
            with pytest.raises(SystemExit) as left:                  # the factory, called as uvicorn calls it
                create_app()
        said = capsys.readouterr().err
        assert left.value.code == EXIT_AUTH_CONFIG and reason in said and "Nothing was opened" in said, said


def test_m10_the_launch_refuses_a_hosted_service_in_token_mode_with_its_tester_unset(tmp_path):
    """The launch, on a real socket, with the first hosted service's own settings and no owner: in token mode it is
    refused (exit 2, nothing opened); in proxy mode it serves; and with the marker taken out it serves in token
    mode, which is what the pages declare of an editor who removes both (run/specs/W16-B33.md F3)."""
    path, name, env = hosted()[0]
    keep = (MODE, REQUIRED, "NEXUS_IDENTITY_HEADER", "NEXUS_HOST", "NEXUS_ALLOWED_HOSTS")
    settings = {k: v for k, v in env.items() if k in keep}
    assert settings.get(REQUIRED), "non-vacuity: the shipped service carries the marker"
    settings.update({OWNER_SETTING: "", "LLM_BACKEND": "stub"})
    cases = {"token": {**settings, MODE: "token"}, "proxy": {**settings, MODE: "proxy"},
             "token-unmarked": {**{k: v for k, v in settings.items() if k != REQUIRED}, MODE: "token"}}
    outcomes = {}
    for case, its in cases.items():
        root, port = tmp_path / case / "root", _free_port()
        (tmp_path / case).mkdir()
        child = _Child([sys.executable, str(START), "--serve", "--port", str(port), "--data-root", str(root)], cwd=REPO,
                       env=_env(tmp_path / case, **its))
        state = child.wait_until(port, timeout=120)
        code = child.stop()
        outcomes[case] = (state, code, child.output(), root)
    state, code, out, root = outcomes["token"]
    print(f"\nM10 ({path}:{name}) token mode: {state}, exit {code}; proxy mode: {outcomes['proxy'][0]}; "
          f"token mode with the marker taken out: {outcomes['token-unmarked'][0]}")
    assert state == "exited" and code == 2, f"the launch served a hosted service in token mode: {state}, exit {code}\n{out[-1500:]}"
    assert REQUIRED in out and "nothing was launched" in out, out[-1500:]
    assert not root.exists(), f"a refused launch made the data root: {sorted(p.name for p in root.iterdir())}"
    assert outcomes["proxy"][0] == "serving", f"non-vacuity: proxy mode did not serve\n{outcomes['proxy'][2][-1500:]}"
    assert outcomes["token-unmarked"][0] == "serving", \
        f"the marker is what refuses: without it the same settings serve\n{outcomes['token-unmarked'][2][-1500:]}"


# ---------------------------------------------------------------- M11: no page says the edit starts (W16-B33)

#: Since the marker, a hosted service edited into token mode does not start, its tester set or not. A sentence of
#: such an edit says so (it does not start, is refused), or names the marker (what taking it out means).
EDIT_ANSWERED = re.compile(r"\b(?:does|do|did|will)\s+not\s+start\b|\bnot\s+start\b|\brefus(?:es|ed|al)\b|"
                           r"NEXUS_AUTH_MODE_REQUIRED|\bmarker\b", re.I)


def edited_start_problems(pages: dict) -> list:
    out = []
    for rel, text in sorted(pages.items()):
        for s in re.split(r"(?<=[.!?])\s+", " ".join(text.replace("`", "").split())):
            if EDITED_INTO.search(s) and not EDIT_ANSWERED.search(s):
                out.append(f"{rel}: {s[:140]!r}")
    return out


def test_m11_no_page_says_a_hosted_service_edited_into_token_mode_starts():
    pages = {rel: read_page(rel) for rel in SHIPPED_PAGES if held(rel)}
    speaking = sorted(rel for rel, text in pages.items() if EDITED_INTO.search(" ".join(text.replace("`", "").split())))
    print(f"\nM11 population: {len(pages)} pages; speaking of the edit: {speaking}")
    assert {"THREAT_MODEL.md", "docs/SECURITY_MAPPING.md"} <= set(speaking), "non-vacuity"
    assert edited_start_problems(pages) == []


@pytest.mark.parametrize("sentence", [
    # THREAT_MODEL.md's own, until W16-B33 (a)
    "Edited into token mode with its tester unset, one starts in token mode, bound to loopback inside its pod; an "
    "edited file is yours (BACKLOG W16-B33).",
    "A hosted service whose mode is edited to token comes up when its tester is unset.",
])
def test_m11_witness_a_sentence_that_says_the_edit_starts_is_named(sentence):
    found = edited_start_problems({"a page": sentence})
    with pytest.raises(AssertionError):
        assert found == [], found
    assert len(found) == 1, found
