# CHANGELOG

## 1.4.0

- **README describes the code beside it.** Its status still said version 1.0.0, because a test held that whole section
  as it stood in November. It names no release and no date now (the badge names the latest release), and its list of
  what is not built is the one in `docs/CONTRACTS.md`; a test holds both. It says what the console's Traces page shows,
  and links the website, https://slickfish.github.io.
- **Claims read out of a server's error, counted.** Until 1.3.0 an error of Ollama's was taken for the answer and read
  for claims, and those claims are still in the store. `python scripts/server_error_claims.py --db data/kb.db` counts
  them; it finds each such record by the record's own hash, and changes nothing. The entry for 1.3.0 below, and that
  release's notes, say that nothing in such a record tells the error from an answer. That is wrong: its hash does.
- **The interceptor's page names the file a stranger needs**: `scripts/nexus_verify.py`, which is whole.
  `scripts/talima_verify.py`, which the page named alone, runs that file and needs it beside it.
- **llama-index-core is no longer required, and Pillow is no longer in the image.** Nothing in NEXUS used it but one
  module that nothing calls. With it go the 30 packages it alone brought (83 MB), Pillow and its advisory
  (CVE-2026-137940) among them, so eight advisories are answered and not nine. An environment that has them keeps them
  until you remove them: `pip uninstall llama-index-core pillow`. The image names its setuptools now, 84.2.1, because
  that package had been what kept it current.
- **A reply of blank lines alone is no answer, on the record too.** After a reasoning, or before an error, Ask said that
  no answer was stated while Traces drew one of a character or two. The record holds an answer of nothing now. A record
  from before 1.4.0 keeps what it holds, and its page says so.
- **The console says `talima-verify`**, the verifier's public name, where it said `nexus-verify`. They are one program.
- **The answer beside its question, proven.** A record holds an answer's hash and none of its words, so Traces could not
  show what a review was about. It shows the answer now wherever a copy exists whose hash is the record's, which your
  browser works out itself: in a later request of the conversation, whole up to 1,800 characters, or in the copy that
  `NEXUS_KEEP_ANSWERS=on` keeps beside the record. That setting is new and **off by default**; it changes no request
  and no record, and disposing of a record deletes the copy beside it, though not what a later turn's kept request
  carries. Where there are no words, the review panel says so before its buttons. `GET /lineage/{id}/answer` gives the
  same.
- **A queue of answers to review**, on Traces: the ones nobody has reviewed whose review would count for a claim, the
  oldest first, each saying whether it can be read, and after each review a way to the next. No person orders, groups
  or counts it. With `NEXUS_LABEL_QUESTIONS=on` it also shows the questions about single claims that nobody answered
  (`GET /outcome/questions`), which until now were shown once.
- **The ledger per work unit.** What the turns of each unit were shown and what their answers used of it, over a window
  and at one level, by where each source came from, with the reviews in force: `GET /work-units/ledger`, or
  `python scripts/unit_ledger.py --db data/kb.db`, which only reads. It is counted from the record each time, stored
  nowhere, and counted a second way beside it; a difference is named. No figure is by a person. It is what a change to
  what NEXUS learns is measured by. The gated reads are thirty-five.
- **Consolidation counts what you used, and no longer what is near it.** It turned a pair of terms into an association
  after counting the signals that crossed it, and every question sends signals to everything near its words. On a test
  instance that made 475 associations in three days of eight questions, and the claims shown fell by almost half. It now
  counts the turns that said both terms, each in the question or in the answer, 7 of them over 3 half days, and every
  pair starts from nothing. `/kairos/status` says since when it counts. The old counters are kept and decide nothing.
  **Learning stays frozen where it is frozen.**
- **A way to decide the unfreeze.** `scripts/unfreeze_decision.py` says what switching learning on would do to your
  instance, down to the first cycle, run on a copy, and says DO NOT UNFREEZE where a reason stands.
  `scripts/unfreeze_after.py` puts the time since beside the 30 days before, a turn, and says GO BACK where it must. Both
  only read, and neither runs while NEXUS serves. The steps are in `docs/OPERATOR_RUNBOOK.md`.
