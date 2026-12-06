# CHANGELOG

## 1.1.0

- **The Talima v1 specification.** `docs/TALIMA_SPEC.md` states the standard so that it can be implemented without
  reading NEXUS: the record's fields, the canonical encoding, each hash, the seal, the chain's links, the Merkle
  proofs, the receipts, the credential and each verification rule, with the 1.0.0 fixtures as its test vectors. A second
  producer written from it alone (`conformance/minimal_producer.py`, the Python standard library only) makes
  records and a chain that `talima-verify` accepts, and the tests break each of its 52 rules in turn and require
  the failure the document names. The verifier gained what that needed: `--chain` for a chain document, the
  record recomputed when every field is disclosed, a header's shape and a key's id. It is also stricter than
  1.0.0's where a document or a command line was wrong: a `--key` or a `--reveal` salt that is not one ends with
  status 2 and no verdict, and an identity whose `keys` is not a list with status 2; a receipt whose block is not
  labelled layout 2, and a proof whose block is labelled neither 2 nor the older 1, are refused
  (`block_malformed`); a document that holds a NaN, a name given twice, upper-case hexadecimal where a byte
  string is read, or `true` where an integer belongs is refused. The 1.0.0 fixtures get the verdicts they got.
  `talima-intercept chain` writes the interceptor's chain.
