// The list of records on the Trace page (UI-1): searched, narrowed and read further back. One request reads a bounded
// part of the record at one level and says how far it got, so "nothing matched" is never said of what was not read.
import { useEffect, useRef, useState } from "preact/hooks";
import { type Failed, levelsOf, read } from "./api";
import { DOORS, REVIEWED, UNDECLARED, brief, instant, many, when } from "./format";
import { Questions } from "./queue";
import { Door } from "./said";
import { Given, Shown, plainly } from "./text";

export type Flag = { flag: string; n: number; of: number; since?: number; belief_ids?: number[]; by_rule?: Record<string, number>; at_least?: boolean };
/** `about`: what the latest of them judged, the answer alone or each claim it used too (CM-4). */
export type Review = { state: "none" | "right" | "wrong" | "not_sure"; n: number; at: number | null; about: string | null };
type Row = {
  lineage_id: string; ts: number; question: string | null; question_chars: number | null; question_missing: string | null;
  model_id: string; record_scope: string; scope: string | null; work_unit_id: string | null; sealed: boolean;
  sources: number; cited: number | null; web_search: { shown: boolean | null } | null; disposed: boolean; flags: Flag[]; review: Review;
  answer_readable?: boolean;                                   // said of the answers that wait for a review
};
type Listed = {
  records: Row[]; read: number; read_back_to: number | null; next: string | null; classification: string; other_levels: string[];
};

/** What a person asked the list for, as it is kept in the page's address. */
export type Asked = {
  q: string; flag: string; review: string; record_scope: string; scope: string; work_unit: string; model: string;
  since: string; until: string; classification: string;
};
export const NOTHING_ASKED: Asked = {
  q: "", flag: "", review: "", record_scope: "", scope: "", work_unit: "", model: "", since: "", until: "", classification: "",
};
const FURTHER: Array<keyof Asked> = ["record_scope", "scope", "work_unit", "model", "since", "until"];

const FLAG_CHIPS: Array<[string, string]> = [
  ["superseded_source", "Superseded source"],
  ["self_sourced", "Only its own earlier turns"],
  ["prominence_zero", "Prominence 0.00"],
  ["all_left_out", "Memory left out"],
  ["gateway_withheld", "Search result withheld"],
];
/** The answers that wait for a review that would count for a claim (UF-1): the one list read from the oldest on. */
export const AWAITING = "awaiting";
const REVIEW_CHIPS: Array<[string, string]> = [[AWAITING, "To review, oldest first"], ["none", "Not reviewed"], ["wrong", "Reviewed wrong"]];

/** Why a record has no question to show, in a few words; the record's own page says it in full. */
export const NO_QUESTION: Record<string, string> = {
  hash_only: "An MCP client's question is not kept, only its hash",
  not_verified: "The kept request does not match the record's hash",
  no_question: "The request holds no words sent as a user's",
  name_given_twice: "The request gives a name twice, so what it asks depends on who reads it",
  keep_off: "No request was kept: keeping was off",
  refused_at_write: "No request was kept: it did not match its hash",
  disposed: "The record was disposed of",
  no_request_hash: "No request was kept: the record predates it",
  before_capture: "No request was kept: the record predates it",
  removed: "The kept request is no longer there",
};

/** What stands out, in a few words: the page's own for a flag it knows, and the instance's name for any other. */
export function FlagWords({ flag }: { flag: Flag }) {
  switch (flag.flag) {
    case "superseded_source":
      return <>{flag.since ? `${many(flag.since, "source")} superseded since` : `${many(flag.n, "source")} already superseded`}</>;
    case "self_sourced":
      return <>Every source from memory is from its own earlier turns</>;
    case "prominence_zero":
      return <>{many(flag.n, "source")} at prominence 0.00</>;
    case "all_left_out":
      return <>{flag.at_least ? "At least " : ""}{many(flag.n, "match", "matches")} in memory left out</>;
    case "gateway_withheld":
      return <>{many(flag.n, "search result")} withheld</>;
    default:
      return <Given text={flag.flag} />;
  }
}

function sourcesOf({ sources, cited, web_search }: Row): string {
  const used = cited === null ? "use not recorded" : `${cited} used`;
  const web = web_search ? web_search.shown === false ? "a web search that gave it nothing" : "a web search" : "";
  return [sources === 0 ? "No source from memory" : `${many(sources, "source")}, ${used}`, web].filter(Boolean).join("; ");
}

