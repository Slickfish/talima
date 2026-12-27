# NEXUS Threat Model

Honest map of the current security posture. This document describes what IS
implemented, not aspirations; what is not built is said where it would be
used.

## What NEXUS is (security-relevant)

A FastAPI server on hardware its operator controls. Its stores are SQLite
files on local disk or, for the hosted profile, a Postgres database
(`NEXUS_STORE=postgres`). It answers with a local model (Ollama or LM
Studio) or an API model (OpenAI-compatible or Anthropic), in which case the
prompt, with the claims put into it, and the API key leave the machine for
that API; embeddings go to the same backend or to `NEXUS_EMBED_URL`. Every
outbound request it makes for a person is recorded before it leaves: the
look-ups in Wikidata, the seeds from Wikidata and ConceptNet and the web
search through SearXNG (`SEARXNG_URL`), each confirmed (Law 3). The look for
a search engine is recorded too and asks for no confirmation: it names no
words and goes only to this machine or its own network. A search's words
reach the public engines that SearXNG asks. One more outbound path is off by
default: anchoring to an RFC 3161 authority. Signing the seed and search
requests under RFC 9421 (also off by default) adds headers to them and opens
no path of its own. Identity is
one of two modes: a bearer token (one operator), or an identity proxy in
front that names the person, one owner per process; the hosted profile runs
one process and one database per tester. The desktop bundle runs the MCP
server over stdio, with the client's own model.

## Assets

- `data/kb.db` — accumulated knowledge base (potentially sensitive).
- `data/archive.db` / archive chain — integrity-critical audit record.
- The live chat stream (SSE) — conversational content in transit.
- `NEXUS_API_TOKEN` — the single API credential.
- `data/chroma/` — vector store derived from KB content.
- `instance_key.json` beside `kb.db` — the instance's Ed25519 signing key (W9): whoever holds it can sign blocks
  and credentials as the instance. Not in a backup unless the backup is made with `--with-key` (W16 part 7b), which
  is then kept as the key is.
- `held_commitments` in `kb.db` — notes a person committed to with `POST /commit` (W9), kept with their salts.
- `request_bodies` in `kb.db` — the exact text of each request sent to the model, kept beside its record
  (`NEXUS_KEEP_REQUESTS`, on by default): the prompt, with the claims and the history it carried, earlier answers
  among it. The words of each answer are kept beside its record only while `NEXUS_KEEP_ANSWERS` is on (off by default).
- `action_records` in `kb.db` — each outbound request NEXUS sent for a person: its target, its hash, a key header's
  name and fingerprint (never its value), and the accountable identity, in clear, with a salted commitment of it in
  the record's hash (so the open lookup by signature names no person, and the token-gated receipt does).
- Backups (`scripts/backup.py`) — copies of the stores and the files beside them: every asset above but `.env`,
  which holds the token, and the instance key unless the backup is made with `--with-key`.
- The identity proxy's header — in proxy mode, whoever can reach the loopback port with that header is the owner.

## Trust boundaries

```
user/browser ─(token, or an identity proxy in front)─ NEXUS API (127.0.0.1:8000 by default)
   NEXUS API ↔ the model: Ollama / LM Studio (local), or an API (prompt and key leave the machine)
             ↔ the store: SQLite on local disk, or Postgres (the hosted profile)
             ↘ Wikidata, ConceptNet and SearXNG: confirmed, each request recorded first
             ↘ an RFC 3161 authority (NEXUS_ANCHOR=rfc3161, off by default): each signed block's hash
MCP client (Claude Desktop) ─stdio─ the bundle's NEXUS (no network listener)
```

## Current protections (verified in code)

