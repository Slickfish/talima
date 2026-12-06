"""W16 part 6d (run/specs/W16.md E25, E26; W16's row Application control): every file a release carries is attested,
the image is signed, and a release with an unattested file is not created.

The release workflow cannot run here: its attestations are GitHub's and exist for a public repository's own run.
What can be held here is held four ways: the gate's decision, by a script that runs anywhere; the gate's place in
the workflow, by running the workflow's own two steps as a runner starts them, against a stand-in for `gh`; the
workflow's shape, read as YAML; and, in tests/test_public_names.py (P3) and tests/test_release_tag.py (T2), the
image job character for character and the tag job's two refusals.

WHAT IS HELD
    R1  `scripts/release_assets.py verify`: for every file under the folder it asks whether the file is attested
        and prints the file's name, its sha256 and the answer. Exit 0 only when every file is; 1 when one is not
        (it is named, and the others are still listed), when two files carry one name, or when there is no file;
        2 when nothing could be verified (no `gh`; arguments that are not a repository, a workflow, a tag). What it
        asks is GitHub's own check, `gh attestation verify FILE --repo R --signer-workflow R/<workflow>
        --source-ref refs/tags/<tag>`, run here against a stand-in on PATH (POSIX).
    R2  THE WITNESS (the row's: an unattested asset). The release job's own two steps, their text read from the
        workflow and run by bash as a runner starts it, one after the other, the second only if the first
        succeeded: with every file attested the release is created once, with every file; with one file planted
        among them that nothing attested, the first step fails, names it, and `gh release create` is never run.
        The same for a file altered after it was attested, and for a file whose name another file also carries.
    R3  The workflow's shape (YAML). The job `attest` waits for every job that uploads a file and the job
        `release` waits for it and for each of them; `attest` runs no command and no checkout, only the download
        and GitHub's attest action over the whole folder, gated off a dry run; in `release` the files are
        downloaded once, the gate runs before the creating step with the same condition, over the folder the
        release is created from, and no step of the job may fail and go on.
    Witnesses to R3: a job that uploads and that `attest` does not wait for; the gate after the creating step; the
        gate under another condition; a step allowed to fail; a second download between the gate and the release;
        a command in the attest job; an attestation of some of the files only; a release created from another
        folder; the gate's own exit discarded.
    R4  The published sha256 (the operator's ruling of 26 November names it as one of the verification route's
        three legs, for binaries, bundles and the image alike; before R4 only the bundles had one). The gate
        writes the sha256 of every file it verified, one line a file as `sha256sum` writes them, and only when
        every file verified: a list left by an earlier run is removed first, and a list that cannot be written
        releases nothing. The creating step puts that list under the release's notes, so the notes give the
        sha256 of exactly the files the release carries, each computed by the job that verified it.
    Witnesses to R4: a refusal leaves no list, and removes a stale one; a list that cannot be written (a folder
        in its place; its own folder missing); a creating step that gives the notes without the list (the step
        as it was) publishes no sha256, and is named; a gate that writes no list, and a gate whose exit is
        discarded: the creating step fails and NO release is created. In the shape: no notes at all, notes read
        from another file, notes left to GitHub to write, a second set of notes beside the file, another list
        than the gate's, a second `gh release` line.
WHAT IS NOT HELD
    GitHub's side: that the attest action attests what it is given, that `gh attestation verify` refuses what was
    not attested, and what a runner does between two steps. That cosign signs and verifies as its page says (the
    binary was run here against a local registry with a key of this machine's; keyless signing needs GitHub's id
    token). The first release of v1.1.0 on the public repository is where all of that is first seen.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import stat
import sys

import pytest
import yaml

from tests import _proc
from tests._tracked import REPO

SCRIPT = REPO / "scripts" / "release_assets.py"
WORKFLOW = REPO / ".github" / "workflows" / "release.yml"
REPOSITORY, TAG = "Slickfish/talima", "v1.2.3"
ATTEST = "actions/attest@"
UPLOADS, DOWNLOADS = "actions/upload-artifact@", "actions/download-artifact@"
PUBLISHING = "env.DRYRUN == 'false'"
THE_GATE = ('python3 scripts/release_assets.py verify --dir assets --repository "$GITHUB_REPOSITORY" \\\n'
            '  --workflow .github/workflows/release.yml --tag "$RELEASE_TAG" \\\n'
            '  --sums "$RUNNER_TEMP/sha256sums.txt" | tee -a "$GITHUB_STEP_SUMMARY"\n')
THE_GATE_WITH_NO_LIST = ('python3 scripts/release_assets.py verify --dir assets --repository "$GITHUB_REPOSITORY" \\\n'
                         '  --workflow .github/workflows/release.yml --tag "$RELEASE_TAG" | tee -a "$GITHUB_STEP_SUMMARY"\n')
SUMS, NOTES = "sha256sums.txt", "notes.md"              # both under $RUNNER_TEMP
GATE_NAME = "Every file is attested by this workflow at this tag, or nothing is released"
CREATE_NAME = "Create the release with the bundles as assets"
AS_A_RUNNER_STARTS_BASH = ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c"]


def load_script():
    import importlib.util
    assert SCRIPT.is_file(), f"{SCRIPT} is missing"
    spec = importlib.util.spec_from_file_location("release_assets", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assets(root, extra: dict = None) -> tuple:
    """A folder as the release job downloads one (a folder an artifact), and the sha256 of every file in it."""
    files = {"nexus-bundle-windows-latest/nexus-1.2.3-windows.mcpb": b"bundle w",
             "nexus-bundle-windows-latest/nexus-1.2.3-windows.mcpb.sha256": b"sha w",
             "nexus-bundle-macos-latest/nexus-1.2.3-macos.mcpb": b"bundle m",
             "talima-verify-linux/talima-verify-linux": b"verifier",
             "nexus-image-list/nexus-v1.2.3-image.freeze.txt": b"pip==26.3\n",
             "nexus-image-audit/nexus-v1.2.3-image.cdx.json": b"{}",
             **(extra or {})}
    folder = root / "assets"
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    return folder, {sha256(folder / name) for name in files}


# ---------------------------------------------------------------- R1: the gate's decision

def _decide(script, folder, attested: set) -> tuple:
    said = []
    code = script.verify(folder, check=lambda path: (sha256(path) in attested, "no attestation for this digest"),
                         out=said.append, said_of=" by the stand-in")
    return code, "\n".join(said)


def test_r1_every_file_attested_is_said_by_name_and_digest_and_accepted(tmp_path):
    script = load_script()
    folder, digests = assets(tmp_path)
    code, said = _decide(script, folder, digests)
    assert code == 0 and said.splitlines()[-1] == "release assets: all 6 attested by the stand-in", said
    for path in script.files_under(folder):
        assert f"attested      {path.name}  sha256:{sha256(path)}" in said, path.name
    assert "NOT attested" not in said


def test_r1_witness_one_unattested_file_refuses_and_is_named_among_the_others(tmp_path):
    script = load_script()
    folder, digests = assets(tmp_path)
    planted = folder / "talima-intercept-linux" / "talima-intercept-linux"
    planted.parent.mkdir()
    planted.write_bytes(b"built by nobody this workflow knows")
    code, said = _decide(script, folder, digests)
    assert code == 1 and "REFUSED" in said.splitlines()[-1] and "Nothing is released" in said, said
    assert f"NOT attested  talima-intercept-linux  sha256:{sha256(planted)}" in said, said
    assert "1 of 7 not attested: talima-intercept-linux" in said, said
    assert sum(line.startswith("attested ") for line in said.splitlines()) == 6, "the others are still listed"


def test_r1_witness_a_file_altered_after_it_was_attested_refuses(tmp_path):
    script = load_script()
    folder, digests = assets(tmp_path)
    (folder / "talima-verify-linux" / "talima-verify-linux").write_bytes(b"verifier, with one byte more")
    code, said = _decide(script, folder, digests)
    assert code == 1 and "NOT attested  talima-verify-linux" in said, said


def test_r1_witness_nothing_to_release_and_one_name_twice_refuse(tmp_path):
    script = load_script()
    empty = tmp_path / "none" / "assets"
    empty.mkdir(parents=True)
    for folder in (empty, tmp_path / "no-such-folder"):
        code, said = _decide(script, folder, set())
        assert code == 1 and "REFUSED" in said and "no file" in said, said
    folder, digests = assets(tmp_path, {"elsewhere/talima-verify-linux": b"verifier"})
    code, said = _decide(script, folder, digests | {hashlib.sha256(b"verifier").hexdigest()})
    assert code == 1 and "talima-verify-linux" in said.splitlines()[-1] and "more than one file" in said, said


def test_r1_witness_a_check_that_fails_or_answers_anything_but_yes_is_not_a_yes(tmp_path):
    script = load_script()
    folder, _ = assets(tmp_path)

    def raises(path):
        raise OSError(13, "permission denied")
    for check in (raises, lambda path: (None, ""), lambda path: ("yes", ""), lambda path: (1, "")):
        said = []
        code = script.verify(folder, check=check, out=said.append)
        assert code == 1 and "NOT attested" in "\n".join(said), said

    def no_tool(path):
        raise script.NotVerified("gh is not on PATH")
    with pytest.raises(script.NotVerified):
        script.verify(folder, check=no_tool, out=lambda line: None)


POSIX_ONLY = pytest.mark.skipif(os.name != "posix", reason="the stand-in for gh is a script with a shebang, and the "
                                "workflow's steps are bash's; the gate's decision is held on every system above")
STAND_IN = """\
#!{python}
import hashlib, json, sys
words = sys.argv[1:]
open({log!r}, "a", encoding="utf-8").write(json.dumps(words) + "\\n")
if words[:2] == ["attestation", "verify"]:
    digest = hashlib.sha256(open(words[2], "rb").read()).hexdigest()
    if digest in {attested!r}:
        print("Loaded digest sha256:" + digest + "\\nVerification succeeded!")
        sys.exit(0)
    sys.stderr.write("Loading attestations from GitHub API failed\\n\\nError: HTTP 404: Not Found (no attestations found for subject)\\n")
    sys.exit(1)
