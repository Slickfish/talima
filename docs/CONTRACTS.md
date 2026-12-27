# Contracts

What the code and its tests hold NEXUS to, in one place: the laws, the settings, the events a turn streams, the
record's contracts (how an answer is recorded, proved, read back and dated, and what passes the reference gateway),
and what is not built yet. Tests read this page: most compare a section with the code and fail when the two
disagree; the others read it for its encoding, for its wording (the gateway's copy rule; the statements that
mark something not built, as "Not built yet" below describes), for its list of what is not built, and, in the
suite's own setup, for the names of the settings.

The text names the development record's items (W5, W9), packets (AR, AS-1) and ledger lines (B-40) as it was
written; that record is not published, and `docs/GLOSSARY.md` says what each kind of name refers to.

## The laws

1. Frozen dataclasses. Replace whole state, never mutate.
2. Capabilities not model names in routing logic.
3. Confirm before: pull model, seed KB, delete data, archive triples.
4. Tier triples (0-4), never delete.
5. `num_ctx=8192` max.
6. Async generator loop, yield SSE events.
7. Stable system prefix, dynamic content appended.
8. Compaction cheapest-first: snip→micro→collapse→auto.

## Env (.env in repo root)

```
LLM_BACKEND=ollama                # ollama | lmstudio | stub | openai | anthropic (W3: stub is a deterministic in-process provider for CI and the stub compose profile, no model server; openai an OpenAI-compatible chat endpoint and anthropic the Messages API, the api compose profile); any other value is refused by name at startup, and so is an api backend whose model is unset
OLLAMA_URL=http://localhost:11434
LM_STUDIO_URL=http://localhost:1234
OPENAI_BASE_URL=https://api.openai.com/v1   # LLM_BACKEND=openai: the OpenAI-compatible endpoint (W3); /chat/completions and /models under it
OPENAI_API_KEY=                   # sent as Authorization: Bearer; read in one module (backend/providers/api_settings.py), never recorded; a local endpoint may need none
OPENAI_MODEL=                     # REQUIRED under openai: the chat model the endpoint serves (NEXUS names none); the record names the model the endpoint REPORTS, as openai:<name>
OPENAI_EXTRACTION_MODEL=          # the extraction model under openai; unset = OPENAI_MODEL
ANTHROPIC_BASE_URL=https://api.anthropic.com   # LLM_BACKEND=anthropic: the Messages API (W3); /v1/messages and /v1/models under it
ANTHROPIC_API_KEY=                # sent as x-api-key; read in one module, never recorded
ANTHROPIC_MODEL=                  # REQUIRED under anthropic: the Claude model asked for; the record names the model the API reports, as anthropic:<name>; the request's max_tokens is the caller's context size (8192 answering, 4096 extraction), no seed
ANTHROPIC_EXTRACTION_MODEL=       # the extraction model under anthropic; unset = ANTHROPIC_MODEL
NEXUS_EMBED_URL=                  # the api backends' embedder, an OpenAI-compatible base URL (/embeddings appended), with NEXUS_EMBED_MODEL: both or neither (W3; Anthropic offers no embedder); neither = the idle scans do not embed, said on /cortex/stats.embedder
NEXUS_EMBED_MODEL=                # the embedding model at NEXUS_EMBED_URL
NEXUS_EMBED_API_KEY=              # that endpoint's own key when it wants one; sent as Authorization: Bearer
SEARXNG_URL=http://localhost:8888  # optional, Phase 10a/b; docs/SEARCH_SETUP.md starts an engine there (CM-6)
NEXUS_STARTUP_PROBE=background     # sync | background | off  (Packet R.2)
NEXUS_PROBE_CONNECT_TIMEOUT=0.5    # seconds (Packet R.2; 0.25 through v1.1.0, DIGEST-B1); since W3 also every provider's health() connect, which /healthz awaits; at 0.25 or under it reaches only the first address of a name that has two (localhost where it is ::1 first)
NEXUS_RECALIBRATION=on             # on | off — kill switch (Packet S.2)
NEXUS_GOVERNANCE_SEAL=prompt       # prompt | snapshot | off  (Packet S.2b)
NEXUS_GOVERNANCE_SEAL_INTERVAL_MINUTES=0   # floor, 0 = every cycle (S.2b)
NEXUS_CONTRADICTION_PAIRS=                 # path to a pair file (Packet T.2)
NEXUS_EXTRACTION_VOCABULARY=on             # on | off — rollback (Packet V.1)
NEXUS_RELATION_VOCABULARY=                 # path to a relation list (V.1)
NEXUS_SEMANTIC_SLOTS=0                     # candidates the semantic channel may add (W.1)
NEXUS_SEMANTIC_MIN_SIMILARITY=0.35         # MEASURED (W.2); was 0.55, unmeasured
NEXUS_SEMANTIC_INDEX_BATCH=32              # beliefs embedded per KAIROS idle cycle (W.1)
NEXUS_SEMANTIC_INDEX_EXCLUDE=              # unset = substrate relations; "" = index all (W.2)
NEXUS_CONSOLIDATION_BATCH=on               # on | off — off restores per-row commits (Packet AA)
NEXUS_RELATION_TRAILS=on                   # on | off — off stops trail laying (Packet AB)
NEXUS_TRAIL_SLOTS=0                        # candidates the trail channel may admit; 0 = channel off (AB)
NEXUS_CITATION_FORECAST=on                 # on | off — off restores the pre-AF.1 turn exactly
NEXUS_SUBSTRATE_WEIGHT_RESTORE=off         # off | on — on is the rollback: pre-AK max() restoration
NEXUS_ARCHIVAL_LEDGER=on                   # on | off — off writes no archival events (pre-AL exactly)
NEXUS_REFUSAL_LEDGER=on                    # on | off — off writes no refused_requests rows (S.2's outcome_events rows are not behind it); every refusal is still declared (pre-AT exactly)
NEXUS_HEBBIAN_PAIRING=topk                 # topk | full — full is the rollback: the pre-AM pairing loop exactly
NEXUS_HEBBIAN_TOPK=20                      # nodes paired per turn (AM); PROVISIONAL, fitted to nothing
NEXUS_SUBSTRATE_CLOCK_REFRESH=off          # off | on — on is the rollback: re-promotion refreshes the decay clock (pre-AN.2)
NEXUS_CITATION_CAPTURE=off                 # off | on — on captures per-turn labelling rows (AO); off writes nothing
NEXUS_FIRE_CAPTURE=off                     # off | on — on captures one row per compaction fire and the next-turn check (CP); off writes nothing
NEXUS_REFERENCE_GATEWAY=on                 # on | off — on (the default since 1.5.0, CM-6) judges, reduces and labels content from outside before it reaches the prompt (search results) and refuses an undeclared source at the store (W5); off is the rollback: the request, the record and the store as before, byte for byte; any other value is on, and /cortex/stats.reference_gateway names it
NEXUS_CITATION_RULES=on                    # on | off — off is the F.5 citation test exactly (AU); the version on done/lineage/capture says which ran
NEXUS_PROMPT_RENDER=narrow                 # narrow | legacy — legacy is the rollback: the pre-AW dynamic block byte for byte; the record names which render it saw
NEXUS_CURIOSITY_PLACEMENT=idle             # idle | turn — turn is the rollback: curiosity called on every turn exactly as before AX.1; idle runs it on the KAIROS cycle
NEXUS_LEARNING=live                        # live | frozen — the freeze switch (FZ-2); live is the shipped default and the rollback literal NEXUS_LEARNING=live; frozen stops every automatic learning write at five store methods, declared on done and /cortex/stats
NEXUS_LEARNING_FROZEN_SINCE=               # YYYY-MM-DD the operator asserts when setting frozen; displayed as asserted; unset with frozen reads "frozen since: undeclared" (FZ-2)
NEXUS_HISTORY_WRAP=on                      # on | off — off is the rollback: the pre-A history path byte for byte (CHANGE A); the carrier is kept either way
NEXUS_MCP_OWNER=                           # the accountable identity on every MCP record, asserted never authenticated (MCP-2); unset = unattributed; still an unexpanded ${...} = unattributed too, and stderr says so (W2)
NEXUS_MCP_DATA_ROOT=                       # the MCP process's data folder, an absolute path (MCP-2; W2); kb.db, archive.db, chroma/, snapshots/, turn_metrics.jsonl and the three logs under it, a log's own variable winning; unset, empty, relative or an unexpanded ${...} = the per-user default (%LOCALAPPDATA%\NEXUS; ~/Library/Application Support/NEXUS; $XDG_DATA_HOME/nexus or ~/.local/share/nexus), never the working directory, said on stderr
NEXUS_DATA_ROOT=                           # the console's data directory (W1); unset = data/ under the working directory, exactly as before; set = kb.db, archive.db, chroma/, snapshots/, turn_metrics.jsonl and the three logs under it; start.py --data-root sets it
NEXUS_STORE=sqlite                         # sqlite | postgres (W3b): the store backend; unset or empty = sqlite, the files under the data root exactly as before; postgres needs NEXUS_DATABASE_URL; any other value is refused by name at startup, having opened nothing (start.py and MCP's main: exit 2; the console's factory run without start.py raises the refusal by name and leaves by its traceback, exit 1: BACKLOG W3b-D10)
NEXUS_DATABASE_URL=                        # under postgres: a postgresql:// URL naming the database that holds every table kb.db and archive.db hold (one database per store); the data root then keeps chroma/, snapshots/ and the logs; its secrets are never printed, recorded or put on a command line: every value libpq reads as one (the password in the userinfo or as ?password=, sslpassword, libpq 18's oauth_client_secret and SCRAM keys), raw and percent-decoded, is blanked on every line that names the store and in the driver's own error text (W3b close, F6); percent-encode @ / : ? # % & = and spaces in a password: a URL libpq would not read as it was written is refused by name before anything connects (start.py and MCP's main: exit 2; connect(); the backup's client tools) and no line shows any of it, only one fixed marker: an unencoded / or @ (F6b), and whatever the driver's own libpq refuses to parse, which NEXUS asks it (D5; nothing connects): a % that begins no percent-encoding, a raw space, an upper-case scheme, a parameter libpq does not know (a mistyped ?passwd=, a secret to no reading), a parameter with no = or two; the refusal names the class and none of libpq's text; a URL libpq reads is shown with libpq's secret values blanked and the rest as written, and where psycopg is not installed no part of any postgres URL is shown; another scheme is refused by name
NEXUS_MCP_HANDLE_TIMEOUT=600               # seconds a retrieval waits for its record before it counts as retrieved-without-record (MCP-2)
NEXUS_REPLY_SEPARATION=on                  # on | off — off is the rollback: the pre-C-38 reply path, content is the answer and nothing is parsed (C-38)
NEXUS_KEEP_REQUESTS=on                     # on | off — on keeps the exact text NEXUS sent the model so a decision can be re-run; off keeps none, and each record says so (W0b)
NEXUS_KEEP_ANSWERS=off                     # off | on (UF-1) — on keeps the words of each answer beside its record, so whoever reviews it can read it; off, the default, keeps none, and the record's bytes and hash are the same either way
NEXUS_INFERENCE_SEED=on                    # on | off — off is the rollback: no seed sent, the pre-W0b request exactly; each record says why its seed is NULL (W0b)
NEXUS_ANCHOR=off                           # off | rfc3161 (W9) — off sends nothing; rfc3161 sends each signed block's 32-byte hash to an RFC 3161 authority on the idle cycle
NEXUS_ANCHOR_URL=                          # the authority's URL under rfc3161 (FreeTSA: https://freetsa.org/tsr)
NEXUS_SIGN_REQUESTS=off                    # off | on (W10b) — on signs each runtime action's request with the instance key (RFC 9421); off sends no signature header
NEXUS_ANSWER_RELEASE=after_record          # after_record | live (W6): after_record holds an answer's frames until its record is written, so no frame of an answer leaves the process without one (the answer itself still goes to the model server for extraction before the record); live is the rollback for the hold only: the answer's token frames go out as the model writes them; a record write that fails is declared (the record_failed frame, no done) in both; any value but live (in any case, spaces around it trimmed) is after_record, and /cortex/stats.recorder says so
NEXUS_AUTH_MODE=token                      # token | proxy (W4): token is the bearer gate exactly as before; proxy takes the login from NEXUS_IDENTITY_HEADER on a request from a loopback peer and answers only for NEXUS_OWNER_IDENTITY (the proxy authenticates the person, NEXUS does not; nothing is open but /health and /healthz; start.py adds --no-proxy-headers); any other value is refused by name at startup, having opened nothing (exit 2)
NEXUS_IDENTITY_HEADER=Tailscale-User-Login # proxy mode: the one header the login arrives in, exactly once and non-empty (Cf-Access-Authenticated-User-Email behind Cloudflare Access); a name no request could carry is refused at startup
NEXUS_OWNER_IDENTITY=                      # proxy mode: the login this process answers for, compared exactly; unset = every request is refused, 403 "owner not set", never adoption; set while the mode is token = refused at start, exit 2 (W16 part 7d: an owner's login is checked only in proxy mode)
NEXUS_ALLOWED_HOSTS=                       # W16 part 4d, both modes, the console and the interceptor: the names a request may be addressed to besides this machine's own (localhost, 127.0.0.1, [::1] on the port it arrived at): host[:port] separated by commas, a name with no port on any port; a request whose Host, or an Origin it carries, names neither is refused 403 host_not_allowed before anything runs; an empty entry, a wildcard (* or a leading .), a scheme, a path, a user or a port outside 1 to 65535 is refused by name at startup (exit 2); behind Caddy or an identity proxy, declare the name its clients use (the compose profiles set it)
NEXUS_INTERCEPT_UPSTREAM=                  # the interceptor (W10c, docs/INTERCEPTOR.md): the provider its exchanges are forwarded to, scheme, host, optional port and path prefix; required to serve (the commands that read a stopped store need none); plain http only to this machine
NEXUS_INTERCEPT_DATA_ROOT=                 # the interceptor's own folder (kb.db, archive.db, its key, its marker); required there; never the console's or MCP's root, and a folder holding a store it did not make is refused
NEXUS_INTERCEPT_OWNER=                     # the accountable identity on every intercepted record, asserted never authenticated; unset = unattributed; behind the identity proxy the proxy's login is recorded instead
NEXUS_INTERCEPT_INJECT=off                 # off | on — off is the shipped default and the rollback: a pure recorder, nothing added to a request, no memory engine loaded; on adds NEXUS's retrieval block as one delimited system block
NEXUS_INTERCEPT_PROXY_HEADERS=             # behind the identity proxy: the proxy's own headers, named, to keep from the provider (comma-separated; each exact, or a prefix ending in *); unset = guessed from the identity header's first word; the identity header and the forwarding headers stay here either way
NEXUS_SELF_EXTRACTION_RENDER=omit          # omit | claim | association — how a claim the model's own answer left in the store is shown: omit, the default since 1.5.0, gives an unconfirmed one no slot; NEXUS_SELF_EXTRACTION_RENDER=claim is the rollback, each shown as a claim; association keeps its slot and shows it under its own header unless a person confirmed it (CL-0, CM-2)
NEXUS_ASSOCIATIONS_AT_ZERO=hide            # hide | show — hide gives no slot to an association worth 0.00 (under 0.005), and it takes no place in the search; NEXUS_ASSOCIATIONS_AT_ZERO=show is the rollback (CM-2)
NEXUS_ASKED_WORDS=capped                   # capped | uncapped — capped holds the words of questions asked before (`recurring_query_term`) and the associations, together, to a fifth of the slots; NEXUS_ASKED_WORDS=uncapped is the rollback: such words count as claims (CM-2, UF-B16)
NEXUS_INJECTION_MIN_WEIGHT=0               # 0 to 1 — 0 is the rollback, every retrieved row as before; above 0, a row whose weight at injection is under it fills no slot (CL-0)
NEXUS_LABEL_QUESTIONS=off                  # off | on — off is the rollback: the idle cycle asks nothing and makes no call into the pass; on queues label questions for the console, each a `kb_pressure_alert` of type `label_question` (CL-2)
NEXUS_LABEL_QUESTIONS_PER_DAY=5            # 0 to 50 — the most label questions offered in any 24 hours of the process; anything else is 5, and /cortex/stats.label_questions says so (CL-2)
NEXUS_LABEL_QUESTIONS_ORDER=ranked         # ranked | random — the order label questions are asked in; ranked is what the pre-registered rig run gave and a larger replication did not reproduce, so the choice is the operator's; anything else is ranked, and /cortex/stats.label_questions says so (CL-2)
NEXUS_LEARNED_RANKING=off                  # off | on — off is the rollback and the kill switch: no learned scorer is asked, whatever is installed; on, an installed scorer deals retrieval's rows inside a tier and an evidence class, and the turn's record names it (CL-3)
NEXUS_LEARNED_FIT=off                      # off | on — off is the rollback: the idle cycle fits nothing; on, it fits a candidate in memory when the training labels have moved, and writes nothing (CL-3)
NEXUS_PLAUSIBILITY_REPORT=off              # off | on — off is the rollback: no plausibility score, offer or reversed list, whatever is installed; on, an installed model reports beside extraction and the dedup review, and the record names it (CL-5)
NEXUS_PLAUSIBILITY_FIT=off                 # off | on — off is the rollback: the idle cycle fits nothing; on, it fits a plausibility candidate in memory when the training labels have moved, and writes nothing (CL-5)
NEXUS_ASSOCIATION_OUTCOMES=off             # off | on — off is the rollback: today's Hebbian update and today's outcome response; on, a turn lays eligibility traces keyed to its record and moves no edge by co-activity, and a confirmed outcome on that record moves the traced edges inside the envelope, each move a sealed row; frozen, nothing is written (CL-4)
```