- **Default bind 127.0.0.1, and no plain HTTP beyond this machine in token
  mode** (`start.py`'s `resolve_bind`; the bind rule, W16 part 3b): in token
  mode a `NEXUS_HOST` that is not a loopback address is refused, exit 2, the
  refusal stating the rule; proxy mode may bind any address, its proxy being
  the TLS and the login. The one exception is the NEXUS image's own
  `NEXUS_BIND_SCOPE=container`, so the shipped compose profiles bind `0.0.0.0`
  inside their container, where TLS is the front's (Caddy); no shipped file
  but the image sets it (`tests/test_w16_bind_rule.py`), and set by hand
  elsewhere it opens the same exception. The rule is `start.py`'s: a launch by
  uvicorn directly checks no bind. A non-loopback host it does bind (proxy
  mode), `start.py` warns for (since W1).
- **Security headers on every response** (`backend/security_headers.py`, W16
  part 3c), but the 500 that the server's outermost handler writes for an
  unhandled exception, which no middleware reaches (BACKLOG W16-B7): a
  Content-Security-Policy (the console's two pages: their own
  origin's files and only the inline script and style elements carrying that
  response's fresh nonce, never `'unsafe-inline'`; every other response:
  nothing at all, and no framing), `X-Content-Type-Options: nosniff` and
  `Referrer-Policy: no-referrer`. The console renders under it in Chromium
  (`tests/test_w16_s1_console_renders.py`), and its pages hold no inline
  handler or style attribute (`tests/test_w16_console_inline.py`).
- **Bearer-token auth on every state-changing endpoint** (POST/PUT/DELETE,
  including `/chat` — it writes to the substrate via extraction and
  consolidation). Constant-time comparison (`secrets.compare_digest`).
  Token from `NEXUS_API_TOKEN`, or generated once per process the first time
  a gated request needs it, and printed once. The console carries no token
  (W16 part 4a): its pages set the session cookie, below.
- **The console's session cookie** (`nexus_session`, W16 part 4a): set in token
  mode by the console's two pages for a local client, and by
  `POST /console/session`, `Secure`, for a client beyond loopback that enters the
  token (W16-B31); a secret each process mints, never the token. HttpOnly, so the
  page's scripts cannot read it; SameSite=Strict; and a request it
  authenticates that can change state is refused when a browser says it came
  from another site (`Sec-Fetch-Site` other than `same-origin`) or sends an
  Origin with no `Sec-Fetch-Site`; a client that sends neither is no browser
  and passes: the cross-site rule proxy mode applies
  (`tests/test_w16_session_cookie.py`).
- **All SQL parameterised** — audit found zero string-built queries
  (`backend/kb/tiered_store.py` and all other DB code use `?` placeholders).
- **No eval / exec in `backend/`, and one subprocess site**: W0b's environment
  read (`backend/providers/replay_capture.py`) runs `git` and `nvidia-smi` as
  argument lists, no shell, a 5 s timeout, once per process. (This line said
  "no subprocess anywhere" until W1 found the W0b site.) `start.py` creates a
  process at four places and never through a shell (W1, by AST guard): two
  children of its own interpreter (`-m venv`, `-m pip install -r
  requirements.txt`, each only on a yes) and the one hand-over, whose argv is
  either this interpreter running uvicorn or the repo's `.venv` interpreter
  re-running `start.py`.
- **Law-gated destructive operations** additionally require `confirmed=true`
  in the request body (seeding, dedup-archival, web search).
- **Signed blocks and offline credentials (W9).** Every archive block appended
  is signed with the instance's Ed25519 key (`backend/memory/instance_key.py`);
  `GET /identity` serves the public keys, each with its period as a block
  range. `scripts/nexus_verify.py` checks a credential or a reveal with no
  store and no NEXUS import (an AST guard holds it to the standard library),
  and names a signature by a key the pinned identity does not list, or
  outside that key's period, and any disclosed value its commitment does not
  open.

## Known limitations, each with its status

Every limitation below carries one status, and `tests/test_w16_threat_model.py` holds that it does and that the
table after the list follows it, row for row.

| Status | What it means |
|---|---|
| `closed` | Built against, and nothing of it is left. It stays listed so that a reader of an earlier version finds it |
| `reduced` | Narrower than it was. What is left is said, and the table names the tests of what was built |
| `declared` | It stays. The supported answer is named, and it is yours to put in place |
| `by design` | A property of what NEXUS is. The alternative is named |

- **Open reads in token mode.** *Status: reduced.* In token mode (the default), the GETs that return no store content are
  open: a GET needs the token or the console's session when it is an
  evidence read (`/lineage/*`, `/belief/*`, `/governance/*`, `/kb/as-of`,
  `/work-units/*`, `/commitments/*`, `/actions/*`), `/whoami`, or a read that
  returns store content (`/events/recent`, `/graph/snapshot`,
  `/memory/column`, `/curiosity/recent`, `/kb/index/pending`,
  `/kb/dedup/pending`, `/search/pending`, `/kb/trails`, `/cortex/stats`,
  `/kairos/status`, `/chain/status`, `/outcome/questions`; W16, UF-1), thirty-six gated reads (A-2, W4, W6,
  W8's proof, W9's credential and commitment receipt, W10b's action receipt,
  W16's eleven and its key revocations, the learned components, UI-1's kept request
  and record search, UF-1's answer and open questions, and UF-2's ledger); every other GET (`/kb/stats` and `/state/summary`, which
  count; `/cortex/drift`; `/eval/recent`, which scores; the status, identity
  and API pages; the UI pages) is open. What is left is that sentence's second half: the reads that count, score or
  describe the instance answer anyone who reaches the port. Mitigated by the localhost bind;
  MUST be revisited before any LAN exposure (proxy mode, below, closes them).
  `tests/test_auth_coverage.py` derives the gated reads from the router and
  checks this sentence, SECURITY.md's and `.env.example`'s against them.
- **No TLS of its own.** *Status: reduced.* NEXUS serves plain HTTP. In token mode `start.py` refuses, at start,
  to bind anything but a loopback address on a host, so the bearer does not cross a network in the clear by its
  configuration; the NEXUS image binds inside its container (`NEXUS_BIND_SCOPE=container`, set in the image's own
  environment), where Caddy or an identity proxy is the TLS. What is left is yours: TLS is always a proxy's and is
  required for any exposure; the chat stream is plain HTTP on localhost; and the rule is `start.py`'s, so a launch
  by uvicorn directly (`docs/FIRST_RUN.md`) checks no bind, and `NEXUS_BIND_SCOPE=container` set by hand anywhere
  but in the image opens the image's exception there.
- **One shared operator token, no per-user identity.** *Status: reduced.* Anyone with `NEXUS_API_TOKEN` has full
  write access. The optional read-only token (`NEXUS_READ_TOKEN`) is the one narrower role: it reads every gated
  read, and a request bearing it that could change state is refused, 403 by name, before the route runs. What is
  left: both tokens are shared, neither is a person's, and there are no per-user tokens. A person's identity is
  proxy mode's, one owner a process; the hosted profile isolates testers by process and database, not by role.
- **No logins and no second factor of its own.** *Status: declared.* NEXUS authenticates no one, so it has no
  second factor to offer. The supported answer for any deployment beyond one machine is proxy mode behind an
  identity provider that enforces multi-factor authentication (`docs/DEPLOY.md`). An owner declared in token mode
  is refused at start, and each hosted service carries a marker for the one mode it runs in
  (`NEXUS_AUTH_MODE_REQUIRED=proxy`, W16-B33), so a hosted service edited into token mode does not start, its
  tester (`NEXUS_T1_OWNER` and on) set or not. As shipped every hosted service runs in proxy mode, and one whose tester is unset accepts no
  request through its proxy but the health checks, and those only once `NEXUS_T1_HOSTS` (and on) declares the
  proxy's name: until then the name is refused (403, `host_not_allowed`), and after it every other request for
  want of an owner (403, owner not set).
  A file edited into token mode with its marker taken out as well and its tester unset runs in token mode, bound
  to loopback inside its pod: that is another deployment, and its editor's.
- **The operator token rode the console's page.** *Status: closed.* Until v1.1.0 the console's page carried the
  operator token in its markup, so whatever could read the page held the token. The page carries none now: the
  console holds a session cookie (`HttpOnly`, `SameSite=Strict`) that script cannot read, and no page is given
  the token. The session itself is the next limitation.
- **The console's session beyond loopback.** *Status: reduced.* In token mode there is no person's login. The
  console's pages give their session, which holds every right of the operator token, to a local client alone: a
  loopback peer whose request carries none of the headers a proxy adds that NEXUS reads (`RELAYED_HEADERS` in
  `backend/identity.py`). A client beyond loopback is asked for the token once a browser session, in a one-field
  form, and is given the session, `Secure`, for the right one (W16-B31), and is asked again after a restart (each
  process mints its own session) or from a link on another site (the cookie is `SameSite=Strict`); behind Caddy
  (the `stub`, `ollama` and `api` compose profiles) that is every client. A fresh host's cloud-init starts
  nothing while the token is still the placeholder it ships, `FILL-ME`, under those profiles; it reads `.env` as
  the shell does, so a line the shell does not take for an assignment (`NEXUS_API_TOKEN = FILL-ME`, spaced) is
  not refused, though compose may read it. What is left: the token is one shared credential, with
  no person's login and no second factor, and nothing counts or slows the attempts, so its strength is the
  operator's (generate it as `SECURITY.md` says); a relay on the same host that adds none of those headers (a TCP
  relay such as `ssh -L`, `socat` or `kubectl port-forward`, or nginx's `proxy_pass` with no forwarding header
  set) makes every client it relays local; and any local process is the operator, as it could take the token
  before. A cookie is scoped
  to the host, never the port, so another server on the same host name receives it whenever the browser visits
  that server. A local client's session is not `Secure` (the console is plain HTTP on loopback), and every session
  ends with the process, so a console left open across a restart reloads once or asks again. Acceptable for one
  operator, on their own machine or behind Caddy on a network only its operator reaches (where Caddy as shipped
  obtains no public certificate: `docs/DEPLOY.md`); where others can reach the console the supported answer is the
  hosted profile: proxy mode behind an identity proxy that signs each person in. Run nothing untrusted on the same
  host name.
