// Beside a record (UI-1): what a person says of the answer, and the evidence someone else can check.
import { useEffect, useState } from "preact/hooks";
import { type Words, unread } from "./answer";
import { type Failed, act, read, save } from "./api";
import { REVIEWED, UNDECLARED, brief, many, short } from "./format";
import type { Kept } from "./record";
import { noAnswer, usedOf } from "./said";
import { Given, Shown } from "./text";

type Verdict = "right" | "wrong" | "not_sure";
const DIRECTION: Record<Verdict, string> = { right: "confirming", wrong: "contradicting", not_sure: "neutral" };
const WORDS: Array<[Verdict, string]> = [["right", "Right"], ["wrong", "Wrong"], ["not_sure", "Not sure"]];

/** What a review of this answer counts for, or why none can be recorded. */
function counts(kept: Kept, counted: number): string {
  if (counted === 0) {
    const why = noAnswer(kept) ? "There was no answer"
      : kept.injected.length === 0 ? "This answer had no source from memory"
      : kept.use_tested === false ? "Whether the answer used its sources was not tested"
      : kept.use_tested === null ? "The record does not say whether the answer used its sources"
      : "The answer was not found to use any of its sources";
    return `${why}, so there is no claim for a review to count for, and none can be recorded.`;
  }
  const last = " “Not sure” is recorded and counts for nothing. A review is sealed like every record: a later one is added, and none is taken back.";
  if (usedOf(kept) === null) {
    return `The record does not say which claims the answer used, so it counts for ${counted === 1 ? "the one it may have used"
      : `each of the ${counted} it may have used, shared equally among them`}.${last}`;
  }
  if (counted === 1) return `It counts for the one claim the answer used.${last}`;
  return `It counts for each of the ${counted} claims the answer used, shared equally among them.${last}`;
}

/** `next` leads on to the next answer that waits, for a person who came to this one through those. */
export function ReviewBox({ kept, words, reviewed, next }: { kept: Kept; words: Words; reviewed: () => void; next?: () => void }) {
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<Verdict | null>(null);
  const [failure, setFailure] = useState<Failed | null>(null);
  const counted = kept.injected.filter((source) => source.cited !== false).length;          // as the instance counts them
  async function say(verdict: Verdict) {
    setBusy(true);
    const got = await act("/outcome/confirm", {
      event_type: "review", decision: verdict, direction: DIRECTION[verdict], references: { lineage_id: kept.lineage_id },
      magnitude: 0.0, confirmed: true,
    });
    setBusy(false);
    setFailure(got.ok ? null : got);
    setDone(got.ok ? verdict : null);
    if (got.ok) reviewed();
  }
  const state = kept.review.state;
  return (
    <section class="box" aria-labelledby="review">
      <h2 id="review">Was this answer right?</h2>
      {state !== "none" && kept.review.at !== null && (
        <p class={state === "wrong" ? "reviewed wrong" : "reviewed"}>
          {REVIEWED[state]
            ? `Reviewed ${REVIEWED[state]}, ${brief(kept.review.at)}${kept.review.n > 1 ? `; ${many(kept.review.n, "review")} in all, and the latest counts here` : ""}.`
            : <>Reviewed {brief(kept.review.at)}{kept.review.n > 1 && ` (the latest of ${many(kept.review.n, "review")})`} as <Given text={state} /></>}
        </p>
      )}
      {counted > 0 && unread(words) && <p class="warn">{unread(words)}</p>}
      <div class="verdicts">
        {WORDS.map(([verdict, words]) => (
          <button type="button" class={`verdict ${verdict}`} disabled={busy || counted === 0} onClick={() => void say(verdict)}>{words}</button>
        ))}
      </div>
      <p class="meta">{counts(kept, counted)}</p>
      <div aria-live="polite">
        {done && <p class="said good">Recorded: {REVIEWED[done]}.</p>}
        {done && next && <button type="button" class="primary" onClick={next}>Go to the next one</button>}
        {failure && <p class="failure" role="alert">Not recorded. <Shown text={failure.say} /></p>}
      </div>
    </section>
  );
}

type Evidence = {
  commitments: Record<string, string>; proof: { block?: { index: number } };
  signatures: Array<{ signed: string; block_index: number; key_id: string }>; anchors: Array<Record<string, unknown>>;
};
/** The fields a person is likely to disclose, in words, in the order they are offered. The rest keep their own name. */
const FIELDS: Record<string, string> = {
  ts: "When it was", model_id: "The model", accountable_identity: "Who is accountable for it",
  work_unit_id: "The work unit", scope: "The scope", injected: "Its sources, and what it says of their use",
  request_hash: "The request's hash", query_hash: "The question's hash", response_hash: "The reply's hash",
  answer_hash: "The answer's hash", reference_gateway: "What the reference gateway withheld", lineage_id: "The record's id",
};
const MARKING = "classification";
const AT_FIRST = ["ts", "model_id"];

