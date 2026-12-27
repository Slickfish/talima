// What a person says of an answer and, apart from it, of each claim it used (CM-4). One word for both judged a true claim
// wrong with the sentence beside it that nothing stood for. The first is about the answer and labels no claim; the second is
// about one claim, and is what NEXUS learns from. Each is an act of its own, sealed, and a later one is added to it.
import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { type Words, unread } from "./answer";
import { type Body, type Failed, act } from "./api";
import { REVIEWED, brief, many } from "./format";
import type { Kept, Source } from "./record";
import { noAnswer, usedOf } from "./said";
import { Given, Shown } from "./text";

type Verdict = "right" | "wrong" | "not_sure";
const DIRECTION: Record<Verdict, string> = { right: "confirming", wrong: "contradicting", not_sure: "neutral" };
const OF_AN_ANSWER: Array<[Verdict, string]> = [["right", "Right"], ["wrong", "Wrong"], ["not_sure", "Not sure"]];
const OF_A_CLAIM: Array<[Verdict, string]> = [["right", "This is right"], ["wrong", "This is wrong"]];
/** Reads the record again after an act, and ends when that has ended; `claim`: the one the act was on, where it was on one. */
type Reread = (claim?: number) => Promise<void>;
/** What became of the last reading that an act brought about: of the record that is shown, and not of one act, so it is held
 *  beside the record and every sentence here goes by it. "" where no act has. */
export type Reading = "" | "reading" | "read" | "failed";
/** What NEXUS made out of its own turns, and is no claim that could be right or wrong. */
const NO_CLAIM = new Set(["consolidation", "procedural"]);

/** The buttons of one question, and what became of the act that one of them is. What was just recorded is not said again by a
 *  second press of the same word: a double click would be a second act. Another word is one. */
function Say({ about, words, off = false, recorded, done, reading }: {
  about: Body; words: Array<[Verdict, string]>; off?: boolean; recorded: (verdict: Verdict) => string; done: Reread; reading: Reading;
}) {
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState<Verdict | null>(null);
  const [failure, setFailure] = useState<Failed | null>(null);
  async function say(verdict: Verdict) {
    setBusy(true);
    const got = await act("/outcome/confirm", {
      event_type: "review", decision: verdict, direction: DIRECTION[verdict], references: about, magnitude: 0.0, confirmed: true,
    });
    setFailure(got.ok ? null : got);
    setSaid(got.ok ? verdict : null);
    if (got.ok) void done();
    else if (unanswered(got)) await done();              // before the same word can be said again, what is recorded is looked at
    setBusy(false);
  }
  return (
    <>
      <div class="verdicts">
        {words.map(([verdict, label]) => (
          <button type="button" class={`verdict ${verdict}`} disabled={busy || off || said === verdict} onClick={() => void say(verdict)}>{label}</button>
        ))}
      </div>
      <div aria-live="polite">
        {said && <p class="said good">{recorded(said)}</p>}
        {failure && (unanswered(failure)
          ? (
            <p class="failure" role="alert">
              Whether this was recorded is not known. {failure.status === 0 ? "The instance's answer did not arrive." : <Shown text={failure.say} />}
              {reading === "reading" ? " The record is being read again."
                : reading === "read" ? " The record was read again since, and what stands here is what it says now." : ""}
            </p>
          )
          : <p class="failure" role="alert">Not recorded. <Shown text={failure.say} /></p>)}
      </div>
    </>
  );
}

/** An act that was sent and not answered, or answered by a failure of the instance's: it can have been recorded all the same. */
const unanswered = ({ status }: Failed): boolean => status === 0 || status >= 500;

/** Why there is no answer to judge; "" where there is one. */
const nothing = (kept: Kept): string =>
  kept.disposed ? "The record was disposed of, so there is nothing left here to judge."
    : noAnswer(kept) ? "No answer came, so there is nothing here to judge." : "";

/** Said first, where the last reading failed: what a person reads below it is older than what was done. */
const Stale = ({ reading }: { reading: Reading }) => reading === "failed"
  ? <p class="failure" role="alert">The record could not be read again, so what stands here may be from before the last act.</p> : null;
/** Stands in the place of what is being read again: that would be older than the act that is told beside it. */
const again = (reading: Reading, of: string, said: ComponentChildren): ComponentChildren =>
  reading === "reading" ? `What has been said of ${of} is being read again.` : said;

/** Whether the answer was right, as a whole. `beside` stands before the buttons: what a person should know first. */
export function OfTheAnswer({ kept, beside, done, reading }: { kept: Kept; beside?: ComponentChildren; done: Reread; reading: Reading }) {
  const { state, at, n, about } = kept.review;
  const none = nothing(kept);
  return (
    <>
      <Stale reading={reading} />
      {state !== "none" && at !== null && (
        <p class={state === "wrong" ? "reviewed wrong" : "reviewed"}>
          {again(reading, "it", <>
            {REVIEWED[state]
              ? `Reviewed ${REVIEWED[state]}, ${brief(at)}${n > 1 ? `; ${many(n, "review")} in all, and the latest counts here` : ""}.`
              : <>Reviewed {brief(at)}{n > 1 && ` (the latest of ${many(n, "review")})`} as <Given text={state} /></>}
            {about === "answer and claims" && " It was said of each claim the answer used too."}
          </>)}
        </p>
      )}
      {!none && beside}
      <Say about={{ lineage_id: kept.lineage_id, about: "answer" }} words={OF_AN_ANSWER} off={none !== ""} done={done} reading={reading}
        recorded={(verdict) => `Recorded: ${REVIEWED[verdict]}.`} />
      <p class="meta">
        {none || "This is about the answer as a whole, and says nothing of any claim. It is sealed like every record: a later one is added, and none is taken back."}
      </p>
    </>
  );
}

