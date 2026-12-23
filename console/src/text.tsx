// Text from outside the page: from a person, a model, a harness or the instance's own store. A character that shows
// nothing, or that changes the direction of what follows, is drawn as its code point: planted text uses them to read one
// way to a person and another to a model. Nothing here is ever markup, and each such text stands in a box of its own
// (`.outside`), so it can neither turn the page's words beside it nor paint over them. Whatever is not drawn is counted
// beside it, so no text is ever cut without a word.
import { useMemo, useState } from "preact/hooks";
import { many } from "./format";

/** A run of one character that shows nothing; a line break and a tab are ordinary. */
const UNSEEN =
  /(?![\n\t])([\p{Cc}\p{Cf}\p{Cs}\p{Co}\p{Cn}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}\u2800])\1*/gu;
/** Of one text: how many such runs are drawn in a mark of their own (the rest are written as codes, in the text), and
 *  how many characters are drawn before a person asks for all of it. A browser can take the square of a text's length
 *  to lay it out (one word with no end, or two directions in turn), so a text can be made to be impossible to open. */
const MARKS_MAX = 200;
export const DRAWN_MAX = 50_000;
const GIVEN_MAX = 300;

const NAMES: Record<number, string> = {
  0x00: "null", 0x08: "backspace", 0x0d: "carriage return", 0x1b: "escape", 0x7f: "delete", 0xad: "soft hyphen",
  0x34f: "combining grapheme joiner", 0x61c: "Arabic letter mark", 0x180e: "Mongolian vowel separator",
  0x200b: "zero-width space", 0x200c: "zero-width non-joiner", 0x200d: "zero-width joiner",
  0x200e: "left-to-right mark", 0x200f: "right-to-left mark", 0x2028: "line separator", 0x2029: "paragraph separator",
  0x202a: "left-to-right embedding", 0x202b: "right-to-left embedding", 0x202c: "pop directional formatting",
  0x202d: "left-to-right override", 0x202e: "right-to-left override", 0x2060: "word joiner",
  0x2066: "left-to-right isolate", 0x2067: "right-to-left isolate", 0x2068: "first strong isolate",
  0x2069: "pop directional isolate", 0x2800: "blank braille pattern", 0xfe0f: "variation selector 16",
  0xfeff: "byte order mark",
};

type Unseen = { code: string; name: string; times: number };

function named(run: string, one: string): Unseen {
  const point = one.codePointAt(0) ?? 0;
  const spells = point > 0xe001f && point < 0xe007f ? `tag character, which spells "${String.fromCodePoint(point - 0xe0000)}"` : "";
  return {
    code: `U+${point.toString(16).toUpperCase().padStart(4, "0")}`,
    name: spells || NAMES[point] || "a character that shows nothing",
    times: run.length / one.length,
  };
}

const written = ({ code, times }: Unseen): string => (times > 1 ? `${code} ×${times.toLocaleString("en")}` : code);

const HIGH = /[\uD800-\uDBFF]/;

/** How many characters a text has, an emoji being one. */
export function lengthOf(text: string): number {
  let pairs = 0;
  for (let at = 0; at < text.length - 1; at += 1) if (HIGH.test(text[at]) && /[\uDC00-\uDFFF]/.test(text[at + 1])) pairs += 1;
  return text.length - pairs;
}

/** `runs` is the text in order: each run of ordinary characters whole, each run of an unseen one by itself. `rest`
 *  counts what is not drawn. */
type Reading = { runs: Array<string | Unseen>; kinds: Map<string, string>; unseen: number; rest: number; crowded: boolean };

export function reading(text: string, max: number = DRAWN_MAX): Reading {
  const out: Reading = { runs: [], kinds: new Map(), unseen: 0, rest: 0, crowded: false };
  let at = 0;
  let drawn = 0;
  let marks = 0;
  let ordinary: string[] = [];
  const flush = () => {
    const run = ordinary.join("");
    if (run) out.runs.push(run);
    ordinary = [];
  };
  const upTo = (next: number): boolean => {
    let end = Math.min(next, at + Math.max(0, max - drawn));
    if (end < next && end > at && HIGH.test(text[end - 1])) end -= 1;                              // never half of a pair
    ordinary.push(text.slice(at, end));
    drawn += end - at;
    at = end;
    return end === next;
  };
  for (const found of text.matchAll(UNSEEN)) {
    if (!upTo(found.index ?? 0) || drawn >= max) break;
    const mark = named(found[0], found[1]);
    at += found[0].length;
    out.unseen += mark.times;
    out.kinds.set(mark.code, mark.name);
    marks += 1;
    if (marks > MARKS_MAX) out.crowded = true;
    else flush();
    if (out.crowded) ordinary.push(`‹${written(mark)}›`);
    else out.runs.push(mark);
    drawn += written(mark).length + 2;
  }
  upTo(text.length);
  flush();
  out.rest = lengthOf(text.slice(at));
  return out;
}

/** The same where a box cannot be drawn (an option of a list): each unseen character written as its code. */
export const plainly = (text: string): string => text.replace(UNSEEN, (run, one: string) => `‹${written(named(run, one))}›`);

function Drawn({ of }: { of: Reading }) {
  return (
    <>
      {of.runs.map((run) =>
        typeof run === "string" ? run : <span class="unseen" title={run.name} data-code={run.code}>{written(run)}</span>,
      )}
    </>
  );
}

/** Words from outside: a question, a source, an answer, a refusal. No stop of the page's ever follows such a box, or a
 *  code: a browser may break the line there, and the stop would begin the next one. They end what they stand in. */
export function Shown({ text, max }: { text: string; max?: number }) {
  const of = useMemo(() => reading(text, max), [text, max]);
  return (
    <>
      <span class="outside"><Drawn of={of} /></span>
      {of.rest > 0 && <span class="cut"> …and {many(of.rest, "more character")}</span>}
    </>
  );
}

/** A name or a label someone gave (a model's, a work unit's, a person's), told apart from the page's own words. */
export function Given({ text }: { text: string }) {
  const of = useMemo(() => reading(text, GIVEN_MAX), [text]);
  return (
    <>
      <span class="outside given"><Drawn of={of} /></span>
      {of.rest > 0 && <span class="cut"> …and {many(of.rest, "more character")}</span>}
    </>
  );
}

/** A block of text kept as it is, with what it holds that a screen would not show said above it. */
export function Exactly({ text, label }: { text: string; label: string }) {
  const [max, setMax] = useState(DRAWN_MAX);
  const of = useMemo(() => reading(text, max), [text, max]);
  const kinds = [...of.kinds].map(([code, name]) => `${code} (${name})`);
  return (
    <>
      {of.unseen > 0 && (
        <p class="warn" role="note">
          {of.unseen === 1 ? "One character here shows" : `${many(of.unseen, "character")} here show`} nothing on a
          screen or turn{of.unseen === 1 ? "s" : ""} the direction of the text. Each is drawn as its code:{" "}
          {kinds.slice(0, 6).join(", ")}{kinds.length > 6 ? `, and ${many(kinds.length - 6, "other kind")}` : ""}.
          {of.crowded && ` After the first ${MARKS_MAX}, the codes stand in the text itself, as ‹U+200B›.`}
        </p>
      )}
      {of.rest > 0 && (
        <p class="warn" role="note">
          This text is long, and is drawn without its last {many(of.rest, "character")}.{" "}
          <button type="button" class="link" onClick={() => setMax(Infinity)}>Draw all of it</button>
        </p>
      )}
      <pre class="exact" tabIndex={0} aria-label={label}>
        <Drawn of={of} />
      </pre>
    </>
  );
}