- **A page under another name could reach the console.** *Status: closed.* The attack: a web page whose host name
  an attacker rebinds to this machine (DNS rebinding) is, to the browser, the console's own origin on the console's
  port. Until v1.1.0 nothing read `Host`, and such a page fetched the console, took its session cookie, read a
  gated route and wrote (measured), and the interceptor recorded exchanges addressed to its port under other
  loopback names. Both servers now answer only a request whose Host, and every Origin it carries, names the
  instance (`localhost`, `127.0.0.1` or `[::1]` on the port it arrived at) or a name the setting declares; anything
  else is refused 403 by name before any route or forwarding runs, with nothing written or recorded, in both
  modes. The setting is `NEXUS_ALLOWED_HOSTS`: `host[:port]` separated by commas, a name with no port on any port,
  a wildcard and an empty entry refused at startup; the shipped compose profiles set it. The names it declares
  are the next limitation.
- **A declared name is trusted as the instance's own.** *Status: declared.* A page under a name
  `NEXUS_ALLOWED_HOSTS` declares (the compose profiles declare Caddy's) is the console's own origin to the
  browser. The supported answer is to declare only names whose DNS you control.
- **No encryption at rest.** *Status: declared.* `kb.db`, `archive.db`, the Chroma folder, the kept requests
  (compressed, not encrypted) and every backup are plain files, and under the hosted store the database holds
  them. NEXUS has no encryption of its own. The supported answer is the disk's (BitLocker, FileVault, LUKS) or,
  under the hosted store, the database's (`docs/DEPLOY.md`).
- **The instance key sits beside the store.** *Status: reduced.* The key file is its owner's alone: mode 0600 on
  POSIX; on Windows an access list of one entry, the account NEXUS runs as, with nothing inherited from the
  folder. It is made so before the key is written, and a key that exists is made so at its first use, its bytes
  untouched; `/cortex/stats.instance_key` says what was found, and `unsupported` there (a file system that keeps no
  access list) leaves the folder's permissions as its only protection. A backup leaves the key out and says so;
  one made with `--with-key` holds a copy of the key and is kept as the key is. A key that was copied, or may have
  been, is replaced and then revoked (`POST /governance/revocations/confirm`): its word is withdrawn from a block
  on, the chain seals the record, `/identity` states it, `talima-verify` refuses that key's signature for that
  block or any after it (`signature_by_revoked_key`), and the instance signs such a block at issue with its key in
  force. What is left: whoever runs as that account, and an administrator of the machine, who can take any file,
  can read the key and sign as the instance; no keystore of the operating system's (DPAPI, Keychain) holds it.
  A revocation does not reach back: a copy of the key still signs a block before the revocation's, and only a
  chain or an anchor shows more. It is made through the console alone: the MCP process and the interceptor make
  none, though their chains and documents honour one they hold. It travels with the identity: a recipient holding
  one taken before the revocation holds a list that lacks it (a chain document shown with it is refused,
  `revocation_unstated`; a credential alone is not). And it needs a verifier that knows it: a `talima-verify` from
  before v1.1.0 passes over a revocation and takes the revoked key's signatures. `/identity` is the instance's own
  word for its keys: a recipient should take it by a channel they trust, or pin a key with `--key` (a pinned key is
  taken as active at every block, so pinning an old key after a rotation accepts its copy's signatures anywhere),
  and take it again after a rotation the operator announces: an identity taken before one leaves the old key's
  range open, which is what a copy of that key is checked against.
- **An undisclosed field is hidden jointly, not alone.** *Status: by design.* The record hash rides every
  credential's proof (W8's leaf) and is over every field, so a credential that discloses every field but one, the
  lineage id
  included, lets that one be tested against guesses. A credential names the lineage id only when it is disclosed,
  so its random bits hide the rest from whoever lacks it; the id is no secret from anyone who reaches the instance
  (it rides every `done` frame and `/events/recent`), and with it small undisclosed fields can be guessed
  together. The alternative is to disclose less: a credential that keeps the lineage id back.
- **A signature proves who sealed, not when.** *Status: declared.* With the store and the key file, an owner can
  rewrite a history and sign it consistently. The supported answer is anchoring (`NEXUS_ANCHOR=rfc3161`, off by
  default), which dates each block by an authority, so a rewrite cannot claim to be older than the stamps it
  lacks. It is the recommended setting for any record that may become evidence (`docs/DEPLOY.md`).
- **A signed request names its sender.** *Status: by design.* With `NEXUS_SIGN_REQUESTS=on` every request NEXUS
  sends for a person carries the instance key's id, and `/identity/signed-action` gives whoever holds a signature,
  with no token, that action's receipt: its kind, target, request hash, status, trigger and seal, with the
  accountable identity only as a salted commitment. The signature value is the capability; it travels in the
  request's own headers. The alternative is the default: off.
- **A release's origin rests on the repository.** *Status: reduced.* Until v1.1.0 a release's files could be
  checked against nothing but the page that served them. Every file a release carries now has a GitHub artifact
  attestation (SLSA provenance) made by the release workflow at the release's tag; the release is created only
  after each one verified, and its notes give each file's sha256; the image is signed with cosign, keyless, by the
  digest the registry gave it (`docs/DEPLOY.md` gives the commands). What is left: whoever can push a tag and
  start the workflow in the repository makes a release that verifies, so an attestation says which workflow at
  which tag and nothing about the source at that tag. The binaries and the bundles carry no publisher's signature
  (Authenticode and Apple notarisation were declined for v1.1.0): allow-list them by hash. Four of the workflow's
  actions, GitHub's own, are named by a major version and not by a commit. And the release workflow's new steps
  have not run: its first dispatch is where they are first seen.
- **What ships is what resolved on the day.** *Status: reduced.* An image is whatever its requirements resolved to
  when it was built. What the built image ships is listed, audited against the advisory database and described by
  an SBOM at each release, and an advisory that nothing answers for stops the release. The image's base is named
  by digest, and a check says when its tag has moved on. What is left: eight advisories have no fixed version, four
  in chromadb (in Chroma's HTTP server, which NEXUS never starts) and four in orjson (in its `loads` and `dumps`, which
  nothing NEXUS runs calls), and tests hold both reasons; and nothing rebuilds the image when its base moves: the check
  is run by hand, and a rebuild is a release.
- **No independent review.** *Status: declared.* Nobody outside the project has reviewed NEXUS's security, and the
  release notes say so until someone has. The supported answer is your own review, and what there is to review it
  with is open to anyone: the tests this page names, the OpenSSF Scorecard run on the public repository, and a
  private route for a report (`SECURITY.md`).

## Proxy mode (`NEXUS_AUTH_MODE=proxy`, W4)

For a process behind an identity proxy (Tailscale Serve, Cloudflare Access,
a pod's reverse proxy), one process per person. Decided once at startup;
any value but `token` and `proxy` is refused by name, having opened nothing.

- **The boundary is a loopback peer and one header, and the process answers
  for one owner.** One middleware (`backend/identity.py`, `IdentityGate`)
  takes every request the app serves (the routes, `/vendor`, the framework's
  `/docs`, `/redoc` and `/openapi.json`) except `/health` and `/healthz`,
  and applies, in order: the peer is a loopback address with a real port
  and not an address the request's `X-Forwarded-For` names (else 401); the
  identity header (`NEXUS_IDENTITY_HEADER`, default `Tailscale-User-Login`)
  arrives exactly once and non-empty (else 401); an owner is set (else 403
  "owner not set", never adoption); the login is the owner's, compared
  exactly (else 403); a request that could change state did not come from
  another site (else 403, below). `require_token` requires the middleware's
  verdict, so a gated route refuses even if the middleware were missing.
- **Exactly means exactly.** Only the spaces and tabs around the header's
  value and around `NEXUS_OWNER_IDENTITY` are trimmed. Nothing is
  case-folded, normalised or split at a comma. So the owner's login in
  another case, with a U+00A0, U+2003 or U+3000 beside it, in fullwidth
  letters or with a lookalike letter is another login, and is refused.
- **A request from another site is refused.** The proxy attaches the login
  to every request the person's browser sends, so a page from another site
  that they open could post to NEXUS as them. So the last step, after the
  owner checks, refuses with 403 any method but GET, HEAD and OPTIONS whose
  `Sec-Fetch-Site` header is present and is not `same-origin`, and one that
  carries `Origin` with no `Sec-Fetch-Site`. The refusal is one fixed
  sentence. It names neither the origin nor the login. The console's own
  requests say `same-origin`. A request with neither header comes from a
  client that is not a browser (curl, the operator's scripts, the simulated
  UAT), and is not refused.
- **What the cross-site rule rests on.** The rule does not compare `Origin`
  with the console's own origin: the Host rule (W16 part 4d) reads `Host` and
  refuses an `Origin` naming another host, but the scheme and the port the
  browser was served on are the proxy's to know. The browser knows them, and
  says what it found in `Sec-Fetch-Site` (W3C Fetch
  Metadata Request Headers, §2.3). A browser that predates the header sends
  `Origin` on a POST and is refused, so the rule fails closed for it. A
  browser that sends neither header is not refused. The proxy must pass
  both headers through as the browser sent them. Serve the console over
  HTTPS or on loopback: a browser appends `Sec-Fetch-Site` only to a
  request whose URL is "potentially trustworthy" (W3C Fetch Metadata
  Request Headers, §3; W3C Secure Contexts, §3.1: `https`, `wss` and the
  loopback ranges `127.0.0.0/8` and `::1/128`), so over plain HTTP at another address the console's own writes
  carry `Origin` alone and are refused. That fails closed, and every
  documented path is HTTPS or loopback (BACKLOG W4-D4, closed by this sentence). GET and HEAD are not
  checked: no GET route writes, and no response carries CORS headers, so a
  page from another site cannot read one. The rule does not cover a program
  on the person's own device that is not a browser. Behind Tailscale, which
  identifies the device, such a program is the person as far as NEXUS can
  tell.
- **The proxy authenticates the person; NEXUS does not.** A bearer token is
  no credential in proxy mode: none is accepted, minted, printed or served
  to the console page, which shows "running as <login>" from `/whoami`.
  Each turn's record carries the login as `accountable_identity` and
  `identity_mechanism` `proxy` (W4 part 1b); a request body naming another
  `accountable` is refused (422 `accountable_mismatch`) and writes nothing.
  Governed acts' `actor_id` and the work units' actor fields stay what the
  body asserts (a register line).
- **What the identity rests on.** The proxy removes a client's own copy of the
  identity header before setting its own: NEXUS takes whatever a loopback
  peer sends. Every process in the network namespace is a loopback peer, so
  nothing else may run in it. uvicorn runs with `--no-proxy-headers`
  (`start.py` passes it in proxy mode): with proxy headers on, uvicorn
  replaces a trusted peer with an address from `X-Forwarded-For` and keeps
  the original nowhere, and uvicorn 0.54.0, the version installed here,
  carries an entry's port too (`_parse_host_port` in
  `uvicorn/middleware/proxy_headers.py`), so a launch that trusts every
  address would let a remote peer write
  itself in as `127.0.0.1:4444`. The peer rule refuses port 0 and any peer
  an `X-Forwarded-For` entry names, so that launch fails closed.
- **The only open paths are `/health` and `/healthz`**: liveness for a
  container's HEALTHCHECK and a monitor, with no belief content. `/healthz`
  says the mode, the header and whether an owner is set, never the login.
- **Not built, and said:** a governed act's `actor_id` is still the body's
  assertion; the real identity providers are documented, not exercised;
  each owner's process must have its own data root (nothing refuses two
  sharing one under Postgres).