function Card({ row, open, pick }: { row: Row; open: boolean; pick: (id: string) => void }) {
  return (
    <li>
      <a
        class="card" href={`/trace?id=${encodeURIComponent(row.lineage_id)}`} aria-current={open ? "true" : undefined}
        onClick={(event) => {
          if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          pick(row.lineage_id);
        }}
      >
        <span class={row.question === null ? "card-question none" : "card-question"}>
          {row.question === null ? NO_QUESTION[row.question_missing ?? ""] ?? "No question is kept" : <Shown text={row.question} />}
        </span>
        <span class="meta">
          {brief(row.ts)}{!row.disposed && <> · <Door of={row.record_scope} /></>} · <span class="mono"><Shown text={row.lineage_id.slice(0, 8)} /></span>
        </span>
        <span class="meta">{sourcesOf(row)}</span>
        {row.answer_readable !== undefined && <span class="meta">{row.answer_readable ? "Its answer can be read" : "Its answer cannot be shown"}</span>}
        {row.flags.map((flag) => <span class="flag"><FlagWords flag={flag} /></span>)}
        {row.review.state !== "none" && (
          <span class={row.review.state === "wrong" ? "reviewed wrong" : "reviewed"}>Reviewed: {REVIEWED[row.review.state] ?? <Given text={row.review.state} />}</span>
        )}
      </a>
    </li>
  );
}

function Chips({ name, chips, value, choose }: {
  name: string; chips: Array<[string, string]>; value: string; choose: (value: string) => void;
}) {
  return (
    <div class="chips" role="group" aria-label={name}>
      {chips.map(([key, words]) => (
        <button type="button" class="chip" aria-pressed={value === key} onClick={() => choose(value === key ? "" : key)}>
          {words}
        </button>
      ))}
    </div>
  );
}

function Field({ label, name, value, change, type = "text" }: {
  label: string; name: string; value: string; change: (value: string) => void; type?: "text" | "datetime-local";
}) {
  return (
    <label class="field">
      <span>{label}</span>
      {type === "text"
        ? <input type="text" name={name} value={value} onChange={(event) => change(event.currentTarget.value)} />
        : <input type="datetime-local" step={1} name={name} value={value} onChange={(event) => change(event.currentTarget.value)} />}
    </label>
  );
}

const atLevel = (level: string): string => (level === UNDECLARED ? "whose classification is not declared" : `at ${level}`);

/** What an empty list says: which level it is of, how far it was read, and that no other level was looked at. */
function nothing(last: Listed, readSoFar: number, narrowed: boolean, waiting: boolean): string {
  const others = last.other_levels.length > 0;
  const these = others ? ` ${atLevel(last.classification)}` : "";
  const elsewhere = others ? ` Records at other levels were not searched (${last.other_levels.join(", ")}).` : "";
  if (waiting) {
    const upTo = last.next && last.read_back_to !== null ? ` in the oldest ${many(readSoFar, "record")}, up to ${when(last.read_back_to)}` : "";
    return narrowed ? `Nothing matched among the answers${these} that wait for a review${upTo}.${elsewhere}`
      : `No answer${these} waits for a review that would count${upTo}.${elsewhere}`;
  }
  if (last.next && last.read_back_to !== null) {
    return `Nothing matched in the newest ${many(readSoFar, "record")}${these}, back to ${when(last.read_back_to)}.${elsewhere}`;
  }
  if (narrowed) return others ? `Nothing matched in any record${these}.${elsewhere}` : "Nothing matched, in the whole record.";
  if (others) return `This instance holds no record${these}. It holds records at other levels (${last.other_levels.join(", ")}).`;
  return "No record yet. Ask a question, and its record appears here.";
}

