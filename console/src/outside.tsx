// Facts from Wikidata (CM-6): a word is looked up, a person picks which of its meanings they mean, sees each statement as the row
// it would be, and ticks what is kept. Nothing is ticked for them. Two confirmations at the least: what leaves this instance,
// and what is stored. What is on the screen is what the instance itself was sent; the page hands it back by number.
import { useState } from "preact/hooks";
import { type Body, type Got, act } from "./api";
import { Row } from "./fact";
import { brief, many } from "./format";
import { mayLeave } from "./search";
import { Given, Shown } from "./text";

type Match = { id: string; label: string; description: string };
type Statement = {
  n: number; subject: string; relation: string; object: string;
  refused: { field: string; reason: string } | null; held: { at: number | null; archived: boolean } | null;
};
type Looked = { look: string; word: string; matches: Match[]; failed: string | null; item?: Match; name?: string; statements?: Statement[] };
type Kept = { stored: number; refusals: Array<{ subject: string; relation: string; object: string; reason: string }> };

/** Neither what the rules refuse, nor what is here and archived: kept again it would stay archived, and be given to no question. */
const mayKeep = ({ refused, held }: Statement): boolean => !refused && !held?.archived;

export function BringIn({ level, more }: { level: string; more: Body }) {
  const [word, setWord] = useState("");
  const [looked, setLooked] = useState<Looked | null>(null);
  const [name, setName] = useState("");
  const [ticked, setTicked] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState("");
  const [say, setSay] = useState<{ bad: boolean; words: string } | null>(null);
  const item = looked?.item;
  const rows = looked?.statements ?? [];

  async function ask<T>(doing: string, path: string, body: Body, quiet = false): Promise<Got<T>> {
    setBusy(doing);
    if (!quiet) setSay(null);
    const got = await act<T>(path, { ...body, confirmed: true });
    setBusy("");
    if (!got.ok) setSay({ bad: true, words: got.say });
    return got;
  }
  async function find() {
    setLooked(null);
    setTicked(new Set());
    const got = await ask<Looked>("Asking Wikidata…", "/kb/outside/find", { word: word.trim() });
    if (got.ok) setLooked(got.data);
  }
  async function pick(match: string, as = "", quiet = false) {
    const got = await ask<Looked>(as ? "Changing the name…" : "Asking Wikidata what it says…", "/kb/outside/statements", { look: looked?.look, item: match, name: as }, quiet);
    if (!got.ok) return;
    setLooked(got.data);
    setName(got.data.name ?? "");
    setTicked((was) => new Set([...was].filter((n) => got.data.statements?.some((s) => s.n === n && mayKeep(s)))));
  }
  async function keep() {
    const got = await ask<Kept>("Keeping them…", "/kb/outside/keep", { ...more, look: looked?.look, name, keep: [...ticked] });
    if (!got.ok) return;
    const { stored, refusals } = got.data;
    const gone = refusals.filter((one) => one.reason === "archived").length, refused = refusals.length - gone;
    setSay({ bad: stored === 0, words: `Kept ${many(stored, "fact")} from Wikidata.${refused ? ` The rules refused ${many(refused, "other")}.` : ""}`
      + (gone === 0 ? "" : gone === 1 ? " 1 was not kept: held already and archived, it would stay so, and no question is given it."
        : ` ${gone} were not kept: held already and archived, they would stay so, and no question is given them.`) });
    setTicked(new Set());
    void pick(item?.id ?? "", name, true);                       // the rows again, which say now what is held
  }
  const tick = (n: number) => setTicked((was) => new Set(was.has(n) ? [...was].filter((m) => m !== n) : [...was, n]));

  if (!mayLeave(level)) {
    return <p class="meta">It would send words outside this instance, so this page does not offer it at <Shown text={level} /></p>;
  }
  return (
    <div class="bring-in">
      <form onSubmit={(event) => { event.preventDefault(); if (word.trim() && !busy) void find(); }}>
        <label class="field"><span>What about</span>
          <input type="text" name="subject" maxLength={100} value={word} placeholder="mercury" autocomplete="off" onInput={(event) => setWord(event.currentTarget.value)} />
        </label>
        <button type="submit" class="primary" disabled={!word.trim() || busy !== ""}>Look it up in Wikidata</button>
        <p class="meta">The word leaves this instance, to wikidata.org, when you press the button. Nothing is kept yet.</p>
      </form>
      <div aria-live="polite">
        {busy && <p class="meta">{busy}</p>}
        {looked?.failed && <p class="failure">Wikidata gave no answer: <Given text={looked.failed} /></p>}
        {looked && !looked.failed && looked.matches.length === 0 && <p class="meta">Wikidata knows nothing by that word.</p>}
        {say && <p class={say.bad ? "failure" : "said good"}><Shown text={say.words} /></p>}
      </div>
      {looked && looked.matches.length > 0 && !item && (
        <section aria-label="Which one">
          <h3>Which one do you mean?</h3>
          <ul class="matches">
            {looked.matches.map((match) => (
              <li>
                <button type="button" class="link" disabled={busy !== ""} onClick={() => void pick(match.id)}><Shown text={match.label} /></button>{" "}
                <span class="meta"><Shown text={match.description || "no description"} /> ({match.id})</span>
              </li>
            ))}
          </ul>
          <p class="meta">The number of the one you pick is sent to Wikidata, to ask what it says of it.</p>
        </section>
      )}
      {looked && item && !looked.failed && (
        <section aria-label="What to keep">
          <h3>What Wikidata says of <Shown text={item.label} /></h3>
          <p class="meta">{item.id} <Shown text={item.description || "no description"} /></p>
          {rows.length === 0 ? <p class="meta">Nothing that has a name in English.</p> : (
            <>
              <form class="call-it" onSubmit={(event) => { event.preventDefault(); if (name.trim()) void pick(item.id, name.trim()); }}>
                <label class="field"><span>What to call it here</span>
                  <input type="text" name="name" maxLength={120} value={name} autocomplete="off" onInput={(event) => setName(event.currentTarget.value)} />
                </label>
                <button type="submit" disabled={!name.trim() || name.trim() === looked.name || busy !== ""}>Use this name</button>
              </form>
              <ul class="statements">
                {rows.map((s) => (
                  <li>
                    <label class="tick">
                      <input type="checkbox" checked={ticked.has(s.n)} disabled={!mayKeep(s)} onChange={() => tick(s.n)} />
                      <span><Row of={s} /></span>
                    </label>
                    {s.refused && <span class="meta bad">This instance's rules refuse it: <Given text={s.refused.reason.replace(/_/g, " ")} /></span>}
                    {s.held && (s.held.archived ? <span class="meta bad">Held already, and archived. Kept again it would stay so, and no question is given it.</span>
                      : <span class="meta">Held already{s.held.at !== null && `, last brought in ${brief(s.held.at)}`}. Kept again, it starts afresh and fades from then.</span>)}
                  </li>
                ))}
              </ul>
              <button type="button" class="primary" disabled={ticked.size === 0 || busy !== "" || name.trim() !== looked.name} onClick={() => void keep()}>
                Keep {ticked.size === 0 ? "what is ticked" : many(ticked.size, "fact")}
              </button>
              <p class="meta">
                What is not ticked is not kept. What is kept is told apart from what you stated, and fades within about five months unless it is
                brought in again. Once learning is switched on, use keeps it too.
              </p>
            </>
          )}
        </section>
      )}
    </div>
  );
}
