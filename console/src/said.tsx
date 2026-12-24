// What the console says of a record (UI-1). Each sentence is worded for what the record can show and for the door the
// request came in by: a console turn, an MCP client's or an application's exchange leaves a different record, and what
// is true of one is not of another. What the record's hash does not cover, or nobody looked at, is said to be so.
import type { ComponentChildren } from "preact";
import type { Got } from "./api";
import { DOORS, many } from "./format";
import type { Action, Checked, Gateway, Kept, Request, Web } from "./record";
import { Given, Shown } from "./text";

export const MCP = "mcp_block";
export const EXCHANGE = "intercepted";
const ANSWERED = /^2\d\d$/;                                      // an HTTP status that carries what was asked for
export const NOTHING = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";          // the sha256 of no bytes

/** The door a request came in by, in words. */
export function Door({ of }: { of: string }) {
  return DOORS[of] ? <>{DOORS[of]}</> : <Given text={of} />;
}

/** The hash the record holds of what the model gave back: of the answer, or before those were kept apart, of the reply. */
export const answerHash = (kept: Kept): string => kept.answer_hash ?? kept.response_hash;

/** The exchange this instance made for an application. A client gives the acts it reports any name it likes, this one's
 *  too, and those are not it. */
export const exchangeOf = (kept: Kept): Action | undefined =>
  kept.actions.find((action) => action.kind === "model_exchange" && action.evidence_class === "runtime");

/** Why no answer was stated; "" where one was. The reason is a note beside the record, which its hash does not cover, so
 *  it is taken only where the hash of the answer is the hash of nothing: what was sealed says whether one came. */
export const unstated = (kept: Kept): string => (answerHash(kept) === NOTHING && kept.answer_empty_reason) || "";

/** Whether there is no answer whose use of its sources could be spoken of: none was stated, it was empty, or an
 *  exchange brought none. */
export function noAnswer(kept: Kept): boolean {
  if (answerHash(kept) === NOTHING) return true;
  const sent = kept.record_scope === EXCHANGE ? exchangeOf(kept) : undefined;
  return sent?.state === "completed" && !ANSWERED.test(sent.status ?? "");
}

/** What stands over the request. That a model was shown it is known only where an answer of its own came: a model's
 *  server is sent things for a model that is not there, a client says what its model was shown, and what an application's
 *  exchange brought back, an error in a response that is not one included, is told by its own entry. */
export function sentOf(kept: Kept): string {
  if (kept.record_scope === MCP) return "What the client was handed";
  return kept.record_scope === EXCHANGE || noAnswer(kept) ? "What was sent" : "What the model was shown";
}

/** How many of its sources an answer was found to use; null where its record does not say of each. Whether anybody
 *  looked is `use_tested`, which each caller has asked first. */
export function usedOf({ injected }: Kept): number | null {
  if (!injected.every((source) => typeof source.cited === "boolean")) return null;
  return injected.filter((source) => source.cited).length;
}

/** Whether one source was used in the answer, for its row. */
export function usedIn(kept: Kept, cited: boolean | null | undefined): string {
  if (noAnswer(kept)) return "No answer";
  if (kept.use_tested === false) return "Not tested";
  if (cited) return "Yes";
  return kept.use_tested === null || cited !== false ? "Not recorded" : "Not detected";
}

/** Whether the record is, as far as this instance can check, the one that was written. */
export const stands = (checked: Got<Checked>): boolean => checked.ok && checked.data.verdict === "intact";

/** Why this record cannot say which of the two was changed, where a copy kept beside it does not match it; "" where it
 *  can: sealed, and standing, it is not the record that was. */
export const cannotSay = (checked: Got<Checked>): string =>
  !checked.ok ? "The record could not be checked"
    : !stands(checked) ? "The record does not verify"
      : checked.data.layers.seal?.unsealed ? "The record is not sealed yet, and a change made to it together with its hash would not show" : "";

/** What is proven of the record: only what was sealed, once it was. */
export function proofOf(kept: Kept, checked: Got<Checked>): { tone: "good" | "bad" | ""; words: ComponentChildren } {
  if (!checked.ok) return { tone: "bad", words: <>Not checked: <Shown text={checked.say} /></> };
  const { layers: { row, seal, chain }, proofs } = checked.data;
  const broken = [
    row?.failed ? "its fields do not match its hash" : "",
    seal?.failed ? "its hash is not the one that was sealed" : "",
    proofs?.failed ? "its proof is not the one that was sealed" : "",
    chain?.ok === false ? "the chain of sealed blocks is broken" : "",
  ].filter(Boolean);
  if (broken.length > 0) return { tone: "bad", words: `Does not verify: ${broken.join(", and ")}` };
  if (!stands(checked)) return { tone: "bad", words: <>Does not verify: <Given text={checked.data.verdict} /></> };
  if (seal?.unsealed) return { tone: "", words: "Not sealed yet: its hash matches, and a change made together with its hash would not show" };
  const block = kept.sealed_block === null ? "was" : `block ${kept.sealed_block}`;                 // sealed since it was read
  if (kept.disposed) return { tone: "good", words: `Verified: what is left of it is what ${block} sealed` };
  return { tone: "good", words: `Verified: what ${block} sealed has not changed` };
}

/** What became of a request this instance sent: its own, or one it passed on for an application. Words alone where they
 *  are all the page's, so that whoever puts a stop after them can see that it may. */
