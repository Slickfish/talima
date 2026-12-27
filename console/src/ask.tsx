// The page at "/" (UI-1): ask, read the answer, and open its trace. An answer is shown when the instance releases it:
// once its record is written, or as it arrives, by a setting this page cannot see and so does not speak of. No file can
// be attached: no path gives a model what is in one.
import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { type Body, failed, read } from "./api";
import { FactForm } from "./fact";
import { UNDECLARED, many } from "./format";
import { BringIn } from "./outside";
import { type AskedWith, type Proposal, ProposalCard } from "./proposals";
import type { Kept, Web } from "./record";
import { JudgeHere, type Reading } from "./review";
import { noAnswer, untold, usedOf, withheldSaid } from "./said";
import { type Found, Results, SearchCard } from "./search";
import { Given, Shown } from "./text";

const LEVELS = ["UNOFFICIAL", "OFFICIAL", "OFFICIAL: Sensitive", "PROTECTED", "SECRET", "TOP SECRET"];
type Turn = {
  key: number; asked: AskedWith; answer: string; state: "asking" | "answered" | "failed"; say: string;
  id: string; model: string; notes: ComponentChildren[]; contradicts: boolean; proposals: Array<Proposal & { key: number }>;
  kept: Kept | null; suggest: string[]; found: Found | null;
  reading?: Reading; begun?: number; shown?: number;             // the record read again after an act on it: the last begun, and the one shown
};

/** The frames of a turn's stream, in order: the name of each and what it carries. */
async function* frames(response: Response): AsyncGenerator<[string, Body | unknown[]]> {
  if (!response.body) return;
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let held = "";
  for (;;) {
    const { value, done } = await reader.read();
    held += decoder.decode(value, { stream: !done });
    const blocks = held.split(/\r?\n\r?\n/);
    held = blocks.pop() ?? "";
    for (const block of blocks) {
      const lines = block.split(/\r?\n/);
      const event = lines.find((line) => line.startsWith("event:"))?.slice(6).trim();
      const data = lines.filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n");
      if (event && data) yield [event, JSON.parse(data)];
    }
    if (done) return;
  }
}

function notesOf(done: Body): ComponentChildren[] {
  const unit = <Given text={String(done.work_unit_id ?? "")} />;
  return [
    done.answer_empty ? <>No stated answer came back: <Given text={String(done.answer_empty_reason ?? "no reason is given")} /></>
      : done.answer_chars === 0 ? "An empty answer came back." : "",
    done.unit_closed ? <>Work unit {unit} is closed.</> : "",
    done.unit_already_closed ? <>Work unit {unit} was closed already.</> : "",
    done.unit_closed_at_time_of_turn ? <>Work unit {unit} was closed when this was asked.</> : "",
    done.boundary_not_applied ? <>The work unit was not closed: <Shown text={String(done.boundary_not_applied)} /></> : "",
    ...(Array.isArray(done.flags) ? done.flags.map((flag) => <>Noted on the record: <Shown text={String(flag)} /></>) : []),
    done.lineage_id ? "" : "This answer has no record: none could be written.",
  ].filter(Boolean);
}

function restsOn(kept: Kept, found: boolean): string {
  const { injected: { length }, web_search: web } = kept;
  const used = usedOf(kept);
  const memory = length === 0 ? withheldSaid(kept) || `No source in memory was found for it.${untold(kept)}`
    : noAnswer(kept) ? `${many(length, "source")} from memory went with the question.`
    : `It was shown ${many(length, "source")} from memory${used === null ? "" : ` and uses the words of ${used}`}.`;
  return web ? `${memory} ${ofSearch(web, found)}` : memory;
}

/** What a web search made for the question came to (UI-B48): by its record, and by whether this page was sent any results. */
function ofSearch({ state, status, shown }: Web, found: boolean): string {
  if (state === "requested") return "A web search was asked for, and what became of it is not recorded.";
  if (state !== "completed") return "A web search was tried, and no search engine answered.";
  if (status !== null && !/^2/.test(status)) return `A web search was tried, and the search engine refused it (HTTP ${status}).`;
  return found || shown ? "A web search was made for it." : "A web search was made for it, and it brought no results.";
}

function RestsOn({ turn: { id, kept, answer, found } }: { turn: Turn }) {
  if (!id) return null;
  const came = kept ? !noAnswer(kept) : answer !== "";                    // only an answer shows that a model was given it
  return (
    <p class="meta rests">
      {kept && <>{restsOn(kept, found !== null)}{" "}</>}
      {kept && kept.marking_in_force !== UNDECLARED && <><span class="badge level"><Shown text={kept.marking_in_force} /></span>{" "}</>}
      <a href={`/trace?id=${encodeURIComponent(id)}`}>{came ? "See what the model was shown" : "See what was sent"}</a>
    </p>
  );
}

const record = (id: string) => read<Kept>(`/lineage/${encodeURIComponent(id)}`);

function Waiting({ turn }: { turn: Turn }) {
  if (turn.state !== "asking") return null;
  if (turn.answer) return <p class="meta">The answer is still arriving.</p>;
  return <p class="meta">{turn.model ? <>Waiting for <Given text={turn.model} /></> : "Asking…"}</p>;
}

