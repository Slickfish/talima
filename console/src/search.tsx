// A web search that a person asks for (CM-6). The words that will leave this instance are on the screen, can be changed, and go
// nowhere until they are confirmed; one confirmation is one search. What it found is listed under the answer. A result is never
// kept itself: a person can keep a fact of their own from its page, with the page's address.
import { useEffect, useState } from "preact/hooks";
import { type Body, act } from "./api";
import { FactForm } from "./fact";
import { UNDECLARED, many } from "./format";
import { Given, Shown } from "./text";

type Result = { title: string; url: string; snippet: string };
export type Found = { results: Result[]; searched_for?: string; gateway?: { withheld_results: Array<{ rank: number; rules: string[] }> } };
type Engine = { state: string; address: string | null };

export const SETUP = "/search-setup";
/** Set up at an address that does not say it is on this computer or its network: it is asked nothing before a search is confirmed. */
const ELSEWHERE = "elsewhere";
export const isSetUp = (engine: Engine | null): boolean => engine?.state === "ready" || engine?.state === ELSEWHERE;
export const NOT_LOOKED = "NEXUS cannot tell from this address that it is on this computer or its network, so it asks it nothing before you confirm a search.";
/** Said where a search cannot be made here, by what was found at the engine's address. */
export const NO_ENGINE: Record<string, string> = {
  unreachable: "No search engine is set up",
  no_answer: "No answer came from the search engine's address",
  refused_json: "The search engine here does not give NEXUS its results",
  failed: "The search engine here answers with an error",
  not_understood: "What answers here is not a search engine NEXUS knows",
};
/** Why a search that was made brought nothing. */
export const NOTHING_CAME: Record<string, string> = {
  unreachable: "No search engine took the request, so the words went nowhere.",
  no_answer: "The words were sent, and no answer came from the search engine.",
  refused_json: "The search engine refused: it does not give its results in the form NEXUS asks for.",
  engines_did_not_answer: "The search engine answered, and none of the public ones it asks did.",
  no_results: "The search engine found nothing for these words.",
  failed: "The search engine answered with an error.",
  not_understood: "What answered is not in a form NEXUS can read.",
};

/** Why the reference gateway keeps a result from the model, by its rule. */
const KEPT_FROM_IT: Record<string, string> = {
  imperative_shape: "it reads as an order", markup: "it holds markup", runtime_grammar: "it imitates this instance's own lines",
};

export const mayLeave = (level: string): boolean => level === "" || level === UNDECLARED || level === "UNOFFICIAL";

/** Whether a search engine is set up here, asked when a person opens something that needs one. No word goes with it. */
export function useEngine(): { engine: Engine | null; say: string; look: () => void } {
  const [engine, setEngine] = useState<Engine | null>(null);
  const [say, setSay] = useState("");
  const look = () => {
    setEngine(null);
    setSay("");
    void act<Engine>("/search/engine", {}).then((got) => (got.ok ? setEngine(got.data) : setSay(got.say)));
  };
  useEffect(look, []);
  return { engine, say, look };
}

/** The words, to be changed and confirmed. They are what the question holds until the person changes them here. `send` is called
 *  once they are confirmed, and says whether a turn took them: the leave is for that turn alone, and is taken back where none did. */
export function WordsToSend({ start, act: button, address, unasked = false, busy, send }: {
  start: string; act: string; address?: string | null; unasked?: boolean; busy: boolean; send: (words: string) => boolean;
}) {
  const [changed, setChanged] = useState<string | null>(null);
  const [now, setNow] = useState<{ state: "offered" | "sending" | "failed"; say: string }>({ state: "offered", say: "" });
  const words = changed ?? start, asked = words.trim(), leave = { query: asked, with_search: true };
  async function confirm() {
    setNow({ state: "sending", say: "" });
    const got = await act<Body>("/search/confirm", { ...leave, confirmed: true });
    if (!got.ok) return setNow({ state: "failed", say: got.say });
    if (send(asked)) return setNow({ state: "offered", say: "" });
    await act<Body>("/search/confirm", { ...leave, confirmed: false });
    setNow({ state: "failed", say: "Another answer was begun before this one, so nothing was sent." });
  }
  return (
    <form class="words-to-send" onSubmit={(event) => { event.preventDefault(); if (asked && !busy && now.state !== "sending") void confirm(); }}>
      <label class="field"><span>The words that will be sent</span>
        <input type="text" name="words" maxLength={400} value={words} autocomplete="off" onInput={(event) => setChanged(event.currentTarget.value)} />
      </label>
      <p class="meta">
        These words leave this instance for the search engine set up for it, which asks public ones for them. Nothing else of the
        question goes, and nothing goes before you press the button. One press is one search.
      </p>
      {address && <p class="meta">That engine is at <Shown text={address} /></p>}
      {unasked && <p class="meta">{NOT_LOOKED}</p>}
      {now.say && <p class="failure" role="alert"><Shown text={now.say} /></p>}
      {busy && <p class="meta">An answer is still being written. These can be sent once it is done.</p>}
      <button type="submit" class="primary" disabled={!asked || busy || now.state === "sending"}>{button}</button>
    </form>
  );
}