if words[:2] == ["release", "create"]:
    sys.exit(0)
sys.exit(64)
"""


def stand_in(tmp_path, attested: set):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "gh.log"
    gh = bin_dir / "gh"
    gh.write_text(STAND_IN.format(python=sys.executable, log=str(log), attested=sorted(attested)), encoding="utf-8")
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    return bin_dir, log


def calls(log) -> list:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


@POSIX_ONLY
def test_r1_the_script_asks_github_about_each_file_for_this_repository_workflow_and_tag(tmp_path):
    folder, digests = assets(tmp_path)
    bin_dir, log = stand_in(tmp_path, digests)
    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
    done = _proc.run([sys.executable, str(SCRIPT), "verify", "--dir", str(folder), "--repository", REPOSITORY,
                      "--workflow", ".github/workflows/release.yml", "--tag", TAG],
                     capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=tmp_path, timeout=120)
    assert done.returncode == 0 and "release assets: all 6 attested by Slickfish/talima/.github/workflows/release.yml " \
        "at refs/tags/v1.2.3" in done.stdout, done.stdout + done.stderr
    made = calls(log)
    assert len(made) == 6 and all(c[:2] == ["attestation", "verify"] for c in made), made
    for call in made:
        assert call[3:] == ["--repo", REPOSITORY, "--signer-workflow", f"{REPOSITORY}/.github/workflows/release.yml",
                            "--source-ref", f"refs/tags/{TAG}"], call
    assert sorted(c[2] for c in made) == sorted(str(p) for p in folder.rglob("*") if p.is_file())


@POSIX_ONLY
@pytest.mark.parametrize("arguments, named", [
    (["--repository", "not a repository"], "is not a repository"),
    (["--tag", "latest"], "is not a release tag"),
    (["--tag", "v1.2.3; touch ran"], "is not a release tag"),
    (["--workflow", "../../elsewhere.yml"], "is not a workflow's path"),
    (["--gh", "no-such-gh-on-this-machine"], "is not on PATH"),
], ids=["no-repository", "no-tag", "a-command-in-the-tag", "another-file", "no-gh"])
def test_r1_witness_arguments_that_name_nothing_and_a_missing_gh_verify_nothing_and_exit_2(tmp_path, arguments, named):
    folder, digests = assets(tmp_path)
    bin_dir, log = stand_in(tmp_path, digests)
    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
    base = ["--dir", str(folder), "--repository", REPOSITORY, "--workflow", ".github/workflows/release.yml", "--tag", TAG]
    done = _proc.run([sys.executable, str(SCRIPT), "verify", *base, *arguments], capture_output=True, text=True,
                     encoding="utf-8", errors="replace", env=env, cwd=tmp_path, timeout=120)
    said = done.stdout + done.stderr
    assert done.returncode == 2 and named in said and "all 6 attested" not in said, said
    assert not (tmp_path / "ran").exists()


@POSIX_ONLY
def test_r1_witness_a_gh_that_does_not_answer_is_not_a_yes(tmp_path):
    folder, _digests = assets(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(60)\n", encoding="utf-8")
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
    only = tmp_path / "one"
    (only / "a").mkdir(parents=True)
    (only / "a" / "tool").write_bytes(b"x")
    done = _proc.run([sys.executable, str(SCRIPT), "verify", "--dir", str(only), "--repository", REPOSITORY,
                      "--workflow", ".github/workflows/release.yml", "--tag", TAG, "--timeout", "2"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=tmp_path, timeout=60)
    assert done.returncode == 1 and "NOT attested  tool" in done.stdout and "did not answer" in done.stdout, done.stdout


# ---------------------------------------------------------------- R2: the workflow's own two steps, as a runner runs them

def release_steps() -> tuple:
    steps = workflow()["jobs"]["release"]["steps"]
    gate = next(s for s in steps if s.get("name") == GATE_NAME)
    create = next(s for s in steps if s.get("name") == CREATE_NAME)
    return gate, create


def run_the_release(tmp_path, attested: set) -> tuple:
    """The release job's gate and then, only if it succeeded, its creating step: each step's own text as the
    workflow has it, and only when the gate's is THE_GATE character for character (anything else is refused
    before a shell is started)."""
    gate, create = release_steps()
    assert gate["run"] == THE_GATE and gate.get("if") == create.get("if") == PUBLISHING, "the steps are not the ones held"
    return run_two_steps(tmp_path, gate["run"], create["run"], attested)


def run_two_steps(tmp_path, gate_text: str, create_text: str, attested: set, assets_from=None) -> tuple:
    """Two steps' text, run one after the other by bash with the options a runner gives `shell: bash`, the second
    only if the first succeeded, in a folder laid out as the job's checkout is (`assets/`, and `scripts/` as the
    repository has it), with a stand-in for gh. (the first's exit, the second's or None when it was not run, gh's
    calls, what was printed). `assets_from`: a folder of assets made elsewhere, copied in as this job's."""
    gate, create = {"run": gate_text}, {"run": create_text}
    tmp_path.mkdir(parents=True, exist_ok=True)
    if assets_from is not None:
        shutil.copytree(assets_from, tmp_path / "assets")
    (tmp_path / "scripts").symlink_to(REPO / "scripts", target_is_directory=True)
    bin_dir, log = stand_in(tmp_path, attested)
    summary = tmp_path / "summary.md"
    env = {"PATH": str(bin_dir) + os.pathsep + os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""),
           "RELEASE_TAG": TAG, "DRYRUN": "false", "GH_TOKEN": "stand-in", "IMAGE_DIGEST": "sha256:" + "a" * 64,
           "GITHUB_REPOSITORY": REPOSITORY, "GITHUB_STEP_SUMMARY": str(summary), "RUNNER_TEMP": str(tmp_path),
           "HOME": str(tmp_path)}
    printed = ""
    first = _proc.run([*AS_A_RUNNER_STARTS_BASH, gate["run"]], env=env, cwd=tmp_path, capture_output=True, text=True,
                      encoding="utf-8", errors="replace", timeout=120)
    printed += first.stdout + first.stderr
    second = None
    if first.returncode == 0:                           # a runner starts the next step only when this one succeeded
        text = create["run"].replace("${{ github.repository }}", REPOSITORY)
        assert "${{" not in text, "an expression of the step is not filled in"
        done = _proc.run([*AS_A_RUNNER_STARTS_BASH, text], env=env, cwd=tmp_path, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=120)
        printed += done.stdout + done.stderr
        second = done.returncode
    return first.returncode, second, calls(log), printed


