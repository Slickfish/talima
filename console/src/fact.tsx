// A fact a person states in three boxes (CM-3). The row that would be kept is shown first, as the instance would store it, and
// kept only by another button, which stands beside the first and never where it was (Law 3). What is confirmed is the fact
// the shown row was made of: a change to any box takes the row away, and an answer that comes after one is not shown. The page
// shapes nothing itself: both answers are the instance's, and it asks the same gate for both.
import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { type Body, act } from "./api";
import { Given, Shown } from "./text";

export type Fact = { subject: string; relation: string; object: string };
type Shape = { row: Fact | null; refused: { field: string; reason: string } | null; shorter: Fact | null };
/** `of` is what the instance was asked about, which is what is kept if the person says so. */
type Look = { state: "none" | "asking" | "seen" | "keeping" | "kept" | "failed"; of: Fact; shape: Shape | null; say: ComponentChildren };

const BOXES: Array<[keyof Fact, string, string]> = [
  ["subject", "Who or what", "The build server"], ["relation", "What about it", "runs on"], ["object", "The rest", "Debian 12"],
];
export const EMPTY: Fact = { subject: "", relation: "", object: "" };
const NONE: Look = { state: "none", of: EMPTY, shape: null, say: "" };
export const whole = (fact: Fact): boolean => BOXES.every(([name]) => fact[name].trim() !== "");

/** A row, as it is stored, its three parts each in a box: where one ends and the next begins is what a person must see, and
 *  whoever has it read out hears which part is which. */
export function Row({ of }: { of: Fact }) {
  return <>{BOXES.map(([name, words], at) => <>{at > 0 && " "}<span class="part"><span class="read-out">{words}: </span><Shown text={of[name]} /></span></>)}</>;
}

/** Why nothing of a confirmed statement was kept: the gate's own words, or why no row was read of it. */
export function Refused({ said }: { said: Body }) {
  const told = Array.isArray(said.beliefs) ? (said.beliefs as Array<{ refused?: string; archived?: boolean }>) : [];
  const by = told.find((one) => one.refused);
  if (told.some((one) => one.archived)) return <>It was held already and is archived, so no question is given it. Stating it again does not bring it back.</>;
  return by ? <>This instance's rules refuse it: <Shown text={by.refused ?? ""} /></> : <Shown text={String(said.detection_reason ?? "")} />;
}

/** `start` fills the boxes; `more` goes with the fact when it is kept: its marking and its work unit. `first` puts the person
 *  in the first box: they asked for the boxes, with a button that is gone. `shorter` is the first fact alone, where what fills
 *  the boxes says two. */
export function FactForm({ start = EMPTY, more, children, onKept, first = false, shorter }: {
  start?: Fact; more: Body; children?: ComponentChildren; onKept?: () => void; first?: boolean; shorter?: Fact;
}) {
  const [boxes, setBoxes] = useState<Fact>(start);
  const [look, setLook] = useState<Look>(NONE);
  const asked = useRef(0);                                         // the newest request: an answer to an older one is about other words
  const form = useRef<Element | null>(null);
  const answer = useRef<{ focus: () => void } | null>(null);
  const fill = (now: Fact) => { asked.current += 1; setBoxes(now); setLook(NONE); };
  const { state, shape } = look;
  const alone = shape ? shape.shorter : state === "none" && boxes === start ? shorter : null;

  useEffect(() => { if (first) form.current?.querySelector("input")?.focus(); }, []);
  // The button that asked is off, or gone, once it is answered, so the person is put where the answer is, unless they went elsewhere.
  useEffect(() => {
    const at = document.activeElement;
    if (["seen", "kept", "failed"].includes(state) && (at === document.body || form.current?.contains(at))) answer.current?.focus();
  }, [state, shape]);

  async function see(of: Fact) {
    const mine = ++asked.current;
    setLook({ ...NONE, state: "asking" });
    const got = await act<Shape>("/kb/assert/shape", of);
    if (mine !== asked.current) return;
    setLook(got.ok ? { state: "seen", of, shape: got.data, say: "" } : { ...NONE, state: "failed", say: <Shown text={got.say} /> });
  }
  async function keep() {
    const mine = asked.current;
    setLook({ ...look, state: "keeping" });
    const got = await act<Body>("/kb/assert/confirm", { ...look.of, ...more, confirmed: true });
    if (!got.ok || Number(got.data.stored) < 1) {
      setLook({ ...NONE, state: "failed", say: got.ok ? <>Nothing was kept. <Refused said={got.data} /></> : <Shown text={got.say} /> });
      return;
    }
    if (mine === asked.current) setBoxes(EMPTY);
    setLook({ ...NONE, state: "kept", say: shape?.row ? <>Kept, as something you stated: <Row of={shape.row} /></> : "Kept." });
    onKept?.();
  }

  return (
    <form class="fact" ref={(node) => { form.current = node; }} aria-label="A fact in three parts" onSubmit={(event) => { event.preventDefault(); if (whole(boxes) && !shape?.row) void see(boxes); }}>
      {children}
      <div class="fact-boxes">
        {BOXES.map(([name, words, example]) => (
          <label class="field"><span>{words}</span>
            <input type="text" name={name} value={boxes[name]} placeholder={example} autocomplete="off"
              onInput={(event) => fill({ ...boxes, [name]: event.currentTarget.value })} />
          </label>
        ))}
      </div>
      <div aria-live="polite" tabIndex={-1} ref={(node) => { answer.current = node; }}>
        {state === "asking" && <p class="meta">Asking the instance what it would keep…</p>}
        {shape?.row && <><p class="meta">This is what will be kept, as something you stated:</p><p class="words claims row"><Row of={shape.row} /></p></>}
        {shape?.refused && (
          <p class="failure">
            It would not be kept. This instance's rules refuse “{BOXES.find(([name]) => name === shape.refused?.field)?.[1] ?? "it"}”: <Given text={shape.refused.reason.replace(/_/g, " ")} />
          </p>
        )}
        {alone && (
          <p class="meta">
            It says two things, and one long fact is seldom found again. To state the first alone:{" "}
            <button type="button" class="link" onClick={() => { const now = { ...boxes, object: alone.object }; fill(now); void see(now); }}>
              <Row of={alone} />
            </button>
          </p>
        )}
        {look.say && <p class={state === "failed" ? "failure" : "said"}>{look.say}</p>}
      </div>
      <div class="acts">
        <button type="submit" class="primary" disabled={!whole(boxes) || state === "asking" || !!shape?.row}>See what will be kept</button>
        {shape?.row && <button type="button" class="primary" disabled={state === "keeping"} onClick={() => void keep()}>Keep it</button>}
      </div>
    </form>
  );
}