export function EvidenceBox({ kept }: { kept: Kept }) {
  const [held, setHeld] = useState<Evidence | null>(null);
  const [failure, setFailure] = useState<Failed | null>(null);
  const canSay = (name: string) => !kept.disposed || kept.disposed.keeps.includes(name);           // the rest of a disposed record is gone
  const [chosen, setChosen] = useState<string[]>(AT_FIRST.filter(canSay));
  const [said, setSaid] = useState("");
  const path = `/lineage/${encodeURIComponent(kept.lineage_id)}/credential`;
  useEffect(() => {
    if (kept.sealed_block === null) return;
    void read<Evidence>(path).then((got) => (got.ok ? setHeld(got.data) : setFailure(got)));
  }, [kept.lineage_id, kept.sealed_block]);

  async function make() {
    setSaid("");
    const got = await read<Record<string, unknown>>(path, { disclose: chosen.join(",") });
    if (!got.ok) { setFailure(got); return; }
    setFailure(null);
    save(`nexus-evidence-${short(kept.lineage_id)}.json`, `${JSON.stringify(got.data, null, 1)}\n`);
    setSaid("The evidence file was made.");
  }
  async function key() {
    const got = await read<Record<string, unknown>>("/identity");
    if (!got.ok) { setFailure(got); return; }
    save("nexus-identity.json", `${JSON.stringify(got.data, null, 1)}\n`);
    setSaid("The key file was made.");
  }
  if (kept.sealed_block === null) {
    return (
      <section class="box" aria-labelledby="evidence">
        <h2 id="evidence">Evidence</h2>
        <p class="meta">The record is not sealed yet. Evidence can be made of it once it is.</p>
      </section>
    );
  }
  const fields = held ? [...Object.keys(FIELDS).filter((f) => f in held.commitments),
    ...Object.keys(held.commitments).filter((f) => !(f in FIELDS) && f !== MARKING)].filter(canSay) : [];
  const offer = (names: string[]) => names.map((name) => (
    <label class="tick">
      <input type="checkbox" name="disclose" value={name} checked={chosen.includes(name)}
        onChange={() => setChosen(chosen.includes(name) ? chosen.filter((c) => c !== name) : [...chosen, name])} />
      <span>{FIELDS[name] ?? <Given text={name} />}</span>
    </label>
  ));
  const known = fields.filter((name) => name in FIELDS);
  const others = fields.filter((name) => !(name in FIELDS));
  const signature = held?.signatures[0];
  return (
    <section class="box" aria-labelledby="evidence">
      <h2 id="evidence">Evidence</h2>
      {held && (
        <>
          <p class="meta">Choose what the file discloses. Every other field stays sealed in it, and whoever receives it can still check the record.</p>
          <fieldset>
            <legend>Disclose</legend>
            {offer(known)}
            {others.length > 0 && <details><summary>{many(others.length, "more field")}</summary>{offer(others)}</details>}
          </fieldset>
          {MARKING in held.commitments && <p class="meta">Its classification is always disclosed.</p>}
          {kept.marking_in_force !== (kept.classification ?? UNDECLARED) && (
            <p class="warn">
              This record is at <Shown text={kept.marking_in_force} /> now, and the file cannot say so. It carries{" "}
              {kept.classification ? <>the classification that was sealed: <Shown text={kept.classification} /></> : "what was sealed, with no classification in it."}
            </p>
          )}
          <button type="button" class="primary" onClick={() => void make()}>Make the evidence file</button>
          <button type="button" class="quiet" onClick={() => void key()}>Make the instance's key file</button>
          <p class="meta">
            Whoever checks it runs <code>talima-verify</code> on the two files, without this instance. Send the key file by
            another way than the evidence: a key that comes with it proves less.
          </p>
          <h3>Proof</h3>
          <p class="meta">
            {signature ? <>Block {signature.block_index} was signed {signature.signed === "seal" ? "as it was sealed" : "after it was sealed, when this evidence was asked for"}. The key: <code><Shown text={short(signature.key_id)} /></code></> : "No signature."}
          </p>
          <p class="meta">
            {held.anchors.length ? "It carries an outside authority's stamp of when, which talima-verify checks with that authority's certificate." : "No outside authority has stamped when: its time is this instance's own word."}
          </p>
        </>
      )}
      <div aria-live="polite">
        {said && <p class="said good">{said}</p>}
        {failure && <p class="failure" role="alert">No evidence was made. <Shown text={failure.say} /></p>}
      </div>
    </section>
  );
}