## Deployment posture

- **Default: localhost only.** This is the supported configuration for one
  operator.
- For testers on a server: the hosted profile (`docs/DEPLOY.md`), proxy mode
  behind an identity proxy you run (Tailscale Serve or Cloudflare Access),
  which terminates HTTPS; Caddy only relays to each tester's NEXUS there, on
  plain HTTP inside the host. `NEXUS_HOST=0.0.0.0` on a host in token mode
  is refused by `start.py` (the bind rule; `uvicorn` run directly checks no bind).
- Keep `.env` (token) out of git — it is gitignored; verify before pushing.

## Hardening: what is built against each limitation

One row a limitation, in the order above and with the status it carries there. A `closed` or `reduced` row names
the tests of what was built. A `declared` or `by design` row names the answer, and the tests of anything built
around it. `docs/SECURITY_MAPPING.md` sets the same work beside the strategies of the Essential Eight.

| Limitation | Status | What is built, or the answer | Its tests |
|---|---|---|---|
| Open reads in token mode | reduced | Every read that returns belief or store content needs the token or the console's session: thirty-six gated reads, listed in `SECURITY.md` and derived from the router, twelve of them the reads that return store content outside the evidence routes (W16 part 4b, UF-1), which the console reads with its session cookie. In proxy mode every path but `/health` and `/healthz` needs the proxy's identity | `tests/test_auth_coverage.py`, `tests/test_w16_store_content_reads.py` |
| No TLS of its own | reduced | The bind rule (W16 part 3b): in token mode a bind that is not loopback is refused at start on a host, stating the rule; the image's own scope is the one exception, behind Caddy or an identity proxy. Under the hosted profile the identity proxy terminates HTTPS; under the `stub`, `ollama` and `api` profiles Caddy serves it (`docs/DEPLOY.md`) | `tests/test_w16_bind_rule.py`, `tests/test_w16_s5_containers_still_bind.py` |
| One shared operator token, no per-user identity | reduced | One narrower role, the optional read-only token (W16 part 4c), refused on every route that could change state. One owner a process under proxy mode | `tests/test_w16_read_token.py`, `tests/test_w16_s4_no_right_lost.py` |
| No logins and no second factor of its own | declared | Proxy mode behind an identity provider that enforces multi-factor authentication. Built around it: an owner declared in token mode is refused at start (W16 part 7d), and the shipped hosted profile is held to proxy mode with an owner each | `tests/test_w16_mfa.py`, `tests/test_w4_hosted.py` |
| The operator token rode the console's page | closed | The console holds a session cookie in place of the token, and no page carries the token (W16 part 4a) | `tests/test_w16_session_cookie.py` |
| The console's session beyond loopback | reduced | The session to a local client alone (a loopback peer whose request carries none of the headers a proxy adds that NEXUS reads); a client beyond loopback is asked for the token in a one-field form, from the console's own origin (once a browser session, and again after a restart (each process mints its own session) or from a link on another site (the cookie is `SameSite=Strict`)), and the session it is given is `Secure` (W16-B31). Left: one shared credential with no lockout; a same-host relay that adds none of those headers (a TCP relay, or nginx's `proxy_pass` with no forwarding header set); wherever others can reach the console, the hosted profile, proxy mode behind an identity proxy | `tests/test_w16_session_cookie.py`, `tests/test_w16_read_token.py` |
| A page under another name could reach the console | closed | The Host rule (W16 part 4d): a request addressed to a name that is not the instance's, or declared, is refused 403 by name before a route or a forwarding runs, by the console and by the interceptor | `tests/test_w16_s10_rebinding.py`, `tests/test_w16_host_rule.py` |
| A declared name is trusted as the instance's own | declared | Declare only names whose DNS you control | none |
| No encryption at rest | declared | The disk's own encryption (BitLocker, FileVault, LUKS), or the database's under the hosted store | none |
| The instance key sits beside the store | reduced | The key file is its owner's alone, made so before the key is written and at a key's first use (W16 part 5a; Windows itself at the operator's gate). A copied key is replaced and revoked from a block on (W16 part 5b; the Talima specification's 1.1, with its vectors). A backup leaves the key out and says so (W16 part 7b) | `tests/test_w16_key_access.py`, `tests/test_w16_revocation.py`, `tests/test_w16_s6_key_never_rewritten.py`, `tests/test_w16_backup_key.py` |
| An undisclosed field is hidden jointly, not alone | by design | A credential names the lineage id only when it is disclosed: keep it back, and the rest is hidden by its random bits | `tests/test_w9_credentials.py` |
| A signature proves who sealed, not when | declared | Anchoring (`NEXUS_ANCHOR=rfc3161`), off by default and recommended for any record that may become evidence | `tests/test_w9_anchor.py` |
| A signed request names its sender | by design | Off by default (`NEXUS_SIGN_REQUESTS`); on, the receipt gives the accountable identity only as a salted commitment | `tests/test_w10b_actions.py` |
| A release's origin rests on the repository | reduced | Every file of a release attested by the release workflow at its tag, the image signed by digest, the release created only after each file verifies, and each file's sha256 in the notes (W16 part 6) | `tests/test_w16_release_assets.py`, `tests/test_public_names.py`, `tests/test_release_tag.py` |
| What ships is what resolved on the day | reduced | Each release lists, audits and describes what its image ships, and an unanswered advisory stops it; the image's pip; the base named by digest, with a check on its tag (W16 part 6) | `tests/test_w16_release_audit.py`, `tests/test_w16_image_pip.py`, `tests/test_w16_base_image.py` |
| No independent review | declared | Your own review. Built around it: an OpenSSF Scorecard workflow for the public repository (W16 part 6e), and a private route for a report (`SECURITY.md`) | `tests/test_w16_scorecard.py` |