- **The public repository and its image.** The project is published as `Slickfish/talima`
  (https://github.com/Slickfish/talima) and its image is `ghcr.io/slickfish/talima`. The compose file's default
  image names it (so do `deploy/cloud-init.yaml`, `.env.example` and `docs/DEPLOY.md`), and the image's source
  label and the contact the seeder sends to Wikidata name the repository. The release workflow names its image
  after the repository it runs in (`ghcr.io/<owner>/<repository>`, in lower case) and writes no name of its own,
  so a fork's release pushes the fork's image. A deployment that pulled the earlier default sets `NEXUS_IMAGE`
  to the image it wants.
- **The front page and the marks.** The README opens with Talima: one sentence, the mark, badges, a quick start of
  three commands that verifies the specification's test vectors offline, and how Talima compares with ordinary
  logs, SCITT receipts and agent audit-trail drafts; NEXUS's page follows unchanged. Three marks in fixed colours
  (clay, ink and paper) join `docs/brand/`, for pages that show an SVG as an image and give it no colour of its own.
- **The release's tag is checked before anything is built.** `release.yml`'s dispatched tag is trimmed of ASCII
  white space, and a tag that is not `v1.2.3` or `v1.2.3-` and lower-case letters and digits, or that the
  repository does not hold, is refused by its first job; every other job waits for that one, takes the tag from it
  and checks the tag out by its full name; the two that publish take from it whether the tag is a dry run, and no
  image is pushed and no release is created unless it said the tag is not one; the release is created only for
  that tag.
- **The model digest where `localhost` has two addresses.** With Ollama at its default address on Windows, no
  record carried the model's content digest (`/cortex/stats` → `replay_capture.with_digest` stayed at 0): the read
  shared the model probe's 0.25 s connect budget, which ends as the HTTP client turns from `::1` to `127.0.0.1`.
  The digest and the daemon's version are read on a budget of their own, after the answer. Earlier records stay
  without a digest. On such a host the model probe and the provider's health check can still fail while the model
  answers: `OLLAMA_URL=http://127.0.0.1:11434` or `NEXUS_PROBE_CONNECT_TIMEOUT=0.5` ends that
  (`docs/OPERATOR_RUNBOOK.md`).
- **Security hardening, mapped to the Essential Eight.** `docs/SECURITY_MAPPING.md` gives each of the eight
  strategies its rows, built with their tests or declared with their reasons, and a release's notes carry those
  rows: `scripts/security_notes.py` writes the section and the release workflow runs it. NEXUS supports an
  adopter's controls; software cannot be compliant with the Essential Eight. `THREAT_MODEL.md` gives every
  limitation a status (closed, reduced, declared or by design) and a table of what is built against each.
  `SECURITY.md` states the update policy and the private reporting route. `docs/DEPLOY.md` says what is left to
  the host: a second factor at the identity provider, encryption at rest, anchoring for evidence, the restore drill.
  On upgrade, a start or a request that is now refused: a bind beyond loopback in token mode on a host; a request
  addressed to a name not declared in `NEXUS_ALLOWED_HOSTS`; an owner set in token mode; a read of store content
  without the token or the console's session; a hosted backup whose `pg_dump` is of another major than the server's.
- **An owner declared in token mode is refused at start.** `NEXUS_OWNER_IDENTITY` is read in proxy mode only, so
  a process that set it while `NEXUS_AUTH_MODE` was token (or unset) named an owner and checked none. The console,
  `start.py` and talima-intercept now refuse those settings by name and exit 2 with nothing opened; a hosted
  service whose tester is set therefore does not start in token mode. If your
  `.env` sets an owner and you run in token mode, clear `NEXUS_OWNER_IDENTITY` or set `NEXUS_AUTH_MODE=proxy`
  behind an identity proxy.
- **The console's session on this machine only; beyond it, the token once.** In token mode the console's pages
  give their session to a local client alone (a loopback peer whose request carries no header a proxy adds). A
  client beyond loopback, which behind Caddy is every client, is shown a one-field form and is given the session,
  `Secure`, for `NEXUS_API_TOKEN` entered there (`POST /console/session`, from the console's own origin; the
  read-only token is refused there by name). On upgrade, a browser that reaches the `stub`, `ollama` or `api`
  profile through Caddy is asked for the token once per browser session, again after NEXUS restarts (each process mints its own session), and again when the console is opened from a link on another site (the session cookie is `SameSite=Strict`). A fresh host's cloud-init starts nothing while `NEXUS_API_TOKEN` is still its placeholder, `FILL-ME`, under the `stub`, `ollama` and `api` profiles; its log says what to run, as root, once it is set.
- **The interceptor.** A standalone recorder an agent harness is pointed at as its model endpoint
  (`python -m backend.intercept`, the binary `talima-intercept`): every exchange passes through on its way to the
  provider and is recorded, the request before it is sent and the response when it is complete, and sealed into a
  chain `talima-verify` checks offline. It speaks the Anthropic Messages and the OpenAI-compatible Chat Completions
  protocols, relays a stream event by event and byte for byte, fails closed (a harness holds a completed response
  only if its record is written), stores a credential by its header's name and a fingerprint only, and records each
  tool use the model asks for and each result the harness reports as seen, never as executed. It loads no memory
  engine, and a guard read from the import graph holds that. Tested against a stub provider; the check against a
  live one is `scripts/intercept_smoke.py`, run with your own key. `docs/INTERCEPTOR.md`.

## 1.0.0 (20 November 2026)

The first public release of NEXUS, the reference engine of the Talima record and verification standard
(`docs/TALIMA.md`).

- **A sealed record of every answer.** When the model answers, NEXUS writes a hashed record of the turn: what the
  model was shown, which claims the answer used, a hash of what it said, whether NEXUS was learning, and who asked,
  when the request or an identity proxy names someone. The console releases an answer only after its record is
  written, and the idle cycle seals the records into a signed, hash-chained archive.
- **Proofs and credentials a stranger checks offline.** Each sealing block carries a Merkle root over its records
  and is signed with the instance's own Ed25519 key (`GET /identity`). A decision credential discloses only the
  fields you choose, and `nexus-verify` (also named `talima-verify`) checks it with no access to the store. A
  commitment seals a note now, to reveal later.
- **Actions recorded beside the answers.** Every request NEXUS sends for a person is recorded before it leaves and
  sealed; signing those requests under RFC 9421 is off by default.
- **The record read back.** Every answer that rested on a given claim, oldest first; and what the store held at any
  past instant.
- **Governed memory.** A claim is never deleted (archival is a recorded act), a weight adjustment is a recorded event
  within a bound, contradictions are kept and surfaced, and learning can be frozen, with the learning state sealed
  into every record. A new instance starts frozen.
- **The reference gateway, switched off by default**, for search results on their way into the prompt: it reduces
  what reaches the model and measures what it withheld (`docs/REFERENCE_GATEWAY.md`).
- **Ways to run it.** The console on your own computer with a local model (Ollama or LM Studio) or an API model; a
  desktop bundle for the Claude desktop app, over MCP; a container image and compose profiles, with a Postgres store
  and a hosted profile behind an identity proxy; backup with a restore check.
- **Replay capture.** The seed, the model digest, the options and the exact request are kept beside each record.

What this release does not do is listed in `docs/CONTRACTS.md`, "Not built yet".
