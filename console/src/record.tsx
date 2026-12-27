// One record on the Trace page (UI-1): what the model was shown, what it did, and what stands out. Everything here is
// the record's own, or says that it was made now; the times of the steps are not recorded, so none is shown. The
// sentences are in said.tsx.
import type { ComponentChildren } from "preact";
import { useEffect, useMemo, useState } from "preact/hooks";
import { type Answer, AnswerBox, type Words, sha256Of, wordsOf } from "./answer";
import { type Failed, type Got, read, save } from "./api";
import { UNDECLARED, brief, many, short, utc, when } from "./format";
import { FlagWords, NO_QUESTION, type Flag, type Review } from "./records";
import {
  Door, EXCHANGE, MCP, NOTHING, answerHash, became, cameBack, exchangeOf, leftOutSaid, noAnswer, noSource, proofOf, sentOf, stands, stepsOf, unstated, untold, usedIn, uses,
  webShown,
} from "./said";
import { DRAWN_MAX, Exactly, Given, Shown, lengthOf } from "./text";

/** What people have said of a claim, counted (CL-1). */
type Evidence = { confirmations: number; refutations: number; last_label_at: number | null };
export type Source = {
  evidence?: Evidence;
  belief_id: number; cited?: boolean | null; weight_at_injection?: number | null; classification?: string | null; reliability?: string | null;
  brought_in?: BroughtIn | null; resolved: boolean; subject?: string; relation?: string; object?: string; source?: string; evidence_class?: string;
  archived?: boolean; archive_reason?: string | null; superseded_at?: number | null; superseded_since_record?: boolean | null;
  classification_now?: string | null; reliability_now?: string | null;
};
export type Action = { action_id: string; kind: string; target: string; evidence_class: string; state: string; status: string | null };
export type Gateway = { admitted: number; withheld: number; by_rule: Record<string, number>; withheld_results: Array<{ rank: number; rules: string[] }> };
export type Web = { state: string; status: string | null; shown: boolean | null };
type BroughtIn = { kind: string; ref: string; name: string; at: number; times: number };
export type Kept = {
  lineage_id: string; ts: number; model_id: string; record_scope: string; scope: string | null; work_unit_id: string | null;
  accountable_identity: string | null; identity_mechanism: string; classification: string | null; marking_in_force: string;
  higher_levels: string[]; injected: Source[]; use_tested: boolean | null; web_search: Web | null;
  disposed: { at: number; reason: string; keeps: string[] } | null;
  flags: Flag[]; flag_meaning: Record<string, string>; review: Review; actions: Action[];
  answer_hash: string | null; answer_chars: number | null; answer_empty_reason: string | null; reasoning_chars: number | null;
  response_hash: string; query_hash: string; request_hash: string | null; learning_mode: string | null; sealed_block: number | null;
  reference_gateway: Gateway | null; context: Context | null; server_error: ServerError | null;
};
/** What the record holds of the sources a question was given: `withheld`, how many of the rows that hold one of its words each
 *  setting left out; `withheld_of`, what that counts, which a record from before 1.5.0 does not say; `withheld_up_to`, the level it
 *  goes up to, where a claim here is marked above it; `min_weight`, the floor. */
export type Context = { hash?: string; withheld?: { unconfirmed?: number; at_zero?: number; under_floor?: number } | null;
  withheld_of?: string; withheld_up_to?: string; min_weight?: number };
/** An error of Ollama's that was taken for the answer, before 1.3.0: `reply` is the text whose hash the record holds, and
 *  what the page says of the error it reads out of that. `checked`: this browser worked the hash out. */
export type ServerError = { reply: string; checked?: boolean };
type Layer = { ok?: number | boolean | null; failed?: number; unsealed?: number };
export type Checked = { verdict: string; layers: { row?: Layer; seal?: Layer; chain?: Layer }; proofs?: { failed?: number } };
type Part = { part: string; role: string; text: string; beside: string[]; check: { against: string; matches: boolean } | null };
export type Request = {
  question: string | null; question_missing: string | null; kept: boolean; reason: string | null; detail: string | null; verified: boolean | null; why: string; complete: boolean | null;
  leaves_out: string[]; raw: string | null; raw_encoding: string | null; bytes: number | null; parts: Part[];
  not_in_parts: string[]; unsplit: string | null; request_hash: string | null; record_scope: string; web_results: boolean | null;
};
export type Opened = { kept: Kept; checked: Got<Checked>; request: Got<Request>; words: Words };

