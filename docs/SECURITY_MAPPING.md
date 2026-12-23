# Security mapping: the Essential Eight

What NEXUS gives each mitigation strategy of the Essential Eight, row by row, as built or as declared. The model
mapped to is the ASD's Essential Eight Maturity Model of November 2023. This page is checked again when ASD
publishes a successor.

The Essential Eight is a set of mitigation strategies an organisation implements across its systems, assessed by
maturity level. Software cannot be compliant with it, and NEXUS is not. What NEXUS does is support an adopter's
controls, never obstruct them, and give each strategy that applies something concrete to point at.

Every row carries one status:

- `built`: NEXUS does it, and the row names the tests that hold it.
- `declared`: NEXUS does not, and the row says why and what stands in its place.

`tests/test_w16_security_mapping.py` holds the page's shape, that every test a row names exists, and that the
"Security hardening" section of a release's notes is this page's own rows: `scripts/security_notes.py` writes that
section from the first sentence of each row, and the release workflow runs it. The strategies carry short names.
This page quotes no section of the model, and none of the standards named at its end: their published texts could
not be fetched from where this page was written, and a citation nobody read is worse than none.

## Application control

Application control is the adopter's: a policy on their machines that says which executables may run. What a release
gives that policy is an origin for every file it carries. The tests below hold the release workflow's text and the
decisions its scripts make. The workflow itself has not run since these steps were written (every workflow is started
by hand), so the first dispatch is where keyless signing, the attestations and their verification are first seen.