- **What a store holds that it should not, counted.** `python scripts/store_hygiene_report.py --db data/kb.db` counts
  the claims read out of a server's error, the ones known only from the instance's own answers, and the associations
  that are given beside claims; it says what it cannot tell, and what `scripts/archive_pregate.py` would do. It knows
  each by the record and not by its words, prints none of them, and changes nothing.

## 1.3.0

- **A new console, at `/`.** It is an application of its own, built from `console/` with every dependency pinned and
  hashed; the instance serves it, it loads nothing from any other host, its build can be reproduced, and it carries
  its SBOM. Ask is its first page: a question with its classification, work unit and accountable person, the answer,
  and what the instance proposes, each confirmed on its own card. The console `/` served until now is at `/legacy`,
  unchanged, and still has the graph, seeding, the model override and the gauges. A bookmark to `/` opens the new one.
  It has no control for a file: what is in one has never been given to a model, on either page.
- **Traces: any record, and what the model was shown.** `/trace` searches and narrows the records
  (`GET /lineage/search`: newest first, at most 1,000 read for one request, and by no person) and opens one: its
  question, its sources with what became of each since, what stands out (a superseded source, an answer whose every
  source from memory was made out of the instance's own earlier turns, a source shown at prominence 0.00, a search
  result withheld), and the request as it was kept, by part and whole. `GET /lineage/{id}/request` gives that request with its check
  against the record's `request_hash`, or says why none was kept, and what the kept bytes do not cover: for an MCP
  client's turn they are the block NEXUS handed it, and for a relayed request the one the application sent. The page
  computes the hash again in the browser. A character that shows nothing or turns the text around it is drawn as its
  code. An answer is reviewed, and its evidence made, on the same page.
- **Classification and source reliability, recorded.** A request may declare one of the PSPF's six markings, and a
  source may be admitted with one and with a grade of its reliability. A record takes the highest marking of what the
  model was shown, and seals it; a source marked later takes the records it was shown in to that level in every view,
  and changes nothing sealed. Nothing declared is not a level and is shown as not declared; an instance where nothing
  is marked answers as it did, but for the two readings put right below.
- **A view is bound to one level.** Once an instance holds several markings (not declared counts as one), a list
  refuses to mix them (`409 mixed_classification`, naming the levels) until it is asked for one with
  `classification=`; what cannot be split by level, the association graph first, is refused or says what it
  withholds. A turn below the highest level the instance has carried is given nothing of that graph: no association
  row, no name of another turn's, no citation forecast, and not the model it would choose. This is a rule about one screen and not access control:
  anyone with the token reads every level, and some traces of a higher turn remain in a lower one
  (`docs/CONTRACTS.md` names those that are known). Where they matter, run one instance for each level.
- **What the reference gateway withheld is on the record** (`reference_gateway`: how many results, by which rule, and
  the rank of each withheld), sealed. Until now it was on the turn's stream alone.
- **Two readings put right.** An error of the model's server is told as one. Until now Ollama's (a model that is not
  there, a server that failed) was the answer: read for claims, kept in the conversation and recorded as what the
  model said; and an error inside a stream that had begun, any provider's, was dropped. Now the answer is empty; the
  stream and `done` tell the error to whoever asked, and the record says that there was one, and not its words, which
  can repeat the question. An error that ends a part of an answer fails the turn by name, and an error status of
  LM Studio, OpenAI or Anthropic fails it as before, with no record. A record made before 1.3.0 of a question that
  met such an error keeps the error as its answer, and Traces shows it as one: nothing in that record tells them apart.
  `NEXUS_REPLY_SEPARATION=off` does as before. And a supersede that named an answer, and no claim, replaced
  nothing for `GET /kb/as-of` and was left out of `/cortex/stats.recall.superseded_claims`; it is now about the claims
  that answer counted for (`held_superseded`).
- **Pillow's one advisory is answered, not fixed** (CVE-2026-137940, a crash in its `ImageMath`; no fixed version is
  published). llama-index-core requires Pillow, and nothing in the image but Pillow itself names that module, which
  `tests/test_w16_release_audit.py` holds. The release's audit refuses it again once a fixed version is published. The
  same applies to v1.2.0, which carries the same Pillow.