/** One record: itself, its check, the request it keeps, and the answer's words where a copy of them is held. */
export async function openRecord(id: string): Promise<Opened | Failed> {
  const path = `/lineage/${encodeURIComponent(id)}`;
  const [kept, checked, request, answer] = await Promise.all([
    read<Kept>(path), read<Checked>(`${path}/verify`), read<Request>(`${path}/request`), read<Answer>(`${path}/answer`)]);
  if (!kept.ok) return kept;
  const its = await provenError(kept.data);
  return { kept: its, checked, request, words: await wordsOf(answer, its, checked) };
}

/** The record with the error that was taken for its answer, where its text has the hash the record holds, and without it
 *  otherwise: the instance's word for it is not taken where this browser can work the hash out. */
async function provenError(kept: Kept): Promise<Kept> {
  const error = kept.server_error;
  if (!error) return kept;
  const digest = await sha256Of(new TextEncoder().encode(error.reply));
  return { ...kept, server_error: digest === null || digest === answerHash(kept) ? { reply: error.reply, checked: digest !== null } : null };
}

/** The error's own words, out of the text it was recorded as. */
function wordsOfError(reply: string): string {
  try {
    return String((JSON.parse(reply) as { error?: unknown }).error ?? reply);
  } catch {
    return reply;
  }
}

const CLASSES: Record<string, string> = {
  asserted: "Stated by a person", external: "From outside", fixture: "Shipped with NEXUS",
  extraction: "Read out of an earlier answer", consolidation: "Made by its own consolidation",
  procedural: "Made from its own patterns",
};
const PARTS: Record<string, string> = {
  instructions: "Instructions", system: "System message", context: "What NEXUS added", history: "Earlier in the conversation",
  question: "The question", last_message: "The last message",
};
const QUESTION_MAX = 4_000;                                      // characters, above the parts, which have it whole
const PARTS_AT_ONCE = 100;
const NAMES_MAX = 50;
const TOOLS_MAX = 200;

/** The record's question, or why there is none, in the instance's own answer: the one its list gives. Whoever wrote it
 *  wrote it to be read, so it stands in a box that says whose words they are. */
function Question({ request, door }: { request: Got<Request>; door: string }) {
  const text = request.ok ? request.data.question : null;
  const why = request.ok ? NO_QUESTION[request.data.question_missing ?? ""] ?? "No question is kept" : "The kept request could not be read";
  return (
    <section class="panel question" aria-labelledby="question">
      <h2 id="question">{door === EXCHANGE ? "The last words sent as a user's" : "The question"}</h2>
      {text === null ? <p class="empty">{why}.</p> : <p class="quoted"><Shown text={text} max={QUESTION_MAX} /></p>}
    </section>
  );
}

function Badges({ kept, checked }: { kept: Kept; checked: Got<Checked> }) {
  const proof = proofOf(kept, checked);
  return (
    <div class="badges">
      <span class={`badge proof ${proof.tone}`}>{proof.words}</span>
      <span class={kept.marking_in_force === UNDECLARED ? "badge" : "badge level"}>
        {kept.marking_in_force === UNDECLARED ? "Classification not declared" : <Shown text={kept.marking_in_force} />}
      </span>
      {kept.record_scope === EXCHANGE && <span class="badge">The request was recorded before it was sent</span>}
      {kept.learning_mode === "frozen" && <span class="badge">Learning was frozen</span>}
    </div>
  );
}

function status(source: Source): { words: string; why?: string; bad: boolean } {
  if (!source.resolved) return { words: "No longer in the store", bad: true };
  if (source.superseded_at) {
    return { words: `Superseded ${source.superseded_since_record ? "since" : "before this turn"}, ${brief(source.superseded_at)}`, bad: true };
  }
  if (source.archived) return { words: "Archived", why: source.archive_reason ?? undefined, bad: true };
  return { words: "In force", bad: false };
}

