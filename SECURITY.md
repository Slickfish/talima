# Security policy

## Reporting a vulnerability

Private vulnerability reporting is on for the public repository, https://github.com/Slickfish/talima (the
maintainer's statement of 26 November 2026). Open a private security advisory there (Security → Advisories →
"Report a vulnerability"), or contact the maintainer directly. Please do not file a public issue for an exploitable
bug.

## Supported versions

Version 1.0.0 is the first public release (`CHANGELOG.md`), and `main` is the only supported branch. There are no
backports.

## Update policy

A fix or a published workaround for a critical vulnerability within 7 days of a confirmed report, on a best-effort
basis by a single maintainer, with no guarantee.

That sentence is the whole commitment. A fix is a new release from `main`, announced in the release's notes and
`CHANGELOG.md` and, when it answers a report, in a published security advisory on the repository; a workaround is
published as an advisory there. No time is stated for a vulnerability that is not critical. The Essential Eight's
48-hour window for critical vulnerabilities is the adopter's obligation, which a published workaround can help them
meet (`docs/SECURITY_MAPPING.md`, Patch applications). What an image ships is audited at each release, and an
advisory that nothing answers for stops the release (`docs/DEPLOY.md`); nothing rebuilds an image between releases.

## What is a security boundary and what is not

`THREAT_MODEL.md` is the longer map, and `docs/SECURITY_MAPPING.md` sets what is built and what is declared beside
each strategy of the Essential Eight. This table is the short answer, for the code as it stands (checked on
16 November 2026 against the code at `48ad15c`; the W9 rows on 17 November, the W10b row on 18 November, and the
rows W16 changed as each part landed, the last on 4 December).

