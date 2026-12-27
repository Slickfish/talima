// An answer's own words (UF-1). A record holds none of them, only their hash (and seals that when it is sealed itself,
// which the badge above the box says, and the box does not), so whatever copy the instance finds is the
// answer's if it hashes to that and is nothing otherwise. The instance's word for it is not taken: this page works the
// hash out from the words it is about to draw, and compares it with the one on the record itself.
import type { Got } from "./api";
import type { Checked, Kept } from "./record";
import { EXCHANGE, MCP, NOTHING, answerHash, cannotSay, stands } from "./said";
import { Shown } from "./text";

export type Answer = {
  kept: boolean; words: string | null; verified: boolean | null; why: string; held_in: string | null; reason: string | null; detail: string | null;
};
/** `proven`: this browser found the record's own hash in them, and the record verifies. `unchecked`: the instance says
 *  so, and this browser computes no hash where it is. `unproven`: they have the hash, and the record does not verify.
 *  `other`: they do not have the hash, and the record is sealed and stands, so they are not the answer. `neither`: they do
 *  not have it, and the record cannot say that it was not the one that was changed. `absent`: there are none, and `reason`
 *  is the instance's one word for why.
 *  `unread`: they could not be read, so nothing here says that they were not kept. `why` is the sentence for either. */
export type Words = {
  state: "proven" | "unchecked" | "unproven" | "other" | "neither" | "absent" | "unread"; text: string; heldIn: string; digest: string; why: string; reason: string;
};

const ANSWER_MAX = 20_000;                                        // characters drawn; what is left out is counted beside them
const HELD: Record<string, string> = {
  kept: "in the copy this instance kept beside the record", later_request: "in a later request of its conversation",
  capture: "in this instance's citation capture",
};

/** The sha256 of these bytes, worked out here; null where this browser computes none (only on https or localhost). */
export async function sha256Of(bytes: Uint8Array<ArrayBuffer>): Promise<string | null> {
  if (!window.crypto?.subtle) return null;
  const raw = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(raw)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

export async function wordsOf(got: Got<Answer>, kept: Kept, checked: Got<Checked>): Promise<Words> {
  const none = { text: "", heldIn: "", digest: "", reason: "" };
  if (!got.ok) return { state: "unread", ...none, why: got.say };
  const { words, verified, why, held_in, reason, detail } = got.data;
  if (words === null) {
    if (got.data.kept) return { state: "unread", ...none, why };
    // That no answer came is this page's to say where it can: the record holds the hash of nothing, or of an error it checked.
    const unproven = reason === "no_answer" && answerHash(kept) !== NOTHING && !kept.server_error;
    return { state: "absent", ...none, why: unproven ? "" : detail ?? why, reason: unproven ? "" : reason ?? "" };
  }
  const digest = await sha256Of(new TextEncoder().encode(words));
  const same = digest === null ? verified === true : digest === answerHash(kept);
  const state = !same ? (cannotSay(checked) ? "neither" : "other") : !stands(checked) ? "unproven" : digest === null ? "unchecked" : "proven";
  return { state, text: words, heldIn: HELD[held_in ?? ""] ?? "", digest: digest ?? "", why, reason: "" };
}

const CANNOT = "so this page cannot show you what you would judge.";

/** What a person who would review the answer is told first, where they cannot be shown what they would judge. */
export function unread({ state, reason }: Words): string {
  const all = "What you say is recorded all the same.";
  if (state === "absent") return `${reason === "exchange" ? "What came back is told by its hash alone" : "The answer's words were not kept"}, ${CANNOT} ${all}`;
  if (state === "unread") return `The answer's words could not be read, ${CANNOT} ${all}`;
  if (state === "other") return `What is kept of the answer is not what was answered, ${CANNOT} ${all}`;
  if (state === "neither") return `What is kept of the answer does not match the record. Nothing here shows what was answered, ${CANNOT} ${all}`;
  if (state === "unproven") return "The answer's words are shown, and nothing proves that they are the ones that were given.";
  return "";
}

export function AnswerBox({ kept, checked, words }: { kept: Kept; checked: Got<Checked>; words: Words }) {
  if (kept.record_scope === EXCHANGE || answerHash(kept) === NOTHING || kept.server_error) return null;      // told where what it did is
  const { state, text, heldIn, digest } = words;
  const none = state === "absent" || state === "unread", altered = state === "other" || state === "neither";
  return (
    <section class="panel its-answer" aria-labelledby="answer">
      <h2 id="answer">{kept.record_scope === MCP ? "The answer the client reported" : "The answer"}</h2>
      {none && (
        <p class="empty">
          {state === "unread" ? "Its words could not be read." : "Its words were not kept."} <Shown text={words.why} />
        </p>
      )}
      {state === "other" && (
        <p class="warn">
          The copy kept of this answer is NOT the answer this record holds the hash of: its sha256 is {digest ? <code>{digest}</code> : "another"} and
          the record holds <code><Shown text={answerHash(kept)} /></code> <span>What the copy holds now:</span>
        </p>
      )}
      {state === "neither" && (
        <p class="warn">
          The copy kept of this answer and this record do not match: the copy's sha256 is {digest ? <code>{digest}</code> : "another"} and the
          record holds <code><Shown text={answerHash(kept)} /></code> <span>
            {cannotSay(checked)}, so nothing here tells which of the two was changed. What the copy holds now:
          </span>
        </p>
      )}
      {!none && <p class={altered ? "quoted altered" : "quoted"}><Shown text={text} max={ANSWER_MAX} /></p>}
      {state === "proven" && <p class="meta">This browser computed the sha256 of these words, and it is the one the record holds. They were found {heldIn}.</p>}
      {state === "unchecked" && (
        <p class="meta">
          The instance says that these words have the hash the record holds. This browser computes a hash only on https or
          localhost, so this page could not check it itself. They were found {heldIn}.
        </p>
      )}
      {state === "unproven" && (
        <p class="meta">
          <span class="bad">
            These words have the hash this record names, and {checked.ok ? "the record does not verify" : "the record could not be checked"}: they are no proof of what was answered.
          </span>
        </p>
      )}
    </section>
  );
}