/** A mark a source carried when the turn was given it, and what it carries now where that is another. */
function mark(name: string, then: string | null | undefined, now: string | null | undefined): string {
  if (!then && !now) return "";
  if ((then ?? null) === (now ?? null)) return `${name}: ${then}`;
  return `${name}: ${then ?? "none"} then, ${now ?? "none"} now`;
}

const marksOf = (source: Source): string[] => [
  mark("Reliability", source.reliability, source.reliability_now),
  mark("Classification", source.classification, source.classification_now)].filter(Boolean);

/** Where a claim was last brought in from, and when (CM-6): a note beside it, and no part of what the record sealed. */
function broughtIn({ kind, ref, name, at, times }: BroughtIn): ComponentChildren {
  const often = times > 1 ? `, the last of ${times} times` : "";
  return kind === "web" ? <>Kept from a page on {brief(at)}{often}: <Shown text={name ? `${name}, ${ref}` : ref} /></>
    : <>Brought in from Wikidata on {brief(at)}{often}: <Shown text={`${name} (${ref})`} /></>;
}

function Sources({ kept }: { kept: Kept }) {
  if (kept.injected.length === 0) return <p class="empty">{noSource(kept)}</p>;
  const alsoLeftOut = leftOutSaid(kept) || untold(kept).trim();       // a count of none is no word that none was
  return (
    <>
      <div class="scroll">
        <table>
          <thead>
            <tr><th>Source</th><th>Where it came from</th><th>Status now</th><th>Used in the answer</th><th>Prominence</th></tr>
          </thead>
          <tbody>
            {kept.injected.map((source) => {
              const now = status(source);
              const at = source.weight_at_injection?.toFixed(2) ?? "Not recorded";
              return (
                <tr class={now.bad ? "changed" : undefined}>
                  <td>
                    {source.resolved ? <Shown text={`${source.subject} ${source.relation} ${source.object}`} /> : `claim ${source.belief_id}`}
                    {marksOf(source).map((words) => <span class="meta mark"><Shown text={words} /></span>)}
                    {source.brought_in && <span class="meta mark">{broughtIn(source.brought_in)}</span>}
                  </td>
                  <td>{CLASSES[source.evidence_class ?? ""] ?? (source.source ? <Given text={source.source} /> : "Not known")}</td>
                  <td class={now.bad ? "status bad" : "status"}>{now.words}{now.why && <>: <Given text={now.why} /></>}</td>
                  <td>{usedIn(kept, source.cited)}</td>
                  <td class={at === "0.00" ? "number zero" : "number"}>{at}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {alsoLeftOut && <p class="meta">{alsoLeftOut}</p>}
      {kept.injected.every((source) => marksOf(source).length === 0) && (
        <p class="meta">No reliability and no classification is stated for {kept.injected.length === 1 ? "this source" : "any of these sources"}.</p>
      )}
      {kept.higher_levels.length > 0 && (
        <p class="meta">
          This instance also holds something at a higher level, and whether any of it is about{" "}
          {kept.injected.length === 1 ? "this source" : "these sources"} is not told here: <Shown text={kept.higher_levels.join(", ")} />
        </p>
      )}
    </>
  );
}

/** Which parts are open at first: the last, and the newest of the others that together are no longer than one text that
 *  is drawn. Whoever wants another opens it. */
function openAtFirst(parts: Part[]): Set<number> {
  const open = new Set([parts.length - 1]);
  let left = DRAWN_MAX;
  for (let at = parts.length - 2; at >= 0; at -= 1) {
    const size = [parts[at].text, ...parts[at].beside].reduce((sum, text) => sum + text.length, 0);
    if (parts[at].part === "instructions" || size > left) continue;
    left -= size;
    open.add(at);
  }
  return open;
}

function PartOf({ part, first }: { part: Part; first: boolean }) {
  const [open, setOpen] = useState(first);
  const name = PARTS[part.part];
  return (
    <details class="part" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <strong>{name ?? <Given text={part.part} />}</strong> <span class="meta">{many(lengthOf(part.text), "character")}, sent as <Given text={part.role} /></span>
        {part.check && (
          <span class={part.check.matches ? "check good" : "check bad"}>
            {part.check.matches ? "matches the record's own hash of it" : <>does not match the record's <Given text={part.check.against} /></>}
          </span>
        )}
      </summary>
      {open && (
        <>
          <Exactly text={part.text} label={name ?? "Another part"} />
          {part.beside.length > 0 && (
            <div class="beside">
              <p class="meta">Beside these words, this part holds:</p>
              <Exactly text={part.beside.join("\n")} label="Beside the words" />
            </div>
          )}
        </>
      )}
    </details>
  );
}

function Parts({ request }: { request: Request }) {
  const [from, setFrom] = useState(Math.max(0, request.parts.length - PARTS_AT_ONCE));
  const first = useMemo(() => openAtFirst(request.parts), [request]);
  if (request.unsplit) return <p class="warn">This request cannot be shown in parts. The exact request has all of it. Why: <Shown text={request.unsplit} /></p>;
  const hidden = Math.max(0, from - 2);                          // the instructions and what comes after them are always here
  const shown = request.parts.map((part, at) => ({ part, at })).filter(({ at }) => at < 2 || at >= from);
  return (
    <>
      {shown.map(({ part, at }) => (
        <>
          {at === from && hidden > 0 && (
            <p class="meta">
              {many(hidden, "earlier message is", "earlier messages are")} not drawn here.{" "}
              <button type="button" class="link" onClick={() => setFrom(Math.max(0, from - PARTS_AT_ONCE))}>Draw {Math.min(hidden, PARTS_AT_ONCE)} more</button>
            </p>
          )}
          <PartOf key={at} part={part} first={first.has(at)} />
        </>
      ))}
      {request.not_in_parts.length > 0 && (
        <p class="meta">
          Also in the request, and shown in the exact request: {request.not_in_parts.slice(0, NAMES_MAX).map((name) => <><Given text={name} />{" "}</>)}
          {request.not_in_parts.length > NAMES_MAX && `and ${many(request.not_in_parts.length - NAMES_MAX, "more name")}`}
        </p>
      )}
    </>
  );
}

type Computed = { state: "computing" | "same" | "other" | "cannot"; digest: string };

function bytesOf(request: Request): Uint8Array<ArrayBuffer> {
  if (request.raw_encoding === "base64") return Uint8Array.from(atob(request.raw ?? ""), (c) => c.charCodeAt(0));
  return new TextEncoder().encode(request.raw ?? "");
}

function Whole({ request, id }: { request: Request; id: string }) {
  const [computed, setComputed] = useState<Computed>({ state: "computing", digest: "" });
  useEffect(() => {
    void sha256Of(bytesOf(request)).then((digest) => setComputed(
      digest === null ? { state: "cannot", digest: "" } : { state: digest === request.request_hash ? "same" : "other", digest }));
  }, [request]);
  return (
    <>
      <p class={`computed ${computed.state}`} role="status">
        {computed.state === "computing" && "Computing the sha256 of these bytes here, in this browser…"}
        {computed.state === "same" && <>This browser computed the sha256 of these bytes. It is the one the record holds: <code>{computed.digest}</code></>}
        {computed.state === "other" && <>This browser computed the sha256 of these bytes, and it is NOT the one the record holds. Here it is <code>{computed.digest}</code> and on the record it is <code><Shown text={request.request_hash ?? ""} /></code></>}
        {computed.state === "cannot" && "This browser computes a hash only on https or localhost, so this page could not check these bytes itself."}
      </p>
      <button type="button" class="quiet" onClick={() => save(`nexus-request-${short(id)}.${request.raw_encoding === "base64" ? "bin" : "txt"}`, bytesOf(request), "application/octet-stream")}>
        Save these {many(request.bytes ?? 0, "byte")}
      </button>
      {request.raw_encoding === "base64"
        ? <p class="warn">This request is not text, so it is shown as base64.</p> : null}
      <Exactly text={request.raw ?? ""} label="The exact request" />
    </>
  );
}

/** What the kept bytes leave out of what the model was sent, by the door it came in by. */
function leftOut({ record_scope, leaves_out }: Request): ComponentChildren {
  if (leaves_out.length === 0) return null;
  if (record_scope === MCP) return "It leaves out the client's own instructions and history, which never came here, and its question, of which only the hash is kept.";
  if (record_scope === EXCHANGE) return "It leaves out the retrieval block added to it before it was forwarded, of which only the hash is kept.";
  return <>It leaves something out: <Shown text={leaves_out.join("; ")} /></>;
}

/** What the kept bytes are worth, said only as far as the record itself holds. */
function Worth({ request, checked }: { request: Request; checked: Got<Checked> }) {
  if (request.verified === null) return null;
  if (!request.verified) return <p class="meta"><span class="bad"><Shown text={request.why} /></span></p>;
  if (!stands(checked)) {
    return (
      <p class="meta">
        <span class="bad">
          The kept request has the hash this record names, and {checked.ok ? "the record does not verify" : "the record could not be checked"}: it is no proof of what was sent.
        </span>
      </p>
    );
  }
  return (
    <p class="meta">
      The kept request has the hash this record names.{" "}
      {request.complete ? (request.record_scope === EXCHANGE ? "It is the whole request the application sent." : "It is every message that was sent.") : null}
      {leftOut(request)}
    </p>
  );
}

const VIEWS = [["sources", "By source"], ["parts", "By part"], ["exact", "Exact request"]] as const;
type ViewName = (typeof VIEWS)[number][0];

function WasShown({ kept, checked, request }: Opened) {
  const [view, setView] = useState<ViewName>("sources");
  const web = webShown(kept, request);
  return (
    <section class="panel" aria-labelledby="shown">
      <div class="panel-head">
        <h2 id="shown">{sentOf(kept)}</h2>
        <div class="toggle" role="group" aria-label="How to show it">
          {VIEWS.map(([key, words]) => <button type="button" aria-pressed={view === key} onClick={() => setView(key)}>{words}</button>)}
        </div>
      </div>
      {request.ok && request.data.kept && <Worth request={request.data} checked={checked} />}
      {view === "sources" && <Sources kept={kept} />}
      {view === "sources" && web && <p class="web">{web}</p>}
      {view !== "sources" && !request.ok && <p class="failure"><Shown text={request.say} /></p>}
      {view !== "sources" && request.ok && !request.data.kept && <p class="empty"><Shown text={request.data.detail ?? "It is not kept."} /></p>}
      {view === "parts" && request.ok && request.data.kept && request.data.raw !== null && <Parts request={request.data} />}
      {view === "exact" && request.ok && request.data.kept && request.data.raw !== null && <Whole request={request.data} id={kept.lineage_id} />}
      {view !== "sources" && request.ok && request.data.kept && request.data.raw === null && <p class="failure"><Shown text={request.data.why} /></p>}
    </section>
  );
}

const TOOL_KNOWN: Record<string, string> = {
  runtime: "This instance made it", client_reported: "The client reported it", intercepted: "Seen as it passed through",
};

/** What the model gave back, in words, and its length where the record notes one. */
function gave(kept: Kept, exchange: Action | undefined): ComponentChildren {
  const theirs = kept.record_scope === MCP;                                                    // the client says it of its own model
  const reasoned = kept.reasoning_chars ? `It reasoned in ${many(kept.reasoning_chars, "character")} first.` : "";
  if (kept.record_scope === EXCHANGE) {
    const back = cameBack(exchange);
    return typeof back === "string" ? `${back}.` : back;
  }
  if (kept.server_error) {
    return <>No answer came. Ollama answered with an error: <Given text={wordsOfError(kept.server_error.reply)} /></>;
  }
  if (unstated(kept)) return <>{reasoned} It gave no stated answer: <Given text={unstated(kept)} /></>;
  if (noAnswer(kept)) return theirs ? "The client reported an empty answer." : "It gave an empty answer.";
  if (kept.answer_chars === null) return "The record does not say how long the answer was.";
  return `${theirs ? "The client reported an answer of" : "It answered in"} ${many(kept.answer_chars, "character")}. ${reasoned}`;
}

function Answered({ kept, exchange }: { kept: Kept; exchange: Action | undefined }) {
  const hash = answerHash(kept);
  const came = hash !== NOTHING && !kept.server_error;           // the hash of no bytes says by itself that nothing did
  const noted = unstated(kept) ? "Why there was no answer" : came && (kept.answer_chars !== null || kept.reasoning_chars) ? "How long it was" : "";
  const its = kept.record_scope === EXCHANGE ? "what came back" : kept.answer_hash ? "the answer" : "the reply";
  const used = uses(kept);
  return (
    <>
      <p>{gave(kept, exchange)}</p>
      {used && <p>{used}</p>}
      {kept.record_scope === EXCHANGE && exchange && <p class="meta">What came back is told by the exchange's own entry, which is sealed apart from this record and is not checked here.</p>}
      {noted && <p class="meta">{noted} is a note beside the record, which its hash does not cover.</p>}
      {came && kept.answer_empty_reason && (
        <p class="warn">
          The hash the record holds of the answer is not the hash of nothing, and a note beside the record, which its hash does not cover,
          says that no answer was stated. That is so in a record from before 1.4.0 after a reply of blank lines alone, and after
          a change to the note. The note: <Given text={kept.answer_empty_reason} />
        </p>
      )}
      {kept.server_error && (
        <p class="meta">
          Before 1.3.0 such an error was taken for the answer, and the record holds the hash of its
          text: <code><Shown text={hash} /></code> <span>{kept.server_error.checked
            ? "This browser worked out the sha256 of that text, and it is the same."
            : "The instance says that it is the text's. This browser computes a hash only on https or localhost, so this page could not check it itself."}</span>
        </p>
      )}
      {came && (
        <p class="meta">
          The record holds the hash of {its} and not its words. The hash: <code><Shown text={hash} /></code>
        </p>
      )}
    </>
  );
}

/** The errors that stopped a request before anything of it left, by the names a record has them by: `NOT_SENT` in backend/memory/actions.py. */
const NEVER_LEFT = ["ConnectError", "ConnectTimeout", "PoolTimeout", "ProxyError", "UnsupportedProtocol", "InvalidURL"];

/** What this instance sent out because a person confirmed it (UI-B42): no act of the model's. */
function Allowed({ kept, exchange }: { kept: Kept; exchange: Action | undefined }) {
  const sent = kept.actions.filter((action) => action !== exchange && action.evidence_class === "runtime");
  if (sent.length === 0) return null;
  return (
    <section class="panel" aria-labelledby="allowed">
      <h2 id="allowed">What a person confirmed</h2>
      <ul class="allowed">
        {sent.map((action) => (
          <li>
            {action.kind === "web_search" ? "A web search. " : <><Given text={action.kind} /> </>}{became(action)}
            <p class="meta">
              {action.state === "failed" && NEVER_LEFT.includes(action.status ?? "") ? "Nothing there took it, so no word of it left: " : "It was sent to "}
              <Shown text={action.target} />
            </p>
          </li>
        ))}
      </ul>
      <p class="meta">
        The instance records each before it sends it: where to, and a fingerprint of the words, not the words. Where the model was shown what
        one found, the words are in the request too.
      </p>
    </section>
  );
}

function Did({ kept, exchange }: { kept: Kept; exchange: Action | undefined }) {
  const tools = kept.actions.filter((action) => action !== exchange && action.evidence_class !== "runtime");
  return (
    <section class="panel" aria-labelledby="did">
      <h2 id="did">What the model did</h2>
      <Answered kept={kept} exchange={exchange} />
      {tools.length > 0 && (
        <div class="scroll">
          <table class="tools">
            <thead><tr><th>Tool use</th><th>On</th><th>How it is known</th><th>What became of it</th></tr></thead>
            <tbody>
              {tools.slice(0, TOOLS_MAX).map((action) => (
                <tr>
                  <td><Given text={action.kind} /></td><td><Given text={action.target} /></td>
                  <td>{TOOL_KNOWN[action.evidence_class] ?? <Given text={action.evidence_class} />}</td>
                  <td>{became(action)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {tools.length > TOOLS_MAX && <p class="meta">{many(tools.length - TOOLS_MAX, "more tool use is", "more tool uses are")} in the whole record, below.</p>}
    </section>
  );
}

function Steps({ steps }: { steps: ComponentChildren[] }) {
  return (
    <section class="panel" aria-labelledby="steps">
      <h2 id="steps">Steps</h2>
      <ol class="steps">{steps.map((step) => <li>{step}</li>)}</ol>
      <p class="meta">In order. How long each took is not recorded.</p>
    </section>
  );
}

function StandsOut({ kept }: { kept: Kept }) {
  if (kept.flags.length === 0) return null;
  return (
    <ul class="stands-out" aria-label="What stands out">
      {kept.flags.map((flag) => (
        <li>
          <strong><FlagWords flag={flag} /></strong>{flag.of > flag.n ? ` (of ${flag.of})` : ""}
          <p><Shown text={kept.flag_meaning[flag.flag]?.replace(/;.*/, "") ?? ""} /></p>
        </li>
      ))}
    </ul>
  );
}

export function RecordView({ opened }: { opened: Opened }) {
  const { kept, checked, request, words } = opened;
  const exchange = useMemo(() => exchangeOf(kept), [kept]);
  return (
    <article class="record" aria-label="Record">
      <h1>Record <span class="mono"><Shown text={kept.lineage_id} /></span></h1>
      <p class="meta">
        <span title={utc(kept.ts)}>{when(kept.ts)}</span>
        {!kept.disposed && (
          <>
            {" "}· <Door of={kept.record_scope} /> · <Given text={kept.model_id} />
            {kept.work_unit_id && <> · work unit <Given text={kept.work_unit_id} /></>}
            {kept.scope && kept.scope !== "default" && <> · scope <Given text={kept.scope} /></>}
          </>
        )}
      </p>
      {!kept.disposed && (
        <p class="meta">
          {kept.accountable_identity
            ? <>Accountable: <Given text={kept.accountable_identity} /> ({kept.identity_mechanism === "proxy" ? "signed in through the identity proxy" : "as stated, not checked"})</>
            : "No one is recorded as accountable for it"}
        </p>
      )}
      <Badges kept={kept} checked={checked} />
      {kept.marking_in_force !== (kept.classification ?? UNDECLARED) && (
        <p class="warn marked">Its classification was <Shown text={kept.classification ?? UNDECLARED} /> when it was written. One of its sources has been marked <Shown text={kept.marking_in_force} /> since.</p>
      )}
      {kept.disposed
        ? (
          <p class="warn disposed">
            What this record held was disposed of on {when(kept.disposed.at)}. Its hash, its time, its classification, its sources, whether
            learning was frozen and some notes beside its hash are kept. The copy kept of its answer was deleted, if there was one, and
            so was its request, unless another record has the same one. The words of its question and its answer can still stand in the
            requests kept of later turns of its conversation, for as long as those are kept, and those of its answer in the citation
            capture's file, if that was on. Any source it names is shown below, and can repeat words of them. The reason
            given: <Shown text={kept.disposed.reason} />
          </p>
        )
        : <><Question request={request} door={kept.record_scope} /><AnswerBox kept={kept} checked={checked} words={words} /></>}
      <StandsOut kept={kept} />
      {kept.disposed
        ? <section class="panel" aria-labelledby="shown"><h2 id="shown">Its sources</h2><Sources kept={kept} /></section>
        : (
          <>
            <Steps steps={stepsOf(kept, request, exchange)} />
            <WasShown {...opened} />
            <Allowed kept={kept} exchange={exchange} />
            <Did kept={kept} exchange={exchange} />
          </>
        )}
      <p class="meta"><a href={`/lineage/${encodeURIComponent(kept.lineage_id)}`}>The whole record, as the instance gives it (JSON)</a></p>
    </article>
  );
}