- **Contracts.** The recall and as-of reads are version 3 and MCP's contract is version 6, for the marking and the
  one-level rule; `done` stays version 6. There are thirty-two gated reads, the newest the kept request and the record
  search. Every record written before this release verifies unchanged.

## 1.2.0

- **A hosted service does not start in token mode.** Each service of the `hosted` compose profile carries a
  marker for the one mode it runs in, `NEXUS_AUTH_MODE_REQUIRED=proxy`: with its mode edited to token it is
  refused at start (exit 2, by name, nothing opened), whether or not its tester is set. Until now only a tester
  that was set refused it. A compose file of your own that was copied from the hosted profile needs the line.
- **The model server's probes reach a name's second address.** `NEXUS_PROBE_CONNECT_TIMEOUT` now defaults to
  0.5 s. It was 0.25 s, which is the HTTP client's own wait between a name's addresses, so where `localhost` is
  `::1` before `127.0.0.1` (Windows) and the model server listens on `127.0.0.1` alone, `/healthz` read
  `model_probe: failed` and each turn proposed pulling a model that was there. A model server that is not running
  now costs each probe 0.5 s where it cost 0.25 s. `OLLAMA_URL=http://127.0.0.1:11434`, or a timeout you set
  yourself, still holds.
- **A ledger of confirmed labels.** What a person confirmed is now read as labels: an accepted outcome, a
  supersede, an assertion and an archival each say something of the claims they touched, and
  `backend/learn/labels.py` reads that from the rows the store already keeps, storing nothing.
  `/cortex/stats.labels` counts them; `scripts/cl_label_count.py --db data/kb.db` counts them read-only on an
  instance and says first when there are fewer than 100; one act in five is held out by a fixed rule, and
  `scripts/cl_evaluate.py` grades a component on those beside prominence order. Nothing is fitted on them yet.
- **Two settings for what fills the prompt's slots, both off.** `NEXUS_SELF_EXTRACTION_RENDER`
  (`claim`, `association` or `omit`) decides how a claim the model's own answer left in the store is shown:
  as a claim, as before; under its own header as unconfirmed, unless a person confirmed it; or not at all.
  `NEXUS_INJECTION_MIN_WEIGHT` gives no slot to a row whose weight at injection is under it. At the defaults
  (`claim` and `0`) every request is byte for byte what it was; each record names a setting that is not at its
  default, and `scripts/cl_loop_measure.py --renders` prints what each changes on a fixture.
- **What people have said of a claim, counted.** A claim's provenance (`GET /belief/{id}/provenance`) and each row
  of an answer's provenance panel now carry its confirmations and refutations, read from the confirmed acts on
  every call and stored nowhere, with a confidence that says how little one label is: the mean and the 90%
  interval of a Beta posterior (one confirmation reads 0.67, between 0.22 and 0.97). An approval of a whole answer
  is spread over the claims it rested on. A claim nobody has checked says "never checked", never a number. The
  counts move no weight and no rank.
- **A learned ranker beside the frozen model (nothing installed by default; off by default).** A projection over
  the claims' vectors and a usefulness scorer can be fitted on the confirmed labels (`scripts/cl_fit.py`, or the
  idle cycle with `NEXUS_LEARNED_FIT=on`; a fit writes nothing). Installing one is a confirmed act
  (`POST /governance/components/confirm`), refused unless the artefact was fitted on every training act the
  ledger holds with seed 0, unless the store reproduces a sent one when it fits it again, and unless the
  evaluation harness reads the scorer more than 0.02 over what is in force on the held-out labels; each act is a sealed governance record, and an earlier scorer can be restored. With
  `NEXUS_LEARNED_RANKING=on` an installed scorer reorders retrieval only among consecutive claims of one tier and
  one evidence class, never past a row of another, and the turn's record names it (`learned_components`; `done`
  contract version 5). On the
  pre-registered rig (60 worlds, seeded, whose vectors vary 16 coordinates) the fitted scorer read +0.1058 over
  the prominence order on the held-out labels, with standard error 0.0095, most of it on claims a confirmed act
  had already judged (on the rest, +0.0477 with standard error 0.0233); on vectors that vary all 768 coordinates a
  few hundred labels were too few, and on an instance the promotion rule at install decides.