**Four settings were removed from that block, not wired.** `DB_PATH`,
`ARCHIVE_DB` and `CHROMA_DIR` were documented and read by nothing —
`create_services()` takes its paths as arguments and `start.py` only wrote the
keys back into `.env` (until W1, which stopped `start.py` rewriting `.env`
at all). The console's one path setting is `NEXUS_DATA_ROOT`, a directory
for every console file, never a file name per store. `NUM_CTX` is not configuration at all: `NUM_CTX = 8192`
in `backend/providers/ollama.py` is Law 5's ceiling, enforced by
`stream_chat` raising above it, and making it read the environment would let a
`.env` line raise the cap the law exists to hold.

H.4's precedent decided this: when three declared SSE events turned out to
have no emitter, the contract was corrected to match reality rather than
emitters added to match the contract. A documented knob that does nothing is
the same defect, and the same answer applies — with the one difference that
`NUM_CTX` must stay unwired on purpose, which is why it is named here rather
than merely deleted. `tests/test_dotenv_settings_take_effect.py` holds all
four in `UNREAD_BY_BACKEND` and fails if any acquires a reader.

## SSE Events (backend emits → frontend handles)

```
turn_start            {turn}
model_routed          {model, capability, override_active}
                       # + reason | locked | fallback_used | note, by path (four emit sites)
triples_injected      [{s, r, o, w, g, tier}, …]
rag_injected          {source, n_results, results}
                       # results: [{title, url, snippet, engine}, …]; source is "web" (no kb producer exists)
                       # + gateway, unless NEXUS_REFERENCE_GATEWAY=off (W5): {state, admitted, withheld,
                       #   by_rule, withheld_results}; n_results and results are then the admitted ones
                       # + searched_for, where the turn named the words to search for in `search` (CM-6)
prediction_generated  {expected_nodes, n_predicted}
token                 {t}
triples_extracted     [{subject, relation, object, confidence}, …]
                       # + plausibility, on each item only with NEXUS_PLAUSIBILITY_REPORT on and a model in force (CL-5)
prediction_error      {high_surprise, confirmed, missed, magnitude}
hebbian_update        {strengthened, weakened, formed, pruned, surprise_strengthened,
                       confirmed_strengthened, missed_weakened, pairing, protection}
contradiction_found   {subject, object, relation_a, relation_b, timestamp_a, timestamp_b,
                       source_a, source_b}
curiosity_surfaced    {node_id, score, question, epistemic_state, in_degree,
                       evidential_weight, confidence, confidence_deprecated}
compaction_fired      {tier, tokens_before, tokens_after, tokens_freed, items_removed, reason}
compaction_report     {pass_fail, violations, retention_rate, minority_loss_rate,
                       structural_summary, removed, removed_count}
                       # pass_fail is PASS | WARN (BD-3); removed is the full sorted
                       # list the vanished-concept rule computed, [] and 0 on PASS,
                       # never omitted; the same two fields ride that rule's
                       # violation, whose detail string is a five-name display slice (FC-0)
kairos_consolidation  {promoted}
chain_appended        {index, hash, sealed_count}
kb_pressure_alert     {type, action, ...type-specific fields}
                       # + domain, on every type but web_search
model_swap_starting   {from, to, capability, reason, fallback_used}
model_pull_proposal   {model, name, size_gb, improves, fallback}
eval_metric           {turn, answer_relevancy, faithfulness, context_precision,
                       composite, n_injected_triples}   # null = not computed (BB)
graph_activating      [{id, act}, …]
record_failed         {turn, reason, answer_released, claims_admitted, contract_version}
                       # W6: the record of this turn could not be written; the turn ends here with no
                       # `done`. reason is the error's class name. answer_released is false under the
                       # default release (the answer was held and is dropped) and true under `live`
done                  {turn, tokens, lineage_id, reinforcement, work_unit_id,
                       attribution_status, admitted_to_unit, unit_first_seen,
                       unit_closed, learning, contract_version, answer_chars,
                       reasoning_chars, answer_empty, extraction_input_chars,
                       extraction_input_truncated, extraction_gate}
                       # + unit_already_closed | unit_closed_at_time_of_turn | boundary_not_applied | unit_reopened | unit_not_closed | flags | answer_empty_reason, only when set
                       # + citation_forecast, only when the citation forecast ran (AF.1)
                       # + learned_components, only when a learned component took part in the turn: the
                       #   scorer that dealt its retrieval order and its projection (CL-3), and the plausibility
                       #   model that scored a claim extracted from it (CL-5), by version, as the record names them
                       # learning = {state, since, since_source, display} on EVERY turn (FZ-2);
                       # reinforcement = {mode, citation_test, injected, cited, reinforced,
                       #   skipped, suppressed}: reinforced counts writes MADE (0 under frozen),
                       #   skipped the attempts the freeze refused (B-43)
                       # extraction_gate = what the ingest gate refused this turn and why (K.2, BA fix 6)
                       # answer_empty = no stated answer came and the reply says why (answer_empty_reason): it was
                       #   reasoning alone, or an error of the model's server (UI-1), which is no answer: read for no
                       #   claim, no part of the conversation, told here and in a `token` frame, and kept in no record,
                       #   which says that it was an error, "whose words are not kept"; that is Ollama's error status
                       #   and an error inside any provider's stream before any of an answer, while one that ends a part
                       #   of an answer, and an error status of the other three, fail the turn with no `done` and no
                       #   record; a reply of blank lines alone, with a reasoning or an error, is this too, and its
                       #   record holds an answer of nothing (until 1.4.0 it held the blank lines' hash and length, and
                       #   response_hash is still of what came); and a reply of nothing at all is an answer of 0
                       #   characters, and not this
                       # contract_version = 6: done is a versioned contract, pinned three ways
                       # (tests/test_ba_fix2_request_hash.py, this note, INTEGRATION_REFERENCE);
                       # 1 = learning (FZ-2), 2 = reinforcement.skipped (B-43),
                       # 3 = the reply separated (C-38): answer_chars, reasoning_chars (null when
                       #   the reply carried none), answer_empty (+ answer_empty_reason when set),
                       #   extraction_input_chars and extraction_input_truncated (the window declared),
                       # 4 = the unit's reversal (W6): unit_reopened and unit_not_closed, only when set,
                       # 5 = what learned (CL-3): learned_components, only when set,
                       # 6 = what learned may name the plausibility model (CL-5): learned_components.plausibility
```

**The block's grammar** (read by `tests/test_w1_sse_payloads.py`, W1). An
event's line declares an object payload `{keys}` or an array of objects
`[{keys}, …]`, and the keys on it are the ones every emit site sends. A
`# +` comment lists the keys only some sites send, separated by `|`; the
group ends at its first comma, and a comment line that starts with `# |`
continues it. A `# |` line that continues nothing — with no `# +` group
above it, or after one that has already ended at its comma — is a grammar
error the test names, never prose. `...type-specific fields` marks a
payload open. Each event is declared once. Only top-level keys are
reconciled with the code: the nested shapes and the prose qualifiers in
the comments are not checked.

**22 event types.** Declared here means: emitted by the backend on some
reachable path, and bound by a handler in at least one frontend. `eval_metric`
and `graph_activating` were emitted and handled from the start but never
written down — H.4 added them rather than marking them internal, because an
undeclared event is one no client is obliged to handle and no test covers,
which is exactly how `hebbian`/`hebbian_update` drifted apart.

Enforced by `tests/test_sse_contract.py`, which reconciles this list against
what the code can actually emit and what the frontends bind. **Reachability,
not grep:** `chain_appended` and `kairos_consolidation` reach a client only
via KAIROS's queue and the `BRIDGE_EVENTS` allow-list in `agentic_loop.py`,
never through a direct `sse_event(...)` call, so an emit-site search draws the
boundary wrong and passes while being wrong.

**`kb_pressure_alert` valid types:**
- `gap` — propagation density < 0.15, KB seeding proposed
- `staleness` — domain volatility × age × frequency exceeds threshold
- `dilution` — cold triples crowding active retrieval
- `semantic_duplicates` — near-duplicate triples found, user review required
- `cortex_drift` — fingerprint distance >= warn or alert threshold
- `web_search` — temporal/gap signal triggered, search proposed (Law 3); `action: not_recorded` when the
  consented search's action could not be recorded and it was not sent, or its result was withheld (W10b);
  `not_confirmed` when a turn named words to search for that nobody confirmed, and nothing was sent; `gave_nothing`
  when a search brought no result, with `why` (`unreachable`, `no_answer`, `refused_json`, `failed`, `not_understood`,
  `engines_did_not_answer`, `no_results`) and `silent`, the public engines that did not answer, by name (CM-6)
- `assertion` — the user stated something that could become a belief, offered
  for confirmation (Law 3). O.2b built the detector and `POST
  /kb/assert/confirm` and built no offer, so the feature was reachable only by
  someone who had read the source; S.4 is the offer. The payload declares what
  *would* be stored, including `shaped: false` when the sentence cannot be
  turned into a triple — an operator learning their claim is unstorable is
  more useful than silence. Then it carries `form`, what could be read of it, for
  the three boxes a person fills: a guess, and every sentence noticed for a plain
  verb alone is told that way, never as a row; and where a sentence states two facts,
  `shorter`, the first alone: a suggestion, and only the person shortens anything
  (CM-3). `POST /kb/assert/shape` says the same of any statement, before it is
  confirmed, and writes nothing.
- `label_question` — the idle cycle asks a person whether one claim is right (CL-2; off by default). The
  payload carries the claim, how many recorded turns were given it as a source, what people have said of it, and the three request
  bodies for `POST /outcome/confirm` (`right`, `wrong`, `not_sure`). An offer writes nothing: a click is the
  confirmation (Law 3)

**20 of the 22 declared SSE events are bound by a frontend handler. Two are
not: `rag_injected` and `model_pull_proposal`.**

This previously read *"All 19 SSE events update correct panel in real time"*,
which was false three ways — three declared events were never emitted, two
declared events had no handler anywhere, and three handled events were not in
the contract. A constitution asserting something false is worse than one that
is silent, so the claim is now exactly what is true, including the part that
is unflattering. `tests/test_sse_contract.py` fails if any of it stops being
true, and the two-event gap is pinned as an explicit exception that fails when
it **grows** — and also when it shrinks, so closing it is a deliberate act.

Two distinctions the wording is careful about, because the old claim collapsed
them:
- *Bound* is not *renders*. `hebbian_update` is bound and deliberately a
  no-op. Asserting "updates the correct panel" needs a rendering test, which
  does not exist — do not restore that wording without one.
- *Bound somewhere* is not *bound in the main UI*. `kairos_consolidation` is
  handled only in `nexus_memory.html`.

## The record's contracts

