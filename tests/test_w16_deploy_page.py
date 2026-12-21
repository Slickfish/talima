"""W16 part 7h (run/specs/W16.md E36): what the other pages send a reader to docs/DEPLOY.md for is on that page,
and what it says of a setting and of a tag is what the code does.

Before this the threat model, the security page and the mapping each ended a sentence with `docs/DEPLOY.md` for
things the page did not say: that an identity provider must enforce a second factor, how to encrypt what NEXUS
leaves in the clear, that anchoring is the setting for evidence. A pointer to a page that is silent is worse than
no pointer.

WHAT IS HELD
    H1  The pointers. Every statement of THREAT_MODEL.md, SECURITY.md and docs/SECURITY_MAPPING.md that names
        `docs/DEPLOY.md` (a sentence, or a table row; the population is derived and printed) is about a topic
        answered for in TOPICS, and the page holds what that topic promises. A statement about anything else
        fails until it is answered for.
    H2  Anchoring. The page writes the setting and its value as `backend/memory/anchor.py` reads them, and says
        it is off by default, which is the reader's own default with nothing set.
    H3  A release's tag. By the tags the release's check accepts (`tests/test_release_tag.py`, ACCEPTED): a
        suffix that begins with `dryrun` is a dry run (`-dryrun`, and since Ruling 18 `-dryrun2`) and any other
        suffix a full release; the page says both, with a version's second dry run and a release candidate as its
        examples, and says that a fault in the workflow is fixed by a new commit and a new tag.
    H4  The drill. The page sends its reader to the runbook's restore drill, and the runbook has it.
    H5  A tripwire, and no more: no tracked backend module imports a library named here that encrypts a file or
        a database, so the page's "NEXUS encrypts nothing at rest" is not said of a tree that does.
    H6  Each of the two identity-proxy notes lists a second factor among what to confirm on the vendor's page.
    Witnesses: a pointer about a topic nobody answered for; the page without each promised thing; a value the
        anchoring reader does not know; a tag rule turned round; a page with no drill; a planted import, three
        forms; a vendor note without the item.
WHAT IS NOT HELD
    That the identity provider does enforce a second factor, or that a disk is encrypted: an adopter's own
    controls, which NEXUS cannot see. A cipher library H5 does not name. The vendors' pages, which could not be
    read from where this was written.
"""
from __future__ import annotations

import ast
import re

import pytest

from backend.memory import anchor
from tests._tracked import REPO, tracked_backend
from tests.test_release_tag import ACCEPTED

PAGE = "docs/DEPLOY.md"
POINTING = ("THREAT_MODEL.md", "SECURITY.md", "docs/SECURITY_MAPPING.md")
RUNBOOK = "docs/OPERATOR_RUNBOOK.md"
DRILL = "**The restore drill.**"
VENDOR_NOTES = ("deploy/tailscale.md", "deploy/cloudflare-access.md")

#: topic: (what a pointing statement speaks of, what the page must then hold: each a literal, compared flat)
TOPICS = {
    "a second factor": (r"multi-factor|second factor", ["multi-factor authentication", "identity provider"]),
    "encryption at rest": (r"encrypt|BitLocker", ["BitLocker", "FileVault", "LUKS", "encrypts nothing at rest"]),
    "anchoring": (r"anchor|become evidence", ["NEXUS_ANCHOR=rfc3161", "may become evidence"]),
    "checking a release": (r"attestation verify|cosign|gives the command|attested", ["gh attestation verify", "cosign verify"]),
    "the release's audit": (r"advisory", ["pip-audit", "deploy/advisories_answered.json"]),
    "the base image": (r"The base image|base's security release", ["## The base image", "scripts/check_base_image.py"]),
    "the deployment's shape": (r"hosted profile|compose deployment|Caddy serves|terminates HTTPS",
                               ["## The hosted profile", "identity proxy"]),
    # W16's close, D2: a network of your own keeps out a public certificate authority, and the page says what to do.
    "a certificate on a network of your own": (r"no public certificate",
                                               ["no public certificate is issued", "DNS challenge", "`tls internal`",
                                                "SSL_CERT_FILE"]),
}
CIPHERS = {
    "sqlcipher3": "an encrypted SQLite", "pysqlcipher3": "an encrypted SQLite", "sqlcipher": "an encrypted SQLite",
    "Crypto": "PyCryptodome's ciphers", "Cryptodome": "PyCryptodome's ciphers", "nacl.secret": "a secret box",
    "cryptography.fernet": "Fernet", "cryptography.hazmat.primitives.ciphers": "a block or stream cipher",
    "pyAesCrypt": "AES files", "gnupg": "GnuPG", "pyrage": "age", "keyring": "an operating system keystore",
}