- **A plausibility report from confirmed claims only (nothing installed by default; off by default).** A small
  model fitted on the claims people confirmed or corrected, installed through the same confirmed act as the learned
  ranker, can score each extracted claim, offer near-duplicate pairs to the existing review and list claims whose
  reverse it finds more plausible (`NEXUS_PLAUSIBILITY_REPORT=on`), and the turn's record names it (`done` contract
  version 6); it never refuses a claim or moves a weight. On
  the pre-registered rig (40 worlds whose truth is a type structure) it read +0.6266 over the prominence order on
  the held-out labels, with standard error 0.0130; its near-duplicate offer found none of the planted pairs, and on
  an instance the promotion rule at install decides.
- **Outcome-steered association, built switched off (CL-4).** With `NEXUS_ASSOCIATION_OUTCOMES=on` a turn's
  co-activity no longer moves an edge of the association graph: it lays an eligibility trace for each pair it would
  have strengthened, keyed to its record, and a confirmed outcome on that record moves those edges inside the envelope
  in force, each move recorded and sealed. Each retrieved claim still enters the graph at its own weight, as before,
  so a contradicting move that takes a retrieved claim's edge below the claim's own weight is undone, as far as that
  weight, the next time the claim is retrieved. The shipped
  envelope permits no move; frozen, nothing is written. Proven on a rig with planted outcomes; it shows the mechanism,
  not that an outcome makes the graph better.
- **The system can ask (off by default).** With `NEXUS_LABEL_QUESTIONS=on` the idle cycle asks, at most
  `NEXUS_LABEL_QUESTIONS_PER_DAY` (5) times a day, whether one claim is right: the claims the most answers rest
  on and the least is known about come first. The console shows a card with the claim, how many answers rest on
  it and what people have said of it, and three answers: right, wrong, not sure. Nothing is written until a
  person clicks; an answer is an ordinary confirmed outcome, and "not sure" is recorded as an answer that labels
  nothing, so the question is not put again for a week. Questions wait for someone to be at the console: while
  any waits, no more are queued. The order is a setting, `NEXUS_LABEL_QUESTIONS_ORDER` (`ranked` or `random`).
  On a rig of 40 seeded worlds, 20 questions asked in the ranked order raised the held-out score from 0.5981 to
  0.659, and 20 asked at random to 0.6005 (a difference of +0.0585, standard error 0.0194, over the 37 worlds
  whose exam could be scored): that was the pre-registered run, and it is why `ranked` is the default. A
  replication on 160 more worlds did not reproduce it (+0.0052, standard error 0.0102, over 155 worlds), so the
  rig does not show that either order gathers better labels (`scripts/cl_question_rig.py`); it is a rig, not an
  instance.
- **orjson's four advisories are answered, not fixed.** The image and the desktop bundles carry orjson 3.13.0 because
  chromadb requires it; it has four advisories and no fixed release, all in its `loads` and `dumps`. chromadb and
  FastAPI import it where NEXUS runs, and nothing NEXUS runs calls either function: chromadb calls them only in its
  server, which NEXUS never starts, and in its HTTP client, which NEXUS never configures. Measured on the built image
  over the console, the MCP server and the interceptor, and held by `tests/test_oj_orjson.py` and a guard that fails
  any test in which orjson's `loads` or `dumps` is called. The release's audit accepts the four with these answers
  (`deploy/advisories_answered.json`), and refuses them again if a fixed release is published. orjson is removed only
  by removing chromadb, or by an unreviewed import shim, neither taken for v1.2.0. The same applies to v1.1.0, with
  one difference: when v1.1.0 was built, langsmith and langgraph-sdk required orjson too, so removing chromadb would
  not have removed orjson from it; langsmith calls orjson only when it traces, and langgraph-sdk only in its client
  for a LangGraph server, neither of which NEXUS uses, and v1.1.0 driven over the same three paths called it nowhere.
  No separate advisory is published.
- **A version's second dry run.** A release tag whose suffix begins with `dryrun` is a dry run, so `v1.2.0-dryrun2`
  builds everything and publishes nothing. Until now only a suffix of exactly `dryrun` was, and `v1.2.0-dryrun2`,
  dispatched on its own tag from the public repository, would have been released. A tag on an earlier commit runs
  that commit's workflow.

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