| Control | Status | What it does, or why it is declared | Its tests |
|---|---|---|---|
| Every file of a release is attested | built | Each bundle, binary and other file a release carries has a GitHub artifact attestation (SLSA provenance) made by the release workflow at the release's tag, and the release is created only after every one verified. One job holds the identity token for the files, builds nothing and attests every file, and the jobs that build the bundles and the two binaries may only read; the image job builds the image and its list of what it ships, and signs and attests the image by its digest. A file that does not verify against the repository, the workflow and the tag (`gh attestation verify`) is named, and nothing is published. A release is dispatched on its own tag from a public repository, or refused by name before any build, so the provenance names the commit that was built. `docs/DEPLOY.md` gives the command for whoever downloads a file | `tests/test_w16_release_assets.py` (its witness runs the release job's own two steps over an unattested file: no release is created), `tests/test_release_tag.py` (a branch, a private repository), `tests/test_w3_ci.py` (each job's permissions) |
| The sha256 of every file is published | built | A release's notes give the sha256 of every file it carries, computed by the job that verified it and written only when every file verified. With no list to publish, no release is created | `tests/test_w16_release_assets.py` |
| The image is signed | built | The image is signed with cosign, keyless, by the digest the registry gave it, and its provenance is attested and verified, all before `latest` moves. The cosign binary is fetched by version and held to its sha256, and the signature is verified against this workflow at this tag. The release's notes give the digest, and a deployment can pull by it (`NEXUS_TAG=<tag>@sha256:<digest>`) | `tests/test_public_names.py` (the image job step by step, and altered copies of it, each named) |
| No publisher's signature | declared | The binaries, the bundles and the image ship without Authenticode or Apple notarisation, because the operator declined both for v1.1.0 (the ruling of 26 November 2026). The attestations, the signed image and the published sha256 are the verification route. Adopters whose policy allows only publisher-signed executables must allow-list by hash; the attestation says where that hash came from | `tests/test_w16_security_mapping.py` |

## Patch applications

What NEXUS ships that needs patching is its Python distributions. `requirements.txt` floats but for four pins, so an
image is whatever resolved on the day it was built, and the audit is of the built image, at each release. Patching
inside the model's windows is the adopter's; NEXUS says how its own fixes arrive.

| Control | Status | What it does, or why it is declared | Its tests |
|---|---|---|---|
| The update policy | built | The Essential Eight's 48-hour window for critical vulnerabilities is the adopter's obligation, which a published workaround can help them meet, and `SECURITY.md` states what the maintainer undertakes: "A fix or a published workaround for a critical vulnerability within 7 days of a confirmed report, on a best-effort basis by a single maintainer, with no guarantee." A fix is a new release; a workaround is published as a security advisory on the repository | `tests/test_w16_security_policy.py` |
| The release's audit, and what the image ships | built | Each release lists what its built image ships, audits that list against the advisory database and writes a CycloneDX SBOM from it, and an advisory that nothing answers for stops the release. The image lists its own distributions (`pip freeze --all`, with no network); a job with no write permission and no identity token runs `pip-audit` on the list, with tools installed from a list that pins and hashes every dependency. The release is also refused on an answered advisory once a fixed version is published, on a distribution the audit skipped or read at another version, and on an SBOM that does not list exactly what the image ships. An answer names the advisory, why NEXUS is not exposed and the test that holds the reason (`deploy/advisories_answered.json`): four on 4 December 2026, chromadb's, all in Chroma's HTTP server, which NEXUS never starts, and four on 20 December 2026, orjson's, all in its `loads` and `dumps`, which nothing NEXUS runs calls. The list, the audit's report and the SBOM are files of the release | `tests/test_w16_release_audit.py` |
| The image's pip | built | Both interpreters of the image hold pip 26.3, where the base image's 24.0 carried six published advisories. Every `pip install` in a tracked Dockerfile names exact versions or `-r requirements.txt` | `tests/test_w16_image_pip.py` |
| A dependency changes only for an advisory | built | A pin of `requirements.txt` that is added, removed or changed needs an entry naming its advisory and the change made for it. One upgrade a commit, the full suite after it | `tests/test_w16_s8_dependencies_for_a_reason.py` |
| Nine advisories ship answered, not fixed | declared | Nine advisories ship answered and not fixed, because no fixed version exists: four in chromadb, all in Chroma's HTTP server, which NEXUS never starts; four in orjson, all in its `loads` and `dumps`, which chromadb and FastAPI import and nothing NEXUS runs calls; and one in Pillow, in its `ImageMath`, which nothing in the image but Pillow names. Each answer names its advisory and the test that holds the reason, and a fixed version, once published, stops the release until it is taken | `tests/test_w16_release_audit.py`, `tests/test_oj_orjson.py` |
| The SBOM's reach | declared | The SBOM lists the image's Python distributions and nothing else, because the operating system's packages are the base image's (named by digest, below) and a desktop bundle or a binary is frozen by its own build. A bundle's build prints the distributions it froze, and the release carries each bundle's list of files with their hashes | `tests/test_w16_release_audit.py` |

## Office macros

Does not apply: NEXUS opens no Office document. The row is declared, and a test holds the declaration.

| Control | Status | What it does, or why it is declared | Its tests |
|---|---|---|---|
| No document is opened | declared | NEXUS runs no macro and no embedded object, because it opens no document at all: a file attached to a turn is read for its type, to route the turn, and nothing decodes it. A turn given a macro-enabled document, or one with an embedded object, sends the model the same request as the turn without it, leaves nothing of the document in the store, the record, the stream or any read, and starts no process. No module of the backend imports a document, archive or XML library | `tests/test_w16_office_macros.py` |

## User application hardening

The console is a web page and the interceptor a local HTTP endpoint.

| Control | Status | What it does, or why it is declared | Its tests |
|---|---|---|---|
| The security headers | built | Every response the application writes carries a Content-Security-Policy that forbids framing, `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`; a 500 the server's outermost handler writes for an unhandled exception carries none, since no middleware reaches it (BACKLOG W16-B7). The console's pages carry a fresh nonce on each inline script and style, never `'unsafe-inline'`; every other response a policy that loads nothing. The API documentation pages are plain pages that link `/openapi.json` | `tests/test_w16_s3_headers_everywhere.py`, `tests/test_w16_security_headers.py`, `tests/test_w16_s1_console_renders.py`, `tests/test_w16_api_docs.py` |
| No script from another host | built | The console loads nothing from another host: every script and stylesheet a page uses is served by the instance, and each vendored file is pinned by its sha256 | `tests/test_w16_s2_no_external_script.py` |
| The Host rule | built | The console and talima-intercept answer only a request addressed to the instance itself or to a name `NEXUS_ALLOWED_HOSTS` declares, and refuse any other before it runs. **The attack:** a web page whose host name an attacker rebinds to this machine (DNS rebinding) is, to the browser, the console's own origin on the console's port. Until v1.1.0 nothing read `Host`, and such a page fetched the console, took its session cookie, read a gated route and wrote (measured); the interceptor recorded exchanges addressed to its port under other loopback names. **The fix:** a request whose Host, or any Origin it carries, names neither the instance (`localhost`, `127.0.0.1` or `[::1]` on the port it arrived at) nor a declared name is refused 403 by name (`host_not_allowed`, `talima_host_refused`) before any route or forwarding runs, with nothing written or recorded, in token and proxy mode alike. **The setting:** `NEXUS_ALLOWED_HOSTS`, `host[:port]` separated by commas, a name with no port matching it on any port; a wildcard or an empty entry is refused at startup. The shipped compose profiles set it: the console profiles declare Caddy's name (`NEXUS_DOMAIN`), each hosted tester its own (`NEXUS_T1_HOSTS` and on). Behind a proxy of your own, declare the name your clients use | `tests/test_w16_s10_rebinding.py`, `tests/test_w16_host_rule.py` |

## Restrict administrative privileges

NEXUS has no user accounts. Until v1.1.0 one shared token carried every right and rode the console's page. What a
product can narrow is what each credential may do and where it travels; privilege on the machine and in the
organisation is the adopter's.

| Control | Status | What it does, or why it is declared | Its tests |
|---|---|---|---|
| The console's session in place of the token | built | The console holds a session cookie (`HttpOnly`, `SameSite=Strict`) in place of the operator token, and no page is given the token. The session ends with the process | `tests/test_w16_session_cookie.py` |
| Reads that return store content need the token | built | In token mode every read that returns store content needs the token or the console's session, thirty-two gated reads in all, and the reads left open are listed. The gated set is derived from the router, and `SECURITY.md` and `THREAT_MODEL.md` are held to it | `tests/test_w16_store_content_reads.py`, `tests/test_auth_coverage.py` |
| A read-only token | built | An optional second token (`NEXUS_READ_TOKEN`) reads every gated read and changes nothing: a request bearing it that could change state, every confirm route among them, is refused 403 by name before the route runs. The operator token keeps every right it had. It narrows a credential, not who can open the console's page (the next row) | `tests/test_w16_read_token.py`, `tests/test_w16_s4_no_right_lost.py` |
| The console's session on this machine only | built | The console's pages give their session, which holds every right of the operator token, to a local client alone (a loopback peer whose request carries none of the headers a proxy adds that NEXUS reads), and a client beyond loopback is asked for the token in a one-field form, from the console's own origin (once a browser session, and again after a restart (each process mints its own session) or from a link on another site (the cookie is `SameSite=Strict`)), and is given the session, `Secure`, for the right one (W16-B31). The read-only token is refused there by name. Behind Caddy (the `stub`, `ollama` and `api` profiles) that is every client, so the token is those profiles' one shared credential: run them on a network that is yours, where Caddy as shipped obtains no public certificate (`docs/DEPLOY.md`), and for anyone else use the hosted profile, behind an identity proxy that signs each person in. A relay on the same host that adds none of those headers (a TCP relay such as `ssh -L` or `socat`, or nginx's `proxy_pass` with no forwarding header set) makes every client it relays local (`THREAT_MODEL.md`) | `tests/test_w16_session_cookie.py`, `tests/test_w16_read_token.py` |
| No accounts of its own | declared | NEXUS has no per-user accounts or tokens, because it authenticates no one: a person's identity is the identity proxy's, one owner a process (proxy mode), and the hosted profile separates testers by process and database | `tests/test_w4_identity.py`, `tests/test_w4_hosted.py` |

## Patch operating systems

The operating system NEXUS ships is the image's base. Under a desktop install, the operating system is the adopter's
to patch, and NEXUS asks nothing of it that would hold a patch back.

| Control | Status | What it does, or why it is declared | Its tests |
|---|---|---|---|
| The base image is named by digest, and watched | built | Both stages of the image's Dockerfile name the base by tag and digest, so a build on any day starts from the same base, and a check says when the tag has moved on. The build's frontend (`# syntax=docker/dockerfile:1`) is named by its major version and not by digest, so it may move between builds (BACKLOG W16-B32). Every tracked Dockerfile is held to that. `scripts/check_base_image.py` asks the registry what the tag names today and says `current`, `behind` (the publisher rebuilt the tag, which is how its security releases arrive) or `unreadable`; a registry that does not answer is never read as `current`. `base-image.yml` runs it by dispatch, and every release prints what it found | `tests/test_w16_base_image.py` |
| Nothing rebuilds by itself | declared | A base's security release is taken by hand, because no workflow runs on a schedule (the operator's ruling of 4 December 2026): run the check, change the digest in one commit, run the suite and the deploy smoke, and release (`docs/DEPLOY.md`, The base image). A rebuild is a release, since the image a deployment pulls changes only when a release pushes one. A release whose base is behind is not refused: it says so | `tests/test_w16_base_image.py` |

## Multi-factor authentication

NEXUS has no logins of its own, so it has no second factor to offer. Proxy mode is the path.

| Control | Status | What it does, or why it is declared | Its tests |
|---|---|---|---|
| A second factor | declared | Multi-factor authentication is the identity provider's to enforce, because NEXUS authenticates no one: proxy mode takes the login an identity proxy established, and any deployment beyond one machine needs a provider that requires a second factor (`docs/DEPLOY.md`) | `tests/test_w4_identity.py` |
| An owner needs proxy mode | built | An owner declared in token mode is refused at start, and each hosted service carries a marker for the one mode it runs in (`NEXUS_AUTH_MODE_REQUIRED=proxy`), so a hosted service edited into token mode does not start, its tester set or not. As shipped every hosted service runs in proxy mode, where one whose tester is unset accepts no request through its proxy but the health checks, and those only once `NEXUS_T1_HOSTS` declares the proxy's name: until then the name is refused, and after it every other request for want of an owner (403, owner not set); an edit that also takes the marker out is another deployment, and its editor's. `NEXUS_OWNER_IDENTITY` is read in proxy mode only, and token mode would name an owner and check none; the console, `start.py` and talima-intercept refuse those settings by name and exit 2 with nothing opened. If your `.env` sets an owner and you run in token mode, clear it or set `NEXUS_AUTH_MODE=proxy` | `tests/test_w16_mfa.py`, `tests/test_w4_hosted.py` |

## Regular backups

Taking backups, keeping the copies and testing a restore are the adopter's. NEXUS gives them a backup that says what
it holds, a verification of it, and a drill to run.

| Control | Status | What it does, or why it is declared | Its tests |
|---|---|---|---|
| A backup made by the wrong client is refused | built | A hosted backup whose `pg_dump` is of another major version than the server's is refused by name before anything is written. The manifest records both versions, and CI's client tools are held to the server's major | `tests/test_w16_s9_backup_versions.py`, `tests/test_w3_ci.py` |
| A backup leaves the instance's key out, and says so | built | A backup holds no copy of the instance's key unless it is made with `--with-key`, and its output and its manifest say which. With the option the copy is made its owner's alone, and the output and the manifest say whether the file system kept it so; the output says that whoever holds the folder can sign as the instance, and the compose backup service never passes the option. A store restored without the key makes a new one | `tests/test_w16_backup_key.py` |
| The restore drill | built | The runbook gives the restore drill as three commands, and a test reads them from the page and runs them: back up, verify and restore into an empty folder, start NEXUS there. A restore is made only after every check passes, the backup's own integrity verdicts among them; it is copied beside the folder, hashed there, and put in place whole or not at all, never over a folder that holds something and never into the scratch folder the checks ran in | `tests/test_w16_restore_drill.py` |

## The other declared limitations, each answered

Not strategies of the Essential Eight: what `THREAT_MODEL.md` lists beside them. The threat model gives each
limitation its status and what is left of it; the rows here say what was built or why it is declared.

| Limitation | Status | What is built, or why it is declared | Its tests |
|---|---|---|---|
| No encryption at rest | declared | NEXUS encrypts nothing at rest, because the disk's encryption or the database's covers every file at once: BitLocker, FileVault or LUKS, or under the hosted store the database's own (`docs/DEPLOY.md`) | none |
| The key file is its owner's alone | built | The instance's key file is its owner's alone: mode 0600 on POSIX, and on Windows a protected access list of one entry, the account NEXUS runs as. It is made so before the key is written, and a key from an earlier version is made so at its first use, its bytes untouched, so `/identity` shows the same `key_id`. `GET /cortex/stats` says what was found (`instance_key`). An administrator of the machine can still take the file, and a file system that keeps no access list is said (`unsupported`), not hidden | `tests/test_w16_key_access.py` (Windows itself at the operator's gate), `tests/test_w16_s6_key_never_rewritten.py` |
| A copied key is revoked | built | A key that was copied is replaced and then revoked from a block on, and `talima-verify` refuses that key's signature for that block or any after it (a `talima-verify` from before v1.1.0 passes over a revocation, so whoever checks your records needs this one). The operator revokes it through `POST /governance/revocations/confirm`; one block seals the record, `/identity` states it, and the instance signs such a block at issue with its key in force. It is the Talima specification's version 1.1, with vectors, and documents of version 1 verify as they did. It does not reach back: before that block a copy of the key still signs | `tests/test_w16_revocation.py`, `tests/test_w11d_conformance.py`, `tests/test_w16_s7_old_records_verify.py` |
| No keystore of the operating system's | declared | The key is a file and not an entry in DPAPI or the Keychain, because v1.1.0 took the file's own access first; a keystore is on the register for a later release | none |
| No TLS of its own | built | In token mode `start.py` refuses a bind that is not loopback on a host, so plain HTTP does not leave the machine by its configuration. The NEXUS image binds inside its container (`NEXUS_BIND_SCOPE=container`, set in the image's own environment), behind Caddy or an identity proxy; TLS is always a proxy's. The rule is `start.py`'s: a launch by uvicorn directly checks no bind, and `NEXUS_BIND_SCOPE=container` set by hand outside the image opens the same exception | `tests/test_w16_bind_rule.py`, `tests/test_w16_s5_containers_still_bind.py` |
| A signature proves who sealed, not when | declared | Anchoring is off by default, because it sends each block's hash to an outside authority and that is the operator's to choose; it is the recommended setting for any record that may become evidence (`NEXUS_ANCHOR=rfc3161`, `docs/DEPLOY.md`) | `tests/test_w9_anchor.py` |
| The verifier's strict mode | built | `talima-verify --strict` refuses the two older forms that no conforming producer writes, each by name, and the specification says that conformance is acceptance in that mode. Without `--strict` every document verifies as it did | `tests/test_w16_strict.py` |
| No independent review | declared | Nobody outside the project has reviewed NEXUS's security, because no review has been commissioned, and the release notes say so until one exists. What is built around it: an OpenSSF Scorecard workflow for the public repository, and a private route for a report (`SECURITY.md`) | `tests/test_w16_scorecard.py`, `tests/test_w16_security_policy.py` |

## The standards beside it

The Essential Eight says nothing about how software is built. The standards an adopter may hold a product to beside
it are the ASD Information Security Manual's guidance on software development and system hardening; OWASP ASVS 5.0,
at Level 2, the level this project sets itself for its console and API (W16's own target, not ASVS's assignment); NIST SP 800-218 (SSDF) and SLSA, for the build and
the release; and the OWASP Top 10 for LLM Applications, for the paths that face the model. NEXUS claims conformance
to none of them, and has been assessed against none. `docs/STANDARDS_MAPPING.md` sets the record beside the
audit-log standards on the same terms.