export function Records({ asked, ask, open, beside, pick, shown, seen }: {
  asked: Asked; ask: (asked: Asked) => void; open: string; beside: string; pick: (id: string) => void;
  shown: (first: string, listed: string) => void; seen: number;
}) {
  const [rows, setRows] = useState<Row[]>([]);
  const [last, setLast] = useState<Listed | null>(null);
  const [read_, setRead] = useState(0);
  const [failure, setFailure] = useState<Failed | null>(null);
  const [busy, setBusy] = useState(true);
  const [typed, setTyped] = useState(asked.q);
  const searched = useRef(asked.q);                          // the words this box last asked for
  const [levels, setLevels] = useState<string[]>([]);
  const turn = useRef(0);
  const waiting = asked.review === AWAITING;
  const wanted = asked.classification || beside;             // `beside` is the level of the record opened, "" with none

  async function load(cursor?: string) {
    const mine = ++turn.current;
    setBusy(true);
    const got = await read<Listed>("/lineage/search", {
      ...asked, classification: wanted, since: instant(asked.since), until: instant(asked.until), cursor, order: waiting ? "oldest" : "",
    });
    if (mine !== turn.current) return;                      // a later question was asked while this one was read
    setBusy(false);
    if (!got.ok) {
      setFailure(got);
      if (levelsOf(got).length) setLevels(levelsOf(got));
      if (!cursor) { setRows([]); setLast(null); }
      return;
    }
    setFailure(null);
    const { records, read: n, classification, other_levels } = got.data;
    setLevels(other_levels.length ? [classification, ...other_levels] : []);
    setRows(cursor ? [...rows, ...records] : records);
    setRead(cursor ? read_ + n : n);
    setLast(got.data);
    if (!cursor && records.length) shown(records[0].lineage_id, classification);
  }

  useEffect(() => { void load(); }, [JSON.stringify(asked), seen]);
  useEffect(() => { if (beside && !asked.classification && last?.classification !== beside) void load(); }, [beside]);
  useEffect(() => {
    if (typed === asked.q) return;
    const wait = setTimeout(() => search(typed), 350);
    return () => clearTimeout(wait);
  }, [typed]);
  useEffect(() => {
    if (asked.q !== searched.current) { searched.current = asked.q; setTyped(asked.q); }          // Back, or Forward
  }, [asked.q]);
  function search(words: string) {
    searched.current = words;
    ask({ ...asked, q: words });
  }

  const narrowed = Object.entries(asked).some(([name, value]) => value !== "" && name !== "classification" && !(waiting && name === "review"));
  const change = (name: keyof Asked) => (value: string) => ask({ ...asked, [name]: value });
  const drawn = !wanted || last?.classification === wanted ? rows : [];     // never one level's rows under another's name
  return (
    <section class="records" aria-label="Records">
      <form role="search" onSubmit={(event) => { event.preventDefault(); search(typed); }}>
        <input type="search" class="search" aria-label="Search the records" placeholder="Search questions, sources, ids"
          value={typed} maxLength={200} onInput={(event) => setTyped(event.currentTarget.value)} />
        <Chips name="What stands out" chips={FLAG_CHIPS} value={asked.flag} choose={change("flag")} />
        <Chips name="Review" chips={REVIEW_CHIPS} value={asked.review} choose={change("review")} />
        <details open={FURTHER.some((name) => asked[name] !== "")}>
          <summary>More filters</summary>
          <label class="field">
            <span>Came in through</span>
            <select name="record_scope" value={asked.record_scope} onChange={(event) => change("record_scope")(event.currentTarget.value)}>
              <option value="">Any door</option>
              {Object.entries(DOORS).map(([key, words]) => <option value={key}>{words}</option>)}
            </select>
          </label>
          <Field label="Scope, exactly" name="scope" value={asked.scope} change={change("scope")} />
          <Field label="Work unit, exactly" name="work_unit" value={asked.work_unit} change={change("work_unit")} />
          <Field label="Model, exactly" name="model" value={asked.model} change={change("model")} />
          <Field label="From (your time)" name="since" type="datetime-local" value={asked.since} change={change("since")} />
          <Field label="Up to (your time)" name="until" type="datetime-local" value={asked.until} change={change("until")} />
        </details>
      </form>
      {levels.length > 0 && (
        <label class="field level">
          <span>{wanted || !failure ? "Level shown" : "This instance holds records at several levels, and a list shows one. Choose it:"}</span>
          <select name="classification" value={wanted || (failure ? "" : last?.classification ?? "")}
            onChange={(event) => change("classification")(event.currentTarget.value)}>
            {failure && !wanted && <option value="">Choose a level</option>}
            {levels.map((level) => <option value={level}>{plainly(level)}</option>)}
          </select>
        </label>
      )}
      <div aria-live="polite" class="list-state">
        {failure && !levelsOf(failure).length && <p class="failure" role="alert"><Shown text={failure.say} /></p>}
        {!failure && !busy && rows.length === 0 && last && <p class="empty"><Shown text={nothing(last, read_, narrowed, waiting)} /></p>}
      </div>
      {waiting && last && <Questions level={last.classification} seen={seen} />}
      <ul class="cards">
        {drawn.map((row) => <Card key={row.lineage_id} row={row} open={row.lineage_id === open} pick={pick} />)}
      </ul>
      {last?.next && (
        <button type="button" class="further" disabled={busy} onClick={() => void load(last.next ?? undefined)}>
          {busy ? "Reading…" : waiting ? "Read further on" : "Read further back"}
        </button>
      )}
    </section>
  );
}