| Mechanism | What it protects against | What it does not |
|---|---|---|
| **Loopback bind** (`NEXUS_HOST=127.0.0.1`, the default) | Other machines on the network: they cannot connect. In token mode `start.py` refuses to launch on an address that is not loopback (the bind rule, W16 part 3b; the NEXUS image's own container excepted); in proxy mode it launches and says the server is reachable beyond the machine. | Anything on the same machine: every local process and user that can open a socket reaches the console. |
| **The bearer token** (`NEXUS_API_TOKEN`, token mode, the default) | A request without it, to a state-changing route or a gated read (constant-time comparison). With no token set, one is generated per process and printed once. | A local client: the console's pages give it the session cookie (`nexus_session`, W16 part 4a; never the token itself), which holds every right of the token, and every process on the machine is one. A client beyond loopback is asked for the token once a browser session, in a one-field form (W16-B31), and again after a restart (each process mints its own session) or from a link on another site (the cookie is `SameSite=Strict`): behind Caddy (the `stub`, `ollama` and `api` profiles) that is every client, so the token is those profiles' one shared credential, with no lockout, and they belong on a network that is yours, where Caddy as shipped obtains no public certificate (`docs/DEPLOY.md`). A local client is a loopback peer whose request carries none of the headers a proxy adds that NEXUS reads (`RELAYED_HEADERS` in `backend/identity.py`): a relay that adds none of them (a TCP relay such as `ssh -L` or `socat`, or nginx's `proxy_pass` with no forwarding header set) makes every client it relays local. A cookie is scoped to the host, not the port. It is one shared credential; whoever holds it may write everything. |
| **The read-only token** (`NEXUS_READ_TOKEN`, optional, token mode; W16 part 4c) | A request bearing it that could change state, every confirm route and every write: refused 403 by name, before the route runs, so nothing is written. | Its holder reads everything the gated reads return: the store's content and the record. It is a second shared credential, not a person's. Proxy mode takes no bearer, so there it is no credential at all. |
| **The Host rule** (`NEXUS_ALLOWED_HOSTS`, both modes, the console and the interceptor; W16 part 4d) | A request addressed to a name that is not this instance's: its Host, or an Origin it carries, names neither `localhost`, `127.0.0.1` nor `[::1]` on the port it arrived at, nor a name the setting declares. Refused 403 by name (`host_not_allowed`) before any route or forwarding runs, so a web page whose host name is rebound to this machine (DNS rebinding) gets nothing from either. | A page under a name you declare, and a process on this machine that uses the instance's own name. |
| **Proxy identity** (`NEXUS_AUTH_MODE=proxy`) | A request that does not come from a loopback peer with the identity header exactly once and the owner's exact login; a state-changing request a browser sent from another site. An owner set while the mode is token is refused at start (W16 part 7d), so a process cannot name an owner and check none. | NEXUS authenticates no one and has no second factor of its own: the identity proxy in front does, and multi-factor authentication is its to enforce (`docs/DEPLOY.md`). Every process in NEXUS's network namespace is a loopback peer, so nothing else may run there. Details below. |
| **The single-writer lock** (`kb.db.lock`; a Postgres advisory lock) | Two NEXUS processes writing one store by accident. | Anyone or anything else: it is an integrity guard between cooperating NEXUS processes, not access control. It is per machine, and a store in a folder synced between computers is not protected across them. |
| **The hash chain and the sealed record** | Undetected edits: `/lineage/verify`, `/governance/verify` and `/chain/status` name a record, a governance row or an archive block whose content no longer matches its hash. | An owner with write access to the store, who can rewrite records and recompute the chain. A record's inclusion proof can be checked without the store (W8), and since W9 every block is signed: a credential verifies offline with `nexus-verify`. Whoever holds both the store and the key file can still write and sign a consistent history; anchoring, when on, bounds how far back. |
| **The instance key** (`instance_key.json` beside `kb.db`, W9) | A credential forged or altered without the key: `nexus-verify` names a signature that is not by a key `/identity` lists, or that falls outside that key's period. A stolen backup holds no key unless it was made with `--with-key`: a backup leaves the key out and its manifest says so (W16 part 7b), and a store restored without it makes a new key. | Anyone who runs as the account NEXUS runs as, and an administrator of the machine, can read the key and sign as the instance. The key file is that account's alone (W16 part 5a): mode 0600 on POSIX, and on Windows an access list of one entry, set before the key is written and, for a key that exists, at its first use; on a file system that keeps no access list (`/cortex/stats.instance_key` says `unsupported`) the folder's permissions are its only protection. A key that was copied is replaced and then revoked (`POST /governance/revocations/confirm`, W16 part 5b): its word is withdrawn from a block on, and `talima-verify` refuses its signature for that block or any after it (`signature_by_revoked_key`); for a block before it a copy of the key still signs. A recipient who fetches `/identity` from the instance itself takes the instance's word for its own keys, its revocations among them. |
| **Anchoring** (`NEXUS_ANCHOR=rfc3161`, off by default, W9) | Backdating: a block an RFC 3161 authority stamped cannot claim to be older than the stamp, checked offline with `nexus-verify --tsa-cert`. Only each signed block's 32-byte hash and a nonce leave the machine. | Whether the authority is trustworthy is the recipient's choice. A stamp dates a hash, never the truth of the content. Whoever watches the network sees when this instance stamps a block. |
| **Governed actions** (`action_records`, W10b) | A request NEXUS sends for a person going unrecorded: its row is written before it leaves or it is not sent, and its outcome before the result is used; a key header is recorded by name and fingerprint only. `NEXUS_SIGN_REQUESTS=on` (off by default) signs each one under RFC 9421 with the instance key. | An action a client takes is recorded only as the client reports it (`client_reported`). `/identity/signed-action` answers anyone holding a signature, with no token, with that action's receipt: its target, request hash, status and trigger, never the person, who is a salted commitment. A signed request tells its recipient which instance sent it. |
| **The container's network** (compose, `internal: true`, no gateway) | A NEXUS container reaching the internet: no default route, and `scripts/verify_deploy.py` proves a connect to a public address fails at once. The policy is the network's, not the application's (law 17). | The `api` profile, whose NEXUS has a route out to its model server (declared). A NEXUS run outside a container has no egress control. |
| **The admission gate** (every claim before it is stored) | Terms shaped like the runtime's own markup or like an imperative clause, from the model or from a seed. | Intent: it reads the shape of a term, not what the text means. |
| **The reference gateway** (`NEXUS_REFERENCE_GATEWAY`, on by default since 1.5.0) | It withholds a search result whose title or snippet breaks one of three rules, labels the rest, and cuts an address to its host. It reduces and measures what reaches the prompt (`docs/REFERENCE_GATEWAY.md` prints the measured rates, including how often a rewritten instruction got through). | It does not judge intent, and the rates it measured are findings, not a bound: whoever knows its rule got 10 of 12 planted instructions past it. `off` switches it off. |
| **Confirmation** (`"confirmed": true`, Law 3) | A governed act (seeding, assertion, archival, search, an envelope) taken without the request saying so. No `confirmed` defaults to true; a refusal is recorded (`NEXUS_REFUSAL_LEDGER=on`, the default). | Whoever holds the token or the identity can confirm. |
| **The desktop bundle** (MCP over stdio) | The bundle opens no network listener and makes no network call: CI's smoke (`scripts/bundle_smoke.py`) records every bind, connect, name lookup and subprocess call of its binary and allows only three, each by its stack and shape: the standard library's own socket pair, urllib3's import-time IPv6 probe, and on Windows the `ver` query Python 3.11 runs for the OS version. | Its owner setting is asserted by the tester and never verified, and every record says so. |
| **A release's origin** (artifact attestations, the signed image, the published sha256; W16 part 6) | A file or an image put in a release's place by anything but this repository's release workflow at that release's tag: `gh attestation verify` and `cosign verify` refuse it (`docs/DEPLOY.md` gives the commands), and a release holding a file that does not verify is never created. From v1.1.0 on. | Whoever can push a tag and start the workflow in the repository makes a release that verifies: the attestation says which workflow at which tag, and nothing about the source at that tag. The binaries and bundles carry no publisher's signature (no Authenticode, no Apple notarisation): allow-list them by hash. A file nobody checks is protected by nothing. |
| **The interceptor's credential pass-through** (`docs/INTERCEPTOR.md`) | A provider's key ending up in the record: the key a harness sends in a header passes through to the provider and is recorded by the header's name and the first 16 hex characters of its SHA-256 only. Its value is in no file the interceptor writes and in nothing it prints. | A header counts as a credential by its name (the page lists the names): a key sent under another name passes through and the record does not mention it. A key a provider takes in the URL's query passes through and is recorded nowhere. The interceptor holds the key in memory while the exchange passes. |
| **OAuth for a remote connector** | **Not built**: the remote connector is not built yet (`docs/CONTRACTS.md`, "Not built yet"). MCP is stdio only. | |

**Secrets NEXUS handles.** An API backend's key (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) is read by one module
(`backend/providers/api_settings.py`), sent as a header and kept out of every record, log and request body.
A Postgres URL's secrets are blanked on every line that names the store (`docs/OPERATOR_RUNBOOK.md`, the hosted
store). The store itself is not encrypted at rest: `kb.db`, `archive.db`, the Chroma folder, the kept requests
(compressed, not encrypted) and every backup are plain files. Protect them as you would the conversations they hold.
A note held by `POST /commit` (W9) is kept with its salt in `kb.db` (`held_commitments`) and in every backup: its
commitment hides it from whoever sees a receipt or the chain, not from whoever reads the store.

## Deployment security checklist

1. Run on localhost (the default, `NEXUS_HOST=127.0.0.1`). In token mode `start.py` refuses to launch on any other
   address of a host (a server started by `uvicorn` directly checks no bind).
   Beyond one machine, use proxy mode behind an identity proxy that terminates TLS and enforces multi-factor
   authentication: the compose deployment's `hosted` profile is that shape (`docs/DEPLOY.md`). The console profiles
   (`stub`, `ollama`, `api`) are not: Caddy adds TLS and no person's login, and every client beyond loopback is
   asked for the token (W16-B31), the console's one shared credential, so run them only on a network that is
   yours, where Caddy as shipped obtains no public certificate (`docs/DEPLOY.md`). Behind a proxy, `NEXUS_ALLOWED_HOSTS` names what your
   clients address the instance by (the compose profiles set it).
2. Set `NEXUS_API_TOKEN` in `.env`. To generate one:
   `python -c "import secrets;print(secrets.token_urlsafe(32))"` (run here). Give a dashboard or an auditor's script
   `NEXUS_READ_TOKEN` (W16), made the same way and different from the API token, rather than the API token: it reads
   and changes nothing. It narrows a credential, not who can open the console: its pages give the operator's
   session to a local client, and to a client beyond loopback that enters the API token.
3. Keep `.env` and `data/` out of git (both are gitignored: check before pushing), and rotate the token at once if
   it ever leaks.
4. In token mode (the default), a GET needs the token or the console's session when it is an evidence read under
   `/lineage`, `/belief`, `/governance`, `/kb/as-of`, `/work-units`, `/commitments` or `/actions`, `/whoami`, or a
   read that returns store content, `/events/recent`, `/graph/snapshot`, `/memory/column`, `/curiosity/recent`,
   `/kb/index/pending`, `/kb/dedup/pending`, `/search/pending`, `/kb/trails`, `/cortex/stats`, `/kairos/status`,
   `/chain/status` or `/outcome/questions` (thirty-six gated reads: A-2, W4, W6, W8's proof, W9's credential and
   commitment receipt, W10b's action receipt, W16's eleven and its key revocations, the learned components, UI-1's
   kept request and record search, UF-1's answer and open questions, and UF-2's ledger); every other GET is open under the localhost posture — see THREAT_MODEL.md before
   changing the bind.
5. Back up the stores (`scripts/backup.py`, then `scripts/restore_verify.py`: `docs/OPERATOR_RUNBOOK.md`); they are
   the system's memory and its audit record. Run the restore drill the runbook gives before you need it. A backup
   leaves the instance's key out; one made with `--with-key` is kept as the key is.
6. Encrypt the disk the stores and the backups live on (BitLocker, FileVault, LUKS), or under the hosted store the
   database: NEXUS has no encryption of its own.
7. For a record that may become evidence, turn anchoring on (`NEXUS_ANCHOR=rfc3161`): a signature proves who
   sealed, and only a stamp from an authority proves when.
8. Read THREAT_MODEL.md before any deployment beyond a single local machine.

## Proxy mode (`NEXUS_AUTH_MODE=proxy`, W4)

For a process behind an identity proxy (Tailscale Serve, Cloudflare Access). The boundary is a loopback peer and one
header: a request is accepted only from a loopback address on a real port, carrying `NEXUS_IDENTITY_HEADER` exactly
once, and only when that login is `NEXUS_OWNER_IDENTITY`, compared exactly; the process answers for that one owner.
The proxy authenticated the person; NEXUS did not, and takes no bearer token. With no owner set, every request is
refused (403 "owner not set"); a login is never adopted.

Exactly means that only the spaces and tabs around the login and around `NEXUS_OWNER_IDENTITY` are trimmed. Nothing
is case-folded or normalised, so the owner's login in another case, or with a U+00A0 beside it, is refused.

The proxy attaches the login to every request the owner's browser sends, so a page from another site could post as
the owner. A request that could change state (any method but GET, HEAD and OPTIONS) is therefore refused with 403
when a browser sent it from another site: its `Sec-Fetch-Site` is present and is not `same-origin`, or it carries
`Origin` and no `Sec-Fetch-Site`. The console's own requests say `same-origin`. A client that is not a browser sends
neither header and is not refused. Serve the console over HTTPS or on loopback: a browser appends `Sec-Fetch-Site`
only to a request whose URL is "potentially trustworthy" (W3C Fetch Metadata Request Headers, §3, Working Draft of
21 September 2026), which W3C Secure Contexts §3.1 defines to include `https` and `wss` and the loopback ranges
`127.0.0.0/8` and `::1/128`. So over plain HTTP at another address the console's own writes would carry `Origin`
alone and be refused. That fails closed, and every documented
deployment path is HTTPS or loopback.

It rests on three facts the operator must make true:

- the proxy removes a client's own copy of the identity header before it sets its own, since NEXUS takes whatever a
  loopback peer sends;
- every process that shares the network namespace is a loopback peer, so nothing else may run there;
- the proxy passes the browser's `Sec-Fetch-Site` and `Origin` headers through as they came, since the cross-site
  rule reads them.

`start.py` launches uvicorn with `--no-proxy-headers`, so the peer is the socket's own. In proxy mode `/health` and
`/healthz` are the only paths open without an identity; they carry no belief content. See THREAT_MODEL.md.