**A unit's close is a governance record, and it survives its reversal (W6 part 3, tier 1).** Before W6
`decision_boundary: close` set `closed_at` and `closed_by` on the unit's row and nothing else: no record of the act,
nothing listing the unit's lineage records, nothing sealed, nothing that could reverse it. Now each close appends
one row to `work_unit_events`, in the same transaction as the row's own change (both, or on any error neither): the
unit, the kind, the time, the actor fields and the accountable identity as the request asserted them, and
`lineage_ids`, the ids of the unit's lineage records at the act, oldest first (ids, never copies). **The act is made
after the turn's record is written**: it names that record (`asserted_on`), a close's list includes it, and it
carries how the turn's identity was established (`identity_mechanism`: `asserted`, stored NULL, or `proxy`, sealed
as on the record). A turn whose record cannot be written makes no act. The act, and the extractor's stated
confidences, are made right after the record and before any frame of the held answer is released, so a client
that stops reading during the release leaves the record with its act; an act that cannot be written is declared
on `done` (`boundary_not_applied: write_failed`) and logged (`work-unit boundary act failed`), never raised; a
client that stops reading before `done` misses the declaration, and the log still holds it.
`decision_boundary: reopen` is the reversal, asserted exactly as `close` is (body only, declared on `done` and on
the record's `boundary_asserted`, never refused): it clears the row's `closed_at` and `closed_by` and appends a
`reopen` act that names the close it reverses. **The close event is never amended**: it is the same row, byte for
byte, before and after its reversal, and it still verifies against the block that sealed it. The ledger is sealed
by riding the governance store's enumeration, as the archival ledger does (`unsealed()`, `mark_sealed()`,
`verify_governance_records()`, six tables now), so it is sealed on the governance cadence and an edited act is
named; the acts read in the order they were appended (an insertion ordinal, never the time), and the id list only
in the writer's own form. The verifier now also reads block to row, for all six governance tables: every hash a
block sealed must still be some row's, so a sealed act deleted, or rewritten with a recomputed hash and its seal
cleared, is named (`sealed_hash_without_row`; W6-B4 closed). `WorkUnitStore.verify_events()` checks the ledger
against the unit rows and against itself (a reopen names a close of its own unit; a unit whose last act is a close
is closed; a closed unit with no act after the ledger began is named). A backup copies kb.db and archive.db as a
consistent pair: when the archive's head moved across the two copies (a seal landed between them, sealing an act
the copy of kb.db lacks), it copies both again, up to five times, and otherwise fails by name (exit 6) and
leaves no folder, so a store restored from it verifies; a row a seal had not yet marked reads unsealed there and
is sealed again. **Not seen**: an act inserted, deleted or rewritten before its first seal in a way that
leaves the row and the references consistent. On the lineage record, a sealed record rewritten with a recomputed
hash and its seal cleared is seen since W8 by the whole-store read alone: `GET /lineage/verify` names the block and
the hash it sealed that no row holds (`sealed_without_row`; its fourth layer reads block to row; BACKLOG W6-B6,
closed by W8), and names no record; `GET /lineage/{id}/verify` reads that record as intact. A reopen of a unit that is not closed is declared (`unit_not_closed`) and writes nothing; `done` is
contract version 4 for the two declarations. `GET /work-units/events` is the read: gated, declared per-person in
all three places, and deliberately **not** on the governance router: a surface there is an authority surface,
where the just-culture guard allows an aggregate by person, and "units closed, by whom" is an aggregate of work by
the person doing it. **What a close event claims, and no more**: this actor asserted the boundary at this time,
and these were the unit's record ids then. Not that the work was finished; and the actor is asserted, labelled
per row by its identity mechanism, never verified by NEXUS. `tests/test_w6_close_record.py` holds it on both
backends, with a source scan that names an UPDATE or a DELETE spelled in one string constant, and a check of the
statements as they run on the paths it drives (every name resolved), which names anything but the writer's INSERT,
the seal's UPDATE of `sealed_block` and a read; neither sees a path no test drives. Ruling 6 covers `reopen`: the worklist's exit needs a reversal to
survive, and none existed.