export function Ask({ proxy }: { proxy: boolean }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [message, setMessage] = useState("");
  const [classification, setClassification] = useState("");
  const [unit, setUnit] = useState("");
  const [closing, setClosing] = useState(false);
  const [accountable, setAccountable] = useState("");
  const [scope, setScope] = useState("");
  const [searching, setSearching] = useState(false);
  const [earlier, setEarlier] = useState(0);
  const busy = turns.some((turn) => turn.state === "asking");
  const busyNow = useRef(false);                              // as it is, and not as the page that a press was made on
  busyNow.current = busy;
  const next = useRef(1);
  const readings = useRef(0);

  useEffect(() => {
    void read<{ turn_count: number }>("/state/summary").then((got) => { if (got.ok) setEarlier(got.data.turn_count); });
  }, []);
  useEffect(() => document.getElementById("latest")?.scrollIntoView({ block: "end" }), [turns]);

  const change = (key: number, now: (turn: Turn) => Partial<Turn>) =>
    setTurns((all) => all.map((turn) => (turn.key === key ? { ...turn, ...now(turn) } : turn)));

  /** A turn's record once more, after something was said of it. What stood there stays where it cannot be read. */
  const again = async (judged: Turn, claim?: number): Promise<void> => {
    const same = (turn: Turn) => turn.key === judged.key || (claim !== undefined && turn.kept?.injected.some((source) => source.belief_id === claim));
    await Promise.all(turns.filter((turn) => turn.id && same(turn)).map(readAgain));         // a claim is judged for every answer that used it
  };
  const readAgain = async ({ key, id }: Turn): Promise<void> => {
    const nth = ++readings.current;
    change(key, () => ({ reading: "reading", begun: nth }));
    const got = await record(id);
    change(key, (turn) => ({                                  // an earlier reading that ends later is neither shown nor spoken of
      ...(got.ok && nth > (turn.shown ?? 0) ? { kept: got.data, shown: nth } : {}), ...(turn.begun === nth ? { reading: got.ok ? "read" : "failed" } : {}),
    }));
  };

  async function send(text: string, asked: AskedWith, close: boolean, search = "") {
    const key = next.current++;
    busyNow.current = true;
    setTurns((all) => [...all, {
      key, asked, answer: "", state: "asking", say: "", id: "", model: "", notes: [], contradicts: false, proposals: [], kept: null, suggest: [], found: null,
    }]);
    const over = (say: string) => change(key, () => ({ state: "failed", say }));
    const body: Body = { message: text, classification: asked.classification, work_unit: asked.work_unit, scope: asked.scope };
    if (asked.accountable) body.accountable = asked.accountable;
    if (close) body.decision_boundary = "close";
    if (search) body.search = search;
    let finished = false;
    let answering = false;
    const stopped = "No finished answer came back. Traces shows whether the question was recorded; if the instance failed, its log says why.";
    try {
      const response = await fetch("/chat", {
        method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      if (!response.ok) {
        over(failed(response.status, (await response.json().catch(() => ({}))) as Body).say);
        return;
      }
      answering = true;
      for await (const [event, data] of frames(response)) {
        const said = data as Body;
        if (event === "token") change(key, (turn) => ({ answer: turn.answer + String(said.t ?? "") }));
        else if (event === "model_routed") change(key, () => ({ model: String(said.model ?? "") }));
        else if (event === "kb_pressure_alert") change(key, (turn) => ({ proposals: [...turn.proposals, { ...said, key: next.current++ }] }));
        else if (event === "rag_injected" && said.source === "web") change(key, () => ({ found: said as Found }));
        else if (event === "curiosity_surfaced") change(key, (turn) => ({ suggest: [...turn.suggest, String(said.question ?? "")].filter(Boolean) }));
        else if (event === "contradiction_found") change(key, () => ({ contradicts: true }));
        else if (event === "record_failed") {
          finished = true;
          over(`${said.answer_released ? "This answer has no record" : "The answer was withheld"}: its record could not be written (${said.reason}).`);
        } else if (event === "done") {
          finished = true;
          const id = String(said.lineage_id ?? "");
          // Where no stated answer came, the stream carried this instance's own word for that, and it is no answer to draw.
          change(key, (turn) => ({ state: "answered", id, notes: notesOf(said), answer: said.answer_empty ? "" : turn.answer }));
          if (id) void record(id).then((got) => {
            change(key, (turn) => (got.ok ? { kept: got.data } : { notes: [...turn.notes, <>Its record could not be read: <Shown text={got.say} /></>] }));
          });
        }
      }
      if (!finished) over(stopped);
    } catch {
      if (!finished) over(answering ? stopped : failed(0).say);
    }
  }

  /** Whether a turn was begun: none is while another is under way. */
  function submit(search = ""): boolean {
    const text = message.trim();
    if (!text || busyNow.current) return false;
    void send(text, { message: text, classification, work_unit: unit.trim(), accountable: proxy ? "" : accountable.trim(), scope }, closing, search);
    setMessage("");
    setClosing(false);
    setSearching(false);
    return true;
  }
  function askAgain(turn: Turn, search: string): boolean {
    if (busyNow.current) return false;
    void send(turn.asked.message, turn.asked, false, search);
    return true;
  }
  /** What goes with a fact that is kept from an answer's search: the level that its record is at, once that is read. */
  const goesWith = ({ kept, asked }: Turn): Body | null => kept && {
    classification: kept.marking_in_force === UNDECLARED ? "" : kept.marking_in_force, work_unit: asked.work_unit,
  };

  return (
    <main id="page" class="ask">
      <h1>Ask</h1>
      {earlier > 0 && (
        <p class="meta">
          This instance has completed {many(earlier, "turn")} since it started, and what was said in the latest of them can be part of what the
          model is shown.
        </p>
      )}
      <div class="turns">
        {turns.map((turn) => (
          <section class="turn" aria-label="Question and answer" key={turn.key} data-state={turn.state}>
            <div class="asked">
              <Shown text={turn.asked.message} />
              {turn.asked.classification && <span class="badge level">{turn.asked.classification}</span>}
            </div>
            <div class="answer">
              {turn.answer && <blockquote class="words" aria-label="The model's answer"><Shown text={turn.answer} /></blockquote>}
              <div aria-live="polite">
                <Waiting turn={turn} />
                {turn.state === "failed" && turn.say && <p class="failure" role="alert"><Shown text={turn.say} /></p>}
                {turn.contradicts && <p class="meta">A claim read out of it opposes another claim, in it or in the answer before it.</p>}
                {turn.notes.map((note) => <p class="meta">{note}</p>)}
              </div>
              <RestsOn turn={turn} />
              {turn.found && <Results found={turn.found} more={goesWith(turn)} />}
              {turn.kept && <JudgeHere kept={turn.kept} done={(claim) => again(turn, claim)} reading={turn.reading ?? ""} />}
              {turn.suggest.length > 0 && (
                <details class="meta">
                  <summary>{many(turn.suggest.length, "question")} this instance suggests</summary>
                  <ul>{turn.suggest.map((question) => (
                    <li><button type="button" class="link" onClick={() => setMessage(question)}><Shown text={question} /></button></li>
                  ))}</ul>
                </details>
              )}
              {turn.proposals.map((proposal) => (
                <ProposalCard key={proposal.key} proposal={proposal} asked={turn.asked} level={turn.kept?.marking_in_force ?? null}
                  gone={() => change(turn.key, (now) => ({ proposals: now.proposals.filter((p) => p.key !== proposal.key) }))}
                  busy={busy} again={(search) => askAgain(turn, search)} />
              ))}
            </div>
          </section>
        ))}
        <div id="latest" />
      </div>
      <details class="state-a-fact">
        <summary>State a fact</summary>
        <FactForm more={{ classification, work_unit: unit.trim() }}>
          <p class="meta">
            One fact, in three parts. It is kept as something you stated, which counts for more than anything read out of an
            answer. The classification and the work unit below go with it, where they are filled in.
          </p>
        </FactForm>
      </details>
      <details class="bring-in-facts">
        <summary>Bring in facts</summary>
        <BringIn level={classification} more={{ classification, work_unit: unit.trim() }} />
        <p class="meta">
          ConceptNet is not offered here: whether its public service still answers could not be established.
        </p>
      </details>
      {searching && message.trim() && (
        <SearchCard start={message.trim()} level={classification} busy={busy} send={submit} close={() => setSearching(false)} />
      )}
      <form class="composer" onSubmit={(event) => { event.preventDefault(); submit(); }}>
        <textarea name="message" aria-label="Your question" placeholder="Ask a question, or state something it should know" rows={3}
          value={message} onInput={(event) => setMessage(event.currentTarget.value)}
          onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); submit(); } }} />
        <div class="composer-row">
          <label class="field"><span>Classification</span>
            <select name="classification" value={classification} onChange={(event) => setClassification(event.currentTarget.value)}>
              <option value="">Not declared</option>
              {LEVELS.map((level) => <option value={level}>{level}</option>)}
            </select>
          </label>
          <label class="field"><span>Work unit</span><input type="text" name="work_unit" value={unit} onInput={(event) => setUnit(event.currentTarget.value)} /></label>
          {!proxy && <label class="field"><span>Accountable</span><input type="text" name="accountable" value={accountable} onInput={(event) => setAccountable(event.currentTarget.value)} /></label>}
          <label class="field"><span>Scope</span><input type="text" name="scope" value={scope} onInput={(event) => setScope(event.currentTarget.value)} /></label>
          <button type="button" disabled={busy || !message.trim() || searching} onClick={() => setSearching(true)}>Search the web</button>
          <button type="submit" class="primary" disabled={busy || !message.trim()}>Ask</button>
        </div>
        {unit.trim() && (
          <label class="tick"><input type="checkbox" name="close" checked={closing} onChange={() => setClosing(!closing)} /><span>Close the work unit with this question</span></label>
        )}
      </form>
    </main>
  );
}