@POSIX_ONLY
def test_r2_with_every_file_attested_the_release_is_created_once_with_every_file(tmp_path):
    folder, digests = assets(tmp_path)
    gate, created, made, printed = run_the_release(tmp_path, digests)
    assert (gate, created) == (0, 0), printed
    creating = [c for c in made if c[:2] == ["release", "create"]]
    assert len(creating) == 1 and creating[0][2] == TAG and "--verify-tag" in creating[0], made
    carried = [word for word in creating[0] if word.startswith("assets/")]
    assert sorted(carried) == sorted("assets/" + p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
    assert [c[:2] for c in made].index(["release", "create"]) == 6, "every file is verified before the release is made"
    assert "all 6 attested" in (tmp_path / "summary.md").read_text(encoding="utf-8")


@POSIX_ONLY
@pytest.mark.parametrize("what, plant", [
    ("a file nothing attested, among the others",
     lambda folder: (folder / "nexus-bundle-macos-latest" / "extra-tool").write_bytes(b"slipped in")),
    ("a file altered after it was attested",
     lambda folder: (folder / "talima-verify-linux" / "talima-verify-linux").write_bytes(b"another binary")),
    ("a second file under a name already carried",
     lambda folder: ((folder / "other").mkdir(), (folder / "other" / "talima-verify-linux").write_bytes(b"verifier"))),
], ids=["an-unattested-file", "an-altered-file", "one-name-twice"])
def test_r2_witness_with_an_unattested_file_the_gate_fails_and_no_release_is_created(tmp_path, what, plant):
    folder, digests = assets(tmp_path)
    plant(folder)
    gate, created, made, printed = run_the_release(tmp_path, digests)
    assert gate != 0 and created is None, (what, gate, created, printed)
    assert not [c for c in made if c[:2] == ["release", "create"]], f"{what}: a release was created: {made}"
    assert "REFUSED" in printed and "Nothing is released" in printed, printed
    assert "REFUSED" in (tmp_path / "summary.md").read_text(encoding="utf-8"), "the refusal is in the run's summary"


@POSIX_ONLY
def test_r2_witness_a_gate_whose_exit_is_discarded_releases_the_unattested_file(tmp_path, monkeypatch):
    """Why R3 holds the gate's text, and that R2's harness can see a release being created with a planted file in
    it. With the gate's exit discarded alone the release is still not created, because a gate that refused wrote
    no list for the creating step to publish (R4: a second lock, not the first). With the exit discarded and a
    list written by hand, the same two steps create the release with the planted file in it. The harness refuses
    to run either text as the workflow's, and R3 names it."""
    folder, digests = assets(tmp_path)
    (folder / "extra-tool").write_bytes(b"slipped in")
    gate, create = release_steps()
    discarded = gate["run"].rstrip("\n") + " || true\n"
    first, second, made, printed = run_two_steps(tmp_path / "one", discarded, create["run"], digests, folder)
    assert first == 0 and second not in (0, None), (first, second, printed)
    assert not [c for c in made if c[:2] == ["release", "create"]], f"a release was created with no list: {made}"
    defeated = discarded + 'echo "by hand" > "$RUNNER_TEMP/sha256sums.txt"\n'
    first, second, made, printed = run_two_steps(tmp_path / "two", defeated, create["run"], digests, folder)
    creating = [c for c in made if c[:2] == ["release", "create"]]
    assert (first, second) == (0, 0) and len(creating) == 1 and "assets/extra-tool" in creating[0], (made, printed)
    for text_planted in (discarded, defeated):
        planted = copy.deepcopy(gate)
        planted["run"] = text_planted
        monkeypatch.setattr(sys.modules[__name__], "release_steps", lambda planted=planted: (planted, create))
        with pytest.raises(AssertionError, match="not the ones held"):
            run_the_release(tmp_path / "again", digests)
        wf = copy.deepcopy(workflow())
        wf["jobs"]["release"]["steps"][3]["run"] = text_planted
        assert "the gate's commands are not the ones held here (its exit must be the step's)" in shape_problems(wf)


# ---------------------------------------------------------------- R4: the published sha256

def sums_of(folder) -> str:
    """What the list must say: every file under the folder, by name, as `sha256sum` writes a line."""
    files = sorted((p for p in folder.rglob("*") if p.is_file()), key=lambda p: p.name)
    return "".join(f"{sha256(p)}  {p.name}\n" for p in files)


def test_r4_the_list_of_sha256_is_written_when_every_file_is_attested_one_line_a_file(tmp_path):
    """One line a file, by the file's name: the fixture holds one whose folder sorts last and whose name first."""
    script = load_script()
    folder, digests = assets(tmp_path, {"zz-the-last-artifact/a-first-name.bin": b"a binary"})
    listed = tmp_path / "out" / SUMS
    listed.parent.mkdir()
    said = []
    code = script.verify(folder, check=lambda path: (sha256(path) in digests, ""), out=said.append, sums=listed)
    assert code == 0, said
    written = listed.read_text(encoding="utf-8")
    assert written == sums_of(folder), written
    assert len(written.splitlines()) == 7 and written.splitlines()[0].endswith("  a-first-name.bin"), written
    assert "\r" not in listed.read_bytes().decode("utf-8"), "the list's line ends are LF on every system"


@pytest.mark.parametrize("stale", [False, True], ids=["no-list-before", "a-list-left-by-an-earlier-run"])
def test_r4_witness_a_refusal_leaves_no_list_and_removes_a_stale_one(tmp_path, stale):
    script = load_script()
    folder, digests = assets(tmp_path)
    listed = tmp_path / SUMS
    if stale:
        listed.write_text(sums_of(folder), encoding="utf-8")          # every file, as an earlier run verified them
    (folder / "extra-tool").write_bytes(b"slipped in")
    code = script.verify(folder, check=lambda path: (sha256(path) in digests, ""), out=lambda line: None, sums=listed)
    assert code == 1
    assert not listed.exists(), "a list is left where the creating step would read it, and nothing was verified"


@POSIX_ONLY
@pytest.mark.parametrize("where, asked", [("taken", 0), ("no-such-folder/sha256sums.txt", 6)],
                         ids=["a-folder-where-the-list-belongs", "a-folder-that-does-not-exist"])
def test_r4_witness_a_list_that_cannot_be_written_releases_nothing(tmp_path, where, asked):
    """A folder stands where the list belongs: refused before anything is asked of GitHub. The list's own folder
    does not exist: every file is asked about, and the run still ends not verified, never `all attested`."""
    folder, digests = assets(tmp_path)
    bin_dir, log = stand_in(tmp_path, digests)
    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
    (tmp_path / "taken").mkdir()
    done = _proc.run([sys.executable, str(SCRIPT), "verify", "--dir", str(folder), "--repository", REPOSITORY,
                      "--workflow", ".github/workflows/release.yml", "--tag", TAG, "--sums", str(tmp_path / where)],
                     capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=tmp_path, timeout=120)
    said = done.stdout + done.stderr
    assert done.returncode == 2 and "NOT verified" in said and "Nothing is released" in said, said
    assert "all 6 attested" not in said, "the last line said every file was attested, and the list was not written"
    assert len(calls(log)) == asked, calls(log)


def notes_problems(call: list, runner_temp, folder) -> list:
    """Every way a `gh release create` call does not publish the sha256 of each file it carries."""
    if "--notes-file" not in call:
        return ["the release's notes are not given as the file the list is written under"]
    given = call[call.index("--notes-file") + 1]
    if given != str(runner_temp / NOTES):
        return [f"the release's notes are read from {given}"]
    notes = (runner_temp / NOTES).read_text(encoding="utf-8")
    problems = []
    if not notes.startswith(f"NEXUS {TAG}. Image: ghcr.io/slickfish/talima:{TAG} (sha256:{'a' * 64}), signed"):
        problems.append("the notes do not open with the release's own line")
    published = [line[4:] for line in notes.splitlines() if line.startswith("    ")]
    wanted = sums_of(folder).splitlines()
    problems += [f"the notes do not give {line.split()[1]}'s sha256" for line in wanted if line not in published]
    problems += [f"the notes give a sha256 for {line.split()[-1]}, which the release does not carry"
                 for line in published if line not in wanted]
    carried = sorted(word.rsplit("/", 1)[-1] for word in call if word.startswith("assets/"))
    if carried != sorted(line.split()[1] for line in wanted):
        problems.append("the files the release carries are not the files the list names")
    return problems


@POSIX_ONLY
def test_r4_the_release_s_notes_give_the_sha256_of_every_file_it_carries(tmp_path):
    folder, digests = assets(tmp_path)
    gate, created, made, printed = run_the_release(tmp_path, digests)
    assert (gate, created) == (0, 0), printed
    creating = [c for c in made if c[:2] == ["release", "create"]]
    assert len(creating) == 1, made
    print(f"\nR4 population: {len(sums_of(folder).splitlines())} file(s), each with its sha256 in the notes")
    assert notes_problems(creating[0], tmp_path, folder) == []
    assert "--notes" not in creating[0], "a second set of notes is given beside the file"


@POSIX_ONLY
def test_r4_witness_a_creating_step_that_gives_the_notes_alone_publishes_no_sha256_and_is_named(tmp_path):
    """The step as it was before R4: the release is created, with every file, and no sha256 of any of them."""
    folder, digests = assets(tmp_path)
    gate, create = release_steps()
    lines = create["run"].splitlines(keepends=True)
    start = next(n for n, line in enumerate(lines) if line.startswith("{"))
    end = next(n for n, line in enumerate(lines) if line.startswith("}"))
    as_it_was = "".join(lines[:start] + lines[end + 1:]).replace(f'--notes-file "$RUNNER_TEMP/{NOTES}"', '--notes "$notes"')
    assert as_it_was != create["run"] and "--notes-file" not in as_it_was and SUMS not in as_it_was, as_it_was
    first, second, made, printed = run_two_steps(tmp_path, gate["run"], as_it_was, digests)
    creating = [c for c in made if c[:2] == ["release", "create"]]
    assert (first, second) == (0, 0) and len(creating) == 1, printed
    problems = notes_problems(creating[0], tmp_path, folder)
    with pytest.raises(AssertionError):
        assert problems == [], problems
    wf = copy.deepcopy(workflow())
    wf["jobs"]["release"]["steps"][4]["run"] = as_it_was
    assert any("the sha256 of every file" in p for p in shape_problems(wf)), shape_problems(wf)


@POSIX_ONLY
def test_r4_witness_with_no_list_written_the_creating_step_fails_and_no_release_is_created(tmp_path):
    """A gate that verifies every file and writes no list (the gate as it was): the creating step has nothing to
    publish, fails, and `gh release create` is never run."""
    folder, digests = assets(tmp_path)
    _gate, create = release_steps()
    first, second, made, printed = run_two_steps(tmp_path, THE_GATE_WITH_NO_LIST, create["run"], digests)
    assert first == 0 and second not in (0, None), (first, second, printed)
    assert not [c for c in made if c[:2] == ["release", "create"]], f"a release was created with no list: {made}"


# ---------------------------------------------------------------- R3: the workflow's shape

def uploaders(wf: dict) -> list:
    return sorted(name for name, job in wf["jobs"].items()
                  if any(str(s.get("uses", "")).startswith(UPLOADS) for s in job.get("steps") or []))


def needs_of(job: dict) -> list:
    needs = job.get("needs") or []
    return [needs] if isinstance(needs, str) else list(needs)


def shape_problems(wf: dict) -> list:
    jobs, problems = wf.get("jobs") or {}, []
    attest, release = jobs.get("attest"), jobs.get("release")
    if not isinstance(attest, dict) or not isinstance(release, dict):
        return ["there is no job `attest`, or no job `release`"]
    built = uploaders(wf)
    if not built:
        problems.append("no job uploads a file: a population of zero fails")
    for name in built:
        if name not in needs_of(attest):
            problems.append(f"{name}: uploads a file, and the attest job does not wait for it")
        if name not in needs_of(release):
            problems.append(f"{name}: uploads a file, and the release job does not wait for it")
    if "attest" not in needs_of(release):
        problems.append("the release job does not wait for the attest job")
    steps = attest.get("steps") or []
    shape = [(str(s.get("uses", "")).split("@")[0], s.get("with"), s.get("if")) for s in steps]
    if any("run" in s for s in steps) or shape != [("actions/download-artifact", {"path": "assets"}, None),
                                                   ("actions/attest", {"subject-path": "assets/**"}, PUBLISHING)]:
        problems.append(f"the attest job is not a download of every file and one attestation of them all, off a dry "
                        f"run: {[(s.get('name') or s.get('uses'), s.get('with'), s.get('if')) for s in steps]}")
    if "if" in attest:
        problems.append("the attest job has a condition of its own: a job that is skipped is waited for by nothing")
    order = [s.get("name") or str(s.get("uses", "")).split("@")[0] for s in release.get("steps") or []]
    wanted = ["actions/checkout", "actions/download-artifact", "The assets", GATE_NAME, CREATE_NAME, "Dry run"]
    if order != wanted:
        problems.append(f"the release job's steps are {order}, not {wanted}")
    by_name = {s.get("name"): s for s in release.get("steps") or [] if s.get("name")}
    gate, create = by_name.get(GATE_NAME) or {}, by_name.get(CREATE_NAME) or {}
    if gate.get("run") != THE_GATE:
        problems.append("the gate's commands are not the ones held here (its exit must be the step's)")
    if gate.get("if") != PUBLISHING or create.get("if") != PUBLISHING:
        problems.append(f"the gate runs when {gate.get('if')!r} and the release is created when {create.get('if')!r}: "
                        "not one condition")
    downloads = [s for s in release.get("steps") or [] if str(s.get("uses", "")).startswith(DOWNLOADS)]
    if [s.get("with") for s in downloads] != [{"path": "assets"}]:
        problems.append(f"the release job's downloads are {[s.get('with') for s in downloads]}, not every file once "
                        "into assets")
    if "find assets -type f" not in str(create.get("run")):
        problems.append("the release is not created from the folder the gate read")
    making = [line.strip() for line in str(create.get("run")).splitlines() if "gh release" in line]
    if (len(making) != 1 or f'--notes-file "$RUNNER_TEMP/{NOTES}"' not in making[0] or "--notes " in making[0]
            or f"sed 's/^/    /' \"$RUNNER_TEMP/{SUMS}\"" not in str(create.get("run"))):
        problems.append("the release's notes do not carry the list the gate wrote: the sha256 of every file is not "
                        "published")
    for job_name in ("attest", "release"):
        for step in jobs[job_name].get("steps") or []:
            if "continue-on-error" in step or "continue-on-error" in jobs[job_name]:
                problems.append(f"{job_name}: a step may fail and the job go on")
    return problems


def test_r3_the_release_is_created_only_after_every_uploaded_file_is_attested_and_verified():
    wf = workflow()
    print(f"\nR3 population: {len(uploaders(wf))} job(s) upload a file: {uploaders(wf)}")
    assert set(uploaders(wf)) >= {"image", "bundles", "verifier", "interceptor", "audit"}, uploaders(wf)
    assert shape_problems(wf) == []


def _a_new_build_job(wf):
    wf["jobs"]["signer-tool"] = {"needs": "tag", "runs-on": "ubuntu-24.04", "steps": [
        {"run": "make tool"}, {"uses": "actions/upload-artifact@v4", "with": {"name": "tool", "path": "dist/tool"}}]}
    wf["jobs"]["release"]["needs"].append("signer-tool")


def _gate_after(wf):
    steps = wf["jobs"]["release"]["steps"]
    steps.insert(4, steps.pop(3))


def _between(wf):
    wf["jobs"]["release"]["steps"].insert(4, {"uses": "actions/download-artifact@v4", "with": {"path": "assets"}})


R3_PLANTS = [
    ("a job that uploads a file and that the attest job does not wait for", _a_new_build_job, "signer-tool: uploads"),
    ("the gate after the release is created", _gate_after, "the release job's steps are"),
    ("the gate under another condition", lambda wf: wf["jobs"]["release"]["steps"][3].update({"if": "always()"}),
     "not one condition"),
    ("the gate allowed to fail", lambda wf: wf["jobs"]["release"]["steps"][3].update({"continue-on-error": True}),
     "may fail and the job go on"),
    ("the gate's exit discarded", lambda wf: wf["jobs"]["release"]["steps"][3].update(
        run=THE_GATE.rstrip("\n") + " || echo 'not attested'\n"), "the gate's commands are not the ones held"),
    ("the gate reading another folder", lambda wf: wf["jobs"]["release"]["steps"][3].update(
        run=THE_GATE.replace("--dir assets", "--dir assets/nexus-image-audit")), "the gate's commands are not the ones held"),
    ("a second download between the gate and the release", _between, "the release job's steps are"),
    ("the release created from another folder", lambda wf: wf["jobs"]["release"]["steps"][4].update(
        run=wf["jobs"]["release"]["steps"][4]["run"].replace("find assets -type f", "find dist -type f")),
     "not created from the folder the gate read"),
    ("a command in the attest job", lambda wf: wf["jobs"]["attest"]["steps"].insert(1, {"run": "cp extra assets/"}),
     "the attest job is not a download"),
    ("an attestation of some of the files only", lambda wf: wf["jobs"]["attest"]["steps"][1]["with"].update(
        {"subject-path": "assets/**/*.mcpb"}), "the attest job is not a download"),
    ("an attestation made on a dry run too", lambda wf: wf["jobs"]["attest"]["steps"][1].pop("if"),
     "the attest job is not a download"),
    ("the attest job skipped by a condition of its own", lambda wf: wf["jobs"]["attest"].update(
        {"if": "needs.tag.outputs.dryrun == 'false'"}), "a condition of its own"),
    ("the release not waiting for the attest job", lambda wf: wf["jobs"]["release"]["needs"].remove("attest"),
     "does not wait for the attest job"),
    ("the release not waiting for the audit", lambda wf: wf["jobs"]["release"]["needs"].remove("audit"),
     "audit: uploads a file, and the release job does not wait"),
    ("the gate writing no list", lambda wf: wf["jobs"]["release"]["steps"][3].update(run=THE_GATE_WITH_NO_LIST),
     "the gate's commands are not the ones held"),
    ("the notes given beside the list and not from it", lambda wf: wf["jobs"]["release"]["steps"][4].update(
        run=wf["jobs"]["release"]["steps"][4]["run"].replace(f'--notes-file "$RUNNER_TEMP/{NOTES}"', '--notes "$notes"')),
     "the sha256 of every file is not published"),
    ("the notes carrying another list than the gate's", lambda wf: wf["jobs"]["release"]["steps"][4].update(
        run=wf["jobs"]["release"]["steps"][4]["run"].replace(f'"$RUNNER_TEMP/{SUMS}"', '"$RUNNER_TEMP/assets.txt"')),
     "the sha256 of every file is not published"),
    ("a release created with no notes at all", lambda wf: wf["jobs"]["release"]["steps"][4].update(
        run=wf["jobs"]["release"]["steps"][4]["run"].replace(f'--notes-file "$RUNNER_TEMP/{NOTES}" ', "")),
     "the sha256 of every file is not published"),
    ("the notes read from another file than the one written", lambda wf: wf["jobs"]["release"]["steps"][4].update(
        run=wf["jobs"]["release"]["steps"][4]["run"].replace(f'--notes-file "$RUNNER_TEMP/{NOTES}"',
                                                             '--notes-file "$RUNNER_TEMP/assets.txt"')),
     "the sha256 of every file is not published"),
    ("the notes left to GitHub to write", lambda wf: wf["jobs"]["release"]["steps"][4].update(
        run=wf["jobs"]["release"]["steps"][4]["run"].replace(f'--notes-file "$RUNNER_TEMP/{NOTES}"', "--generate-notes")),
     "the sha256 of every file is not published"),
    ("a second set of notes given beside the file", lambda wf: wf["jobs"]["release"]["steps"][4].update(
        run=wf["jobs"]["release"]["steps"][4]["run"].replace(f'--notes-file "$RUNNER_TEMP/{NOTES}"',
                                                             f'--notes-file "$RUNNER_TEMP/{NOTES}" --notes "$notes"')),
     "the sha256 of every file is not published"),
    ("a second release made beside the first", lambda wf: wf["jobs"]["release"]["steps"][4].update(
        run=wf["jobs"]["release"]["steps"][4]["run"] + 'gh release upload "$RELEASE_TAG" extra\n'),
     "the sha256 of every file is not published"),
]


@pytest.mark.parametrize("what, plant, named", R3_PLANTS, ids=[p[0].replace(" ", "-") for p in R3_PLANTS])
def test_r3_witness_a_workflow_that_could_release_an_unattested_file_is_named(what, plant, named):
    wf = copy.deepcopy(workflow())
    plant(wf)
    problems = shape_problems(wf)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert named in str(refused.value), (what, problems)