/** Opened beside Ask: a search for the question that is written there, whenever the person wants one. */
export function SearchCard({ start, level, ...rest }: Card & { level: string }) {
  if (!mayLeave(level)) {
    return (
      <section class="proposal" aria-label="Search the web">
        <h3>Search the web</h3>
        <p class="meta">It would send words outside this instance, so this page does not offer it for a question at <Shown text={level} /></p>
        <div class="acts"><button type="button" class="quiet" onClick={rest.close}>Close</button></div>
      </section>
    );
  }
  return <OpenCard start={start} {...rest} />;
}

type Card = { start: string; busy: boolean; send: (words: string) => boolean; close: () => void };

function OpenCard({ start, busy, send, close }: Card) {
  const { engine, say, look } = useEngine();
  const ready = isSetUp(engine);
  const title = engine && !ready ? NO_ENGINE[engine.state] ?? NO_ENGINE.failed : "Search the web, then answer";
  return (
    <section class="proposal" aria-label="Search the web">
      <h3 aria-live="polite">{title}</h3>
      {!engine && !say && <p class="meta">Looking for the search engine…</p>}
      {say && <p class="failure" role="alert"><Shown text={say} /></p>}
      {engine && ready && <WordsToSend start={start} act="Send these words, then ask" address={engine.address} unasked={engine.state === ELSEWHERE} busy={busy} send={send} />}
      {engine && !ready && (
        <>
          <p>Your words were not sent. <a href={SETUP}>How to set one up</a></p>
          {engine.address && <p class="meta">This instance looks for one at <Shown text={engine.address} /></p>}
        </>
      )}
      <div class="acts">
        {engine && !ready && <button type="button" onClick={look}>Look again</button>}
        <button type="button" class="quiet" onClick={close}>Close</button>
      </div>
    </section>
  );
}

const PAGE = /^https?:\/\//i;
const siteOf = (address: string): string => { try { return new URL(address).hostname; } catch { return ""; } };

function One({ result, more }: { result: Result; more: Body | null }) {
  const [keeping, setKeeping] = useState(false);
  const { title, url, snippet } = result;
  return (
    <li>
      {PAGE.test(url) ? <a href={url} target="_blank" rel="noopener noreferrer"><Shown text={title} /></a> : <Shown text={title} />}
      {" "}<span class="meta"><Shown text={siteOf(url)} /></span>
      {snippet && <blockquote class="words"><Shown text={snippet} /></blockquote>}
      {PAGE.test(url) && more && !keeping && <p><button type="button" class="link" onClick={() => setKeeping(true)}>Keep a fact from this</button></p>}
      {keeping && (
        <FactForm more={{ ...more, page: { address: url, name: title } }}>
          <p class="meta">
            Write the fact in your own words. It is kept as something you stated, with this page's address: <Shown text={url} />
          </p>
          {more?.classification && <p class="meta">As this answer's record is, it would be marked <Shown text={String(more.classification)} /></p>}
        </FactForm>
      )}
    </li>
  );
}

/** What a turn's search found: what the model was given of it, and how much was kept from it. `more` goes with a fact that is
 *  kept from it, and is there once the answer's record is read, which says the level that the fact is marked with. */
export function Results({ found, more }: { found: Found; more: Body | null }) {
  const { results, searched_for: words, gateway } = found;
  const withheld = gateway?.withheld_results ?? [];
  return (
    <details class="found" open={results.length > 0}>
      <summary>What the web search found{words && <> for <Given text={words} /></>}</summary>
      <p class="meta">
        {results.length === 0 ? "The model was given none of it." : `The model was given ${many(results.length, "result")}, a line or two of each.`}
        {withheld.length > 0 && (
          ` The reference gateway kept ${many(withheld.length, "result")} from it: ${withheld.map(({ rank, rules }) =>
            `number ${rank}, because ${rules.map((rule) => KEPT_FROM_IT[rule] ?? "another rule says so").join(" and ")}`).join("; ")}.`
        )}
      </p>
      <ol class="results">{results.map((result) => <One result={result} more={more} />)}</ol>
    </details>
  );
}