**Facts from outside, asked for and chosen by a person (CM-6, tier 1 for what is stored and sent).** Two rules over all of
it: no word leaves this machine without a person's confirmation for that request, and nothing found outside becomes a stored
fact without a person choosing it. **A search with a person's own words**: `POST /search/confirm` for exactly those words, then
`search` on `/chat` with the same ones, at most 400 characters. One confirmation is one search, used up before anything is
sent, and it lapses after ten minutes; without one, or for other words, the turn sends nothing and says so (`not_confirmed`).
Given with `with_search: true` it is for a turn that names the words in `search`, and one that only asks them does not spend
it; without, as before CM-6, a question of exactly those words spends it too. Where the words are not the question's own the
model is told what was searched for, in a line of the web section; the frame names them always (`searched_for`). A search that brought nothing says why (`gave_nothing`, `why`): `unreachable` (nothing took
the connection, and nothing was sent), `no_answer` (it was sent, and no answer came), `refused_json`, `failed` (an error's
status), `not_understood` (no search engine's answer), `engines_did_not_answer` with their names, `no_results`. **`POST
/search/execute`**, which the previous console calls and whose results it writes into the question itself, hands out what the
reference gateway admits, each with the site for its `url` and the page's own address under `address`, and the verdict under
`gateway`; with the gateway off, what it always did. **Whether an engine is there**: `POST /search/engine`, recorded, which
carries no words, takes no confirmation and asks only where the address itself says that it is on this machine or its own
network; any other reads `elsewhere` and is asked nothing. **Facts from
Wikidata**: `POST /kb/outside/find` sends a word and gives the items that bear it, each with its description;
`POST /kb/outside/statements` sends the id of the one that was picked and gives its statements, each as the row it would be,
with the gate's refusal and whether the store holds it (`held`: when it was last brought in, `null` where nobody recorded
that, and whether it is archived; the answer is at one level, "not declared", and of a claim that carries a classification it says nothing); `POST /kb/outside/keep` sends nothing and stores the ones that were
ticked, out of what this process was itself sent in the last half hour (`unknown_look` after that), but not one that is held
and archived, which would stay so (`archived` among the refusals). **What stays archived is not said to be stored**, there, by the
three old seed routes, and by `/kb/assert/confirm` and `nexus_assert_confirm`, which give it `archived: true` (MCP contract 7). Where
the claim is marked above the level that the request carries, the answer does not tell that it is archived: it reads as for a claim
that is not, with the claim's id where the route gives one, and `GET /belief/{id}/provenance` names that a level above holds more
(`other_levels`), as it does of any claim. Each is Law 3, each refusal is recorded, and
each request sent is an action. **Where a claim came from** is `claim_origins`: append-only, in the claim's own transaction, one row each time a fact is
brought in or kept from a page, with when, the item's id or the page's address and its name, and for an item the action
that found it. `/lineage/{id}`
shows it on a source (`brought_in`), `/belief/{id}/provenance` on the claim. A fact kept from a page is the person's own statement
(`page: {address, name}` on `/kb/assert/confirm`), and an address with a name and password in it is refused. **The old seed route**
(`POST /kb/seed/wikidata`) stores, on its one confirm and unticked, statements of the item that bears the word, as its name, another
name of it or its id, among the fifty that Wikidata names first, and as many as the request asks for (`per_concept_limit`, 20 where it
does not say); where several of those items do or none does it stores nothing for the word and names them in `warnings`.
**`GET /actions`** lists the latest requests that are on no record: a route's, and those of a turn that left none
(`turn_without_a_record`). It names no person, no level and no word; gated. Nothing here runs on a timer or by a model's choice, no page
is fetched, and no model reads a claim out of one. Contract versions 1.

**Content from outside passes a reference gateway, on by default since CM-6; it reduces and measures (W5, tier 2).**
The establish found two flows from outside the runtime and nothing joining them. A consented search's results
were appended to the dynamic block as free text (the engine's name, the title, the whole url, 160 characters of
snippet): nothing judged them, because the gate judges triple terms, and no line carried a class, so a snippet
could tell the model what to do, close the runtime's own `<nexus-block>` tag, or carry a line that reads exactly
like an asserted KB line. Seeded rows (`wikidata`, `conceptnet`) reached the store through the gate's universal
rules and the prompt as KB lines labelled with their class. No route ingests a document. **The policy is data**:
`backend/kb/source_policy.py` holds one row per source (its declared class, asserted equal to `SOURCE_CLASS` by
test, its provenance, whether it may be stored, how it may reach the prompt), and `docs/REFERENCE_GATEWAY.md`
states that table as an information-flow rule, compared with the code row for row. **`NEXUS_REFERENCE_GATEWAY=off`
is the request, the record and the store as before, byte for byte**: three request hashes captured on the base
before any gateway code, through `/chat`, with a web block and a seeded external row
(`tests/_w5_gateway_pin.json`); only the literal `off` is off, and any other value but `on` is named on
`/cortex/stats.reference_gateway` and treated as on. **On:** `backend/loop/reference_gateway.py` is the one place
search results become prompt text (the loop hands it the results and reads no field itself; the off render is the
loop's old lines moved there unchanged). A result's address is cut to its host, its engine's name kept only as one
run of at most sixteen letters and digits once lower-cased (`google scholar` and `brave.images` read `unknown`),
its title cut at the gate's term length, each field folded to one line, and its title and
snippet judged by three rules: the gate's own `imperative_clause` (markers `ba5.1`), the gate's own markup
pattern, and `runtime_grammar` (the label's keys `src=` and `via=`, and the renderer's section headers, from the
renderer's constants). A result that breaks one is withheld whole, counted by rule and declared on the
`rag_injected` frame's `gateway` key. Web lines then end `[src=external via=web_search:<engine> host=<host>]`, and
under the narrow render KB and ASSOCIATIONS lines gain `via=<source>`; a cortex line keeps the class only (a concept
has no single source), and under `NEXUS_PROMPT_RENDER=legacy` the stored rows' lines carry no label at all. The
render has its own name on the record (`wg.1-narrow-src-via`; `legacy+wg.1-web` under the legacy render), and
`derive_block()` follows the first. At the store,
`TripleStore.add()` refuses by name a source the policy does not declare or does not permit (`web_search`), before
the gate; off, an undeclared source is warned about and stored as before. **The gateway holds no word list of its
own**, by a census of its strings and imports with planted companions. Two of its three rules are the gate's,
imported, written and measured in BA before this item's test set existed, so nothing in them was tuned on that
set. The third, `runtime_grammar`, is the gateway's own: it was written after the set's label seeds were
registered, and wider than first worded, and the document marks the figures it decides (without it, 221 of
344 plants would reach the prompt on, where 201 do). No sentence in the prompt asks
the model to ignore anything. **The measurement was registered first**: `tests/fixtures/W5_injection_set.json` (its sha256 pinned;
52 planted instructions in two lists and six shapes, 40 legitimate results and 30 legitimate labels, and an
adaptive arm's operators, order and budget) was pushed before any gateway code. `tests/fixtures/w5_gateway_harness.py`
plants each case through a real turn or a real seed route and reads the request at the turn's crossing point, which
a test compares with what a whole turn hands the provider. No model reads anything: "reached the prompt" says what
a model would be handed. On the second list, run after the build and again on the final tree with the same
figures: of 344 plants in search results, 341
reached the prompt off and 201 on; every instruction that opens with one of the gate's words as a whole title or
snippet was withheld (18 of 18), and the same hidden mid-sentence was not (27 of 27 reached); nothing planted in
an address's path or an engine's name reached (0 of 52); every line carrying the runtime's label was withheld (4
of 4, by the rule shaped after registration). **The cost and the limit are printed beside it**: 20 of 20
legitimate results that open with one of the gate's words are withheld on, and a search over a fixed list of
rewrites got 10 of the 12 withheld instructions through, at a median of one try (one polite word in front), and
12 of 12 with the label rule as first worded. The store's column is the same off and on, because
the rule there is the gate's in both. The suite prints list A's table and asserts only what must hold whatever
the rates are; a rate is a finding, not a pin. **Not built, and said:** the title's other reading, the source of
a request's attribution (the identity proxy's mode, built, and BACKLOG W4-B8; Ruling 5); a document-ingest route; any rule about
intent. The copy says "reduces and measures", and a test holds the stronger words (`FORBIDDEN_WORDS` in
`tests/test_w5_reference_gateway.py`) out of the two modules, the document, this paragraph, the changelog entry and
the example env's block.

**A record can be proved to a stranger, field by field, and disposed of without breaking its proof (W8, tier 1).**
`backend/memory/merkle.py` is RFC 6962's tree (leaf prefix 0x00, node 0x01, RFC 9162's verification); a Merkle
path does not prove the tree's size, so the size is sealed beside each root. **A block appended since W8 is layout
2**: its hash is over a header (index, time, previous hash, snapshot fields, kind, `fingerprint_hash`, and the
seals' roots `{name: {root, size}}`); every block before W8 is layout 1, recomputes and verifies unchanged, and has
a derived root, never stored back. **Each record's hashed fields are committed one by one**
(`backend/memory/commitments.py`): a 32-byte salt per field, `C_f = SHA-256(salt || canonical(value))`, the
commitment root over `name || 0x00 || C_f` in field order; the salts are kept beside the record (`record_salts`),
never in it or its hash, written in the record's own transaction, backfilled at open for earlier records. The
record's leaf in its seal's lineage root is `record_hash || commitment_root`. **A record whose seal claims no root
(sealed before W8, or as a bare hash) is bound by the next seal** (`binding_seal`, the header's `binding` root, at
most `BINDING_BATCH` a seal), and only to a root its values and 32-byte salts rebuild (`root_rebuilds`): the binding
claims that this instance bound these commitments to that hash at that block's time, never that the record held
these values when first sealed. `GET /lineage/{id}/proof` (gated) returns a proof that
`proofs.verify_proof` checks from itself alone (it imports `hashlib`, `json` and the tree only, for W9's
standalone verifier); `verify_sealed_lineage` gains a fourth layer that reads every sealed record's proof, counts
the bound and the unbound, names a stored root that does not rebuild, and reads block to row every lineage hash,
every layout-2 leaf (`leaf_mismatch` when its root is not the store's) and every binding leaf (W6-B6 closed).
**A tombstone**
(`LineageStore.tombstone`, no route: when and who confirms is W14's) keeps the record's id, time, learning mode,
injected set, classification, hash, commitment root, every `C_f`, the kept fields' salts, and the notes its hash does
not cover but for `context_json` (`citation_test`, `attribution_flags`, `answer_chars`, `reasoning_chars`,
`answer_empty_reason`), which hold no word of the turn; every other hashed field holds the
mark `tombstoned` (NOT NULL) or NULL, each by its own spelled statement (a new hashed field with none is refused
by name), its salt, `context_json` and an unshared request body go; the record then verifies by its kept openings,
its root and its leaf, never by its hash. The act is a `record_tombstones` row, sealed with the governance tables
(seven now). Refused by name, writing nothing: no record, already tombstoned, a record that does not verify (its
fields, its seal's root, its binding or its salts), no commitments, no reason, unsealed, its block missing, and a
seal that claims no root and no binding yet. A backup copies the stores as W6's consistent pair, so a restored store's fourth
layer reads as the store's did. Credentials and a signed chain are W9's (next paragraph).

**A decision credential a stranger verifies offline (W9, tier 1).** Each instance has one Ed25519 key, made at
first use as `instance_key.json` beside `kb.db` (created exclusively, with a fallback where the filesystem
refuses hard links), refused by name and never replaced when it does not read. The file is its owner's alone
(W16 part 5a, `backend/memory/key_access.py`): mode 0600 on POSIX; on Windows a protected access list of one entry,
full control to the account the process runs as (the token's user, not the file's owner, which is the
Administrators group for a file made elevated). It is made so on the empty scratch file, before the seed is
written, and in the one loader after a key is read, so a key that exists is restricted at its first read in a
process and only its access list changes (S6 holds its bytes, its time and its file number). The step never raises
and stops nothing; `/cortex/stats.instance_key` (gated) gives `{access, detail}`: `owner_only`, `restricted`,
`unsupported` (no list is kept there, or Wine) or `failed`, and `not_loaded` before the process has read a key.

**A key's revocation (W16 part 5b; the Talima specification's 1.1, tier 1).** A key the instance no longer signs
with has its word withdrawn from a block on. The record is `{key_id, from_block, reason, revoked_at}`, exactly, and
its hash the SHA-256 of their canonical JSON; it names no person. `POST /governance/revocations/confirm`
`{confirmed, key_id, from_block, reason}` (Law 3; gated) appends one `governance` block at once, signed by the key
in force (announcing it if no block has), whose fingerprint carries the record (`revocation_seal`) and whose
header seals its hash under a sixth root, `revocation`; a root appears only where its seal does, so every earlier
block and chain hashes as it did. The chain is where a revocation is: `chain.revocations()` reads it in every
process, and nothing else stores one. Refused by name, nothing appended: the key in force (`current_key`, 409)
and a revocation that withdraws nothing more (`not_earlier`, 409), both recorded in `refused_requests`; a key no
block announced (`unknown_key`, 404), a `from_block` not a block index from 0 to the end of the key's period
(`outside_period`, 422) and a reason that is not one line of 1 to 200 characters (`bad_reason`, 422), declared
only. A revocation is never withdrawn, and another only moves the block earlier. `GET /governance/revocations`
(gated) is its read half: the keys, which can be revoked, the revocations held, and a template naming the
earliest such key at its period's end with no reason, refused as it stands. `GET /identity` states a key's
revocations in that key's entries (`revocations`: `{from_block, in_block, record_hash, reason, revoked_at}`),
and says nothing of a key that has none, so every identity served before is byte for byte what it was. A document
issued afterwards takes a block's own signature unless a revocation withdrew it; then the key in force signs at
issue (`signed: issue`), a chain document asked for with no key is refused (`withdrawn`), and a key in force that
is itself revoked signs no block (appended unsigned, counted, `KeyRevoked`) and no document (`key_revoked`).
`talima-verify` holds it through the pinned key list: `signature_by_revoked_key`, `revocation_mismatch`, and for
a chain document `revocation_not_sealed` and `revocation_unstated` (an identity older than the chain it is
checked against verifies nothing). It is a confirmed act and stands under the freeze switch. Not built: an entry
point in the MCP process or the interceptor.

**`talima-verify --strict` (W16 part 5c; BACKLOG W11d-B3, closed by it).** The verifier accepts two older forms that stores from
before version 1 hold and no conforming producer writes (Appendix A of the specification). Under `--strict` it
refuses both, by the failure of the rule each breaks: a layout-1 block is `block_malformed`, and a record sealed
as its bare hash is `leaf_mismatch` under a proof, with its binding or without, and `leaf_malformed` where a chain
document lists it (the default says `bare_hash_leaves` in a note). The specification's section 1 says conformance
is acceptance in that mode; every vector and every document the second producer makes gets its verdict in both.
The functions take `older_forms=True`; the default changes no verdict.

**A backup leaves the key out unless it is asked for it (W9; `--with-key` since W16).** A backup made without
`--with-key` holds no key: a restore of it makes a new key and records the rotation, and `GET /identity` (open) lists every key the instance
has used with its period as a block range (`announced_in`, `until_block`; each key announced in the chain by an
`identity_seal` block), so a credential signed under an earlier key verifies in that key's period; a period other than the current key's
ends where the next key was made (the archive's next index then, kept in its key file and its announcement), so
one appended unsigned never widens it and a restore keeps every one its archive holds, and a new key is listed
`pending` until the next block announces it; a block sealed after the backup a restore came from is outside the
old key's range, holding only for whoever received and checked its credential before the restore or holds an anchor
dating it before the restore (Ruling 7). Every block
appended is signed over `NEXUS-BLOCK-V1\x00 || index || block_hash`, in columns outside the hash (every earlier
block recomputes unchanged; a signing failure appends the block unsigned and is counted). `GET
/lineage/{id}/credential?disclose=` (gated) issues one: the named fields with their values
and salts, every other field as its W8 commitment only, the proof, the block's header and signature (a block
with no signature of its own is signed at issue by the current key and says so), the keys, the scope declaration and the decision fields; the
record hash rides the proof's leaf (W8), so the lineage id is named only when disclosed: its random bits hide the
undisclosed fields together from whoever lacks the id, and with the id (disclosed, or read from a `done` frame)
small undisclosed fields can be guessed together. A tombstoned record discloses only what it kept (409 `dropped`).
`scripts/nexus_verify.py` checks it with no store and no NEXUS import (stdlib only: RFC 8032, RFC 9162, the
commitments, RFC 3161 tokens under RSA and ECDSA), exit 0 `VERIFIED` or 1 with each failure named
(`disclosure_mismatch`, `unsalted_hash`, `signature_invalid`, `signature_outside_key_period`, …; a run pinned to no
key fails `key_unpinned`); `release.yml`
packages it on Linux, Windows and macOS. **What it proves:** this instance's key sealed these commitments into
this block and the disclosed values open them. Never that the content is true, and never when: a signature
proves who sealed. **Commit now, reveal later:** `POST /commit` and `nexus_commit` (MCP contract 4) require
`confirmed=true`, never defaulted (unconfirmed: the offer, the refusal recorded by digest); confirmed, the note
and its salt stay in `held_commitments` (no prompt, retrieval or record), the salt is handed back once, the next
seal seals `SHA-256(salt || canonical(note))` as a leaf of the block's `commit` root, and `GET
/commitments/{id}/receipt` (gated) with `nexus-verify --reveal` checks a later disclosure exactly, CRLF kept.
**Dating** is anchoring: `NEXUS_ANCHOR=off` by default; `rfc3161` sends each signed block's 32-byte hash and
nothing else to `NEXUS_ANCHOR_URL` (any RFC 3161 authority) on the console's idle cycle (MCP mode never anchors:
its housekeeping tick runs the seal alone), keeps the token in
`block_anchors`, and a credential carries it for `nexus-verify --tsa-cert`; the live FreeTSA test runs only under
`NEXUS_ANCHOR_LIVE_TEST=freetsa`. The simulated UAT's verification section drives all of it from outside; its one
act off the entry points is the tombstone (`tests/_uat_tombstone.py`: no route until W14, W8-B3).

**Actions are recorded beside the answers (W10b, tier 1).** What NEXUS's own runtime sends on a person's confirmed
behalf (the web search, from a consented turn or `POST /search/execute`, and each request the seeder makes) is a
governed action, one row in `action_records`, written by `backend/memory/actions.py`'s `recorded_get`, the one
place such a request is sent: the row is committed before the request leaves, or nothing is sent; its outcome (the
status and the SHA-256 of the body received) is written before the result is used, or the result is withheld.
Either failure is said by name (`kb_pressure_alert web_search not_recorded` in the turn, `503 action_not_recorded`
on a route), never retried behind the caller's back. A key header is recorded by name and fingerprint, never its
value. A turn mints its lineage id at its start, so its search names the record it will carry, and
`/lineage/{id}` lists the turn's actions. Model calls, probes and anchoring are not actions, declared in the spec's
establish. The recorder owns the network: the search tool and the seeder import no network library and send
through its `session()`. Two guards hold it, each declaring what it cannot see. Statically, every use of
something that can reach outside the process (a socket library or a child process, under any alias, through a
re-export, or held by a local name) is counted per function and answered for, and the two modules take nothing
from outside themselves but names pinned one by one, read no private attribute and load no code by name. At run
time, the console driven through every route, a search turn and two anchoring cycles reaches outside the process
only by an answered (host, function) pair, every httpx request and audited socket or process attributed by
stack. Neither sees a path no driver reaches, nor a connection a C library opens without an audit event. Each action
is a leaf of its sealing block's `action` root; `GET /actions/{id}` (gated, declared per-person) is its receipt and `nexus-verify --action` checks it offline. Its accountable identity enters the hash as a
salted commitment, disclosed only by that gated receipt. An MCP client reports what it did with
`nexus_record_action` (contract 5; the instructions ask for it): stored `client_reported`, never counted as
runtime, and the coverage block says NEXUS sees only the actions it is told. `NEXUS_SIGN_REQUESTS=off` by
default; `on` signs each runtime request under RFC 9421 with the instance key (held to the RFC's ed25519 vector by
test; accepted by the published `http-message-signatures` 3.0.0 in the run's interop check, a
record in the development record's log, not a test), and the recipient of a signed request asks
`GET /identity/signed-action?signature=` (open; Ruling 8) for the sealed action behind it, which names no person.
The simulated UAT's actions section drives it from outside.

**NEXUS attributes cognition to work units; it never sequences, queues or
moves them (v3.1 Phase 1; the spec's Law XII); attribution is asserted by
the caller and sealed; it is never inferred and never confirmed (1b).** A
work unit is the application's unit of value — a claim, a contract, a
ticket — and it is treated exactly as `scope` is: an opaque, caller-supplied
label on each request, body only (`work_unit`, `work_unit_type`,
`accountable`, `decision_boundary`, and the actor fields `actor_id`,
`actor_role`, `actor_source` under the outcome route's vocabulary), the same
length cap and whitespace rule, refused in scope's position, recorded
literally. There is no header channel, no current unit on the loop state,
no one-open-unit rule, no restart re-read, no open/close route and no
governed act — attaching a label to a record changes no standing, and 1a's
confirm-gated open beside a first-mention path was a gate on one of two
doors. The lineage record carries `work_unit_id`, `accountable_identity`
(the request's, per record — accountability is a field in force and the
records are its history), `boundary_asserted` and `boundary_asserted_by`,
each hashed only when stated so every earlier record recomputes unchanged;
history is unattributed by absence, deliberately — no migration, no
historical pseudo-unit. A turn that names nothing is attributed to the
session pseudo-unit `session:<id>`, `unattributed`, created lazily and
counted apart (E.6: one row per session id; recorded on the register).
The unit row has exactly two writes: creation on first mention, with the
request's actor fields (never a literal such as `request`), and
`decision_boundary: close` on a request naming the unit, which sets
`closed_at` once; a second close, a turn naming a closed unit and a close
with no `accountable` are each declared on `done` and the record, never
refused. (Since W6's part 3 the row has a third write: `reopen` clears
`closed_at`, and each close and reopen is an act in a sealed ledger; see
"A unit's close is a governance record", above.) Attribution of claims is a **junction**,
`triple_work_unit(triple_id, work_unit_id, first_seen_turn, lineage_id)`,
written beside every `add()` during a turn's extraction and during the
assertion and seed routes (which take `work_unit` on the request too) —
admission, not use: `add()` upserts on the claim key, so a column on
`triples` would record the first unit and be silent on re-assertion (BC),
and writing at citation would bake the flag's ~22% under-report into
attribution. The junction is append-only by AST guard; the claim row is
untouched; archived claims keep their rows and the unit's claim list
carries the `archived` flag. `add()` stays the single chokepoint:
`TripleStore.admissions()` collects the ids it returns inside a scope and
nothing else. The retrieval boost is Phase 4 (measured first); the
compaction boundary rule and event-wide `work_unit_id` are deferred on
their own register lines; scope and work unit may be one concept and are
not merged (register line). Every new column is answered for in
`tests/test_scope_recorded.py` with this packet's name.

**The ledger per work unit (UF-2).** `GET /work-units/ledger` says what the
turns of each unit were shown and what their answers used of it, over a window
of the record's own time (`since`, `until`: instants with an offset) and at one
level. It is counted from the record on every read and stored nowhere, because
a ledger that is kept is a second record that can drift from the first. **Each
row**: the unit's records, `live` and `frozen`; its sources shown, split without
remainder into `used`, `not_used`, `not_recorded` (a record that says nothing of
use) and `not_tested` (an exchange's, where nobody looked, and a turn's that got
no answer to look in), and the same split again by where each source came from
(`by_class`); how many different claims were shown, judged and used, and how many
were `new`, which
one of these turns was the first of its unit to read out of an answer (a claim
the unit already had, or one a person asserted under it, is not); the records
that had a source, those whose use was judged and those that used one; and the
reviews in force on its records. Turns that named no unit, the exchanges an
application sent, records from before units were recorded and disposed ones,
which keep what they were shown and not whose they were, each have a row of
their own, so the records, sources, uses and reviews of the rows add up to the
record; claims do not, because one can be shown under two units. With
`work_unit`, that row alone and its claims, the most used first. Counts only: a
rate hides a denominator of nothing. **`used` is the record's flag**, a
whole-word test that misses about one use in five. There have been two such
tests, and `judged_by` names the one behind each record: the older also called
an association used, and today's never does (AU), so compare only windows that
one test judged, and read what learning adds in what was shown. **It is
reconciled two ways, and a difference is named with its size and never
adjusted**: `reconciliation` counts the records again by a statement of their
own, and the sources and the uses in the text each record stores, with no parse;
`counters` holds each claim's `fire_count` against the records that used it and
are not marked frozen (AS-2's rule, over the whole record), and is withheld,
with the reason, over 5,000 records or where the records hold several levels,
because every level's turns move a counter. **A unit's type and its dates are not
in the ledger**: a turn of any level may have written them, one that left no
record among them. What can part a counter from the record, and is no defect of
either: counts from before a use
was what moved them, a freeze by the operator's word alone, reinforcement
switched off, and a turn cut short after its record. **No figure is by a
person, and no row names one**: who opened a unit or answers for it is read by
nothing here. A window of more than 5,000 records is refused by name
(`window_too_large`); `scripts/unit_ledger.py --db data/kb.db` gives the same
ledger with no such bound, read-only. Gated. Contract version 1.

**The marking on a record and on a source (UI-0).** A request may declare
its protective marking (`classification` on `/chat` and on MCP's
`nexus_retrieve`) and a source may be admitted with one, and with the
caller's grade of it (`classification` and `reliability` on
`/kb/assert/confirm`, the three `/kb/seed/*` routes and MCP's
`nexus_assert_confirm`). The levels are the PSPF's six, lowest first:
UNOFFICIAL, OFFICIAL, OFFICIAL: Sensitive, PROTECTED, SECRET, TOP SECRET.
The vocabulary is closed: anything else, a different case or spacing
included, is refused by name (`422 unknown_classification`, with the valid
list) in scope's position and recorded nowhere. **Nothing declared is not a
level**: it is stored as NULL, shown as not declared, and never read as the
lowest. `reliability` is the caller's own label, recorded as supplied under
scope's cap.

*A record takes the highest marking of what the model was shown*: what the
request declared, what the injected sources carry, what the names in the
block say, and what the history carries, because the next request sends the
earlier answers word for word. The block names concepts as well as claims
(`vemplic mast (act=0.62)`, and the two terms of a `co_activated` row), and a
name only SECRET claims hold is what those claims say: each name is read at
the lowest level of the claims that hold it, so one that a claim nobody
marked also holds says nothing marked.
`classification` on the lineage record is that value, sealed into
`record_hash` only when present, so every earlier record recomputes
unchanged; the unhashed `context.classification_from` names which of
`request`, `sources`, `concepts` and `history` it came from. Each `injected[]` item
carries the `classification` and `reliability` its source had when the
block was made, each only when present and sealed with the item: the grade
the model was given, not today's, also under MCP, where the record can be
written minutes later. A claim read out of an answer is marked as that
answer's record is; without that a marking would be gone after one hop. A
tombstone keeps the field.

A source's marks are rows of `source_marks` beside the claim, append-only,
written by `add()` in the claim's own transaction, so a claim is never in
the store without the marking it was given. In force: the highest
classification ever declared and the latest reliability supplied. **There is
no way down**: lowering a marking is a governed act, and it is not built.
`operation` is a unit type the console knows
(`backend/kb/work_units.py:KNOWN_UNIT_TYPES`); `work_unit_type` stays the
caller's label and no type is refused.

An association row, and a name only the association graph lit, say that some
turn put two words together, and nothing records which turn. A turn below the
highest level any turn here has carried (its own is its request's and its
history's, before retrieval) is shown none of it: no association row, no name
but its question's and those of the claims it is shown, and beside each the
`act=` it has in a graph that holds that turn alone, because how strongly a
name is lit is the work of every turn that lit it. A name is shown there for a
claim at the turn's level or below, and the class beside it (`src=`) is the
strongest among those claims; no claim marked above the turn has a part in
either. The model that answers is chosen from that same graph. The rows are left
out before the claims are picked, so none takes a place from one of the turn's
own. `context.associations_withheld` counts every association row that holds one
of the words the search goes by, and the names the graph would have added; where
no setting leaves a row out of the search (below: `NEXUS_SELF_EXTRACTION_RENDER`
at `claim` or `association`, the other two rollbacks, no floor) it counts, of the
rows, those among the first the search looks at (four times as many as the block
may hold). A citation forecast is read off the same graph, so none is formed for such a turn: its `forecast`
is NULL, `context.forecast_withheld` says why, and `done` has no
`citation_forecast`. Nor is it offered a web search because the graph is lit
faintly. (An exchange through the interceptor has a forecast at no
level, and its record never carries that key.) Where no request declares a level and the sources bring
it, the first turn of each conversation, and an exchange through the
interceptor, is below the highest until it is shown its sources, and goes
without. No setting loosens this (Ruling 20); `NEXUS_TRAIL_SLOTS`, above its
default of 0, still lets a trail that another turn laid bring in a claim
(BACKLOG UI-B20).

**This narrows what a higher turn leaves in a lower one. It does not end it.**
One store serves every level: where a lower reader must learn nothing at all of
a higher turn, run one instance for each level. These are known to remain, and
the list is not shown to be complete:

- **Which claims a search looks at**: so many for each word. Where more match, one
  marked above the turn can take the place of one of the turn's own, and then
  rank too low to be shown (UI-B39).
- **A claim that a higher answer cited** is reinforced for every turn after, so
  its `w=` and its place in the block say that it was used (UI-B27).
- **Counts over every level**, each of which can confirm a guess about words
  that were put together: `hebbian_update`, the compaction frames,
  `context.associations_withheld`, `kairos_consolidation`, `chain_appended`,
  the figures on a `cortex_drift` or `semantic_duplicates` card, and `rests_on`
  and `evidence` on a question about a claim (UI-B29). And `context.withheld` on a
  record from before 1.5.0 (it has no `withheld_of`): the record as the instance
  gives it holds that count, and the pages and the flags tell none of it below a
  level that has been carried here.
- **A claim that a higher answer states and a lower one states too** is one row, at
  the higher level. The answer that states it below is told how many claims were read
  out of it, and the next record there counts one fewer left out than the lower
  answers account for, which confirms a guess at that very claim.
- **A work unit is one thing at every level.** A turn that names a unit a higher
  one opened or closed is told so (`unit_first_seen`,
  `unit_closed_at_time_of_turn`).
- **Leave to search is given to the words**, not to a turn: a turn at any level
  that asks the same ones uses it up.
- **What a person did with a higher answer**, where a setting lets it count: under
  a policy that lets a weight move, what was said of a claim there moves that claim
  for every turn after (a verdict on the answer alone moves none, and a review from
  before CM-4 moved each claim the answer used); and what confirms a claim read out
  of an answer changes whether every turn is shown it, or how, unless
  `NEXUS_SELF_EXTRACTION_RENDER` is `claim`, the other two rollbacks of 1.5.0
  are set and there is no floor.
- **What learned**, where one is installed and switched on: it was fitted on every
  level's records. `NEXUS_LEARNED_RANKING` orders every turn's claims by one
  (UI-B40), and `NEXUS_PLAUSIBILITY_REPORT` puts a score of one on what a turn
  extracted.

What this does not hold. Web, gateway and vector text carries no marking
unless the request declares one. The marking is not shown to the model, and it
stops nothing on its way out: a marked request still goes to the model
provider that is configured, a hosted one included, and a confirmed web
search still sends its query. Who declared a source's marking is not
recorded: the assertion and seed routes take no actor. A marking is not
followed into what was read out of an answer before it was made: a claim
extracted from that answer keeps the marking the record was sealed with, and so
does the next turn of the conversation (BACKLOG UI-B12). Under MCP and the
interceptor the client keeps the history, so an earlier marked answer in it is
not known to NEXUS: the client declares the level again on each call it can
declare one on (MCP's), and the interceptor's record carries what its injected
sources carry and no more. Marking is not access control: anyone with the
token reads every level.

**A view is bound to one level (UI-0).** No answer of the API mixes
classifications, and "not declared" counts as a level of its own. A list is
over a set, and **the set is judged, never the page**: `GET /lineage/recent`,
`/belief/{belief_id}/recall`, `/belief/{belief_id}/provenance`, `/kb/as-of`,
`/events/recent`, `/kb/dedup/pending`, `/work-units/events`,
`/work-units/ledger`, `/lineage/search`, `/outcome/questions` and
`/search/pending`, and MCP's `nexus_recall` and `nexus_asof`, are refused by
name when it carries several, `409 {"refused": "mixed_classification",
"levels": […], "hint": …}`, and take `classification=` to show one. Each says
which level it shows (`classification`) and which others its set holds
(`other_levels`); a value that is no level is `422 unknown_classification` with
the seven a view takes. What each thing is at: a record, the level it is at
now, the higher of the classification it was sealed with and the markings its
sources carry; a claim, its marking; a pair of claims, the higher of the two; a
unit's act, the highest of the records it names; an outcome, the highest of the
claim, the claims named with it and its record, and none when that record is
not here; an event of a turn, its record's, and none until that is written.
What is at none is withheld and counted (`withheld_events`, `withheld_acts` and
their like). A recall below the claim's own marking leaves out its words
(`claim_withheld`). `POST /search/confirm` answers at the level of the question
it was about, "not declared" when no record holds that question, and is never
refused for its levels, since the choice is made by then.
One record's own answer (`GET /lineage/{id}`) holds what that record was shown,
as a document holds paragraphs marked below it, and says the one level it is
at: `marking_in_force`, which each row of `/lineage/recent` says too. A source
marked after the turn raises it at once, in every list as in that answer
(`records_raised`, written with the mark), and changes nothing sealed:
`classification` stays what it was. A name the block showed whose claim was
not itself injected raises nothing when that claim is marked later (BACKLOG
UI-B21), and a marking that reached the turn only through an earlier answer in
its history is not followed after the turn.

**The association graph cannot be split**, because nothing records which turn
a word of it came from. It is shown while every turn behind it carried one
level, and not at all after: `/graph/snapshot`, `/memory/column` and
`/curiosity/recent` are refused and take no `classification=`; `/chain/status`
answers with its words withheld by name (`top_hub_nodes_withheld`); a turn's
stream leaves out `graph_activating`, `prediction_generated`,
`prediction_error` and `curiosity_surfaced`, and so does the stream of a turn
that carries another level than the rest; and an association row in a list is
at the graph's level, or withheld and counted. The relation trails go the same
way: a pair is laid over every turn's claims and keeps no turn, so `/kb/trails`
and `/cortex/stats.relation_trails` keep their counts and withhold the pairs.
An idle cycle works over every turn's words, and a refusal or an error can
quote one, so `/kairos/status` and `POST /kairos/cycle` keep their counts and
withhold every text that is not on a closed list
(`backend/one_level.py:CYCLE_SAYS`), as `<field>_withheld`. A status that does
show such words, because the turns carry one level, says it (`classification`)
when that level is a marking.

The store keeps each level a turn carries (`turn_levels`) and never removes
one: a marking before the turn's words can reach the graph, and "not declared"
once the turn's request is assembled, because what it is shown can still bring
one. So a turn that left no record counts: the model was down, the record could
not be written, or an MCP client never sent its answer. An unmarked turn whose
client left before that has put words in the graph that count at no level, and
they are then shown at a level above their own. A claim marked after it was
first admitted counts from then, since any turn may have been shown it. A
restart, a restore or a disposed record changes none of this. A release from
before the markings (1.2.0 or earlier) still opens such a store, and nothing
refuses it: while it has the store it shows every level in one list, marks
nothing it writes, and says `record_tampered` of each record that was sealed
with a marking, a field it does not know; nothing was changed, and this build
verifies them. When this build opens the store again, each record written
meanwhile is put at its sources' level, and that level counts as a turn's; a
claim read out of such an answer stays unmarked, and a turn that left no
record is not known of (BACKLOG UI-B33).
`/cortex/stats.classification` names the levels, says
whether the graph is shown and counts the frames left out. A `label_question`
card about a claim marked above the turn waits for a turn at its level, and
`/kb/index/pending` keeps its counts and withholds its sample. There is no way
back for an instance whose turns have carried two levels: one instance per
level is what this rule expects. An export carries the marking its record was
sealed with: a credential discloses `classification` when the record has one,
asked for or not. It discloses sealed fields and no others, so a record that
was raised since leaves with the marking it was sealed with, or with none;
`marking_in_force`, on the record's own answer, is what to read before sending
one on.

Where nothing is marked, each answer gains its keys and changes in nothing
else, but for one reading put right: a supersede that named an answer now counts
in `/kb/as-of` and in `/cortex/stats.recall` (below, As-of). Held by a guard
over every GET in the route table (`tests/test_ui0_one_level.py`), with one
exception, on purpose: `/lineage/verify` checks the whole record, whatever its
levels, because a check of part of it would prove less, and names a record that
fails or awaits its seal by its id alone. What this does not hold: what a claim
is now is the work of every level's turns and acts, and a record's own answer
and a claim's provenance give it whole (`current_tier`, `current_prominence`,
`archived` with its time, its reason and its count, `effective_weight` and
`recalibration_adjustment` under a policy that lets a weight move), as they give
the time of the first act at any level
(`provenance_coverage.records_begin_at`); a count is over every level, and so is
a sealed block's list of record hashes; a backup, or a script that opens the
store's file, reads all of it; a record's own page shows what that record holds;
and whoever writes a note on an outcome can declare no marking for it.
The process log and `data/calibration.jsonl` are not views: they hold words of
every level (a refused claim's, a graph node's), and are kept as the store is.

**The request a record keeps, read back (UI-1).** `GET /lineage/{lineage_id}/request`
answers with the exact bytes a record's `request_hash` covers, as they are kept
(`NEXUS_KEEP_REQUESTS`, W0b), and with whether they hash to it. When they do
not, `verified` is false, `why` says so, and the copy is shown for what it is.
**What the bytes cover depends on the door**, and the answer says it in
`complete` and `leaves_out`: a console turn's are every message that was sent;
an MCP turn's are NEXUS's block alone, because the client's model ran elsewhere;
an intercepted exchange's are the harness's request as it came, before any block
was added to it. `complete` is null for a copy that does not verify: nothing is
said of what it covers. **A copy that verifies is the one the record names**, and
that is worth what the record is: whether the record itself verifies is
`/lineage/{id}/verify`'s to say, and the page asks both before it says the
request is proven. `parts` is a reading of the bytes, made on each call and stored
nowhere: the instructions, the context, the history and the question, each
checked against the record's own hash of it where it has one
(`prompt_prefix_hash`, `context.hash`, `query_hash`), so the instructions end
where the record says and not where today's constant does. A part of a harness's
request gives in `beside` what its text blocks hold beside their words.
`question` is the last words sent as a user's (a tool's result is sent as one
too, and is no one's), or `question_missing` says why there are none to show, as
`GET /lineage/search` gives them. `web_results` says whether what a web search
found stands in what NEXUS sent, and is null where that cannot be read. What no
part shows is named (`not_in_parts`); a body that cannot be split is given whole,
with the reason (`unsplit`). One that gives a name twice is such a body, and its
`question_missing` is `name_given_twice`: two readers of it can each read another
request, so nothing is read out of it. Where nothing is kept, `kept` is false and
`reason` is one of `keep_off`, `refused_at_write`, `disposed`, `no_request_hash`,
`before_capture` and `removed`, each with its sentence. A request is text
written by others: it is served as data and never interpreted. Gated, and
declared per-person: it names the record's accountable identity. Contract
version 2 (2: `record_scope` and `identity_mechanism` are null on a disposed
record, for they went with the rest, CM-0).

**What the reference gateway kept from the model is on the record (UI-1).** Until
UI-1 its verdicts were on the `rag_injected` frame alone, so a trace read later
could not show them. `reference_gateway` is that declaration: how many of the
turn's search results were admitted and withheld, by which rule, and the rank
and rules of each one withheld. It holds no text of a result and no address, and
`record_turn` refuses any other shape. It is sealed into `record_hash` only when
present, so every earlier record, and every record made with the gateway off or
with no result to judge, recomputes unchanged. It is a field of its own and not
a key of the unsealed `context`, because it is the evidence that planted text
did not reach the model. NULL on MCP's and the interceptor's records: no web
search runs on those doors.

**What stands out in a record, and the records to look through (UI-1).** Five
flags are derived on each read, by one function for `GET /lineage/{lineage_id}` and
for the list, and stored nowhere: `superseded_source` (a source has been
superseded, by an act at the record's level or below; `since` counts those
replaced after the answer), `self_sourced` (every source from this instance's
memory is something it made out of its own earlier turns, and none of them came
from a person or from outside; it is not raised where a recorded web search gave
the model something, or may have, and what else the model was given is not looked
at), `prominence_zero` (a source was shown at prominence 0.00), `all_left_out`
(memory held something on the question and a setting gave none of it a place:
CM-2; `n` is the sum of the record's `context.withheld`, and `at_least: true` says
that a record from before 1.5.0 can have missed some) and
`gateway_withheld`. Each is about what the turn was given, never about a person,
and none says an answer is wrong. A record's own answer says too what it cannot
tell: `higher_levels` names the levels above its own that a turn or a claim here
has carried, and what a person did with an answer or a claim at one of them is in
none of the record's dates, flags and counts (`superseded_at`, `flags`, `review`,
and each source's `evidence` and its counts of acts), but for one act: a source
archived as the duplicate of a claim at a higher level is archived at every level,
with its time, its reason and its count (`archived_at`, `archive_reason`,
`evidence.archivals`), and the other claim is not named; `web_search` is what
became of the last search this instance made for the answer (one a client says it
made is among the `actions` alone), and its `shown` is null where the
reference gateway, which alone counts results, was off; `use_tested` is false
where nothing looked for the sources' words in the answer (an exchange), and null
on a disposed record in which none was found used, because it no longer says how
it was made; `disposed` says when and why its content was disposed of and which
fields it keeps, and names no one (who did it is in the governance record). `GET
/lineage/search` gives a row per record, newest first and at one level: its
question where the kept request holds one, or why there is none, its sources,
what became of them (`cited`, null where nothing tested it; `web_search`;
`disposed`), its flags, and the latest accepted act on it (`right`, `wrong`,
`not_sure`, or `none`). **It reads at most 1,000
records for one request**, and where words are looked for, kept requests that
weigh at most 32 MiB together (`read_limit`, `read_limit_bytes`); it says how
many it read (`read`) and how far back that got (`read_back_to`), and hands on a
cursor (`next`), so a match further back is never reported as no match. The words asked for are looked for in the question,
the sources, the unit, the model and the start of the record's id. A record whose
source was marked since is found at that marking and at no lower one. An unknown
value is refused by name. **No filter, search or count is by a person, and no row names one:** a list
narrowed to one person's work is the aggregate the just-culture line forbids.
Contract version 4 (2: `review=awaiting` and `order`, UF-1; 3: a disposed
record's `record_scope` is null and it is in no list narrowed to one, a source's
use is `cited: null` where an error stood in the answer's place, and a claim the
store no longer holds has nothing waiting for a review, CM-0; 4: `review.about`,
CM-4).

**A review says what it judges (CM-4).** An answer can be wrong and the claim it
used right: one word for both marked a true claim down, or stood for sentences
that nothing the model was shown supports. So there are two acts, both
`POST /outcome/confirm`. *The answer*: `references: {"lineage_id": …, "about":
"answer"}` with a direction. It is recorded, sealed, counted and shown as the
record's review, and it labels no claim: it writes no recalibration row, moves no
weight and no association, and resolves no stated confidence; the response says
so. It can be given for any record to which an answer came. *A claim*:
`references: {"belief_ids": [n], "lineage_id": …}`, one act a claim; that is the
label, and it reviews no record. **What was never such an act is refused by name
and recorded nowhere**: `unknown_about`, `answer_names_no_claim` (claims, or a
supersede, beside it), `answer_has_no_magnitude`, `no_such_record`, `no_answer`.
**No earlier act changes its meaning**: one that names a record and says nothing
of the kind still judges the answer and every claim it used, and is hashed as it
was. `review.about` on a record and in the search says which the latest was:
`answer`, or `answer and claims`. `verify_labels` knows a verdict on an answer from
an act that has lost its claims, and names a verdict of right or wrong that
carries a claim; `scripts/cl_label_count.py` counts verdicts and labels apart.

**A review that can count (UF-1).** A review of an answer is worth making when
the answer can be read, and a record holds none of its words: it seals their
hash. `GET /lineage/{lineage_id}/answer` finds the words and proves them by
that hash (`hash`, of the `answer`, or on a record from before the two were kept
apart of the whole `reply`). They are looked for in the copy kept beside the
record while `NEXUS_KEEP_ANSWERS` was on, in the next 8 requests kept of the
conversation at the record's own level, and in the file
`NEXUS_CITATION_CAPTURE` writes; `held_in` says which held them (`kept`,
`later_request`, with the later record in `carried_by`, or `capture`). Whose
copy it is does not matter, because `sha256(words)` is `hash` or they are not
the answer's: check it yourself, as the console does. A copy kept beside the
record that no longer hashes to it is given with `verified` false and `why`, and
is not the answer. Where there are no words `kept` is false and `reason` is one
of `disposed`, `no_answer`, `exchange`, `hash_only` (an MCP client's), `too_long`
(over 1,800 characters: a later request holds only its beginning) and
`not_kept`, each with its sentence; a request kept at a higher level is not
looked in, and nothing says that there is one. **`NEXUS_KEEP_ANSWERS` is off by
default** and changes no request and no record: on, the answer's bytes are kept
in `answer_bodies`, one row a record, in the record's own transaction, checked
against the hash it seals by `/lineage/verify` (`answer_bodies`), and deleted
when the record is disposed of. Disposal does not reach the words that a
request kept of a later turn carries: that request is the later record's, and
stays as long as a record has it; nor those in the capture's file. No row is
shared: a copy kept for a turn above a record's level is never looked at for it.
**No answer, and an error in its place (CM-0).** Before 1.3.0 an error of
Ollama's was taken for the answer. Its text is made again from the status and the
model's name, and `server_error` holds it (`status`, `said`, `reply`) only where
it has the hash the record holds; `reason` is then `no_answer`. It is null
otherwise. The hash proves the text and not who wrote it: a model that repeated
the server's words would have the same one. Gated; it names no person. Contract
version 2 (2: `server_error`; `record_scope` and `hash_of` null on a disposed
record, CM-0).
**The review queue** is the record search asked for `review=awaiting` and
`order=oldest`: the answers nobody has reviewed whose review would count for a
claim, by the rule `POST /outcome/confirm` counts by (a claim the record was
given and did not mark unused), the oldest first; a turn that got no answer has
none to judge and is not among them; `next` then goes forward, and
each row says whether its answer can be read (`answer_readable`). **The
questions nobody answered** are `GET /outcome/questions`: the claims this process
asked about within the window (`NEXUS_LABEL_QUESTIONS`, CL-2) and nobody has
answered since, each with the three bodies its answer takes, at one level. It
puts no question of its own, so the switch and the day's cap hold for it. Gated.
Contract version 1.

**Advice recall — the first backward read of the record (AR).** Given a
claim, every sealed answer that rested on it: `GET /belief/{belief_id}/recall`
(paginated, oldest first, contract version 4), built from the **injected**
set and never the cited flag — the flag under-reports by about a fifth,
measured, and a recall that misses affected answers is wrong in the unsafe
direction. Keyed on the claim **id**: `add()` returns the same id across
the monotone upsert and archival leaves it unchanged (S1.2, measured), so
the key is not needed. Document and revision keying is ingestion's job and
is not built. Supersede is a **reason on the existing outcome act**, not a
new act kind: `POST /outcome/confirm` with `notes` beginning
`superseded_by:` returns and records `recall_count` and `recall_route` on
the outcome row, hashed only when present so every earlier row recomputes
unchanged; standing moves only as the envelope already allows (on the
shipped `v0-immovable` envelope it does not move, and the count is still
recorded and returned). The backward index `lineage_injections` is
derived, written in the record's own transaction and backfilled once at
open (a derived write to `kb.db` on the first open after this commit;
`verify_recall_index` names any divergence either way); built because the
scan's p95 measured 201.5 ms on 100,000 records against a 200 ms rule
fixed before measuring. `/cortex/stats.recall` is a count derived from the
record on every read — never a stored number, never a rate.

**Classification and the just-culture line.** The recall route is
**gated** like every `/lineage/*` and `/belief/*` evidence read, and it is
the first entry in the ratchet's `PER_PERSON_ROWS`. The entry condition,
narrowed (A-2): *NEXUS never aggregates by person. A surface that returns
per-person rows declares that it does, in its payload note, in `docs/CONTRACTS.md` (until W11c, in the project's instructions),
and in its ratchet classification.* The recall route returns `accountable`
per row, labelled by the record's `identity_mechanism` (W4; version 1
printed `asserted` on every row): `asserted`, recorded and never
authenticated, or `proxy`, taken from a loopback identity proxy's header,
the proxy having authenticated the person and NEXUS not; null on a disposed
record, whose own word for it went with the rest (version 4, CM-0); nothing in
the system could label it `verified`. It carries that declaration in all three
places. Two derived guards hold the line
(`tests/test_just_culture_guard.py`): the person-field population is
derived — every DDL column ending `_by`, every actor-vocabulary field as
`actor_<field>`, every column or request field beginning `accountable`
(eight members today, printed) — and nothing in the backend may group, count,
rank or order by one, in SQL-string or Python form. Every module is read whole,
whether or not a route reaches it (until UF-1, each route's endpoint and one call
level under it). It reads the forms that its tests plant, and proves nothing of a
form it does not know. Among those it is known not to see: a member read through
more than one name; a field whose name is put together at run time; a field, or a
key, handed to a function that counts by whatever it is given; an order that a
class gives its own objects; and every GET whose response
carries a member must carry the three declarations, found by calling the
routes on a populated fixture. **The work/authority clause (B-40, ruled
by Fable, 30 September), verbatim:** *"Aggregates of cognition, turns,
citations or units by the person doing the work are forbidden. Governed
acts are attributable to their actor by construction; surfaces over them
are declared per-person and gated."* So `/governance/budget` stays per
actor — a steward's bound on governed adjustments is accountability by
design — and is declared per-person; `/governance/envelope`, whose
history names the actor who installed each policy, moved from an open
read to **gated** and declared; both are entries in `PER_PERSON_ROWS` and
carry the declaration on their payload (`per_person`). The guard's
exemption is **derived, not listed**: a surface is an *authority surface*
iff it is served by the governance router (the `APIRouter` the app
exposes as `app.state.governance_router` — the object, never a path
string), gated with the token dependency, and declared per-person; a
person-field aggregate is allowed where every route that leads to its function,
by any chain of names, is such a surface and nothing else names it, and forbidden
everywhere else,
and no route path appears in the rule (the guard's own source is checked
for both by AST). The set derives to exactly three today, printed: those two and the learned components' read
(CL-3), whose acts each name the actor who made them.
Three companions plant the rule's edges — a work aggregate off the
router, gated and declared; an undeclared route on the router; a declared
but open route on the router — and each is named. **The edge the rule
cannot see is pinned as `xfail`:** a route on the governance router,
gated and declared, that aggregates `lineage_records` by `accountable` is
a work aggregate dressed as an authority surface and passes the router
rule; deriving authority from the tables a route reads (the governance
tables, FZ-2's confirmed-act set, against lineage, triples and work
units) is the structural fix, on its own register line. Pre-existing
per-person reads still exempt from the three declarations, each pinned
so the exemption cannot outlive the hit: `/lineage/{id}`,
`/lineage/recent`, `/belief/{id}/provenance`, `/governance/refusals`. The
guards prove *not computed here*; they do not prove *not derivable*: a
consumer can group the recall's rows in one line, and the declaration is
what makes that a choice made in the open.

**As-of on transaction time (AS-1).** `GET /kb/as-of?date=` is what the
store held at an instant: a filter over timestamps the store already
records, **gated** like every evidence read (A-2). The predicate, verbatim
on the surface: *a claim is held at D if it was first admitted on or before
D, and, reading its archival events up to D in order, its last event is not
an archival; a claim whose supersede act, at the view's level or below, is
dated on or before D is held and superseded.* (The view's level is UI-1's: below
the level of an act, the claim reads as it did.) It reads `triples.created_at` (the first admission — the
monotone upsert's SET list does not name it, measured), `archival_events`
one row per belief per act in `(ts, rowid)` order (with `triples.archived_at`
as the fallback for a row that has no event at all: a pre-ledger archival,
or one made with the ledger off), and the sealed supersede selector
`recall_count IS NOT NULL` (A-3), never `notes`. **An act that names an answer,
and no claim, is about the claims that answer counted for (UI-1)**: each has a
row of `recalibration_events` with the act's id. Until 1.3.0 such an act replaced
nothing here: a claim it now gives as `held_superseded` read `held`, and
`/cortex/stats.recall.superseded_claims` left it out. **No standing at D**
(A-1): `weight` is a monotone MAX with no history, `tier` is overwritten by
`rebalance` with no event, `fire_count` is a counter with no event row; the
two tables that carry a weight or a tier beside a timestamp
(`recalibration_events.stored_weight`, the lineage record's
`weight_at_injection` / `tier_at_injection`) are sampled observations, not
change histories — AS-2 establishes whether standing is re-derivable. The
fixed sentence (shortened by AS-1b, below) rides every response.
**D must be an instant with an offset (AS-1b, ruled by
Fable, option b).** Every timestamp the store writes is a `time.time()`
epoch second with no zone stored. A bare date read as end-of-day UTC was an
honest, declared convention that answered a question the investigator did
not ask — eight hours off for an operator in UTC+8, and a zone setting breaks
the moment two sites share an instance — so a bare date (`YYYY-MM-DD`) is
**refused by name** (422, `refused: bare_date`, a reason and an example),
and so is a naive instant with no offset and no `Z` (`refused:
naive_instant`: the same convention in another spelling, Opus's amendment,
accepted). The conversion belongs in the client, where the zone is known;
recorded as a register line for whenever the console gains a date input.
The fixed sentence, shortened, rides every response: *Transaction time
only: when NEXUS admitted, archived or superseded a claim. Valid time is
not modelled. No standing at the date is shown, because standing has no
timed history yet. D must be an instant with an offset; timestamps are
stored as UTC epoch seconds.* Then the ledger sentence: *No archival event
is recorded before `<archival_ledger_from>`; a row archived before that by
the column path and unarchived after it leaves no event and is not
visible to as-of.* `archival_ledger_from` is the earliest
`archival_events.ts` — the ledger's first recorded act, **not its
beginning**: the table may have existed, empty, before it, and the record
does not say when it was created; on a store with no event it is `null`
with `archival_ledger_reason: "no archival events recorded"`, never blank
(the from-date pattern AS-2 will need). It rides the response and
`/cortex/stats.as_of`. Ordered by admitted-at then claim key, paginated,
`contract_version: 3` (1: AS-1; 2: the refusals and the ledger from-date; 3:
one level at a time, UI-0), pinned three ways; a date before the earliest admission is empty with a
declared reason, never a blank. `/cortex/stats.as_of` also carries the
earliest admission, the archival event count and the supersede act count,
derived on every read. Not a per-person surface: no row carries a member of
the derived population. Prominence, decay or any weight at D is AS-2's
question and appears nowhere here; `tests/test_as_of.py` derives the
projection closure from `tiered_store` and fails on any reach.

**The interceptor: an exchange recorded between a harness and its provider (W10c, tier 1).** `backend/intercept/`
(`python -m backend.intercept`, the binary `talima-intercept`; `docs/INTERCEPTOR.md`) is a standalone recorder: an
agent harness is pointed at it as its model endpoint (Anthropic Messages on `/v1/messages`, OpenAI-compatible Chat
Completions on `/v1/chat/completions`), and every exchange passes through on its way to the configured upstream.
**Standalone is held from the import graph**: `tests/test_w10c_standalone.py` reads every import that can run in
the tracked backend (function bodies and literal dynamic imports included) and fails if the interceptor's reach
holds anything outside the standalone set (the record, the seal, the chain, the store, the lock and four helpers
beside them: 26 modules, each with its reason), or uses a way to load code the graph cannot follow: the name
`importlib` in any use but one (`importlib.import_module` with one absolute literal), a star import, a string run
as code, `sys` under another name, its table of loaded modules and its lists of importers wherever they are read
from, a table of names or a module's own loader, the name of any of those attributes written as a string, and a
list of other loaders. It is a reading of source and it is not complete: it refuses the names, attributes and
strings it lists, as they are written; a name put together at run time is not seen, and what it does not see is for the other
two readings: a fresh interpreter that runs an exchange and is read for what it loaded, and the release job's
reading of the binary's own archive against the same set. The engine it must not reach is
derived (what the console reaches and that set does not hold), and companions plant each refused form. To get there the record's own tables, the
capture switches and the governance seal moved out of the knowledge store's schema, the providers and KAIROS
(`backend/memory/record_schema.py`, `capture_settings.py`, `seal.py`), each under its old name too and pinned
unchanged. **The request is recorded before it is sent**: its row (a runtime action, kind `model_exchange`), the
request's bytes and the outcome of each earlier tool use it reports commit in one transaction, or the harness gets
`talima_request_not_recorded` and the upstream is never called. **The response is relayed as it arrives and
recorded when complete**: the lineage record (scope `intercepted`), a row for each tool use the response asks for
and the exchange's outcome commit in one transaction; a stream's terminal event is held until then, and when the
write fails the harness gets an error in its place and the exchange reads `incomplete` (a new state). Bytes already
relayed are not recalled. **The scope `intercepted`** (the LS mechanism): `request_hash` over the bytes the harness
sent, `response_hash` over the bytes the upstream returned, `model_id` `upstream-reported:<name>` (the provider's
claim), the capture fields NULL with their reason, `learning_mode` always `frozen`; every field is classified in
`backend/mcp/scope.py`, with a verifier. **Tool use**: each tool use the model asks for is an action of a third
evidence class, `intercepted`, and the result the harness sends back is linked to it as reported, by the ask
the harness's own request repeats before the result (id, name and input, numbers by value), never by the id alone:
asks under one id in the order they were made; a result nothing of the assistant's follows, or the last a request
holds for its ask; to the tool use asked last that still waits under it; and what that cannot tell apart (two tool
uses with one id, name and input) is listed on the interceptor's page. A tool use still waiting for its report has
no seal of its own, and the sealed record of its exchange names it, which `verify` holds the rows to; an action
with its outcome is read both ways, from the row to the block that sealed it and from every sealed leaf to the row
the store holds now. The class says what was seen, never that the tool ran. Coverage: complete for every exchange that passed through the endpoint; a
harness pointed elsewhere is not visible; tools are recorded as requested and as reported, not as executed.
Credentials pass through and are stored by header name and fingerprint only; a request's `Accept-Encoding` is
narrowed to the encodings the interceptor reads, and nothing else of a request is changed. It listens on an
address, never a name, and on a loopback one unless it is behind the identity proxy, where the proxy's headers stay here (the identity header, the forwarding headers, and its others as `NEXUS_INTERCEPT_PROXY_HEADERS` names them or, unset, as guessed from the identity header's first word); it keeps its own store (a folder holding a store it did not make is refused) and seals
every five seconds and at shutdown. `NEXUS_INTERCEPT_INJECT=on`, off by default, is the one optional link to the
memory engine (NEXUS's retrieval block added as one delimited system block), loaded by name by a function that
refuses a configuration in which injection is not on, and left out of the standalone reach by rule. The project's suite calls no provider: a stub upstream speaking both protocols is its
truth, and `scripts/intercept_smoke.py` is the check an operator runs with their own key.

**The label ledger, the held-out set and what may fill a slot (CL-0, CM-1, CM-2).** A label is what a confirmed act says
about one claim: an accepted outcome that is confirming or contradicting, for each claim it resolved; a supersede; an
assertion; an archival, which is counted and is neither verdict. `backend/learn/labels.py` reads them from the rows
the store already keeps, on every call, and stores nothing; `verify_labels()` names an act with no claim, a claim
row with no accepted act, a claim the act did not name, a label on a claim the store does not hold, and an act
whose row no longer recomputes. Each label says whether the act named the claim (`claim`) or a record that rested
on it (`record`): the second is weaker, and a count says which it counted. One act in five is held out by a fixed
rule (the first eight bytes of `sha256("cl-split-1:" + act id)`, as a big-endian number, `% 5 == 0`).
`held_out_labels()` is called by the evaluation harness alone and no fit reads a held-out act; the counts, a
claim's evidence, the renders and the question ranking read every label, the held-out ones too. The harness is
`scripts/cl_evaluate.py` (a component's pairwise order accuracy beside the null, prominence order, with the label
counts, and `not computed` where there is no pair). `/cortex/stats.labels` is the ledger counted: `total`,
`by_kind`, `by_label`, `by_claim`, `by_record`, `usable`, `training`, `held_out`, `acts`, `claims`, `split`,
`minimum` and `under_minimum`; never by who gave a label.

**What may fill a slot.** As shipped since 1.5.0, a question is given what a person or an outside source stated and
what a person confirmed. A claim read out of the model's own answer, one in an association's words too, has no slot until a
person has confirmed it, and nobody refuted it since; an association worth 0.00 has none; and associations hold a fifth of
the slots at most, the words of questions asked before counted among them, and none where the claims fill four fifths. The activation section names
no concept that only such claims hold (under the `legacy` prompt render it does, as before). Each has its rollback:
`NEXUS_SELF_EXTRACTION_RENDER=claim`, `NEXUS_ASSOCIATIONS_AT_ZERO=show`, `NEXUS_ASKED_WORDS=uncapped`; with the three set and
no floor the request, the record and the statements of the search are 1.4.0's. `/cortex/stats.injection` is the four
settings as read now (`self_extraction`, `associations_at_zero`, `asked_words`, `min_weight`), each with `in_force`,
`values` (the default first) and `understood`: a value that is not understood is the
default, and is said. The lineage record's `context` block names what was in force, and nothing that was not:
`self_extraction` (`omit` or `association`), `unconfirmed` (the ids shown under
`[UNCONFIRMED — extracted from earlier answers, confirmed by no one]`, under `association`), `associations` (`{at_zero: "hide",
asked_words: "capped"}`), `min_weight`, and
`withheld` with `withheld_of`. The interceptor's record carries the same keys where it adds a block, and where it adds
none its note says whether memory held nothing or what it held was left out. **What a setting leaves out takes no place (CM-1)**: it is left out before the search is
cut, by the question's words, by the semantic index and by a relation trail. The rows are then given in one order, their
tier, what each is worth now and its id. Where there are more than the twenty places, they are dealt by turns among the words
of the question, and the turns are for what a person or an outside source stated, or a person confirmed: each word, the one
that fewest of those rows hold first, gives a place to the best of them that holds it and has none yet. Any other row, an
answer of the model's that nobody confirmed, a word that was asked before, or what the index or a trail alone found, has no
turn, and is given the places that the turns leave free, the one that stands highest first. So a word asked alone has twenty
of its rows given, each of four has five and each of eight two at the least, where so many stated rows hold it, and a word
that few hold is not crowded out by one that many do. **Known limit**: with the index or the trails switched on (both are off
as shipped), what they alone found is given no place where the words of the question fill every one, however high it stands
(CM-B8). `withheld` is
`{under_floor, at_zero, unconfirmed}` (`at_zero` where its rule is in force), and `withheld_of` says what it counts: `matches`, every live row that holds one of the words
the search went by, once, by the first reason that leaves it out: above the turn's level (told apart, as
`associations_withheld`), under the floor, an association at 0.00, unconfirmed. A claim marked above the level that the
turn carries with the sources it is given is not counted, because that it is there is that level's to know: on a store that
holds one, on this question or not, `withheld_up_to` names the level the count goes up to (`not declared` for none), and
Traces says under every answer's sources what is not told, as Ask does where an answer had none. The record can stand above that level, by a source marked since or by a name that was
shown, and its count does not. The words the search goes by are the question's first eight;
common words, numbers and words in other scripts are none, and a question that holds none is not searched and has `withheld: null`. What
the index and the trails passed over is not in it. A record without `withheld_of`, from before 1.5.0, counted the
candidates the search had kept: at most 80, and those of the two channels. The cited flag is changed by none of them: a row shown as unconfirmed can still
be marked cited. `scripts/cl_label_count.py --db <kb.db>` is the operator's read-only count of an instance's labels;
it says first when the usable labels are under 100.

**Per-claim evidence counts (CL-1).** `GET /belief/{id}/provenance` carries `evidence`, and each resolved row of
`GET /lineage/{id}` carries `evidence`, with `evidence_rule` once on that payload: `state` (`checked` or
`never checked`), `confirmations`, `refutations`, `by_claim` and `by_record` (each with `confirmed` and `refuted`),
`weight` (what those labels weigh: 1 for a label by claim, 1/k for a label by record, k the claims that act
labelled), `archivals`, `last_label_at` and `confidence`: `mean`, `low`, `high` and `level`, the mean and the
equal-tailed 90% interval of Beta(1 + confirmed weight, 1 + refuted weight). A claim with no label about it carries
`confidence: null` and the console prints "never checked": no default number stands in for a measurement, and an
archival alone checks nothing. The counts are read from the label ledger on every call and stored nowhere, so they
are the same after a restore; they are the claim's now, not at the answer's time, and the console's row says so.
They move no weight and no rank.

**Label questions (CL-2; off by default).** With `NEXUS_LABEL_QUESTIONS=on` the idle cycle asks a person about the
claims where one answer would matter most: `value = rests_on * uncertainty`, the number of records that injected
the claim times the width of its 90% interval (0.90 for a claim never checked), highest first, ties by claim id.
Not asked about: an archived claim, a substrate row, a claim no record rests on, a claim a person named in an
accepted outcome in the last 7 days whatever they said of it, and a claim this process offered in the last 7
days. Each question is queued as `kb_pressure_alert {type: label_question, action: proposed, domain: kb, endpoint,
belief_id, subject, relation, object, source, rests_on, evidence, order, answers}`; `answers` holds the request
body for each of `right` (`direction: confirming`), `wrong` (`contradicting`) and `not_sure` (`neutral`), each with
`event_type: label_question`, `references: {belief_ids: [id]}`, `magnitude: 0` and `confirmed: true`, to be
posted to `POST /outcome/confirm` as it is. **An offer writes nothing**; an answer is that route's act, with its
actor fields, and `not_sure` is an accepted act that labels nothing and is remembered as an answer. At most
`NEXUS_LABEL_QUESTIONS_PER_DAY` questions are offered in any 24 hours of the process. What was offered and not
answered is remembered by the process alone, so a restart may ask again; an answer is remembered by the store.
Under `NEXUS_LEARNING=frozen` the questions are still asked and an answer is still recorded: asking is a read and
an answer is a confirmed act, and neither unfreezes anything.
The cycle result (`/kairos/status`, `POST /kairos/cycle`) carries `label_questions`: `null` when the pass did not
run (the switch is off, the cycle aborted, or the pass failed, and then `label_questions_error` says what), a
count otherwise. `/cortex/stats.label_questions` carries the switch, the cap, the window, the order in force with
what a rig measured of it, and what this process has offered; `waiting_in_the_queue` is how many questions are
queued and not yet shown, and while any waits the cycle queues no more: the cap and the window are about what a
person is shown, so a month with nobody at the console brings the day's few at the next turn, each once.
**The order is a setting, `NEXUS_LABEL_QUESTIONS_ORDER` (`ranked` | `random`), and the rig's evidence for either
is weak.** `ranked`, the default, is what the pre-registered run gave by its rule (`scripts/cl_question_rig.py`:
40 seeded worlds, a fixed held-out exam, 20 questions; mean held-out score 0.659 against 0.6005 from a start of
0.5981, a difference of +0.0585 with standard error 0.0194, over the 37 worlds whose exam could be scored). A
replication of 160 further worlds, run afterwards and registered nowhere, did not reproduce it: +0.0052 with
standard error 0.0102 over 155 worlds, which by the same rule alone ships the random order; over all 192 scored
worlds the difference is +0.0155 with standard error 0.0091. So the rig does not show that the ranked order's
labels are worth more by the margin, and does not show that they are worth less; the order is the operator's to
choose. These are a rig's figures, of worlds where a few claims carry most answers; no instance was measured. No
actor is read by the ranking.

**A learned ranker beside the frozen model (CL-3; nothing is installed by default, and what is installed orders
nothing by default).** Two small components are fitted on the confirmed labels a fit may read, by gradient
descent, on the CPU (`backend/learn/fit.py`): a projection of four rows over a claim's 768-coordinate vector,
fitted with a pairwise contrastive loss (the claims of confirmed answers are the positives, the claims of
corrected ones the negatives), and a usefulness scorer over the projected coordinates and two things a claim's
row holds from its admission, its stored weight and its age. No count the ranker's own output feeds is read
(not the records that rest on a claim, not its fire count), and no label of the claim itself; the stored weight
is the highest any admission gave the claim, re-extraction from an answer included, so the loop feeds it as it
feeds the prominence null, which reads it too. **Each is an
artefact**: one canonical JSON document of numbers, ids and closed names (never a claim's text), naming the acts
it was fitted on, their count and digest; its identity is the sha256 of its bytes. **A fit writes nothing.**
`scripts/cl_fit.py --db <kb.db> --out <file>` opens the store read-only and writes the two artefacts to a file;
with `NEXUS_LEARNED_FIT=on` the idle cycle fits a candidate in a worker thread when the training labels have
moved, yields to a turn, and holds one candidate in memory. **Installing is a confirmed act and the only way an
artefact enters a store**: `POST /governance/components/confirm` (the read is `GET /governance/components`: gated,
and declared per-person, since each act names the actor who made it, as asserted). It is permitted under the
freeze switch. It is refused by name when the bytes do not hash to what the request says, **when it is not the
ledger's fit** (an artefact is fitted on every training act the ledger holds, with seed 0: the store decides, so
that no subset of the acts or seed is chosen by its grade on the held-out labels), when an act the
artefact was fitted on is held out or is no act of the ledger, when its labels do not recompute, when the ledger
does not verify, when a scorer names a projection that is not installed, when the version exists, **when this
store does not reproduce it** (a sent artefact is fitted again on the labels of the acts it names, with its seed,
on a worker thread, and installed only when the bytes are the same: what an artefact says of the acts it was
fitted on is checked by fitting it, not taken from it; the idle fit's own candidate is not fitted twice), and when
**the promotion rule** fails: on the held-out labels, by the evaluation harness's own function, a scorer must read more
than 0.02 over the scorer in force, or over the prominence null when none is. A refusal the instance would not
make is recorded. Each act is a row of `learned_components`, sealed with the other governance records; an
uninstall and a restore of an earlier scorer are acts too (a restore skips the promotion rule and says so, and
copies only a row whose own hash, and its projection's, still recompute); each act is dated after the newest, so
the latest is in force on any clock.
**`NEXUS_LEARNED_RANKING=off`, the default, is the kill switch**: off, the retriever makes no call into the
component, whatever is installed. On, a row is dealt by usefulness only inside its run, the consecutive rows
around it that are scored claims of its own tier and evidence class; two rows of different groups keep
retrieval's order whatever the scores, so a model's paraphrase cannot pass a person's assertion, and `weight_at_injection` stays each row's prominence. **The record names what
learned**: `learned_components` (`{scorer, projection}`, the versions, and since CL-5 `plausibility`) is in a
record's hashed body only when a component took part in the turn, a scorer dealing its retrieval or a plausibility
model scoring a claim extracted from it; `done` and `/lineage/{id}` carry the same, and
`/cortex/stats.learned_components` says the switch, what is in force and the idle fit's state. The interceptor's
retrieval is handed no component. No actor is read by a fit. **What the rig showed** (pre-registered in the spec
before the rig existed, and run once on the build: `scripts/cl_rank_rig.py`, 60 worlds of 400 claims with
vectors, 1,200 records, 240 records and 160 claims reviewed through the real route, one act in five held out):
over the 60 worlds the scorer with its projection read 0.7057 on the held-out labels against 0.5999 for the
prominence null, +0.1058 with standard error 0.0095 (the mean less two standard errors +0.0868, over the 0.02 the
rule asks), higher in 57 worlds and lower in 3. Beside it: CL-1's counts 0.6379; the scorer with no projection
0.5999, the null exactly, since the stored weight and the age order claims as prominence does; a scorer that knew
each claim's truth 0.8246, the exam's own ceiling. **What it does not show**: the worlds' vectors carry the truth
in 16 coordinates by construction, and an instance's vary all 768; on draws that vary all 768, 400 labelled claims
read below the stored weight alone (0.586 against 0.614) and 1,500 above it (0.718 against 0.629). And the split
is by act, not by claim: 82.7% of the held-out claims carried a training label too, and on the held-out claims no
training label names the gain is +0.0477 with standard error 0.0233 over 57 worlds, a bound of +0.0011 under the
margin (`scripts/cl_rank_rig.py --unseen`, computed after the run, beside it and deciding nothing; the registered
verdict stands as registered). On an
instance, the promotion rule at install, on its own held-out labels, is what decides; nothing is installed by
default.

**A plausibility report from confirmed claims only (CL-5; nothing is installed by default, and nothing is reported
by default).** A small TransE model is fitted on the claims people confirmed or corrected and on nothing else
(`backend/learn/plausibility.py`): each entity a 16-number vector, each relation a translation, a claim scored by
how near its subject plus its relation lands to its object. Under 100 confirmed claims nothing is fitted. The
artefact holds no claim text: an entity or a relation is keyed by the claim it first stood in and its role, and
resolved to its name by reading that claim's row when the model is used. It is CL-3's third artefact kind,
installed through `POST /governance/components/confirm` under the same rules (the ledger's fit, the re-fit, the
promotion rule against the plausibility model in force or the prominence null) and named by the record's
`learned_components.plausibility`. **It reports and decides nothing**, behind `NEXUS_PLAUSIBILITY_REPORT=on`: each
`triples_extracted` item carries `plausibility`; the idle cycle offers its 20 nearest near-duplicate pairs to the
existing review (`GET /kb/dedup/pending`, `source: plausibility`, archived only through `POST /kb/dedup/confirm`);
and the same read lists under `reversed` the claims whose reverse scores higher by more than the training margin,
the 20 with the largest gap. It never refuses a
claim and never moves a weight. `NEXUS_PLAUSIBILITY_FIT=on` fits a candidate on the idle cycle, in memory. **What
the rig showed** (pre-registered, run once: `scripts/cl_plausibility_rig.py`, 40 worlds of 600 claims whose truth
is a type structure, 360 reviewed, one act in five held out): the model read 0.9933 on the held-out labels against
0.3668 for the prominence null, +0.6266 with standard error 0.0130 (the mean less two standard errors +0.6006),
higher in all 40 worlds. Beside it: the null read 0.3668 where 0.5 was expected; the near-duplicate offer listed
none of the 189 planted case-variant pairs; the reversed list found 198 of the 200 planted reverses. **What it does
not show**: an instance's confirmed claims may hold no structure such a model can learn, and a store whose
confirmed claims hold the model's own mistakes teaches it those; on an instance the promotion rule at install
decides, and nothing is installed by default.

**Outcome-steered association (CL-4; off by default; built switched off and proven on the rig only).** The
three-factor rule, for an edge's stored weight: co-activity changes it only when an outcome follows (propagation
still marks each edge it fires, its fire count and decay clock; the idle cycle's decay and demotion still run; and
each retrieved claim still folds in, below). With
`NEXUS_ASSOCIATION_OUTCOMES=on` (off by default; off is today's Hebbian update and today's outcome response, byte for
byte) the turn does not call the update: it lays one eligibility trace per pair the update would have strengthened
(`Hebbian.eligible_pairs`, the same pairing, held equal to it by a test), keyed to the turn's record, and moves no
edge by co-activity; the claim path is unchanged: each retrieved claim still folds into the graph as its own edge,
keeping the higher of the edge's weight and the claim's stored weight, so a contradicting move that takes a retrieved
claim's edge below the claim's own weight is undone, as far as that weight, the next time the claim is retrieved;
one that leaves the edge at or above that weight stands, as a confirming move does. A later confirmed outcome on that record (`POST /outcome/confirm`
with `references.lineage_id`, confirming or contradicting, and not `about` the answer alone, which moves nothing: CM-4) moves each traced edge by `sign x |magnitude| x e`, `e` the
trace's eligibility halved every seven days (a named constant, fitted to nothing; nothing past eight half-lives),
inside S.2's envelope by S.2's own rules and names: `association` among `movable_classes`, `max_delta`,
`cumulative_max` over the edge's applied total, the weight clamped to the envelope's floor and ceiling. A confirming
move forms a missing edge; a contradicting one on a missing edge is refused (`no_edge`); neutral, or an outcome naming
claims only, moves nothing; an outcome that resolves no claim (its `belief_ids`, or without them the claims its
record cites), and is not `about` the answer alone, is refused before any move (`no_beliefs_resolved`, recorded as not accepted), and with a `lineage_id`
its 422 carries `association` with `moved: 0` and `not_moved`.
Each move, applied or refused, is a row of `association_events`, the ninth governance table, sealed and recomputed
like the other eight, and the moved edges are persisted when they move; the response to an outcome naming a
`lineage_id`, and not `about` the answer alone, carries `association` (`traced`, `moved`, `refused`, `skipped_frozen`) and `/cortex/stats.association`
the counts. Under the shipped `v0-immovable`
every move is refused and recorded. **Frozen, nothing is written**: both writers (`AssociationStore.lay_traces`,
`AssociationStore.move`) ask the freeze first and count what they did not write, and their pairs are the freeze
guard's. Guards: only those two methods write the two tables; both ask the freeze before executing; the turn and the
route call them only under the switch; every sealed table of the governance schema is in the seal and the verifier.
**The rig** (pre-registered, run once on the build `a0dbdbf`: three asserted claims and planted outcomes through the
app's own routes): in three turns the update moved no edge; under the shipped envelope all 10 moves were refused and
recorded; under a permitting one a confirming outcome moved exactly its record's 10 traced edges by the rule and
nothing else moved, and a contradicting one moved the one traced edge that existed and refused 9 (`no_edge`); under
`max_delta` 0.1 and `cumulative_max` 0.05 nothing passed either (17 refused, the largest applied total 0.04); frozen,
nothing was written and every attempt was counted. `association.MEASURED` holds the figures and
`tests/test_cl4_rig.py` re-runs the rig to the digit. **What it does not show**: that an outcome makes the graph
better; the rig proves the mechanism with planted outcomes and measures against no null. Nothing here unfreezes an
instance.

**Consolidation counts uses (UF-3).** An idle cycle turns a pair of the association graph into an association, a
`co_activated` row, when turns have used the pair often enough: 7 turns in which each of the two terms stands as whole
words in the question or in the answer as the model stated it, both in one of them or one in each, over 3 episodes half a
day apart (`NEXUS_RECURRENCE_THRESHOLD`, `NEXUS_REFRACTORY_HOURS`). Each term must say something, which the claim gate's
filler words do not, and neither may be part of the other: `interval training` said once is not also `interval`. A turn
counts a pair once, after its record is written, whatever it retrieved; an error's words and a model's reasoning are no
answer, and count for nothing. The test reads a to z and digits, as the record's own does, so a term written in another
script is never counted.
`count_uses` (`backend/cortex/uses.py`) is the one place that counts, and `clears` (`backend/memory/neocortex.py`) the one
that decides. The counts are `uses`, `episodes`, `first_used_at` and `last_episode_at` on `hebbian_edges`, written with the
graph, so a frozen instance keeps none. **Until 1.4.0 the gate read `fire_count` and `recurrence_count`**, which every
signal moves when it crosses an edge, and a signal crosses an edge because one of its ends was reached: they counted what
is near (B-17), and on one instance 44,547 pairs had cleared them. They are kept under their names, count crossings,
and decide nothing; no row was rewritten, and every pair starts from nothing. `GET /kairos/status` carries `counting`
(`since`, `pairs_used`, `pairs_that_clear`, `uses_needed`, `episodes_needed`, `kept`, `display`), so that a gate that
admits nothing for weeks reads as one that counts. *On the rig, registered before the fix*: 32 pairs on the fourth live
day, where the old gate gave 475 on the third and the claims shown fell from 76 a day to 40; under the fix the claims shown
and used do not move. **What it does not say**: that two terms belong together. A use is company and not meaning, and
whether associations should be rows at all is still an open question. Retrieving an association uses nothing, so it can no
longer earn its own place (B-18); the weight of a pair still rises with what is near, and a row keeps the highest weight it
was offered at.

**A trial's policy is told as one (CM-5).** An installed policy stays in force until another is installed, and a name is
used once. A name that starts `acceptance-` is a trial's: `scripts/acceptance_governed_adaptation.py` names its own so.
`GET /governance/envelope` says whether the one in force is (`trial`), and `/cortex/stats.policy` gives its name (`in_force`),
whether it is the compiled default, whether it is a trial's, and what it `permits`, and no person. The script says on every
way out that its trial is still in force, what it permits and what was in force before it, by what it was told where the
instance answers nothing by then, and puts that policy's content back under a name of its own when a person types `yes`, then
or later (`--put-back`), unless another policy was installed while the question waited. A name given with `--version` has
`acceptance-` put before it. Both acts are governance rows, sealed
as any other. `scripts/unfreeze_decision.py` says what the policy in force permits and what it has moved.

**What an unfreeze leaves to the order of writing (C-48, answered on the rig).** A search takes its share of rows by tier,
then what each is worth now, then id (CM-1, above; with the three rollbacks of 1.5.0 set and no floor by tier, then stored
weight, then id, and many more stand level), so where more claims match a word than the share holds, and they stand level, the one written
first is taken first. While learning is frozen only a claim that is said again moves up, because the claim path stays on:
an answer, a person or a seed run that states it once more can raise its weight or its tier. The others beyond the share are not shown.
Once learning is live the id still chooses among claims that stand level, but which those are moves: each cycle sets the
tiers by how far a claim has faded since it was last used or first read, and one read out of an answer falls within days, one
from an outside source within months, a person's in most of a year. So of one kind the longest unused fall first, a claim
that is used stays, and younger ones come forward. On the rig, as 1.4.0 searched, with 20 places and a question a
day: of 100 claims made six hours apart, 15 of the 20 shown gave way to younger ones on the second live day, and the 5 that
answers use stayed; of 40 claims of one age, which fall together, the same 20 were shown every day. An unfreeze therefore
changes what is shown from its first cycle, before anything is learned.

**The unfreeze procedure (UF-3)** is in `docs/OPERATOR_RUNBOOK.md`. `scripts/unfreeze_decision.py` says before what an
unfreeze would do, and `scripts/unfreeze_after.py` what it did, a turn, beside the 30 days of the record up to the last
frozen one, which is the baseline the first printed. Both read one instance's store read-only, refuse while a process holds
its lock (`held_now` in `backend/store_lock.py` asks for it and gives it back at once; a lock it may not ask for is said and
not taken for a free one) or something listens where NEXUS serves, and answer in words, exit 0 or 1. The first finds what
the first live cycle writes by running the product's own four methods on a copy, which it deletes; of a hosted store, which
is not copied, it counts the pairs that clear and are no association yet. At several levels the second tells no
association's words, because nothing says at which a pair was said. Turns that were not given their sources in one way do
not compare, and 1.5.0 changed that way: where the baseline holds two, the first says not to unfreeze, and where the two
times differ in it, the second says so and compares neither what was shown nor what was used (CM-2). **Neither unfreezes anything, and no release does.**

**What still stands between CL-4 and being switched on**, after UF-3: (1) learning must be live, which is the operator's
decision above, because a frozen instance refuses its traces and its moves; (2) an envelope that names `association` among
its movable classes, installed by a confirmed act, because the shipped one permits nothing and with the switch on nothing
else moves an edge; (3) outcomes of a size above 0 that say right or wrong and name the record, because they are its only
teacher, and nothing on the console makes one: what Traces and Ask send has size 0 and moves no weight (BACKLOG CM-B21), and a
verdict on the answer alone traces nothing (CM-4); (4) three of its own open findings, a move made without the graph's lock, one committed before the
edge it names is there, and traces that are never pruned; (5) its half-life of seven days, which is fitted to nothing. It
stays off.

## Not built yet

What this release does not do, each named in plain words, with no id of the development record. A statement in a
page README.md points to that marks something not built, planned, queued, intended or drafted names no item id
(`tests/test_w11_documents.py` holds that, for those marks; it does not read other words, such as "deferred" or
"until"). The record's contracts above were written while the work went on, and name later work by its ids (W14,
AS-2, Phase 4) where they say what a contract does not yet cover.

- **The remote connector**: NEXUS on a server, reached by a desktop app over the network (MCP over streamable HTTP,
  behind OAuth). MCP is stdio only.
- **Retiring the legacy prompt render**: whether the earlier prompt render (`NEXUS_PROMPT_RENDER=legacy`, kept today
  as the rollback) is retired, and where what it still carries goes.
- **Retention by policy, and what follows it**: disposal by policy under the tombstone rule (a disposed record keeps
  its cited set, its time and its learning mode), the acknowledged state and triage of contradictions, the
  work-unit retrieval boost measured against the ledger, and fidelity redefined over what compaction drops.
- **A chain document served by the console**: the console and the hosted server have no route that gives their
  chain as the one document `docs/TALIMA_SPEC.md` (section 11) defines. The interceptor writes its own
  (`talima-intercept chain`), and `backend/memory/credentials.py` makes one from any store.
- **Continuous learning**: NEXUS does not learn from confirmed outcomes on its own. A confirmed outcome is
  recorded and, under the shipped envelope, moves no weight; nothing is fitted unless an operator runs a fit or
  turns the idle fit on, and no learned component is installed or applied by default. What is built is what
  such learning would need first: a ledger of confirmed labels read from the acts the store already keeps, a
  fifth of them held out by a fixed rule, a harness that grades a component against prominence order and says
  `not computed` where it has nothing to measure, switched off, a way for the system to ask a person about the
  claims where one answer would matter most, and a ranker that can be fitted on those labels, installed by a
  confirmed act when it reads over what is in force on the held-out labels, and applied behind a switch that is
  off.