export function cameBack(sent: Action | undefined): ComponentChildren {
  if (!sent || sent.state === "requested") return "What came back is not recorded";
  const status = sent.status ?? "";
  if (sent.state === "completed") {
    return ANSWERED.test(status) ? `A response came back (HTTP ${status})` : <>What came back was no answer: <Given text={`HTTP ${status}`} /></>;
  }
  const how = sent.state === "incomplete" ? "The exchange did not finish" : "The request failed";
  return status ? <>{how}: <Given text={status} /></> : how;
}

const REPORTED: Record<string, string> = { reported: "A result was reported", reported_error: "An error was reported" };

/** What became of one tool use, as far as the way it is known can say. */
export function became(action: Action): ComponentChildren {
  if (action.evidence_class === "runtime") return cameBack(action);
  if (action.evidence_class === "client_reported") return action.status ? <>In its words: <Given text={action.status} /></> : "It gave no status";
  if (action.state === "requested") return "No result was reported";
  return REPORTED[action.status ?? ""] ?? <Given text={action.status ?? action.state} />;
}

function searched({ state, status }: Web, gateway: Gateway | null): ComponentChildren {
  if (state === "requested") return "A web search was asked for, and what became of it is not recorded";
  if (state !== "completed") return <>A web search was tried, and it failed: <Given text={status ?? state} /></>;
  if (status !== null && !ANSWERED.test(status)) return <>A web search was sent, and what came back was no results: <Given text={`HTTP ${status}`} /></>;
  if (!gateway) return "A web search was made";
  const judged = gateway.admitted + gateway.withheld;
  if (gateway.withheld === 0) return `A web search was made, and the reference gateway withheld none of its ${many(judged, "result")}`;
  return (
    <>
      A web search was made, and the reference gateway withheld {gateway.withheld} of its {many(judged, "result")} for{" "}
      <Given text={Object.keys(gateway.by_rule).join(", ")} />
    </>
  );
}

/** Whether search results stand in the request, as the request itself shows; null where it cannot be read for them. */
const holdsResults = (request: Got<Request>): boolean | null => (request.ok ? request.data.web_results : null);

/** Whether the model was shown what a web search found: read from the request where it is kept, a search recorded or
 *  not (the first builds recorded none), and "" where there was no search to speak of. */
export function webShown(kept: Kept, request: Got<Request>): string {
  const inside = holdsResults(request);
  if (inside) return "What a web search found was in the request too: By part shows it.";
  if (!kept.web_search) return "";
  if (inside === false || kept.web_search.shown === false) return "Nothing a web search found was in the request.";
  return "Whether anything a web search found was in the request could not be read here.";
}

/** What happened, in order. */
export function stepsOf(kept: Kept, request: Got<Request>, exchange: Action | undefined): ComponentChildren[] {
  const n = kept.injected.length;
  const size = request.ok && request.data.verified && request.data.bytes ? ` (${many(request.data.bytes, "byte")})` : "";      // of its own bytes
  const found = n ? `${many(n, "source")} found in memory` : "No source found in memory";
  const recorded = kept.sealed_block === null ? "Recorded, and not sealed yet" : `Recorded, and sealed in block ${kept.sealed_block}`;
  if (kept.record_scope === MCP) {
    return ["An MCP client asked for context", found,
      kept.request_hash === NOTHING ? "There was nothing to hand the client" : `The client was handed what NEXUS made of it${size}`,
      <>The client reported {noAnswer(kept) ? "an empty answer" : "an answer"}, and its model as <Given text={kept.model_id} /></>, recorded];
  }
  if (kept.record_scope === EXCHANGE) {
    return [`An application sent a request through this instance${size}`, n ? `${many(n, "source")} from memory added to it` : "",
      <>The request was recorded, and then sent on{exchange && <> to <Shown text={exchange.target} /></>}</>,
      cameBack(exchange), recorded].filter(Boolean);
  }
  const search = kept.web_search ? searched(kept.web_search, kept.reference_gateway)
    : holdsResults(request) ? "What a web search found was added to the request" : "";
  const model = <Given text={kept.model_id} />;
  return ["A question came in", found, search,
    noAnswer(kept) ? <>The request was sent for {model} to answer{size}</> : <>The request went to {model}{size}</>,
    unstated(kept) ? "No stated answer came back" : noAnswer(kept) ? "An empty answer came back" : "An answer came back",
    recorded].filter(Boolean);
}

/** What the answer used of its sources; "" where it had none, or there was no answer. */
export function uses(kept: Kept): string {
  const shown = kept.injected.length;
  const used = usedOf(kept);
  if (shown === 0 || noAnswer(kept)) return "";
  if (kept.use_tested === false) return `Whether the answer used the ${shown === 1 ? "source" : `${shown} sources`} added to the request was not tested.`;
  if (used === null) {
    return shown === 1 ? "The record does not say whether the answer used its one source."
      : `The record does not say which of its ${shown} sources the answer used.`;
  }
  if (shown > 1) return `The answer uses the words of ${used} of its ${shown} sources.`;
  return used ? "The answer uses the words of its one source." : "The answer does not use the words of its one source.";
}

/** Why a record has no source to list. */
export function noSource({ disposed, record_scope }: Kept): string {
  if (disposed) return "The record names no source.";
  return record_scope === EXCHANGE ? "This instance added no source to this request." : "No source was found in memory for this question.";
}