def read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def _flat(text: str) -> str:
    return " ".join(text.split())


def pointers(documents: dict) -> list:
    """(document, statement) for each statement that names the page: a table row whole, else the sentence."""
    out = []
    for rel, text in sorted(documents.items()):
        rows = [line for line in text.splitlines() if line.lstrip().startswith("|")]
        prose = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("|"))
        sentences = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z*`\-(|])", _flat(prose))]
        out += [(rel, s.strip()) for s in rows + sentences if PAGE in s]
    return out


def pointer_problems(documents: dict, page: str) -> list:
    flat, out = _flat(page), []
    for rel, statement in pointers(documents):
        topics = [name for name, (speaks, _needs) in TOPICS.items() if re.search(speaks, statement, re.I)]
        if not topics:
            out.append(f"H1: {rel} sends its reader to {PAGE} for something no topic answers for: {statement[:110]!r}")
        for name in topics:
            for needed in TOPICS[name][1]:
                if needed not in flat:
                    out.append(f"H1: {rel} points to {PAGE} for {name}, and the page does not hold {needed!r}")
    return sorted(set(out))


def anchoring_problems(page: str) -> list:
    flat, out = _flat(page), []
    written = set(re.findall(rf"{anchor.ANCHOR_SETTING}=([A-Za-z0-9_-]+)", flat))
    if not written:
        out.append(f"H2: the page does not write the anchoring setting ({anchor.ANCHOR_SETTING}=...)")
    for value in sorted(written - set(anchor.MODES)):
        out.append(f"H2: the page writes {anchor.ANCHOR_SETTING}={value}, a value the reader does not know {anchor.MODES}")
    if not re.search(r"anchoring is off by default|off by default: nothing leaves", flat, re.I):
        out.append("H2: the page does not say anchoring is off by default")
    return out


def tag_problems(page: str) -> list:
    flat, out = _flat(page), []
    candidate = [s for s in re.split(r"(?<=[.!?])\s+", flat) if re.search(r"-rc\d", s)]
    if not any("full release" in s for s in candidate):
        out.append("H3: the page does not say that a release-candidate tag is a full release")
    if any(re.search(r"\bis a dry run\b|\bnot a release\b|\bpublishes nothing\b", s) for s in candidate):
        out.append("H3: the page says a release-candidate tag publishes nothing")
    second = [s for s in re.split(r"(?<=[.!?])\s+", flat) if re.search(r"-dryrun\d", s)]
    if not any(re.search(r"\bis a dry run\b|\bpublishes nothing\b", s) for s in second):
        out.append("H3: the page does not say that a version's second dry-run tag (v1.2.0-dryrun2) is a dry run")
    if any("full release" in s for s in second):
        out.append("H3: the page says a version's second dry-run tag is a full release")
    if not re.search(r"new commit and (?:release )?a new tag", flat):
        out.append("H3: the page does not say a fault in the workflow is fixed by a new commit and a new tag")
    return out


def drill_problems(page: str, runbook: str) -> list:
    out = []
    if DRILL not in runbook:
        out.append(f"H4: {RUNBOOK} has no paragraph {DRILL}")
    if not re.search(r"restore drill[^.]*`docs/OPERATOR_RUNBOOK\.md`|`docs/OPERATOR_RUNBOOK\.md`[^.]*restore drill",
                     _flat(page)):
        out.append("H4: the page does not send its reader to the runbook's restore drill")
    return out


def cipher_imports(sources: dict) -> list:
    found = []
    for rel, text in sorted(sources.items()):
        for node in ast.walk(ast.parse(text)):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                names = [node.module] + [f"{node.module}.{alias.name}" for alias in node.names]
            elif (isinstance(node, ast.Call) and ast.unparse(node.func) in ("importlib.import_module", "import_module",
                                                                           "__import__")
                  and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                names = [node.args[0].value]
            for name in names:
                hit = next((c for c in CIPHERS if name == c or name.startswith(c + ".")), None)
                if hit:
                    found.append(f"H5: {rel} imports {name} ({CIPHERS[hit]})")
    return sorted(set(found))


def vendor_problems(notes: dict) -> list:
    return [f"H6: {rel} does not list a second factor among what to confirm"
            for rel, text in sorted(notes.items())
            if not re.search(r"second factor|multi-factor", _flat(text.split("confirm", 1)[-1]), re.I)]


def check(found: list, rule: str) -> None:
    kept = [p for p in found if p.startswith(rule)]
    assert kept == [], "\n".join(kept)


def documents() -> dict:
    return {rel: read(rel) for rel in POINTING}


def backend_sources() -> dict:
    return {p.relative_to(REPO).as_posix(): p.read_text(encoding="utf-8") for p in tracked_backend()}


# ---------------------------------------------------------------- the pages as they are

def test_h1_what_the_other_pages_point_to_the_deployment_page_for_is_on_it():
    docs = documents()
    found = pointers(docs)
    by_topic = {name: sum(bool(re.search(speaks, s, re.I)) for _r, s in found) for name, (speaks, _n) in TOPICS.items()}
    print(f"\nH1 population: {len(found)} statements name {PAGE}: {by_topic}")
    assert len(found) >= 10 and all(by_topic.values()), f"non-vacuity: the pointers, and each topic pointed to: {by_topic}"
    check(pointer_problems(docs, read(PAGE)), "H1")


def test_h2_the_page_writes_the_anchoring_setting_as_the_reader_reads_it(monkeypatch):
    monkeypatch.delenv(anchor.ANCHOR_SETTING, raising=False)
    assert anchor.anchor_mode() == "off" and "rfc3161" in anchor.MODES, "the reader's default, and the mode"
    check(anchoring_problems(read(PAGE)), "H2")


def test_h3_the_page_says_what_a_suffixed_tag_does_as_the_releases_check_decides_it():
    suffixed = {tag: dryrun for _what, _given, tag, dryrun in ACCEPTED if "-" in tag}
    print(f"\nH3 population: the suffixed tags the check accepts: {suffixed}")
    dry = {t for t in suffixed if t.split("-", 1)[1].startswith("dryrun")}
    assert dry and {suffixed[t] for t in dry} == {"true"}, suffixed
    assert {d for t, d in suffixed.items() if t not in dry} == {"false"}, \
        f"a suffix that does not begin with dryrun is no longer a full release: {suffixed}"
    assert any(re.fullmatch(r"v[\d.]+-dryrun\d+", t) for t in dry), "non-vacuity: a version's second dry run"
    assert any(re.fullmatch(r"v[\d.]+-rc\d+", t) for t in suffixed), "non-vacuity: a release candidate among them"
    check(tag_problems(read(PAGE)), "H3")


def test_h4_the_page_sends_its_reader_to_the_runbooks_drill():
    check(drill_problems(read(PAGE), read(RUNBOOK)), "H4")


def test_h5_no_backend_module_imports_a_named_library_that_encrypts_at_rest():
    sources = backend_sources()
    print(f"\nH5 population: {len(sources)} tracked backend modules; {len(CIPHERS)} libraries named")
    assert len(sources) >= 100, "non-vacuity: the backend was not read"
    check(cipher_imports(sources), "H5")
    assert "encrypts nothing at rest" in _flat(read(PAGE))


def test_h6_each_vendor_note_lists_a_second_factor_to_confirm():
    notes = {rel: read(rel) for rel in VENDOR_NOTES}
    assert all("confirm" in text for text in notes.values()), "non-vacuity: each note has its list to confirm"
    check(vendor_problems(notes), "H6")


# ---------------------------------------------------------------- witnesses

def _swap(text: str, old: str, new: str) -> str:
    assert text.count(old) >= 1, old[:60]
    return text.replace(old, new)


POINTER_PLANTS = {
    "a pointer about something nobody answered for": (
        lambda docs, page: ({**docs, "SECURITY.md": docs["SECURITY.md"] + "\nRate limits are a proxy's to set "
                             "(`docs/DEPLOY.md`).\n"}, page), "for something no topic answers for"),
    "the page without the second factor": (
        lambda docs, page: (docs, _swap(page, "multi-factor authentication", "a strong sign-in")),
        "for a second factor, and the page does not hold 'multi-factor authentication'"),
    "the page without one of the disk's ciphers": (
        lambda docs, page: (docs, _swap(page, "LUKS", "a Linux volume")), "does not hold 'LUKS'"),
    "the page without the evidence sentence": (
        lambda docs, page: (docs, _swap(page, "may become evidence", "matters")), "does not hold 'may become evidence'"),
    "the page without the command that checks a file": (
        lambda docs, page: (docs, _swap(page, "gh attestation verify", "gh verify")), "does not hold 'gh attestation verify'"),
    "the page without its base image section": (
        lambda docs, page: (docs, _swap(page, "## The base image", "## Images")), "does not hold '## The base image'"),
}


@pytest.mark.parametrize("plant", sorted(POINTER_PLANTS))
def test_witness_a_pointer_the_page_does_not_honour_is_named(plant):
    make, said = POINTER_PLANTS[plant]
    docs, page = documents(), read(PAGE)
    check(pointer_problems(docs, page), "H1")
    planted = make(docs, page)
    assert planted != (docs, page), "the plant changed nothing"
    with pytest.raises(AssertionError) as failed:
        check(pointer_problems(*planted), "H1")
    assert said in str(failed.value), str(failed.value)


PAGE_PLANTS = {
    "a value the anchoring reader does not know": (
        anchoring_problems, lambda p: _swap(p, "NEXUS_ANCHOR=rfc3161", "NEXUS_ANCHOR=tsa"), "a value the reader does not know"),
    "anchoring said to be on": (
        anchoring_problems, lambda p: re.sub(r"(?i)anchoring is off by default", "anchoring is on by default", p),
        "does not say anchoring is off by default"),
    "a release candidate said to publish nothing": (
        tag_problems, lambda p: _swap(p, "is a full release", "is a dry run"), "is a full release"),
    "a version's second dry run said to be a full release": (
        tag_problems, lambda p: re.sub(r"(`v1\.2\.0-dryrun2`[^.]*?)publishes nothing", r"\1is a full release", p),
        "is a dry run"),
    "no word on a fault in the workflow": (
        tag_problems, lambda p: _swap(p, "new commit and a new tag", "fix"), "a new commit and a new tag"),
    "a page with no drill": (
        lambda p: drill_problems(p, read(RUNBOOK)), lambda p: re.sub(r"(?i)restore drill", "restore", p),
        "does not send its reader to the runbook's restore drill"),
}


@pytest.mark.parametrize("plant", sorted(PAGE_PLANTS))
def test_witness_a_page_that_says_what_the_code_does_not_is_named(plant):
    rule_of, make, said = PAGE_PLANTS[plant]
    page = read(PAGE)
    assert rule_of(page) == []
    planted = make(page)
    assert planted != page, "the plant changed nothing"
    found = rule_of(planted)
    with pytest.raises(AssertionError):
        assert found == [], found
    assert any(said in p for p in found), found


def test_witness_a_runbook_without_the_drill_is_named():
    found = drill_problems(read(PAGE), read(RUNBOOK).replace(DRILL, "**Restoring.**"))
    assert found and "has no paragraph" in found[0], found


@pytest.mark.parametrize("what, planted, named", [
    ("an import", "import sqlcipher3\n", "imports sqlcipher3"),
    ("a name from a package", "from cryptography import fernet\n", "imports cryptography.fernet"),
    ("a name from a module", "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n", "a block or stream cipher"),
    ("by name at run time", "import importlib\nbox = importlib.import_module('nacl.secret')\n", "imports nacl.secret"),
], ids=lambda v: v if isinstance(v, str) and " " in v and "\n" not in v else None)
def test_witness_a_planted_import_of_a_named_cipher_is_named(what, planted, named):
    sources = backend_sources()
    assert cipher_imports(sources) == []
    found = cipher_imports({**sources, "backend/kb/at_rest.py": planted})
    with pytest.raises(AssertionError):
        check(found, "H5")
    assert any(named in p for p in found), found


def test_witness_signing_is_not_taken_for_encryption():
    """The instance's key signs with Ed25519: an import of the signing half of the same package passes."""
    honest = "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey\nimport hashlib\n"
    assert cipher_imports({"backend/memory/planted.py": honest}) == []


def test_witness_a_vendor_note_without_the_item_is_named():
    notes = {rel: read(rel) for rel in VENDOR_NOTES}
    assert vendor_problems(notes) == []
    rel = VENDOR_NOTES[0]
    planted = {**notes, rel: re.sub(r"(?i)second factor|multi-factor", "sign-in", notes[rel])}
    found = vendor_problems(planted)
    assert found == [f"H6: {rel} does not list a second factor among what to confirm"], found


def test_h1_witness_the_certificate_pointer_needs_the_pages_answer():
    """W16's third delta check: the certificate topic (D2) had no plant."""
    documents = {"SECURITY.md": "Keep it on a network that is yours, where Caddy as shipped obtains no public "
                                "certificate (`docs/DEPLOY.md`).\n"}
    page = read(PAGE).replace("`tls internal`", "its own authority")
    found = pointer_problems(documents, page)
    assert any("a certificate on a network of your own" in p and "tls internal" in p for p in found), found