const times = (n: number): string => (n === 0 ? "never" : n === 1 ? "once" : n === 2 ? "twice" : `${n} times`);

/** What people have said of one claim so far, as far as the record's level is told it: what was said at a lower one is, and what
 *  was said at a higher one is not. A person's own statement of it is the first of them, and being replaced counts as wrong. */
function toldOf({ evidence, evidence_class, superseded_at }: Source, higher: string[]): string {
  const untold = higher.length > 0 ? " Whether more was said at a higher one is not told here." : "";
  const said = (alone: string, told: string): string => (untold ? `As far as is told at this record's level, ${told}` : alone);
  if (!evidence || evidence.confirmations + evidence.refutations === 0) {
    return said("Nobody has said whether it is right.", "nobody has said whether it is right.") + untold;
  }
  const stated = evidence_class === "asserted" ? ", stating it counted," : "";
  const last = evidence.last_label_at === null ? "" : ` The last was on ${brief(evidence.last_label_at)}.`;
  const right = `${times(evidence.confirmations)}${stated}`, wrong = times(evidence.refutations);
  if (superseded_at) {
    const counted = `counted as right ${right} and as wrong ${wrong}: being replaced counts as wrong.`;
    return said(`C${counted.slice(1)}`, `it is ${counted}`) + last + untold;
  }
  return said(`Said to be right ${right} and wrong ${wrong}.`, `it was said to be right ${right} and wrong ${wrong}.`) + last + untold;
}

/** Whether each claim the answer used is right: the claims in words, and an act for each. */
export function OfItsClaims({ kept, done, reading }: { kept: Kept; done: Reread; reading: Reading }) {
  if (nothing(kept)) return null;
  const known = usedOf(kept) !== null;
  const claims = kept.injected.filter((source) => source.cited !== false && !NO_CLAIM.has(source.evidence_class ?? ""));
  if (claims.length === 0) {
    const why = kept.injected.length === 0 ? "This answer had no source from memory"
      : kept.use_tested === false ? "Whether the answer used its sources was not tested"
      : kept.use_tested === null ? "The record does not say whether the answer used its sources"
      : "The answer was not found to use any claim it was shown";
    return <p class="meta">{why}, so there is no claim here to judge.</p>;
  }
  return (
    <>
      <Stale reading={reading} />
      <p class="meta">
        {known ? "" : `The record does not say which claims the answer used: ${claims.length === 1 ? "it may have used this one" : "it may have used any of these"}. `}
        What you say of a claim is what NEXUS learns from.
      </p>
      <ul class="judged">
        {claims.map((claim) => (
          <li key={claim.belief_id}>
            {claim.resolved
              ? (
                <>
                  <p class="words"><Shown text={`${claim.subject} ${claim.relation} ${claim.object}`} /></p>
                  <p class="meta">{again(reading, "it", toldOf(claim, kept.higher_levels))}</p>
                  <Say about={{ belief_ids: [claim.belief_id], lineage_id: kept.lineage_id }} words={OF_A_CLAIM} reading={reading} done={() => done(claim.belief_id)}
                    recorded={(verdict) => `Recorded: this claim is ${REVIEWED[verdict]}.`} />
                </>
              )
              : <p class="meta">Claim {claim.belief_id} is no longer in the store, so nothing can be said of it.</p>}
          </li>
        ))}
      </ul>
      {known && <p class="meta">What else the answer says was found in no source from memory that it was shown. The test for that misses some.</p>}
    </>
  );
}

/** Beside a record: both questions. `next` leads on to the next answer that waits, for a person who came to this one through those. */
export function ReviewBox({ kept, words, reviewed, reading, next }: {
  kept: Kept; words: Words; reviewed: Reread; reading: Reading; next?: () => void;
}) {
  const [judged, setJudged] = useState(false);
  const warning = unread(words);
  return (
    <>
      <section class="box" aria-labelledby="review">
        <h2 id="review">Was this answer right?</h2>
        <OfTheAnswer kept={kept} beside={warning && <p class="warn">{warning}</p>} done={() => { setJudged(true); return reviewed(); }} reading={reading} />
      </section>
      {!nothing(kept) && (
        <section class="box" aria-labelledby="claims-used">
          <h2 id="claims-used">Are the claims it used right?</h2>
          <OfItsClaims kept={kept} done={reviewed} reading={reading} />
        </section>
      )}
      {judged && next && <button type="button" class="primary" onClick={next}>Go to the next one</button>}
    </>
  );
}

/** Under an answer in Ask, where its words still are: the same two questions, folded away. */
export function JudgeHere({ kept, done, reading }: { kept: Kept; done: Reread; reading: Reading }) {
  if (nothing(kept)) return null;
  return (
    <details class="judge">
      <summary>Was this answer right?</summary>
      <OfTheAnswer kept={kept} done={done} reading={reading} />
      <h3>Are the claims it used right?</h3>
      <OfItsClaims kept={kept} done={done} reading={reading} />
    </details>
  );
}
